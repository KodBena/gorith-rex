# AGENTS.md — gorith-rex contributor instructions

## Mission and repository boundary

gorith-rex is an independent Python library for exact-integer arithmetic
expression rewriting, initially intended to recommend lower-effort evaluations
of gorith MAC allocations. Preserve its independence.

- Do not add runtime imports from gorith. The integration boundary is a
  validated arithmetic value translated into gorith-rex's own domain types;
  see [docs/integration.md](docs/integration.md).
- Do not import cache, board, exercise-session, persistence, clock, terminal,
  or web-UI concepts into the rewrite engine.
- Keep the library useful without gorith. A different caller should be able to
  construct a `LinearForm` or `DotProduct`, inject a catalogue, cost model and
  optimizer, and consume an `OptimizationResult`.
- Read [consult.md](consult.md) as a research source, not as the executable
  specification. A proposal's presence there does not establish that its
  identity, preconditions, cost unit, or claimed usefulness have been proven.

## Governing design law

Read the repository copies of [ADR-0000](docs/adr/0000-the-alpha-and-the-omega-type-driven-design.md)
and [ADR-0012](docs/adr/0012-compositional-and-structural-hygiene.md) in full
before substantial structural work. They are governing documents, not optional
style guidance. Also read [ADR-0013](docs/adr/0013-execution-integrity.md) when
accepting a multi-step work order or reviewing task completion.

The practical consequences are:

1. **Types establish the design.** Define domain values, valid states, and
   collaborator contracts before implementation. Prefer constructors and
   boundary decoders that reject values they cannot honour.
2. **One fact, one change-sized home.** Keep each rule's identity and
   implementation in one rule module; catalogue composition in its catalogue
   module; cost policy in the cost model/profile; and the rule concordance in
   its single documentation home.
3. **Explicit seams and one-owner collaborators.** Rules do not own search or
   costs. The optimizer does not own rule algebra. Evaluation planning does not
   own arithmetic syntax. Presentation does not own sessions or persistence.
4. **Functional core.** Arithmetic values, rewrite applications, evaluation
   plans, and cost profiles are immutable data. Rewrites return values; they do
   not mutate expressions in place. Effects belong at explicit caller
   boundaries.
5. **Exactness and loud refusal.** Use integer arithmetic and explicit exact
   quotients. A candidate that violates its preconditions must not be emitted.
   Never turn failed divisibility, parity, or pattern checks into an
   approximation or float.
6. **No speculative weakening.** Do not weaken typing, validation, search
   bounds, or verification merely to make a local change convenient.

Before fixing a defect, ask both questions in order:

- What general defect class is this, and what type or typing discipline would
  have made that class unrepresentable?
- What operational lapse allowed this instance to be introduced or remain
  undetected?

A symptom-only patch that leaves the defect class representable is not an
acceptable default remedy.

## Architectural map

The intended dependency direction is:

- **Domain syntax:** `src/gorith_rex/domain.py` owns `LinearForm`, `AxisId`,
  `Vector`, `ShiftedVector`, `DotProduct`, `VectorSum`, and the immutable
  `Expression` algebra.
- **Expression operations:** `src/gorith_rex/expression.py` owns constructors,
  traversal, copy-on-write replacement, node counting, and rendering helpers.
- **Interpretation:** `fold_expression` and `ExpressionAlgebra` define the
  catamorphism/interpreter seam; exact integer interpretation is
  `expression_value`.
- **Rule API and evidence:** `src/gorith_rex/rules/api.py` owns
  `RewriteRule`, `RuleCandidate`, `RewriteApplication`, and
  `RewriteCatalogue`; `rules/witnesses.py` owns typed rewrite evidence.
- **Rule implementations:** one independently reviewable module per rule
  under `src/gorith_rex/rules/`.
- **Default composition:** `rules/catalogue.py`; a new rule is not available
  in the default engine until deliberately registered there.
- **Costs:** `src/gorith_rex/costs.py` and packaged
  `src/gorith_rex/default-costs.toml`.
- **Evaluation planning:** `src/gorith_rex/evaluation.py` owns independent
  residual tasks, task references, pending operation syntax, task schedule,
  trace, and the replaceable `EvaluationPlanner` contract.
- **Search:** `src/gorith_rex/optimizer.py` owns bounded rewrite-graph
  exploration. It does not own rule algebra or evaluation-plan representation.
- **Presentation:** `src/gorith_rex/presentation.py` and
  `evaluation.render_evaluation_plan` are pure renderers.
- **Public API:** `src/gorith_rex/__init__.py` exports types intended to be
  supported package contracts.

See [docs/architecture.md](docs/architecture.md) for the full structural,
search, cost, and evaluation contracts.

## Structural preservation law

The expression's integer denotation is not its complete identity.
Mathematically equivalent expressions may carry different operation trees,
vector axes, rewrite histories, task boundaries, and human costs. Preserve that
information categorically:

- The validated `LinearForm` boundary translates to a first-class `DotProduct`.
  Do not flatten paired vectors into a `Sum` of `Product` nodes at input time.
- Vector components carry stable `AxisId` values. Pairing is by identity, not
  current tuple position. Selection and transposition preserve those IDs.
- `ShiftedVector` represents a shared affine offset. Do not expand it into
  unrelated literals unless an explicit rewrite justifies that transformation
  and retains its witness.
- `VectorSum` is the explicit all-ones reduction result. Do not silently
  flatten it into literals in a rule or constructor.
- Do not erase identity factors in constructors. An identity transformation
  that matters to a derivation is an explicit rule, not hidden normalization.
- Do not encode structural facts only in explanation strings.
  `RewriteApplication.witness` is typed evidence; custom cost interpreters may
  inspect axes, block partitions, offsets, divisors, and rule-specific data.
- `PrimitiveOperation` and `OperationSite` retain exact operands, result,
  expression path, optional axis identity, and vector side. Do not reduce them
  to flat operation counts.
- `EvaluationPlan` is data: independently resolvable tasks plus a multi-hole
  pending assembly. Do not replace it with opaque Python closures. The
  assembly may retain arbitrary subexpressions and any number of task holes.
- `ExpressionAlgebra` and `fold_expression` provide independent interpretation
  of the same syntax. Add interpreters without changing the syntax's owner or
  collapsing distinctions needed by other interpreters.

Erasing vector axes, rewrite evidence, operation order, affine shifts, task
boundaries, or pending operations is an architectural change, not a harmless
presentation simplification. It requires an explicit design decision and
updated tests and documentation.

## Rewrite-rule change protocol

Whenever a new rewrite rule is implemented:

1. Give it a stable, descriptive rule ID and a dedicated implementation
   module. Keep its algebra, applicability conditions, and explanation
   together.
2. State the exact identity and all integral preconditions before coding:
   positivity/sign requirements, parity, divisibility, non-zero denominators,
   index/block structure, and parameter bounds. Identify whether the rule is
   atomic or a macro.
3. Add a typed witness for every structural fact a later interpreter may
   need. Test that the witness corresponds to the axes, values, blocks, and
   offsets actually changed.
4. Add focused tests for valid applications, refused/non-applicable cases,
   exact value preservation, and composition with another rule where
   meaningful. Include counterexamples to non-trivial preconditions.
5. Register the rule deliberately in the intended catalogue, export it only
   if it belongs in the public API, and add its configured cost wherever the
   enabled catalogue requires one. Missing prices must fail loudly.
6. **Update [docs/rewrite-catalogue.md](docs/rewrite-catalogue.md) in the same
   change.** Mark it Implemented, record its stable ID, state behaviour and
   effective preconditions in your own words, link to the originating consult
   passage or derivation when one exists, and preserve important mathematical
   caveats. For a new proposal, say so explicitly; do not fabricate provenance.
7. Keep [consult.md](consult.md) as the research/source record unless the
   maintainer explicitly asks to revise it. Do not copy its prose verbatim into
   the concordance.
8. If the rule belongs to the default catalogue, or an existing default rule's
   behaviour changes, mirror it in `native/rex_kernel.cpp` in the same change, or
   make `native_search` decline the new catalogue. `tests/test_native.py` runs
   the kernel against the Python strategy and fails on any divergence in plans or
   counters; do not weaken it to make a port pass.

The converse also applies: adding a paragraph to the concordance does not
implement a rule. Status must reflect code actually registered in the relevant
catalogue.

## Cost-model discipline

- Costs apply to rewrite applications and primitive operations. They estimate
  human effort; they are not algebraic facts.
- Keep costs configurable. Do not encode fixed rule priorities in the optimizer
  or individual rule implementations.
- Rewrite-cost callbacks receive the complete application and typed witness.
  Primitive-cost callbacks receive exact operands, result, operation kind,
  expression path, and optional axis/vector-side provenance.
- Preserve enough structure for future models to price transpositions per axis
  and estimate addition effort from operand digits and carry propagation.
- Use an immutable cost-model snapshot for one optimization run. A model that
  changes during search undermines reproducibility and Dijkstra's
  non-negative-edge assumptions.
- The packaged default profile is provisional. Never describe its values as
  empirically calibrated until exercise data supports that claim.
- The current objective does not separately price working-memory occupancy or
  task scheduling. Do not claim that it does; the evaluation plan preserves
  that structure for future interpreters.
- The teacher objective requires five cost components; only the first two are
  serviced today. `docs/architecture.md` owns the contract and
  `docs/work-orders/human-cost-model.md` the motivation.
- Declare `cost_locality` on a model. Locality-dependent optimisations (today,
  leaf pruning) run only for `CostLocality.LOCAL`; a model that declares nothing
  gets none; a `NON_LOCAL` model is refused until the extended contracts in
  `docs/architecture.md` are implemented. Never keep an expression-only frontier
  key while charging for derivation history.

## Search and evaluation semantics

The initial optimizer is bounded Dijkstra over a directed graph of exact,
value-preserving rewrite applications. It minimizes accumulated rewrite cost
plus explicit primitive-operation cost of the terminal expression.

- Keep all edge costs finite and non-negative when using Dijkstra.
- `optimize` is the exact reference strategy. Other strategies, such as
  `optimize_best_first`, are injected behind the `Optimizer` protocol, must
  preserve the contracts in `docs/architecture.md`, and are tested
  differentially against `optimize` before they are trusted.
- Preserve explicit bounds on expansions, rewrite depth, expression size, and
  generated applications.
- A truncated search returns a best-known plan, not a proven global optimum.
  Preserve and expose the reason the search stopped.
- Keep a derivation replayable: each application identifies its source
  expression, path, replacement/result, rule identity, explanation, and
  witness.
- `EvaluationPlanner` is an independent collaborator. The default planner is
  conservative and expression-directed; callers can inject another task
  decomposition/order without changing the plan representation.
- Do not silently discard equally valuable or structurally distinct
  derivations if doing so changes the declared search contract.

If replacing the search strategy, retain the shared input/output contract and
document any changed optimality or completion guarantees.

## Verification and working practice

- Use strict type annotations on public and internal functions; the project
  config targets `mypy --strict`. Fix typing at the design boundary rather
  than layering casts over an unclear contract.
- Run focused rule tests first, then `python -m pytest`. Run
  `python -m mypy --strict` and Ruff when available.
- After any change to `native/rex_kernel.cpp`, also run `tests/test_native.py`
  against the sanitizer build (`make -C native asan`, then the command in
  `native/Makefile`). A relocating-storage bug in the kernel passed ordinary builds
  and was found only because a differential run depended on call history.
- Run under the declared Python floor (currently Python 3.14+) before claiming
  version compatibility. If a tool is unavailable, state that it was not run;
  do not imply a passing result or relax the version floor to accommodate an
  older runner.
- For exact arithmetic changes, independently check representative identities
  and include boundary/counterexample tests.
- Keep commits coherent and bisectable. Do not amend or force-push shared
  history; use append-only commits. Do not touch unrelated branches or merge
  into `main` unless explicitly requested.
- Work on the requested feature branch. Before publishing, verify the diff
  against its actual base and ensure relevant gates pass.
- Do the commissioned work rather than substituting a status memo for
  implementation. Report what changed, what was tested, and what remains
  unverified precisely.

## Documentation ownership

- `consult.md` is the accumulated research conversation/work order and source
  context.
- `docs/rewrite-catalogue.md` is the canonical rule concordance and current
  implementation-status register.
- `docs/architecture.md` owns architecture, algebra, evaluation, cost, and
  search contracts.
- `docs/work-orders/` holds open work orders. They state motivation and
  acceptance criteria; the contracts that result belong in `docs/architecture.md`.
- `docs/integration.md` owns the caller boundary with gorith.
- `src/gorith_rex/default-costs.toml` owns provisional packaged cost values.

When in doubt, update the one document that owns the fact; do not create a
second catalogue or duplicate a cost table in prose.
