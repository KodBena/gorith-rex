# Native engine end-to-end benchmark report

## Scope and method

This report records the reproducible CI benchmark from
[verification run 48394624661](https://github.com/KodBena/gorith-rex/actions/runs/48394624661),
on commit `7a59b4c410b70720868d9fc4e77c497ea86fb93b`.

Environment: GitHub-hosted Ubuntu 26.04.1 runner, CPython 3.14.10, C++20
kernel built with the repository's `-O2` release flags. Each row is the
median of three end-to-end runs. The sparse search budget is fixed at 48
expansions, 2 rewrite steps, 20,000 expression nodes, and 20,000 generated
applications.

The Python measurement runs `optimize_best_first`. The native measurement
runs the public `execute(..., preference=NATIVE_REQUIRED)` API and includes
Python input validation, wire serialization, the C++ search, and replay of
the returned derivation against Python's typed rules and exact cost model.
Each supported native/Python pair is checked for equal rewrite plan, baseline
and total costs, stop reason, counters, and exact value preservation before
its timing is accepted. These are not matcher-only timings.

## Measurements

| Workload | Axes | Python median | Native median | Python/native | Native disposition |
|---|---:|---:|---:|---:|---|
| Sparse allocation | 24 | 820.832 ms | 9.223 ms | 89.00× | Served natively |
| Sparse allocation | 48 | 2458.544 ms | 29.704 ms | 82.77× | Served natively |
| Sparse allocation | 64 | 4176.182 ms | 56.423 ms | 74.02× | Served natively |
| Sparse allocation | 96 | 8898.496 ms | — | — | Explicit refusal: `expression_limit`; native maximum 64 axes |
| Scaled/permuted/shifted triangular | 5 | 0.343 ms | 0.507 ms | 0.68× | Served natively |
| Scaled/permuted/shifted odd-square | 5 | 0.361 ms | 0.520 ms | 0.69× | Served natively |
| Shifted periodic block with truncated tail | 7 | 1.133 ms | 0.660 ms | 1.72× | Served natively |
| Shifted multiplicity coalescing | 7 | 1.003 ms | 0.624 ms | 1.61× | Served natively |

The 96-axis refusal itself took a median 0.270 ms and reported:
`left dot-product vector has 96 axes; native limit is 64`. It is not
presented as a native optimization time and no Python fallback is attributed
to native execution.

## Interpretation and limits

- The native path provides approximately 74–89× lower end-to-end latency on
  these sparse allocations within the 64-axis envelope. The corresponding
  bounded Python searches take seconds and hit the 48-expansion budget.
- The small triangular and odd-square cases are faster in Python. On such
  tiny inputs, crossing the Python/C ABI and replaying the result costs more
  than the matcher/search saved. Native availability is a throughput option,
  not a promise of lower latency for every expression.
- The periodic and multiplicity examples show a modest native advantage
  (about 1.6–1.7×) at these sizes.
- Sparse workloads stop at the configured expansion limit; these timings do
  not claim that search converged or found a global optimum. The VectorSum
  cases complete under the same budgets.
- The 64-axis and 64-rewrite limits remain explicit capability boundaries.
  Inputs outside them receive a typed native refusal. Raising those bounds
  requires a separate integer-width, memory, and ABI analysis.
- Measurements are from one hosted-runner environment and three repetitions.
  They characterize these fixtures and this budget, not every deployment CPU,
  Gorith allocation, or cost profile.

The benchmark is executable as
`python benchmarks/benchmark_engine.py --repeat 3`; CI treats a parity
failure or an unexpected refusal as a failed verification gate.
