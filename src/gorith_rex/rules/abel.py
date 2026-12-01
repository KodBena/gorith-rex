"""R9: summation by parts using positive weight differences and coefficient suffix sums."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import Expression, IntegerLiteral, Product, Sum
from ..expression import make_product, make_sum
from .api import RuleCandidate


@dataclass(frozen=True, slots=True)
class AbelSuffixRule:
    """Transform an ordered positive dot product into weight increments and suffix sums."""

    @property
    def rule_id(self) -> str:
        return "abel_suffix_transformation"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, Sum) or len(expression.terms) < 2:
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
        weights = tuple(weight for weight, _ in pairs)
        if any(left >= right for left, right in zip(weights, weights[1:])):
            return ()
        deltas = (weights[0],) + tuple(
            right - left for left, right in zip(weights, weights[1:])
        )
        coefficients = tuple(coefficient for _, coefficient in pairs)
        suffix_terms = tuple(
            make_product(
                IntegerLiteral(deltas[index]),
                make_sum(tuple(IntegerLiteral(value) for value in coefficients[index:])),
            )
            for index in range(len(pairs))
        )
        return (RuleCandidate(
            make_sum(suffix_terms),
            "Replace the weights by successive differences and the coefficients by suffix sums.",
        ),)
