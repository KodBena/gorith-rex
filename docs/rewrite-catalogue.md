# Initial rewrite catalogue

This is the first executable subset of the larger proposal in consult.md. A consult item is not an executable rule until its preconditions, exact integer semantics, cost unit, and test obligations are explicit in code.

| Rule ID | Consult reference | Behaviour | Main preconditions |
| --- | --- | --- | --- |
| gcd_extraction | R1 | Extract GCDs from both factor rows of a sum of products | Every summand is a product of positive integer literals |
| local_factor_transposition | Follow-up | Swap one product's factor order | Any product with unequal operands |
| equal_coefficient_coalescing | R2 | Combine summands sharing a right factor | Sum of products of integer literals |
| minimum_baseline_peeling | R6 | Extract the minimum coefficient; retain non-negative residuals | Sum of positive integer products |
| abel_suffix_transformation | R9 | Replace ordered weights by first/difference weights and coefficient suffix sums | Positive integer products with strictly increasing left factors |
| radix_digit_transpose | R13 | Group coefficient digits by radix position | Positive integer products; configured radix greater than one |

## Why transposition is separate

A product can be transposed so formerly unlike right-hand factors become equal. Keeping this as its own local rule is more compositional than embedding a special case in R2:

    3*8 + 11*3
    -> 8*3 + 11*3
    -> (8+11)*3

Both steps are independently valid; the optimizer, not either rule, discovers the sequence.

## Deliberate restrictions

- R6 uses the minimum coefficient, not the mode. The minimum guarantees non-negative residual coefficients. A mode-based rule needs its own signed-residual policy and presentation.
- R2 groups equal right-hand coefficients only. It does not conflate weights with coefficients.
- R13 initially offers bases 2 and 10; the immutable rule instance owns that configuration.
- Rules currently match a conservative literal-product shape and do not algebraically match through arbitrary nested expressions.

## Not yet implemented

R3-R5, R7-R8, R10-R12, R14-R17, and the follow-up bilinear transformations remain candidates. Some require signed arithmetic, parity/divisibility preconditions, structural block recognition, or more precise search policy.

## Consult accuracy notes

1. R3 examples compress multiple atomic divisor migrations. Examples such as 6*6 -> 2*18 -> 4*9 use two legal transfers, not one. Decide whether one application prices one transfer or a multi-transfer macro before collecting empirical costs.
2. R8 needs equal parity. The midpoint and half-difference are integers only when the paired weights have the same parity.
3. The displayed SL2 shear matrix and scalar identity use opposite orientations. Re-derive the matrix under one row/column-vector convention before implementing it.
4. R5 needs a Cartesian block factorization. Individual factorability of terms is insufficient; the index set and both factor arrays must form the complete product structure, or the residual must be accounted for.
5. The claim that these operators generate the full group of value-preserving transformations is not established by the consult. The identities provide useful candidate generators; a group characterization needs a precise action, domain, and proof.

These are reasons to give each rule a narrow executable contract, not reasons to discard the consult.
