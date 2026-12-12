# gorith-rex

`gorith-rex` is an independent, typed expression-rewriting engine for human
arithmetic. It accepts a sparse positive-integer linear form (the shape of a
`gorith` MAC allocation), preserves it as a paired-vector dot product, searches
composable value-preserving rewrites, and returns a replayable derivation plus
a compositional human evaluation plan.

The repository is deliberately independent of `gorith`: it has no runtime
imports from that project, no cache/session/persistence code, and no UI
framework. A caller translates its arithmetic input into `LinearForm` and
owns when and where to display the result.

## Install and try

The package targets Python 3.14 or newer and has no mandatory third-party
runtime dependencies.

```sh
python -m pip install -e '.[test]'
make -C native
python -m pytest
python -m mypy --strict
```

The native library is optional for Python-only use. On Linux, the normal
package build automatically compiles the C++20 kernel locally when `make`
and a C++20 compiler (`g++`, `c++`, or `clang++`) are available. The build
stages the resulting shared library and the matching C++ source, ABI header,
and Makefile into `gorith_rex/_native/`; no separate staging command is
required. The wheel is tagged `py3-none-<platform>`: the native C ABI is
independent of the CPython ABI, while the shared object is tied to the build
platform and architecture.

Build a wheel directly from this checkout:

```sh
python -m pip wheel . --no-deps --wheel-dir dist
```

This compiles the binary on the machine performing the package build. It
does not download or use a GitHub-built wheel. If the Linux build lacks
`make` or a C++20 compiler, package construction reports that native
compilation was skipped and keeps the Python optimizer installable;
native-required execution then remains unavailable. A source checkout can
still build the kernel explicitly with `make -C native`, which places it at
`native/build/librex_kernel.so`. Set `REX_NATIVE_LIB` only when deploying
a separately built library outside the package's normal `_native` location.

A minimal use from Python:

```python
from gorith_rex import (
    LinearForm,
    default_catalogue,
    load_default_cost_profile,
    optimize_linear_form,
    render_optimization,
)

form = LinearForm.from_pairs(((3, 5), (7, 6), (10, 5)))
costs = load_default_cost_profile()
result = optimize_linear_form(form, default_catalogue(), costs)
print(render_optimization(result))
```

The initial problem is preserved as two aligned vector rows, not flattened into
a scalar sum:

```text
[ 3  7  10 ]
[ 5  6   5 ]
```

For direct use, `DotProduct`, `Vector`, `ShiftedVector`, `VectorSum`, and stable
`AxisId` values are public domain types. A dot product pairs its components by
axis identity, preserving those identities when one factor is transposed or a
block is selected. `ShiftedVector` retains common offsets such as
`[1 2 3] + 5 × [1 1 1]` without expanding the relationship into unrelated
literals.

## Arithmetic syntax and interpretation

The immutable `Expression` constructors form an initial algebra.
`fold_expression` is its catamorphism: independent interpreters can give the
same syntax exact-integer, rendering, node-count, or cost interpretations.
`expression_value` is the exact-integer interpretation. Equal integer values
do not imply structurally interchangeable expressions.

Every rewrite application carries typed rule evidence and a separate,
rule-independent structural footprint. Footprints distinguish localized
source/result correspondences, insertions, removals, broad effects, and
explicitly unlocalizable mappings. Their addresses are validated against the
matched before/after subexpressions; vector components are addressed by stable
`AxisId`, not tuple position. Native search receipts are replayed through the
Python rule contracts, so the same provenance is attached without a second
C++ implementation or a wire-format change.

## Compositional evaluation

`RewritePlan` contains a separate `EvaluationPlan`. It consists of named,
independently resolvable residual tasks and an inspectable multi-hole assembly
expression containing task references and pending operations. For example,
a plan can retain `3 × □t1` while task `t1` resolves `8 + 11 + 5`; several
tasks can also be resolved independently and substituted into a larger
pending expression. These are data structures, not opaque Python closures.

`EvaluationPlanner` is replaceable independently of the optimizer. Different
planners can choose different decompositions or task orders without changing
the mathematical expression, rewrite contracts, or evaluation-plan
representation.

See the [architecture contract](docs/architecture.md), the
[rewrite-rule concordance](docs/rewrite-catalogue.md), the
[capability manifest contract](docs/capabilities.md), the
[end-to-end native benchmark report](docs/native-benchmark-report.md), and
the [gorith integration seam](docs/integration.md).

## Current built-in rules

The built-in catalogue includes global GCD extraction, per-axis local factor
transposition, equal-coefficient coalescing, minimum-baseline peeling, Abel
suffix transformation, radix digit transposition, unit coefficient
extraction, ones-vector reduction, uniform vector-offset distribution, and
constant-coefficient block splitting. Other rules in `consult.md` remain
candidates until implemented and tested.

## Optional VectorSum recognitions

The opt-in `vector_sum_catalogue()` adds exact recognizers for scaled
triangular-number and first-odd-number permutations, repeated periodic blocks
with a truncated tail, and equal-value multiplicities represented as actual
multiplicity `DotProduct` nodes with typed source-axis witnesses. The default
catalogue remains the original ten rules. Runtime native availability is published by `discover_capabilities()` and
checked against the built-in rule registry. Callers select any ordered subset
by stable `RuleId` through `catalogue_for()`; the default membership is not
silently expanded.
The Python matcher contracts are authoritative, and every native derivation is
replayed against them before it is accepted. See the [VectorSum section of the
rewrite concordance](docs/rewrite-catalogue.md#vectorsum-human-recognition-rules)
for identities, preconditions, limitations, and further candidates.

## Costs and search

The next integration work is specified in the [arithmetic procedure cost-integration work order](docs/work-orders/arithmetic-procedure-cost-integration.md), including the non-associative cost of n-ary operation trees and the staged measurement-to-profile and SPA path.

The default optimizer, `optimize`, uses bounded Dijkstra search. Its current
objective is rewrite cost plus primitive-operation cost. Search limits cap
expansions, rewrite depth, expression size, and generated applications. An
incomplete search returns a best-known plan but does not claim a global optimum.

`execute()` reports the engine that actually served a request. Use
`ExecutionPreference.NATIVE_REQUIRED` to require native execution and receive
a typed refusal when the request is unsupported; use
`ExecutionPreference.PREFER_NATIVE` to allow a Python fallback that is
explicitly marked `ExecutionBackend.PYTHON` with its native refusal reason.
`optimize_native()` is native-only and raises `NativeExecutionRefused` rather
than hiding a fallback. Build the kernel with `make -C native`; it requires a
C++20 compiler and adds no Python dependency.

`optimize_best_first` is an alternative strategy over the same graph, objective,
and limits. It orders the search by the projected total of each state, so it
reaches good plans much sooner, which suits a small application budget and
interactive use. Run to completion it returns the same optimal total as
`optimize`; pass it as the `optimizer` argument of `optimize_linear_form`.

`CostModel` receives full rewrite witnesses and primitive operations with
exact operands, expression paths, and optional vector-axis identities. This
preserves information needed for later models that price per-axis
transpositions or estimate addition effort from operand digits and carry
propagation. The packaged profile is provisional relative effort, not
empirically calibrated human data. The current objective does not yet assign a
separate price to working-memory occupancy or evaluation-task scheduling;
the evaluation plan preserves that structure for a future interpreter.
