# Integration boundary with gorith

gorith-rex is a side repository and has no import dependency on gorith. The
caller translates only the mathematical content of a validated MAC allocation
into a Rex expression, selects built-in rewrite IDs, injects one immutable cost
snapshot, and consumes a replayable derivation. Rex owns rule registration,
catalogue validation, Decimal validation, and native capability discovery;
Gorith must not maintain a second registry or instantiate internal rule classes.

## Discover capabilities and select rules

```python
from gorith_rex import (
    RuleId,
    catalogue_for,
    discover_capabilities,
)

manifest = discover_capabilities()
public_manifest = manifest.to_dict()  # JSON serializable, schema_version = 1

# Select any registered subset/order by its stable public IDs.
catalogue = catalogue_for((
    RuleId("ones_vector_reduction"),
    RuleId("vector_sum_triangular_recognition"),
    RuleId("vector_sum_multiplicity_coalescing"),
))
```

`catalogue_for` rejects unknown and duplicate IDs and preserves caller order
as the deterministic search tie-break. All four VectorSum rules are registered
opt-in; the unchanged ten-rule `default_catalogue()` does not acquire them
implicitly.

The capability manifest distinguishes Python and native implementation
availability from input-dependent applicability. Each rule entry contains its
stable ID, description, matcher preconditions, and default-catalogue status.
The native section reports the runtime ABI/wire versions, registered native
IDs, finite request limits, integer width, exact-price precision, and native
binary digest. Manifest discovery fails if the Python registry's declared
native handlers and the loaded C++ registry drift.

## Construct an immutable cost snapshot

```python
from decimal import Decimal
from gorith_rex import (
    PrimitiveKind,
    make_cost_profile,
    load_default_cost_profile,
    validate_cost_profile,
)

# The packaged profile prices all fourteen registered rules and all five
# primitive operation kinds. It can be validated against a selected subset.
costs = load_default_cost_profile()
validate_cost_profile(costs, catalogue)
```

Applications with user-selected prices should construct the snapshot through
`make_cost_profile(catalogue, identity=..., rewrite_prices=...,
primitive_prices=...)`. The mapping must include exactly one price for every
selected rule ID and all five primitive kinds: addition, subtraction,
multiplication, exact division, and power. Values must be Python `int` or
`Decimal`; binary floats are rejected. Rex enforces finite, non-negative
prices and returns an immutable `CostProfile`. The caller must advance the
identity/version when any price changes.

```python
custom_costs = make_cost_profile(
    catalogue,
    identity="allocation-effort:v1",
    rewrite_prices={
        RuleId("ones_vector_reduction"): Decimal("0.25"),
        RuleId("vector_sum_triangular_recognition"): Decimal("0.30"),
        RuleId("vector_sum_multiplicity_coalescing"): Decimal("0.45"),
    },
    primitive_prices={
        PrimitiveKind.ADDITION: Decimal("1.0"),
        PrimitiveKind.SUBTRACTION: Decimal("1.0"),
        PrimitiveKind.MULTIPLICATION: Decimal("1.5"),
        PrimitiveKind.EXACT_DIVISION: Decimal("1.6"),
        PrimitiveKind.POWER: Decimal("2.0"),
    },
)
```

The packaged `provisional-relative-effort-v3` values are provisional relative
weights, not empirical measurements of human performance. They must not be
presented as calibrated facts.

## Execute with an explicit backend policy

```python
from gorith_rex import (
    ExecutionBackend,
    ExecutionPreference,
    OptimizationStrategy,
    SearchLimits,
    execute,
)

receipt = execute(
    expression,
    catalogue,
    costs,
    strategy=OptimizationStrategy.BEST_FIRST,
    limits=SearchLimits(
        max_expansions=10_000,
        max_rewrites=4,
        max_expression_nodes=200,
        max_applications=50_000,
    ),
    preference=ExecutionPreference.NATIVE_REQUIRED,
)

assert receipt.backend is ExecutionBackend.NATIVE
result = receipt.result
```

`NATIVE_REQUIRED` raises `NativeExecutionRefused` with a structured
`NativeRefusal.reason` and detail when any selected rule lacks a native
implementation or another native envelope constraint is exceeded. It never
silently drops selected rules and never reports a Python fallback as native.

`PREFER_NATIVE` attempts the same native request. If declined, it returns an
`ExecutionReceipt` whose `backend` is `ExecutionBackend.PYTHON` and whose
`native_refusal` explains why the Python strategy served the request.
`PYTHON_ONLY` skips native execution deliberately. The native-only
`optimize_native()` compatibility entry point raises on refusal; use
`execute()` whenever fallback policy or engine provenance matters.

## Consume derivations and structural footprints

Each `RewritePlan` step exposes its checked `RewriteApplication` through
`step.application`. The application carries a required `footprint` separate
from its rule-specific mathematical `witness`. Gorith's derivation transport
must preserve the footprint's tagged variant and structured addresses; it must
not reconstruct provenance from explanations, witnesses, or a text/DOM diff.

Footprint addresses are relative to the application envelope:
`before_subexpression` and `after_subexpression`. To resolve an address
against a complete expression state, prepend `RewriteApplication.path` to
the address's own `path`. The source side resolves against the before
expression; the result side resolves against the after expression.

There are two address forms:

- `ExpressionAddress(path)` follows scalar expression-child paths.
- `VectorAxisAddress(path, role, axis)` first locates a `DotProduct` or
  `VectorSum`, then selects `VectorRole.LEFT`, `RIGHT`, or `VECTOR` and
  the stable `AxisId`. Never translate this axis identity into a vector tuple
  offset.

The footprint is a closed tagged union:

- `LocalizedFootprint.regions` is a deterministic ordered tuple of disjoint
  regions. A `LocalizedCorrespondence` groups source addresses with result
  addresses; the two groups can have different cardinalities, so do not zip
  them or assume one-to-one pairing. `LocalizedInsertion` has only a result
  address, while `LocalizedRemoval` has only a source address.
- `BroadFootprint` provides source and result expression addresses for a
  coarse enclosing region, together with a rationale.
- `UnlocalizableFootprint` provides a rationale and deliberately supplies
  no localized address.

For the sequential view, use result-side regions to highlight the resulting
expression; report source-only removals as part of the transition rather than
inventing an after-side location. For an isolated transition, use both source
and result regions. A broad footprint should highlight its declared enclosing
region. An unlocalizable footprint should use an explicit truthful fallback.
The mathematical `witness` remains available for on-demand rule detail but
is not the structural highlighting contract.

## Mathematical boundary

The adapter should translate validated allocation facts into ordered
`(weight, coefficient)` pairs. Rex does not prescribe or import Gorith's
allocation object model:

```python
from collections.abc import Iterable
from gorith_rex import LinearForm, expression_from_linear_form

def rex_expression_for_pairs(
    weighted_coefficients: Iterable[tuple[int, int]],
):
    form = LinearForm.from_pairs(tuple(weighted_coefficients))
    return expression_from_linear_form(form)
```

The caller is responsible for preserving the allocation's exact sparse
weights and coefficient values while translating them to this algebraic
boundary. The adapter transfers no cache, cover, exercise identity, answer,
clock, or session state. The repository boundary is the mathematical value,
which both sides can state and test independently.
