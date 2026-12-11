"""R6: peel the minimum coefficient from a positive linear form or dot product."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum, Vector, VectorComponent, VectorSum
from ..expression import make_product, make_sum
from .api import RuleCandidate
from .provenance import whole_envelope_footprint

from .witnesses import MinimumBaselineWitness


@dataclass(frozen=True, slots=True)
class MinimumBaselinePeelingRule:
    """Extract the minimum right factor, retaining a residual paired-vector problem."""

    @property
    def rule_id(self) -> str:
        return "minimum_baseline_peeling"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if isinstance(expression, DotProduct):
            vector_pairs = expression.axis_pairs
            if any(left <= 0 or right <= 0 for _, left, right in vector_pairs):
                return ()
            baseline = min(right for _, _, right in vector_pairs)
            common = make_product(IntegerLiteral(baseline), VectorSum(expression.left))
            if isinstance(expression.right, ShiftedVector):
                residual_offset = expression.right.offset - baseline
                residual_vector = (
                    expression.right.base
                    if residual_offset == 0
                    else ShiftedVector(expression.right.base, residual_offset)
                )
                original_offset: int | None = expression.right.offset
            else:
                residual_vector = Vector(tuple(
                    VectorComponent(component.axis, component.value - baseline)
                    for component in expression.right.components
                ))
                original_offset = None
            residual_values = residual_vector.values
            witness = MinimumBaselineWitness(
                baseline,
                tuple(axis for axis, _, _ in vector_pairs),
                original_offset,
            )
            if all(value == 0 for value in residual_values):
                return (RuleCandidate(
                    common,
                    f"Extract the common coefficient {baseline}; no residual coefficients remain.",
                    witness,
                    footprint=whole_envelope_footprint("The coefficient baseline is factored across the full paired-vector problem."),
                ),)
            residual = DotProduct(expression.left, residual_vector)
            return (RuleCandidate(
                make_sum((common, residual)),
                f"Peel the minimum coefficient {baseline}; retain the non-negative residual vector.",
                witness,
                footprint=whole_envelope_footprint("The baseline term and residual dot product jointly partition the full paired-vector problem."),
            ),)

        if not isinstance(expression, Sum):
            return ()
        scalar_pairs: list[tuple[int, int]] = []
        for term in expression.terms:
            if (
                not isinstance(term, Product)
                or not isinstance(term.left, IntegerLiteral)
                or not isinstance(term.right, IntegerLiteral)
                or term.left.value <= 0
                or term.right.value <= 0
            ):
                return ()
            scalar_pairs.append((term.left.value, term.right.value))
        baseline = min(coefficient for _, coefficient in scalar_pairs)
        common = make_product(
            IntegerLiteral(baseline),
            make_sum(tuple(IntegerLiteral(weight) for weight, _ in scalar_pairs)),
        )
        residuals = tuple(
            make_product(IntegerLiteral(weight), IntegerLiteral(coefficient - baseline))
            for weight, coefficient in scalar_pairs
            if coefficient > baseline
        )
        return (RuleCandidate(
            make_sum((common,) + residuals),
            f"Peel the minimum coefficient {baseline}; evaluate it against the sum of all weights.",
            footprint=whole_envelope_footprint("The scalar terms are globally decomposed into a baseline aggregate and residual terms."),
        ),)
