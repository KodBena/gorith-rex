# Runtime capability contract

`gorith_rex.discover_capabilities()` returns an immutable
`CapabilityManifest`. `CapabilityManifest.to_dict()` serializes the
installed engine contract as JSON. The schema version is
`CAPABILITY_SCHEMA_VERSION == 1`.

The manifest is generated from the installed Python registry and the loaded
native kernel, not copied from a static hand-maintained catalogue. Its
`source_revision` is a SHA-256 content fingerprint of the installed
`gorith_rex` Python/TOML sources plus the native C++ source, public ABI
header, and build recipe. The native source files are staged with the library
for wheel builds so the fingerprint remains meaningful outside a source
checkout. When a native library is loaded, `binary_sha256` identifies the
actual library file. `package_version`, ABI version, and wire-format version
are reported separately; they are not substitutes for the content identity.

The native expansion budget is capped at `2**53 - 1`, even though the C
ABI carries the value in a signed 64-bit integer. The capability manifest is
JSON consumed by JavaScript clients, whose `number` type cannot represent
larger integers exactly. The C++ kernel enforces the same ceiling and refuses
a larger request; the advertised capability therefore stays lossless across
the Python, C ABI, JSON, and browser boundaries.

## Rule entries

Each rule entry contains:

- Stable snake-case `id`.
- Human-readable `description`.
- Mathematical matcher `applicability` preconditions.
- `python_available`, `native_available`, and `native_expected`.
- `default_catalogue`, which is independent of native support.

An available implementation does not promise applicability to every input.
The applicability field states necessary matcher conditions; the rule may
still decline a particular expression. The default catalogue retains ten
rules. The opt-in VectorSum catalogue contributes four additional rule IDs.
All fourteen current IDs are expected to be registered by the native ABI-v2
kernel. Manifest discovery fails if the actual native registry differs from
the Python registry's declared native set.

## Native execution envelope

The loaded kernel reports:

- ABI version and wire-format version.
- Stable native rule IDs; selection is passed by ID and explicit request order,
  never inferred from Python registry positions.
- Maximum vector axes, rewrite count, expression path depth, expression-node
  count, generated applications, and expansion counter.
- Signed integer width and maximum exact decimal places for scaled prices.

The public C-compatible declarations and the `RexOutcome` layout are defined
in [`native/rex_kernel.h`](../native/rex_kernel.h), which CI also compiles
as C11; the Python `ctypes`
structure is checked against this versioned boundary by the native differential
tests. ABI v2 supports wire format v2. Wire token 9 represents
`TriangularNumber(index)`; native rule requests carry a list of selected
stable rule IDs with one exact scaled price for each. The native integer domain
is signed 64-bit. Decimal prices are scaled only when all selected rewrite and
primitive prices can be represented exactly with at most the reported decimal
places and fit the native price range.

Native refusal is explicit. Unknown IDs, missing native implementations,
unsupported expression nodes, out-of-range values, unsupported cost models,
excessive precision, and search-envelope violations are not silently omitted.
`execute(NATIVE_REQUIRED)` raises `NativeExecutionRefused`; 
`execute(PREFER_NATIVE)` returns a Python receipt with the exact decline
reason. The native result is accepted only after the returned applications
have been replayed against the selected Python catalogue and its exact costs
and search counters have been checked.

## Public configuration API

The following symbols are exported from the package root:

- `RuleId`, `catalogue_for`: stable built-in rule selection.
- `make_cost_profile`, `validate_cost_profile`: immutable exact Decimal
  cost snapshots and selected-catalogue validation.
- `discover_capabilities`, `verify_capability_manifest`: runtime capability
  discovery and drift verification.
- `execute`, `ExecutionReceipt`, `ExecutionBackend`,
  `ExecutionPreference`, `OptimizationStrategy`, `SearchLimits`,
  `NativeExecutionRefused`, and `NativeRefusal`: explicit strategy,
  budgets, engine preference, actual backend, and refusal details.

`make_cost_profile` requires exactly one price for every selected rewrite
rule and all five primitive operation kinds. Prices accept `int` or
`decimal.Decimal`, reject binary floats, and are validated as finite and
non-negative. Profile identity is caller-supplied; a caller must version the
identity whenever prices change. `validate_cost_profile` allows a
superset profile such as the packaged all-rules profile to be applied to a
selected subset, but refuses a missing selected-rule price.

The packaged default cost identity is
`provisional-relative-effort-v3`. It prices all fourteen built-in rewrite
rules and all five primitive operations. These are provisional relative-effort
weights, not empirical human-performance measurements.

For Gorith-facing examples and adapter boundaries, see
[integration.md](integration.md).
