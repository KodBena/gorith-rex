"""Local factor transposition, with per-axis witnesses for vector dot products."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import DotProduct, Expression, Product
from .api import RuleCandidate
from .witnesses import FactorTranspositionWitness


@dataclass(frozen=True, slots=True)
class LocalFactorTranspositionRule:
    """Swap one paired factor at a time; each axis change is independently priced."""

    @property
    def rule_id(self) -> str:
        return "local_factor_transposition"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if isinstance(expression, Product):
            if expression.left == expression.right:
                return ()
            return (RuleCandidate(
                Product(expression.right, expression.left),
                "Use commutativity to transpose the two factors.",
            ),)
        if not isinstance(expression, DotProduct):
            return ()
        candidates: list[RuleCandidate] = []
        for axis, left_value, right_value in expression.axis_pairs:
            if left_value == right_value:
                continue
            replacement = DotProduct(
                expression.left.with_value(axis, right_value),
                expression.right.with_value(axis, left_value),
            )
            candidates.append(RuleCandidate(
                replacement,
                f"Transpose the paired factors on axis {axis.value}.",
                FactorTranspositionWitness((axis,)),
            ))
        return tuple(candidates)
