"""R2: coalesce terms with equal coefficients (right-hand factors)."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import Expression, IntegerLiteral, Product, Sum
from ..expression import make_product, make_sum
from .api import RuleCandidate


@dataclass(frozen=True, slots=True)
class EqualCoefficientCoalescingRule:
    """Group products sharing a coefficient, preserving weight/coefficient roles."""

    @property
    def rule_id(self) -> str:
        return "equal_coefficient_coalescing"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, Sum):
            return ()
        if any(
            not isinstance(term, Product)
            or not isinstance(term.left, IntegerLiteral)
            or not isinstance(term.right, IntegerLiteral)
            for term in expression.terms
        ):
            return ()
        coefficients = sorted({
            term.right.value
            for term in expression.terms
            if isinstance(term, Product) and isinstance(term.right, IntegerLiteral)
        })
        candidates: list[RuleCandidate] = []
        for coefficient_value in coefficients:
            coefficient = IntegerLiteral(coefficient_value)
            matched = tuple(
                (index, term.left)
                for index, term in enumerate(expression.terms)
                if isinstance(term, Product) and term.right == coefficient
            )
            if len(matched) < 2:
                continue
            first_index = matched[0][0]
            combined = make_product(
                make_sum(tuple(weight for _, weight in matched)),
                coefficient,
            )
            matched_indices = {index for index, _ in matched}
            output: list[Expression] = []
            for index, term in enumerate(expression.terms):
                if index == first_index:
                    output.append(combined)
                elif index not in matched_indices:
                    output.append(term)
            candidates.append(RuleCandidate(
                make_sum(tuple(output)),
                f"Collect the equal coefficient {coefficient_value} from {len(matched)} terms.",
            ))
        return tuple(candidates)
