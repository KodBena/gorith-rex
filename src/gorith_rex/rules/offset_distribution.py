"""Distribute an affine vector offset into a base dot product and vector sum."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum, VectorSum
from ..expression import make_sum
from .api import RuleCandidate
from .provenance import whole_envelope_footprint

from .witnesses import UniformVectorOffsetDistributionWitness, VectorSide


@dataclass(frozen=True, slots=True)
class UniformVectorOffsetDistributionRule:
    """Apply (v + k·1)·w = v·w + k·sum(w), one vector side at a time."""

    @property
    def rule_id(self) -> str:
        return "uniform_vector_offset_distribution"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, DotProduct):
            return ()

        candidates: list[RuleCandidate] = []
        axes = expression.left.axes
        if isinstance(expression.left, ShiftedVector) and expression.left.offset != 0:
            replacement = make_sum((
                DotProduct(expression.left.base, expression.right),
                Product(IntegerLiteral(expression.left.offset), VectorSum(expression.right)),
            ))
            candidates.append(RuleCandidate(
                replacement,
                "Distribute the left vector's uniform offset into a dot product and a scaled vector sum.",
                UniformVectorOffsetDistributionWitness(
                    VectorSide.LEFT, expression.left.offset, axes,
                ),
                footprint=whole_envelope_footprint("The affine offset contributes to both a base dot product and a scaled vector sum; the full matched dot product is the honest coarse region."),
            ))

        if isinstance(expression.right, ShiftedVector) and expression.right.offset != 0:
            replacement = make_sum((
                DotProduct(expression.left, expression.right.base),
                Product(IntegerLiteral(expression.right.offset), VectorSum(expression.left)),
            ))
            candidates.append(RuleCandidate(
                replacement,
                "Distribute the right vector's uniform offset into a dot product and a scaled vector sum.",
                UniformVectorOffsetDistributionWitness(
                    VectorSide.RIGHT, expression.right.offset, axes,
                ),
                footprint=whole_envelope_footprint("The affine offset contributes to both a base dot product and a scaled vector sum; the full matched dot product is the honest coarse region."),
            ))

        return tuple(candidates)
