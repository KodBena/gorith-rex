"""R1: extract common divisors from every weight and coefficient."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from math import gcd

from ..domain import Expression, IntegerLiteral, Product, Sum
from ..expression import make_product
from .api import RuleCandidate


@dataclass(frozen=True, slots=True)
class GcdExtractionRule:
    """Extract the GCD of the weight row and coefficient row of a sum of products."""

    @property
    def rule_id(self) -> str:
        return "gcd_extraction"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, Sum):
            return ()
        pairs = _positive_integer_products(expression.terms)
        if pairs is None:
            return ()
        weight_gcd = _gcd_all(weight for weight, _ in pairs)
        coefficient_gcd = _gcd_all(coefficient for _, coefficient in pairs)
        if weight_gcd == coefficient_gcd == 1:
            return ()
        reduced = tuple(
            make_product(IntegerLiteral(weight // weight_gcd), IntegerLiteral(coefficient // coefficient_gcd))
            for weight, coefficient in pairs
        )
        inner = Sum(reduced)
        factor = weight_gcd * coefficient_gcd
        replacement = make_product(IntegerLiteral(factor), inner)
        return (RuleCandidate(
            replacement,
            f"Extract common factor {weight_gcd} from the weights and "
            f"{coefficient_gcd} from the coefficients (combined factor {factor}).",
        ),)


def _positive_integer_products(
    expressions: tuple[Expression, ...],
) -> tuple[tuple[int, int], ...] | None:
    pairs: list[tuple[int, int]] = []
    for expression in expressions:
        if not isinstance(expression, Product):
            return None
        if not isinstance(expression.left, IntegerLiteral) or not isinstance(expression.right, IntegerLiteral):
            return None
        if expression.left.value <= 0 or expression.right.value <= 0:
            return None
        pairs.append((expression.left.value, expression.right.value))
    return tuple(pairs)


def _gcd_all(values: Iterable[int]) -> int:
    result = 0
    for value in values:
        result = gcd(result, value)
    return result
