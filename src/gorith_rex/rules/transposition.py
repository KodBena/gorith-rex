"""Local commutative transposition: expose equal factors on the same side."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import Expression, Product
from .api import RuleCandidate


@dataclass(frozen=True, slots=True)
class LocalFactorTranspositionRule:
    """Swap one product's factor order, preserving its exact integer value."""

    @property
    def rule_id(self) -> str:
        return "local_factor_transposition"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, Product) or expression.left == expression.right:
            return ()
        return (RuleCandidate(
            Product(expression.right, expression.left),
            "Use commutativity to transpose the two factors and expose a common coefficient.",
        ),)
