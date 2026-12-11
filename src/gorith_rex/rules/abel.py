"""R9: summation by parts using positive weight differences and coefficient suffix sums."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum
from ..expression import make_product, make_sum
from .api import RuleCandidate
from .provenance import whole_envelope_footprint

from .witnesses import AbelSuffixWitness


@dataclass(frozen=True, slots=True)
class AbelSuffixRule:
    """Transform an ordered positive dot product into weight increments and suffix sums."""

    @property
    def rule_id(self) -> str:
        return "abel_suffix_transformation"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if isinstance(expression, DotProduct):
            if isinstance(expression.left, ShiftedVector) or isinstance(expression.right, ShiftedVector):
                return ()
            vector_pairs = expression.axis_pairs
            if any(weight <= 0 or coefficient <= 0 for _, weight, coefficient in vector_pairs):
                return ()
            weights = tuple(weight for _, weight, _ in vector_pairs)
            if any(left >= right for left, right in zip(weights, weights[1:])):
                return ()
            deltas = (weights[0],) + tuple(
                right - left for left, right in zip(weights, weights[1:])
            )
            coefficients = tuple(coefficient for _, _, coefficient in vector_pairs)
            suffix_terms = tuple(
                make_product(
                    IntegerLiteral(deltas[index]),
                    make_sum(tuple(IntegerLiteral(value) for value in coefficients[index:])),
                )
                for index in range(len(vector_pairs))
            )
            return (RuleCandidate(
                make_sum(suffix_terms),
                "Replace the weights by successive differences and the coefficients by suffix sums.",
                AbelSuffixWitness(tuple(axis for axis, _, _ in vector_pairs), deltas),
                footprint=whole_envelope_footprint("Summation by parts reorganizes every weight and coefficient into successive differences and suffix aggregates."),
            ),)

        if not isinstance(expression, Sum) or len(expression.terms) < 2:
            return ()
        scalar_pairs: list[tuple[int, int]] = []
        for term in expression.terms:
            if (
                not isinstance(term, Product)
                or not isinstance(term.left, IntegerLiteral)
                or not isinstance(term.right, IntegerLiteral)
                or term.left.value <= 0
                or term.right.value <= 0
            ):
                return ()
            scalar_pairs.append((term.left.value, term.right.value))
        weights = tuple(weight for weight, _ in scalar_pairs)
        if any(left >= right for left, right in zip(weights, weights[1:])):
            return ()
        deltas = (weights[0],) + tuple(
            right - left for left, right in zip(weights, weights[1:])
        )
        coefficients = tuple(coefficient for _, coefficient in scalar_pairs)
        suffix_terms = tuple(
            make_product(
                IntegerLiteral(deltas[index]),
                make_sum(tuple(IntegerLiteral(value) for value in coefficients[index:])),
            )
            for index in range(len(scalar_pairs))
        )
        return (RuleCandidate(
            make_sum(suffix_terms),
            "Replace the weights by successive differences and the coefficients by suffix sums.",
            footprint=whole_envelope_footprint("The scalar product terms are globally reorganized into successive differences and suffix aggregates."),
        ),)
