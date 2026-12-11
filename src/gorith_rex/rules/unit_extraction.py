"""Extract one unit from a positive right-hand factor on one paired axis."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import DotProduct, Expression, IntegerLiteral, Sum
from .api import RuleCandidate
from .provenance import (
    ExpressionAddress, LocalizedCorrespondence, LocalizedFootprint, LocalizedInsertion,
    VectorAxisAddress, VectorRole,
)
from .witnesses import UnitCoefficientExtractionWitness, VectorSide


@dataclass(frozen=True, slots=True)
class UnitCoefficientExtractionRule:
    """Apply w*c = w + w*(c-1) at one axis, leaving the residual dot product intact."""

    @property
    def rule_id(self) -> str:
        return "unit_coefficient_extraction"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, DotProduct):
            return ()
        candidates: list[RuleCandidate] = []
        for axis, left_value, right_value in expression.axis_pairs:
            if left_value <= 0 or right_value <= 1:
                continue
            residual = DotProduct(
                expression.left,
                expression.right.with_value(axis, right_value - 1),
            )
            candidates.append(RuleCandidate(
                Sum((IntegerLiteral(left_value), residual)),
                f"Extract one unit at axis {axis.value}, retaining {left_value} as an addend.",
                UnitCoefficientExtractionWitness(axis, left_value, VectorSide.RIGHT),
                footprint=LocalizedFootprint((
                    LocalizedCorrespondence(
                        (VectorAxisAddress((), VectorRole.LEFT, axis), VectorAxisAddress((), VectorRole.RIGHT, axis)),
                        (VectorAxisAddress((1,), VectorRole.LEFT, axis), VectorAxisAddress((1,), VectorRole.RIGHT, axis)),
                    ),
                    LocalizedInsertion(ExpressionAddress((0,))),
                )),
            ))
        return tuple(candidates)
