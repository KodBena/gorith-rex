"""R13: transpose coefficient digits into a sum grouped by radix position."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import Expression, IntegerLiteral, Product, Sum
from ..expression import make_product, make_sum
from .api import RuleCandidate


@dataclass(frozen=True, slots=True)
class RadixDigitTransposeRule:
    """Group coefficient digits by radix position for configured integer bases."""

    bases: tuple[int, ...] = (2, 10)

    def __post_init__(self) -> None:
        if not isinstance(self.bases, tuple) or not self.bases:
            raise ValueError("radix bases must be a non-empty immutable tuple")
        if any(type(base) is not int or base < 2 for base in self.bases):
            raise ValueError("radix bases must be integers greater than one")
        if len(set(self.bases)) != len(self.bases):
            raise ValueError("radix bases must be unique")

    @property
    def rule_id(self) -> str:
        return "radix_digit_transpose"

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
        candidates: list[RuleCandidate] = []
        for base in self.bases:
            digits_by_position: list[tuple[int, ...]] = []
            for _, coefficient in pairs:
                digits: list[int] = []
                remaining = coefficient
                while remaining:
                    digits.append(remaining % base)
                    remaining //= base
                digits_by_position.append(tuple(digits))
            max_positions = max(len(digits) for digits in digits_by_position)
            blocks: list[Expression] = []
            for position in range(max_positions - 1, -1, -1):
                digit_terms = tuple(
                    make_product(IntegerLiteral(weight), IntegerLiteral(digits[position] if position < len(digits) else 0))
                    for (weight, _), digits in zip(pairs, digits_by_position)
                    if position < len(digits) and digits[position] != 0
                )
                if not digit_terms:
                    continue
                block = make_sum(digit_terms)
                place_value = base ** position
                blocks.append(make_product(IntegerLiteral(place_value), block))
            replacement = make_sum(tuple(blocks))
            candidates.append(RuleCandidate(
                replacement,
                f"Expand coefficients in base {base} and group equal digit positions.",
            ))
        return tuple(candidates)
