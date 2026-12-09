# Rewrite-rule concordance

This document is the working concordance for rewrite rules in gorith-rex. It
records each proposal's source, intended identity, status, and important
preconditions. Use the linked passages in [consult.md](../consult.md) for the
originating discussion and examples.

The consult is a research proposal, not an executable specification. A rule is
implemented only when it has a precise domain, integral preconditions, a
registered implementation, and tests. The code and tests—not this summary or
the consult—are authoritative for executable behaviour.

**Status vocabulary:** **Implemented (default)** means the rule is registered
in `default_catalogue()`; **Implemented (opt-in)** means it is registered in
a separately named built-in catalogue and must be composed deliberately;
**Candidate** means no executable implementation is registered. Candidate
descriptions are research directions, not endorsements or proofs. The default catalogue is a deliberate compatibility boundary: it retains its
original ten-rule membership. The native ABI v2 registers implementations for
all fourteen current rules, including the four opt-in VectorSum recognizers.
An opt-in rule is therefore native-capable without becoming a default rule.
Native availability is established from the loaded C++ registry and
differential tests, not inferred from catalogue membership alone.

## Original catalogue

### R1 — Global GCD Extraction

**Implemented** · [consult.md, R1](../consult.md#L16)

Extract the common divisor of each factor vector and retain the result as an
explicit scalar factor around a reduced `DotProduct`. The vector form requires
positive integer components and fires only when at least one vector GCD exceeds
one. It also retains the legacy scalar-sum form. A reduced dot product is not
flattened: a later ones-vector reduction can remain a separate application.
The current vector matcher declines `ShiftedVector` inputs rather than
silently erasing their affine representation.

### R2 — Equal-Coefficient Coalescing

**Implemented** · [consult.md, R2](../consult.md#L21)

Group axes with the same right-hand coefficient by summing their left-hand
vector components and multiplying by that common coefficient. The vector
implementation preserves original axis identities and leaves ungrouped axes
as a residual `DotProduct`; it records the selected and remaining axes in a
typed witness. The legacy scalar-sum form remains supported.

### R3 — Divisor Migration

**Candidate** · [consult.md, R3](../consult.md#L26)

Move an integer divisor from one side of a product to the other without
changing the product, potentially exposing equal factors or common divisors
across terms. The consult's examples sometimes show several transfers as one
chain; decide whether one application is an atomic transfer or a priced macro
before implementation and calibration.

### R4 — Difference-of-Squares Evaluation

**Candidate** · [consult.md, R4](../consult.md#L31)

Replace a product `w*c` with `((w+c)/2)^2 - ((w-c)/2)^2` when the factors
have matching parity. The parity condition is required for integer
intermediates; a small difference is a usefulness heuristic, not an algebraic
precondition.

### R5 — Kronecker / Rank-1 Block Factoring

**Candidate** · [consult.md, R5](../consult.md#L36)

Recognize a complete rectangular block whose paired factors separate into row
and column factors, then factor the block into a product of two sums. The
implementation must prove the Cartesian index structure (or account for every
residual term); individually factorable products do not establish a rank-one
block.

### R6 — Baseline Coefficient Peeling

**Implemented** · [consult.md, R6](../consult.md#L44)

Choose the minimum positive right-vector component `b`, extract
`b × VectorSum(left)`, and retain the non-negative residual coefficient
vector in a second `DotProduct`. If every residual is zero, only the common
term remains. The legacy scalar-sum form is also accepted. A shifted right
vector retains its affine base and has its offset reduced by `b`; a shifted
left vector remains visible inside `VectorSum`.

### R7 — Complement to a Round Anchor

**Candidate** · [consult.md, R7](../consult.md#L49)

Replace one or both factors by nearby round anchors and subtract the
corresponding correction terms. Anchor choice is a search-space decision; the
identity is exact, but the useful anchor family and signed correction
representation need explicit contracts.

### R8 — Symmetric Midpoint Pairing

**Candidate** · [consult.md, R8](../consult.md#L54)

For two weights symmetric about an integer midpoint, rewrite their products as
a midpoint-times-sum plus a half-difference-times-coefficient-difference
correction. The midpoint and half-difference are integral only when the
weights have the same parity; the correction may be negative and must remain
explicit.

### R9 — Summation by Parts / Abel Suffix Transformation

**Implemented** · [consult.md, R9](../consult.md#L63)

Replace a strictly increasing positive weight sequence by its first value and
successive positive differences, paired with suffix sums of the coefficients.
The vector implementation retains the axis sequence and increments in a typed
witness. It currently declines shifted-vector inputs rather than discarding
their affine representation. The legacy scalar-sum form is also accepted.

### R10 — Affine Weight Decomposition

**Candidate** · [consult.md, R10](../consult.md#L68)

On a block whose weights form an arithmetic progression, split each weight
into its starting value plus an index-scaled common difference. This exposes
an unweighted coefficient sum and a weighted index sum; block recognition and
the treatment of incomplete progressions need to be explicit.

### R11 — Faulhaber / Polynomial Progression Collapse

**Candidate** · [consult.md, R11](../consult.md#L73)

Recognize paired weight and coefficient sequences defined by polynomials in
the block index, then replace their product-sum with an exact closed form. The
rule needs a bounded, checkable way to establish the polynomial pattern and
choose the relevant summation identity; visual resemblance is insufficient.

### R12 — Geometric Block Reduction

**Candidate** · [consult.md, R12](../consult.md#L78)

Collapse a block with geometric weights and a constant coefficient using the
finite geometric-series identity. The quotient formula requires ratio `r != 1`
and integral output; the constant-ratio-one case must be handled separately.

### R13 — Radix-B Digit Transpose

**Implemented** · [consult.md, R13](../consult.md#L87)

Expand each right-vector component into base-`B` digits, retain the original
left vector and axis identities, and produce one digit-vector `DotProduct` per
place value, weighted by the corresponding power of `B`. The immutable rule
instance configures its bases (currently 2 and 10). The vector matcher
currently requires a literal right vector; the legacy scalar-sum form is also
accepted.

### R14 — Signed-Digit / Non-Adjacent-Form Recoding

**Candidate** · [consult.md, R14](../consult.md#L92)

Represent coefficients using signed radix digits to reduce non-zero digit
terms before grouping by place value. A concrete rule needs a precise recoding
objective, deterministic tie-breaking, and explicit signed intermediate
semantics; the fewest non-zero digits are not automatically the cheapest human
evaluation.

### R15 — Euclidean Quotient-Remainder Splitting

**Candidate** · [consult.md, R15](../consult.md#L97)

Split each weight into quotient and remainder modulo `M`, then group the
quotient contribution and equal non-zero residue contributions. The modulus
must be explicit, greater than one, and shared by the whole application.

### R16 — Hierarchical Scale Partitioning / Block Horner Decomposition

**Candidate** · [consult.md, R16](../consult.md#L102)

Partition weights into scale blocks and factor successive powers of a common
scale, arranging the resulting expression in nested Horner form. The rule
needs an exact partition predicate and a defined treatment of missing or
perturbed blocks.

### R17 — Binomial Basis Reduction / Hockey-Stick Collapse

**Candidate** · [consult.md, R17](../consult.md#L107)

Replace a sum of consecutive binomial-basis values by the next binomial
coefficient using the hockey-stick identity. In its direct form, the other
factor must be constant across the block, or a separate exact decomposition
must account for its variation.

## Additional ring-level and bilinear proposals

These proposals were added to the consult after the original R1–R17 catalogue.
The first is implemented; the remaining seven are candidates.

### Follow-up 1 — Local Transposition / Commutative Folding

**Implemented** · [consult.md, Local Transposition](../consult.md#L132)

Swap the paired factors on exactly one selected `AxisId` per application. The
typed witness records the affected axis. This is intentionally a local rule: a
later GCD extraction, coefficient coalescing, or other rule—not transposition
itself—discovers and performs the next step. The scalar `Product` form is also
supported.

### Follow-up 2 — Cross-GCD Extraction

**Candidate** · [consult.md, Cross-GCD Extraction](../consult.md#L139)

For a selected pair of products, extract factors shared across opposite sides
of the two products, then rewrite the remaining factors under the common
multiplier. Exact divisibility must be demonstrated for both original
summands.

### Follow-up 3 — Zero-Sum Weight Pivot

**Candidate** · [consult.md, Zero-Sum Pivot](../consult.md#L152)

Use the identity `w1(c1-k*w2)+w2(c2+k*w1)=w1*c1+w2*c2` to transfer a multiple
of one weight between coefficients. The integer parameter is a search choice;
signed coefficients are legitimate results. Reconcile the consult's matrix
orientation with its scalar identity before implementation.

### Follow-up 4 — Coefficient Teleportation / Bilinear Commutator Swap

**Candidate** · [consult.md, Coefficient Teleportation](../consult.md#L175)

Swap the pairing of two coefficients and compensate with the exact correction
`(w2-w1)(c2-c1)`. The correction may be negative and remains an explicit part
of the complete expression.

### Follow-up 5 — Bilinear Centering

**Candidate** · [consult.md, Bilinear Centering](../consult.md#L193)

Choose anchors for both factor sequences and expand each product into the
common anchor term, two linear offset sums, and a residual offset product-sum.
Integer anchors keep this within the current exact-integer domain; rational
means require an explicit rational domain or exact-quotient construction.

### Follow-up 6 — Unimodular Dual Shear

**Candidate** · [consult.md, Unimodular Dual Shear](../consult.md#L210)

Apply an integer shear to one factor sequence and the inverse shear to the
other, preserving the dot product while potentially reducing a large weight
by a Euclidean step. Make the matrix orientation consistent with the chosen
vector convention first.

### Follow-up 7 — Hadamard Polarization

**Candidate** · [consult.md, Hadamard Polarization](../consult.md#L223)

Replace a two-term dot product with a midpoint/sum term plus a
half-difference/difference term. Enforce the parity condition that makes the
half-values integral before constructing the expression.

### Follow-up 8 — Diagonal Square Completion

**Candidate** · [consult.md, Diagonal Square Completion](../consult.md#L240)

Rewrite a pair using the product of the two sums minus the crossed pairing, or
use the related identity for two squares. Expose and price the crossed
expression explicitly; the identity is not necessarily beneficial.

## New compositional rules

The following rules were added from the design discussion in this repository.
They are **new proposals**, not entries copied from consult.md; no consult
links are claimed for them.

### Unit Coefficient Extraction

**Implemented** · New proposal from the compositional evaluation design

At one selected axis, apply `w*c = w + w*(c-1)` for positive integer factors
with `c > 1`. The extracted left factor becomes an explicit addend, while the
residual `DotProduct` retains all original axes and the decremented right
component. One unit is extracted per application; a typed witness records the
axis, extracted value, and side.

### Ones-Vector Reduction

**Implemented** · New proposal from the compositional evaluation design

Replace a `DotProduct` whose left or right vector consists entirely of ones
with an explicit `VectorSum` of the opposite vector. This is a separate rule,
not an identity silently applied by a constructor or hidden inside GCD
extraction. `VectorSum` preserves a shifted vector, axes, and per-axis offset
operations for later interpreters.

### Constant-Coefficient Block Split

**Implemented** · New proposal from the compositional evaluation design

Split a `DotProduct` into a sum of independent dot products at contiguous runs
of equal right-vector coefficients. The current rule requires at least two
runs and at least two axes in every run. It preserves original `AxisId` values
in each block. When blocks have matching length and corresponding weights
share a uniform offset, it represents the later block as a `ShiftedVector`
relative to the first block; existing shifts are composed rather than applied
twice. A typed witness records the axis partition, coefficient levels, and
offsets. This exposes independent residual tasks without flattening the blocks.

### Uniform Vector-Offset Distribution

**Implemented** · New proposal from the compositional evaluation design

For a dot product containing a shifted factor vector, distribute the uniform
offset into a dot product of the base vector and a scaled vector sum of the
opposite vector. This is a separate algebraic rule whose witness records the
affected vector side, offset, and axes. Keeping it explicit preserves the
option to price the distribution as one operation or to inspect its axis-level
effects later.



## VectorSum human-recognition rules

These rules operate on a `VectorSum`: an exact integer sum whose components
retain stable source-axis identities. The arithmetic denotation is
commutative, but the original vector order and axes remain useful evidence.
The rules below distinguish three different recognition strategies instead of
hiding all of them under a generic "sort and simplify" operation.

The four rules are available through the opt-in `vector_sum_catalogue()`.
Compose them deliberately with the unchanged default catalogue, or select by
stable rule ID:

```python
from gorith_rex import RuleId, catalogue_for, default_catalogue
from gorith_rex.rules import vector_sum_catalogue

catalogue = default_catalogue().extend(*vector_sum_catalogue().rules)
selected = catalogue_for((
    RuleId("vector_sum_triangular_recognition"),
    RuleId("vector_sum_multiplicity_coalescing"),
))
```

Native ABI v2 registers all fourteen built-in rule IDs and receives the
selected IDs explicitly; selection does not depend on registry positions.
The four recognizers remain opt-in, so the ten-rule default is unchanged.
Every native step is replayed through the Python rule catalogue and its cost
is recomputed before the native result is accepted. A native refusal is
structured and explicit. Use `execute(PREFER_NATIVE)` for a fallback receipt
or `execute(NATIVE_REQUIRED)` to refuse unsupported requests.

### Scaled triangular-number recognition

**Implemented (opt-in)** · `vector_sum_triangular_recognition`

Recognize any permutation of
`k, 2k, ..., nk` as `k × T_n`, for non-zero integer `k` and `n >= 3`.
The matching is by value, not source position: `[2, 1, 3]` is recognized as
`T_3`, just as `[1, 2, 3]` is. Negative common scales are also exact.
The typed witness retains the original axis/value pairs, the canonical
axis-order that corresponds to `k, 2k, ..., nk`, the scale, and any source
affine offset. This makes the permutation explicit rather than silently
reordering or erasing its provenance.

The expression language now includes `TriangularNumber(n)`, rendered
`T_n`, with the exact denotation `n(n+1)/2`. This is a named arithmetic
family, not a floating-point approximation or an opaque shortcut. Its
memorized recognition is priced as a rewrite; the provisional default cost
for that opt-in rule is configurable like the other rewrite costs.

### First-odd-number square recognition

**Implemented (opt-in)** · `vector_sum_odd_square_recognition`

Recognize any permutation of the first `n` odd integers, optionally scaled
by a non-zero integer `k`, as `k × n²`:
`1 + 3 + 5 + ... + (2n-1) = n²`. This covers a second common memorized
series family. The witness records the exact source axes and the canonical
odd-number order. The result uses the existing `Power` expression node;
there is no special-case square value type.

### Periodic block and truncated-tail reduction

**Implemented (opt-in)** · `vector_sum_periodic_block_reduction`

Find the shortest non-constant source-order period of length at least two
that repeats at least twice, with a final incomplete prefix permitted. For
example, `[1, 2, 1, 2, 1]` becomes
`2 × (1 + 2) + 1`. The period is deliberately sequence-sensitive; unlike
triangular recognition, this rule does not treat an arbitrary permutation as
a repeated block. Its witness records the complete source sequence, shortest
period, repeat count, tail length, axes, and source offset.

### Multiplicity coalescing

**Implemented (opt-in)** · `vector_sum_multiplicity_coalescing`

Group equal component values by frequency, independently of their positions,
then represent the compressed sum as an actual `DotProduct`. For example,
`[1, 2, 1, 2, 1]` becomes `[3 2] · [1 2]`: the first vector contains
multiplicities and the second contains the corresponding distinct values.
Their shared fresh axis identities pair each multiplicity with exactly one
value. The typed witness records both sides of that mapping: every original
source axis belongs to exactly one value group, and each group identifies its
coordinate in the compressed dot product.

This is different from periodic-block reduction: multiplicity coalescing
intentionally forgets source order in the arithmetic representation, while
periodic reduction depends on it. The rule is useful when repeated values are
visually distributed rather than adjacent. It is also the direct algebraic
form of counting frequencies and taking their dot product with the distinct
values.

### Recognition boundary and further candidates

A separate permutation/sort rewrite is not implemented or needed for these
cases. The triangular and odd-square recognizers match the complete value set
directly and attach the canonical axis permutation to their witnesses.
Emitting an intermediate sorted vector would add a search edge and another
presentation step without adding mathematical information. Periodic
recognition, by contrast, must preserve source order, so its matcher is
separate.

The current domain is exact integer arithmetic: `VectorSum` components are
integers, not symbolic variables. Therefore a numeric prefix can be recognized
and a numeric tail retained, but a sequence such as
`1 + 2 + 1 + 2 + 1 + b + c + d` cannot yet carry symbolic `b`, `c`, and
`d` as vector components. Adding symbolic arithmetic would require an
explicit typed symbolic domain and corresponding interpretation, cost, and
rewrite contracts; silently treating unknown symbols as integers would be
dishonest.

General collection of like terms across arbitrary `Sum` and other expression
nodes is intentionally not folded into this integer-vector rule. Such a rule
needs a typed equivalence relation for terms, a coefficient domain, and
witnesses that preserve the source-term partition. This implementation is
recursive only in the optimizer's existing sense: `applications_for` visits
every expression-tree subnode, so a `VectorSum` nested in a larger expression
can be coalesced; the rule itself remains a one-step transformation of one
integer-valued `VectorSum`. Its `DotProduct` result then re-enters ordinary
optimizer search and can be considered by other rules.

The following are separate proposals. None is implemented by the current
four-rule consolidation, and each requires its own mathematical contract,
witness design, adversarial tests, and review.

### General finite arithmetic progressions

**Candidate — not implemented**

Recognize a complete finite progression
`a, a+d, a+2d, ..., a+(n-1)d` and apply the exact endpoint-average identity
`n × (first + last) / 2`. The matcher must prove that every expected value
occurs exactly once; a permutation may be accepted only by complete multiset
matching. The witness must retain the canonical index-to-original-axis map.
Negative differences are valid. The numerator's divisibility by two must be
proved before constructing an integer expression. Constant progressions,
singletons, and two-term inputs are degenerate cases and should be handled
separately rather than confused with the general recognizer. Scaled triangular
recognition is a special case, not a reason to create a separate sort rewrite.

### Binomial basis and hockey-stick identities

**Candidate — not implemented**

Recognize complete consecutive runs of binomial coefficients and use an
exact hockey-stick identity, for example
`Σ[j=r..n] C(j, r) = C(n+1, r+1)`. The witness must establish the common
lower index, upper index, coefficient order, and complete interval. A typed
`BinomialCoefficient(n, r)` expression node is worth considering only if
retaining that mathematical family improves subsequent rule matching or
human evaluation; an opaque closed-form shortcut is not sufficient.

### Power sums and Faulhaber families

**Candidate — not implemented**

Investigate exact finite families such as `1² + ... + n²`,
`1³ + ... + n³`, and higher powers. The matcher must prove the complete
index pattern and exact exponent; it must not infer a family from an arbitrary
short prefix that happens to agree with a polynomial formula. Candidate
representations include existing arithmetic nodes or typed named family nodes
when the name preserves useful mathematical structure. Every formula must
remain exact over the declared integer domain.

### Geometric and figurate-number families

**Candidate — not implemented**

Investigate finite geometric series and figurate families, including
tetrahedral and polygonal numbers. Handle ratio-one, zero-ratio, negative-ratio,
and other degenerate cases separately. Use exact integer arithmetic and prove
the complete finite pattern before applying any closed form. Named expression
nodes are candidates only where they preserve an actually useful recognized
family rather than hiding a long expansion.

### General collection of like terms over arbitrary Sum nodes

**Candidate — not implemented**

The VectorSum multiplicity rule is intentionally limited to integer-valued
vector components. General collection over arbitrary `Sum` nodes requires a
typed term-equivalence relation, a coefficient domain, and typed witnesses
that preserve the exact partition of source terms. Structural equality is a
safe initial equivalence for symbolic expressions; equality of evaluated
integer values is not a general symbolic-equivalence contract. The example
`1 + 2 + 1 + 2 + 1 + b + c + d` requires a genuine symbolic expression
domain with its own interpretation, coefficient rules, and cost contracts.
Do not smuggle symbolic terms into the current integer-only vector domain.

### Recognition versus generic sorting

**Candidate disposition — do not add a generic sort/permutation rewrite**

Do not add an independent generic sort/permutation edge where a family
recognizer can match a complete value multiset directly and retain its
canonical axis mapping in the witness. Triangular and odd-square recognition
already follow this form. Periodic recognition is fundamentally different:
its predicate is source-order-sensitive, so it must retain the original
sequence and axis order.



## Cost and calibration notes

The intended cost model prices rewrite applications and primitive arithmetic
operations, with costs potentially depending on the full application context.
Rewrite-application prices remain separate from primitive addition,
subtraction, multiplication, exact division, and power prices. Primitive
operation sites retain expression path, vector axis, and vector side;
shifted-vector construction is exposed as per-axis addition. This permits later
models to price transposition per axis or estimate addition effort from operand
digits and carry propagation without changing the domain or optimizer.

The packaged `provisional-relative-effort-v3` profile includes every
registered rule, including the four opt-in VectorSum rules, plus all five
primitive operation prices. Its identity/version changes when the contents
change. The prices are provisional relative-effort weights, not empirical
measurements of human performance or measured calculator behaviour. Do not
treat the numbers as facts, fixed priorities, or evidence that one rule is
intrinsically better. The current search objective
does not yet assign a separate price to working-memory occupancy or evaluation
task scheduling; the evaluation plan preserves that information for a future
interpreter.

## Adding or changing a rule

When a rule is implemented, update this concordance in the same change: mark
its status, record its stable rule ID, state its effective preconditions and
behaviour in your own words, link to its consult source where one exists, and
note mathematical caveats future work must preserve. Also update the
implementation catalogue, tests, and cost profile as required. If a rule is a
new proposal rather than derived from consult.md, say so explicitly instead of
inventing provenance.

Do not silently change a rule's meaning under an existing name. If the
contract materially changes, record the change here and keep the derivation,
witness, and tests aligned.
