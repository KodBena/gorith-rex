# Handoff: gorith-rex optimizer speed work

Written at the end of a long session so a new one can continue without the history.
Every number names its context. "Corpus" means the 28 synthetic forms in `bench_corpus.py`;
"real" means the 100 instances in the user's `rex-report.json` (katago nncache, threshold 0.75).
Timings are from a one-core sandbox, Python 3.14.6, provisional default cost profile.

## 1. State of the repository

- Repo `gorith-rex`, branch `feat/composable-expression-optimizer`, base `76ffefc`, HEAD `51a6432`.
  Nine commits on top of the base, delivered as `0001`..`0009-*.patch` and `gorith-rex.tar.gz`
  (the archive has the full `.git`; it excludes `native/build/`, so rebuild the kernel).
- Tests: 124 pass (~25 s). `mypy --strict` reports 23 errors that existed before this work
  (in `costs`, `domain`, `evaluation`, `rules/abel`, `baseline`, `coalesce`, `radix`); none were added
  and none were fixed (ADR-0004: minimal touch). Ruff has pre-existing findings; the `B008` on
  `SearchLimits()` defaults mirrors the `Optimizer` protocol and was kept.
- Set-up in a fresh sandbox:
  ```
  tar xzf gorith-rex.tar.gz && cd gorith-rex
  uv python install 3.14 && uv venv --python 3.14 .venv && . .venv/bin/activate
  uv pip install -e '.[test]'          # add ruff if wanted
  make -C native                       # builds native/build/librex_kernel.so (needs g++, C++20)
  python -m pytest -q
  ```
- Background processes are killed when the tool call that started them ends; keep any run under ~285 s
  and in the foreground.

## 2. What was built, by commit

| Commit | Change | Measured effect (context) |
|---|---|---|
| `32f99d9` | `DotProduct.axis_pairs` linear instead of quadratic | ~1.1x (corpus) |
| `d47ad76` | per-node integer value cache; `fold_expression(memo=...)` | ~1.44x on top (corpus) |
| `803a755` | leaf pruning: a state at the depth limit that is provably strictly worse than the incumbent is not queued (exact, uses cost locality) | 1.68x at equal work, 10x fewer expansions (corpus, complete searches) |
| `b600251`, `51823cc` | `CostLocality` (`LOCAL`, `NON_LOCAL`); pruning only for `LOCAL`; `NON_LOCAL` models refused; undeclared models get no pruning | behaviour/contract |
| `cd24369` | docs for the human-cognitive work order (`docs/work-orders/human-cost-model.md`, `docs/architecture.md`, `AGENTS.md`) | docs |
| `f4665c3` | shared `locality.py` (`ReplacementCosts`, `exceeds_incumbent`) and `check_search_inputs` | refactor |
| `3df9e42` | `optimize_best_first`: anytime strategy, queue by accumulated + terminal cost, evaluates every generated state | see section 4 |
| `51a6432` | native C++20 kernel (`native/rex_kernel.cpp`) + `native.py` (`native_search`, `optimize_native`) | see section 4 |

Contracts to keep in mind (owner documents in brackets):
- `optimize` is the exact reference; other strategies sit behind the `Optimizer` protocol and are tested
  differentially against it [architecture.md "Search strategies"].
- Leaf pruning and incremental costing are sound only for a model declaring `CostLocality.LOCAL`
  [architecture.md "Leaf pruning and cost locality"].
- Native kernel: an accelerator, never a source of truth. It proposes `(rule, application index, path)`
  steps; Python replays them through the typed rules and raises `NativeKernelMismatch` on any disagreement.
  It serves only the default ten-rule catalogue and a flat `CostProfile` with at most nine decimals and
  int64 values; otherwise `native_search` returns `None` and `optimize_native` uses Python
  [architecture.md "Native accelerator"].
- Changing a default rule in Python means mirroring it in `native/rex_kernel.cpp` in the same change
  [AGENTS.md rule-change protocol, step 8].

## 3. What the real benchmark showed

- Instances: 1 to 10 terms (median 4), weights at most 18 and near-consecutive from 1, coefficients at
  most 10, exact value at most 159. The user's "max length 7" was approximate.
- The report was produced with the patched code (counters match HEAD exactly): median 850 ms, p95 3.9 s,
  max ~10 s per optimize call; everything else in the pipeline is under 1 ms.
- Winning plans use only four rules: transposition (95 steps), ones-reduction (87), coalescing (61),
  unit extraction (38). The other six never win in 100 plans (also true across 40 randomly perturbed cost
  tables on the synthetic corpus). Do not read that as licence to drop rules.
- The "optimal" strategy truncated three searches at the application limit; two returned suboptimal plans:
  n=10 gave 18.45 against an exact 16.15, n=8 gave 15.65 against 15.30.
- 28 of 100 optimal plans use all 4 allowed rewrites, so the horizon binds. On the 26 of those with at most
  6 terms, horizon 5 or 6 found a cheaper plan in 3 (for example 11.80 to 9.75). Every deeper run hit its
  40,000-application budget, so this is evidence, not proof.

## 4. Performance now (real instances unless stated)

| Search | Plan quality | Time |
|---|---|---|
| Python `optimize_best_first`, 3,000 applications | optimal 100/100 | median 166 ms, max 293 ms |
| native, complete (certified) | optimal 100/100 | median 6 ms, p95 33 ms, max 0.2-0.35 s (n=10, n=8) |
| native, 3,000 applications | optimal 100/100 | median 2.6 ms, p95 3.4 ms |
| native, 10,000 applications | optimal 100/100 | max 16 ms |
| native, 1,000 applications | optimal 94/100, worst +12.7% | ~2 ms |

- The kernel matches the Python best-first strategy exactly (plan steps, result, total, counters, stop
  reason) on 100/100 real instances. 24 native tests; 18 behaviour-changing mutations of the C++ are each
  caught (2 further mutants were equivalent). The whole native suite passes under ASan+UBSan.
- Bug found and fixed on the way: rules held pointers into the interner's key vector across interning
  (use-after-free; results depended on earlier calls). Keys now live in a chunked arena.
- Default `SearchLimits` (10,000 expansions, 50,000 applications) still truncate n >= 8; pass larger limits
  with the native strategy.

## 5. Findings that closed off options (so they need not be re-tried)

- Cached structural hashes: ~1% (cProfile had suggested 10%). Trusted `Cost.__add__`: ~2%. Incremental
  `node_count` and a subtree-cost cache: no net gain. None were kept.
- Early stopping on a small budget is unsafe across cost tables: with Dijkstra order, a 5,000-expansion
  budget was optimal in 34/40 runs but up to +95% worse otherwise. Best-first fares far better but keeps
  a heavy tail at very small budgets.
- Decomposing into independent sub-problems looks weak at horizon 4: distinct non-root subtrees (13k-26k)
  exceed states (8k-17k) on synthetic forms. It may matter at larger horizons (unmeasured).
- E-graphs: poor fit while costs may be asymmetric (operand order can carry cost); only safe for identities
  proven cost-invariant. The user noted this independently.
- `consult_2.md` (the user's external suggestions): its sizing (branching in the hundreds, depth in the
  tens) does not match the data (depth 4, roughly 10-25 applications per state). Anytime search with a
  bound is right and is what exists. CP-SAT or value-level reformulation would yield integer programs, not
  rule-based derivations with typed witnesses. Admissible-A* ideas (value-relaxation table, additive
  decomposition) are untried; with certified search at 6-350 ms the pressure is low. Its own text says
  history-dependent costs need an augmented state or CP-SAT, which matches the work order.

## 6. Open items, roughly in priority order

1. **Unanswered question to the user:** will the coefficient tables be one price per operation kind (like
   the current profile), or depend on operand size, digits or site? A flat table can be passed to the
   kernel as data; operand-dependent prices need the kernel extended to carry operands. The user expected
   to supply some data before the end of the week.
2. Wire `optimize_native` into the user's CLI/harness (not visible in this repo); choose limits. Suggested:
   a budget of ~10,000 applications for interactive use, and a complete search where a certificate is
   wanted. Decide whether to certify in the background.
3. Consider a deeper horizon (5-6 rewrites): measure on real instances with the native complete search
   (state count grows roughly 8x per level; check time and memory).
4. The work order's non-local components (live intermediates, scheduling, cumulative axis bookkeeping) are
   specified but not implemented: needs a plan-level pricing hook and, for history, a typed search context
   (see architecture.md "Extended contracts for non-local models"). The kernel does not support them.
5. Native packaging: only a `.so` loader exists (`native/build/`, `gorith_rex/_native/`, or `REX_NATIVE_LIB`);
   no wheel build, no macOS or Windows path, no CI job for the sanitizer build.
6. Optional: native hot-loop tuning (~1.8 microseconds per generated application now).

## 7. How to verify quickly

- `python -m pytest -q` (124 tests); `tests/test_native.py` builds the kernel itself with g++.
- Sanitizer build: `make -C native asan`, then run `tests/test_native.py` with
  `LD_PRELOAD="$(g++ -print-file-name=libasan.so) $(g++ -print-file-name=libstdc++.so)"`,
  `ASAN_OPTIONS=detect_leaks=0` and `REX_NATIVE_LIB=native/build/librex_kernel_asan.so`
  (libstdc++ must be preloaded or ASan aborts on the first C++ exception).
- Re-analyse a report: `python real_bench.py path/to/rex-report.json` from the repo root.
- mypy: compare against the 23 pre-existing errors, ignoring line numbers and the "Found N errors" count.

## 8. Working rules from the user and the repo

- Read `AGENTS.md` first; it requires reading ADR-0000 and ADR-0012 in full before structural work.
  ADR-0009 (performance discipline) is written for a frontend: its rule that a performance claim is either
  substantiated or marked unsubstantiated applies here.
- Understated ("lagom") tone; token-conscious but not at the cost of rigor. Name the context of every
  measurement and do not carry a number into a different context.
- Do not narrow mandated work; if something looks costly, put a neutral cost-of-doing versus
  cost-of-skipping question and keep doing it. Never tune constants that cannot give a large structural gain.
- Commits are append-only, with evidence and contexts in the message. When delivering files, include the
  `git am` command line.
- The user explicitly delegated search strategy and implementation language to the assistant.

## 9. Files delivered alongside this note

- `gorith-rex.tar.gz`; `0001`..`0009-*.patch`.
- `real_bench.py` (analyse a report), `bf_check.py` and `bf_budget.py` (best-first versus exact),
  `difftables.py` (pruned versus unpruned across cost tables), `bench_corpus.py`, `bench_corpus_big.py`,
  `compare.py` (corpus benchmark and equivalence check). The benchmark scripts expect `SRC` to point at
  the repo's `src` directory (default `./src`) and `bench_corpus.py` to sit beside them.
