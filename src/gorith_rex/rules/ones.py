"""Reduce a dot product with an all-ones vector to a sum."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import DotProduct, Expression, VectorSum
from .api import RuleCandidate
from .provenance import BroadFootprint, whole_envelope_footprint
from .witnesses import OnesVectorReductionWitness, VectorSide


def _ones_reduction_footprint() -> BroadFootprint:
    """Treat the complete pairing and resulting vector sum as one changed class."""
    return whole_envelope_footprint(
        "The complete bilinear pairing is reduced to one vector sum; every component participates in this single change."
    )


@dataclass(frozen=True, slots=True)
class OnesVectorReductionRule:
    """Turn an all-ones factor vector into the explicit sum of the opposite vector."""

    @property
    def rule_id(self) -> str:
        return "ones_vector_reduction"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, DotProduct):
            return ()
        axes = expression.left.axes
        if all(value == 1 for value in expression.right.values):
            replacement = VectorSum(expression.left)
            return (RuleCandidate(
                replacement,
                "A dot product with an all-ones right vector is the sum of the left vector.",
                OnesVectorReductionWitness(VectorSide.RIGHT, axes),
                footprint=_ones_reduction_footprint(),
            ),)
        if all(value == 1 for value in expression.left.values):
            replacement = VectorSum(expression.right.select(axes))
            return (RuleCandidate(
                replacement,
                "A dot product with an all-ones left vector is the sum of the right vector.",
                OnesVectorReductionWitness(VectorSide.LEFT, axes),
                footprint=_ones_reduction_footprint(),
            ),)
        return ()
