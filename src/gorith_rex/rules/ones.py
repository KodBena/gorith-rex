"""Reduce a dot product with an all-ones vector to a sum."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import DotProduct, Expression, VectorSum
from .api import RuleCandidate
from .provenance import (
    LocalizedCorrespondence, LocalizedFootprint, LocalizedRemoval, VectorAxisAddress, VectorRole,
)
from .witnesses import OnesVectorReductionWitness, VectorSide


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
                footprint=LocalizedFootprint(tuple(
                    region
                    for axis in axes
                    for region in (
                        LocalizedCorrespondence((VectorAxisAddress((), VectorRole.LEFT, axis),), (VectorAxisAddress((), VectorRole.VECTOR, axis),)),
                        LocalizedRemoval(VectorAxisAddress((), VectorRole.RIGHT, axis)),
                    )
                )),
            ),)
        if all(value == 1 for value in expression.left.values):
            replacement = VectorSum(expression.right.select(axes))
            return (RuleCandidate(
                replacement,
                "A dot product with an all-ones left vector is the sum of the right vector.",
                OnesVectorReductionWitness(VectorSide.LEFT, axes),
                footprint=LocalizedFootprint(tuple(
                    region
                    for axis in axes
                    for region in (
                        LocalizedCorrespondence((VectorAxisAddress((), VectorRole.RIGHT, axis),), (VectorAxisAddress((), VectorRole.VECTOR, axis),)),
                        LocalizedRemoval(VectorAxisAddress((), VectorRole.LEFT, axis)),
                    )
                )),
            ),)
        return ()
