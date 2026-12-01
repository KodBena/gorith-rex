# Rewrite-rule concordance

This document is the working concordance for rewrite rules in gorith-rex. It records the proposed rule vocabulary, where each idea came from, what it is intended to do, and whether it is implemented. It is deliberately brief: use the linked passages in [consult.md](../consult.md) for the originating discussion, examples, and derivations.

The consult is a research proposal, not an executable specification. A rule becomes implemented only when it has a precise domain, integral preconditions, a registered implementation, and tests. The code and tests—not this summary or the consult—are authoritative for executable behaviour.

**Status vocabulary:** **Implemented** means the rule is present in the built-in catalogue returned by `default_catalogue()`; **Candidate** means it is not implemented. Candidate descriptions are research directions, not endorsements or proofs.

## Original catalogue

### R1 — Global GCD Extraction

**Implemented** · [consult.md, R1](../consult.md#L16)

Extract the common divisor of all left factors and the common divisor of all right factors, then take their product outside the sum. The current rule accepts sums of positive integer-literal products and only fires when at least one of those two GCDs exceeds one.

### R2 — Equal-Coefficient Coalescing

**Implemented** · [consult.md, R2](../consult.md#L21)

Collect two or more products that share the same right-hand factor by adding their left-hand factors and multiplying the result by that common factor. This is a local grouping opportunity; it does not identify left factors with right factors or imply a general algebraic canonicalization.

### R3 — Divisor Migration

**Candidate** · [consult.md, R3](../consult.md#L26)

Move an integer divisor from one side of a product to the other without changing the product, potentially exposing equal factors or common divisors across terms. The consult's examples sometimes show several such transfers as one displayed chain; before implementation, decide whether one application represents one atomic transfer or a priced macro, because that choice affects both derivation length and calibration.

### R4 — Difference-of-Squares Evaluation

**Candidate** · [consult.md, R4](../consult.md#L31)

Replace a product \(wc\) with \(((w+c)/2)^2-((w-c)/2)^2\) when the two factors have matching parity. The parity condition is required for integer intermediates; small difference is a usefulness heuristic, not an algebraic precondition.

### R5 — Kronecker / Rank-1 Block Factoring

**Candidate** · [consult.md, R5](../consult.md#L36)

Recognize a complete rectangular block whose paired factors separate into row and column factors, then factor the block into a product of two sums. The implementation must prove the Cartesian index structure (or account for every residual term); individually factorable products do not by themselves establish a rank-one block.

### R6 — Baseline Coefficient Peeling

**Implemented** · [consult.md, R6](../consult.md#L44)

Choose a common baseline coefficient \(b\), extract \(b\sum_i w_i\), and leave the residual products \(w_i(c_i-b)\). The built-in rule deliberately chooses the minimum coefficient, guaranteeing non-negative residuals; choosing a mode or another baseline would be a distinct policy with signed residuals to represent and price.

### R7 — Complement to a Round Anchor

**Candidate** · [consult.md, R7](../consult.md#L49)

Replace one or both factors by nearby round anchors and subtract the corresponding correction terms. The choice of anchor is a search-space decision; the identity is exact, but the useful anchor family and the signed correction representation need explicit contracts.

### R8 — Symmetric Midpoint Pairing

**Candidate** · [consult.md, R8](../consult.md#L54)

For two weights symmetric about an integer midpoint, rewrite their products as a midpoint-times-sum plus a half-difference-times-coefficient-difference correction. The midpoint and half-difference are integral only when the weights have the same parity; the correction may be negative and must remain explicit.

### R9 — Summation by Parts / Abel Suffix Transformation

**Implemented** · [consult.md, R9](../consult.md#L63)

Replace an increasing weight sequence by its first value and successive positive differences, paired with suffix sums of the coefficients. This changes the representation of the same dot product and can expose small increments or useful grouped sums; the current rule requires positive integer products with strictly increasing left factors.

### R10 — Affine Weight Decomposition

**Candidate** · [consult.md, R10](../consult.md#L68)

On a block whose weights form an arithmetic progression, split each weight into its starting value plus an index-scaled common difference. This exposes an unweighted coefficient sum and a weighted index sum; block recognition and the treatment of incomplete progressions need to be explicit.

### R11 — Faulhaber / Polynomial Progression Collapse

**Candidate** · [consult.md, R11](../consult.md#L73)

Recognize paired weight and coefficient sequences defined by polynomials in the block index, then replace their product-sum with an exact closed form. The rule needs a bounded, checkable way to establish the polynomial pattern and to choose the relevant summation identity; visual resemblance is not a sufficient precondition.

### R12 — Geometric Block Reduction

**Candidate** · [consult.md, R12](../consult.md#L78)

Collapse a block with geometric weights and a constant coefficient using the finite geometric-series identity. The ordinary quotient formula requires ratio \(r\ne1\) (and integral output); the constant-ratio-one case should be handled separately rather than allowed to divide by zero.

### R13 — Radix-\(B\) Digit Transpose

**Implemented** · [consult.md, R13](../consult.md#L87)

Expand each right factor into base-\(B\) digits, group terms by digit position, and weight each group by the corresponding power of \(B\). The built-in rule is parameterized by an immutable tuple of bases (currently 2 and 10) and only matches sums of positive integer-literal products.

### R14 — Signed-Digit / Non-Adjacent-Form Recoding

**Candidate** · [consult.md, R14](../consult.md#L92)

Represent coefficients using signed radix digits to reduce the number or difficulty of non-zero digit terms before grouping by place value. A concrete rule needs a precise recoding objective, deterministic tie-breaking, and explicit signed intermediate semantics; the shortest recoding is not automatically the cheapest human evaluation.

### R15 — Euclidean Quotient-Remainder Splitting

**Candidate** · [consult.md, R15](../consult.md#L97)

Split each weight into quotient and remainder modulo \(M\), then group the quotient contribution and equal non-zero residue contributions. The modulus must be explicit, greater than one, and shared by the whole application; zero remainders contribute no residue term.

### R16 — Hierarchical Scale Partitioning / Block Horner Decomposition

**Candidate** · [consult.md, R16](../consult.md#L102)

Partition weights into scale blocks and factor successive powers of a common scale, arranging the resulting expression in a nested Horner form. The rule needs an exact partition predicate and a defined treatment of missing or perturbed blocks; an approximate scale pattern cannot silently become an identity.

### R17 — Binomial Basis Reduction / Hockey-Stick Collapse

**Candidate** · [consult.md, R17](../consult.md#L107)

Replace a sum of consecutive binomial-basis values by the next binomial coefficient using the hockey-stick identity. In its direct form, the other factor must be constant across the block (as in the consult's examples), or a separate exact decomposition must account for its variation.

## Additional ring-level and bilinear proposals

These proposals were added to the consult after the original R1–R17 catalogue. The first is implemented; the remaining seven are candidates.

### Follow-up 1 — Local Transposition / Commutative Folding

**Implemented** · [consult.md, Local Transposition](../consult.md#L132)

Swap the two operands of one product, using commutativity to move a useful factor to the other side of the pairing. It is intentionally an independent local rule: a later coalescing, factoring, or progression rule—not transposition itself—discovers and performs the next step.

### Follow-up 2 — Cross-GCD Extraction

**Candidate** · [consult.md, Cross-GCD Extraction](../consult.md#L139)

For a selected pair of products, extract factors shared across opposite sides of the two products, then rewrite the remaining factors under the common multiplier. This differs from R3: it coordinates two terms and requires careful divisibility accounting so the extracted product divides both original summands exactly.

### Follow-up 3 — Zero-Sum Weight Pivot

**Candidate** · [consult.md, Zero-Sum Pivot](../consult.md#L152)

Use the identity \(w_1(c_1-kw_2)+w_2(c_2+kw_1)=w_1c_1+w_2c_2\) to transfer a multiple of one weight between coefficients. The integer parameter \(k\) is a search choice; signed coefficients are legitimate results, and the consult's matrix derivation should be reconciled with the scalar identity's sign and row/column convention before implementation.

### Follow-up 4 — Coefficient Teleportation / Bilinear Commutator Swap

**Candidate** · [consult.md, Coefficient Teleportation](../consult.md#L175)

Swap the pairing of two coefficients and compensate with the exact correction \((w_2-w_1)(c_2-c_1)\). The correction can be negative, so a candidate must retain its sign and be evaluated as part of the complete expression rather than treated as an informal penalty.

### Follow-up 5 — Bilinear Centering

**Candidate** · [consult.md, Bilinear Centering](../consult.md#L193)

Choose anchors for both factor sequences and expand each product into the common anchor term, two linear offset sums, and a residual offset product-sum. Integer anchors keep this within the current exact-integer language; rational means would require an explicit rational domain or exact-quotient construction.

### Follow-up 6 — Unimodular Dual Shear

**Candidate** · [consult.md, Unimodular Dual Shear](../consult.md#L210)

Apply an integer shear to one factor sequence and the inverse shear to the other, preserving the dot product while potentially reducing a large weight by a Euclidean step. The scalar identity is useful, but the displayed matrix orientation in the consult must first be made consistent with the chosen vector convention.

### Follow-up 7 — Hadamard Polarization

**Candidate** · [consult.md, Hadamard Polarization](../consult.md#L223)

Replace a two-term dot product with a midpoint/sum term plus a half-difference/difference term, exposing round sums and small corrections. The division by two is integral when the paired weights have matching parity (or the corresponding coefficient-side parity condition is used); enforce that condition before constructing the expression.

### Follow-up 8 — Diagonal Square Completion

**Candidate** · [consult.md, Diagonal Square Completion](../consult.md#L240)

Rewrite a pair using the product of the two sums minus the crossed pairing, or use the related identity for two squares. This is valuable only when the crossed expression itself becomes simpler; the rule should expose that expression explicitly and let the optimizer price the complete derivation rather than assuming the identity is beneficial.

## Cost and calibration notes

The intended cost model prices both rewrite applications and primitive arithmetic operations, with costs potentially depending on the full application context. The packaged default profile is provisional relative effort, not measured calculator behaviour. Do not treat its numbers as facts, fixed priorities, or evidence that one rule is intrinsically better.

Calibration exercises should estimate the effort of a clearly specified action. In particular, keep the unit of a rewrite stable: an atomic divisor transfer and a compound sequence of transfers are not the same observation. A rule implementation must not bake in a preferred ranking; the cost model owns that judgement.

## Adding or changing a rule

When a rule is implemented, update this concordance in the same change: mark its status, record its stable rule ID, state its effective preconditions and behaviour in your own words, link to its consult source where one exists, and note any mathematical caveat that future work must preserve. Also update the implementation catalogue and cost profile as required by the code contract. If a rule is new rather than derived from consult.md, say so explicitly instead of inventing provenance.

Do not silently change a rule's meaning under an existing name. If the contract materially changes, record the change here and keep the derivation/tests aligned.
