# Native engine staged and end-to-end benchmark report

## Scope and method

This report records the reproducible CI benchmark from
[verification run 48417055811](https://github.com/KodBena/gorith-rex/actions/runs/48417055811),
on commit `c51a48df8d8978f727b5cceecf8228c1896ba6c9`.

Environment: GitHub-hosted Ubuntu runner, CPython 3.14.10, C++20 kernel
built with the repository's `-O2` release flags. Each timing is the median
of three repetitions. The sparse search budget is fixed at 48 expansions,
2 rewrite steps, 20,000 expression nodes, and 20,000 generated applications.

The Python measurement runs `optimize_best_first`. The native end-to-end
measurement runs the public
`execute(..., preference=NATIVE_REQUIRED)` API and includes Python input
validation, wire serialization, the C++ request parser/search, and replay of
the returned derivation against Python's typed rules and exact cost model.
Each supported native/Python pair is checked for equal rewrite plan,
baseline and total costs, stop reason, counters, and exact value preservation
before its timing is accepted.

The separate **native kernel + fixed ABI** measurement prepares the same
expression program, selected stable rule IDs, exact scaled prices, ctypes
buffers, and output structure once, outside the timed region. Each timed
sample then calls `rex_best_first` directly using those pre-marshalled
buffers. It includes the fixed ABI call, C++ request parsing/search, and
native result construction. It excludes Python request validation, Python
wire serialization/buffer preparation, and replay of the derivation. Its raw
rule IDs, paths, costs, counters, and stop reason are checked against the
public API's verified native receipt. This is a staged measurement, not a
pure matcher-only microbenchmark.

## Measurements

| Workload | Axes | Python end-to-end | Native end-to-end | Native kernel + fixed ABI | Python/native | Native disposition |
|---|---:|---:|---:|---:|---:|---|
| Sparse allocation | 24 | 586.360 ms | 7.226 ms | 3.969 ms | 81.14× | Served natively |
| Sparse allocation | 48 | 1850.225 ms | 23.356 ms | 12.854 ms | 79.22× | Served natively |
| Sparse allocation | 64 | 3159.210 ms | 42.331 ms | 24.054 ms | 74.63× | Served natively |
| Sparse allocation | 96 | 6772.273 ms | — | — | — | Explicit refusal: `expression_limit`; native maximum 64 axes |
| Scaled/permuted/shifted triangular | 5 | 0.226 ms | 0.372 ms | 0.014 ms | 0.61× | Served natively |
| Scaled/permuted/shifted odd-square | 5 | 0.264 ms | 0.372 ms | 0.013 ms | 0.71× | Served natively |
| Shifted periodic block with truncated tail | 7 | 0.777 ms | 0.475 ms | 0.020 ms | 1.64× | Served natively |
| Shifted multiplicity coalescing | 7 | 0.703 ms | 0.438 ms | 0.019 ms | 1.61× | Served natively |

The 96-axis refusal itself took a median 0.182 ms and reported:
`left dot-product vector has 96 axes; native limit is 64`. It is not
presented as a native optimization time and no Python fallback is attributed
to native execution.

## Interpretation and limits

- The native path provides approximately 74.6–81.1× lower end-to-end latency
  on these sparse allocations within the 64-axis envelope. The corresponding
  bounded Python searches take hundreds of milliseconds to several seconds
  and hit the 48-expansion budget.
- The triangular and odd-square cases are slower end-to-end through the
  native public API (0.372 ms versus 0.226 ms, and 0.372 ms versus 0.264 ms).
  Their direct native kernel + fixed ABI calls take 0.014 ms and 0.013 ms.
  The measured end-to-end excess is therefore outside the timed C++ request
  processing/search call; it is in the excluded Python-side validation,
  serialization/buffer preparation, and derivation replay collectively.
  This benchmark does **not** isolate those three Python-side stages from
  one another, so it does not claim which one dominates. The earlier
  attribution of the micro-fixture excess to ABI crossing/replay specifically
  is withdrawn; the staged measurement now supports only the collective
  boundary/preparation/replay conclusion.
- The periodic and multiplicity examples show a modest native end-to-end
  advantage (about 1.6×) at these sizes.
- Sparse workloads stop at the configured expansion limit; these timings do
  not claim that search converged or found a global optimum. The VectorSum
  cases complete under the same budgets.
- The 64-axis and 64-rewrite limits remain explicit capability boundaries.
  Inputs outside them receive a typed native refusal. Raising those bounds
  requires a separate integer-width, memory, and ABI analysis.
- Measurements are from one hosted-runner environment and three repetitions.
  They characterize these fixtures and this budget, not every deployment CPU,
  Gorith allocation, or cost profile. Sub-millisecond medians should be read
  as small-fixture observations, not universal crossover thresholds.

The benchmark is executable as
`python benchmarks/benchmark_engine.py --repeat 3`; CI treats a parity
failure or an unexpected refusal as a failed verification gate.
