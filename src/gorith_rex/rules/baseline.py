"""R6: peel the minimum coefficient from a positive linear form."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import Expression, IntegerLiteral, Product, Sum
from ..expression import make_product, make_sum
from .api import RuleCandidate


@dataclass(frozen=True, slots=True)
class MinimumBaselinePeelingRule:
    """Extract the minimum coefficient as a common baseline, leaving nonnegative residuals."""

    @property
    def rule_id(self) -> str:
        return "minimum_baseline_peeling"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, Sum):
            return ()
        pairs: list[tuple[int, int]] = []
        for term in expression.terms:
            if (
                not isinstance(term, Product)
                or not isinstance(term.left, IntegerLiteral)
                or not isinstance(term.right, IntegerLiteral)
                or term.left.value <= 0
                or term.right.value <= 0
            ):
                return ()
            pairs.append((term.left.value, term.right.value))
        baseline = min(coefficient for _, coefficient in pairs)
        if baseline <= 0:
            return ()
        common = make_product(
            IntegerLiteral(baseline),
            make_sum(tuple(IntegerLiteral(weight) for weight, _ in pairs)),
        )
        residuals = tuple(
            make_product(IntegerLiteral(weight), IntegerLiteral(coefficient - baseline))
            for weight, coefficient in pairs
            if coefficient > baseline
        )
        replacement = make_sum((common,) + residuals)
        return (RuleCandidate(
            replacement,
            f"Peel the minimum coefficient {baseline}; evaluate it against the sum of all weights.",
        ),)
