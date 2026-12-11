"""R1: extract common divisors from each side of a dot product."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from math import gcd

from ..domain import DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum, Vector, VectorComponent
from ..expression import make_product
from .api import RuleCandidate
from .provenance import (
    ExpressionAddress, LocalizedCorrespondence, LocalizedFootprint, LocalizedInsertion,
    VectorAxisAddress, VectorRole, whole_envelope_footprint,
)
from .witnesses import VectorGcdExtractionWitness


@dataclass(frozen=True, slots=True)
class GcdExtractionRule:
    """Extract the GCD of each positive factor vector while retaining dot-product syntax."""

    @property
    def rule_id(self) -> str:
        return "gcd_extraction"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if isinstance(expression, DotProduct):
            if isinstance(expression.left, ShiftedVector) or isinstance(expression.right, ShiftedVector):
                return ()
            left_values = expression.left.values
            right_values = tuple(right for _, _, right in expression.axis_pairs)
            if any(value <= 0 for value in left_values + right_values):
                return ()
            left_gcd = _gcd_all(left_values)
            right_gcd = _gcd_all(right_values)
            if left_gcd == right_gcd == 1:
                return ()
            axes = expression.left.axes
            reduced_left = Vector(tuple(
                VectorComponent(component.axis, component.value // left_gcd)
                for component in expression.left.components
            ))
            reduced_right = Vector(tuple(
                VectorComponent(component.axis, component.value // right_gcd)
                for component in expression.right.components
            ))
            factor = left_gcd * right_gcd
            return (RuleCandidate(
                make_product(IntegerLiteral(factor), DotProduct(reduced_left, reduced_right)),
                f"Extract {left_gcd} from the left vector and {right_gcd} from the right vector.",
                VectorGcdExtractionWitness(left_gcd, right_gcd, axes),
                footprint=LocalizedFootprint(
                    tuple(LocalizedCorrespondence(
                        (VectorAxisAddress((), VectorRole.LEFT, axis), VectorAxisAddress((), VectorRole.RIGHT, axis)),
                        (VectorAxisAddress((1,), VectorRole.LEFT, axis), VectorAxisAddress((1,), VectorRole.RIGHT, axis)),
                    ) for axis in axes) + (LocalizedInsertion(ExpressionAddress((0,))),),
                ),
            ),)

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
        return (RuleCandidate(
            make_product(IntegerLiteral(factor), inner),
            f"Extract common factor {weight_gcd} from the weights and "
            f"{coefficient_gcd} from the coefficients (combined factor {factor}).",
            footprint=whole_envelope_footprint("The scalar-product terms are jointly rescaled and regrouped; the honest affected region is the entire matched sum."),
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
