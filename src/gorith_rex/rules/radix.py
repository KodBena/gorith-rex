"""R13: transpose coefficient digits into a sum grouped by radix position."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum, Vector, VectorComponent
from ..expression import make_product, make_sum
from .api import RuleCandidate
from .witnesses import RadixDigitTransposeWitness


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
        if isinstance(expression, DotProduct):
            if isinstance(expression.right, ShiftedVector):
                return ()
            pairs = expression.axis_pairs
            if any(weight <= 0 or coefficient <= 0 for _, weight, coefficient in pairs):
                return ()
            candidates: list[RuleCandidate] = []
            for base in self.bases:
                digits_by_axis: dict[AxisId, tuple[int, ...]] = {}
                max_positions = 0
                for axis, _, coefficient in pairs:
                    digits: list[int] = []
                    remaining = coefficient
                    while remaining:
                        digits.append(remaining % base)
                        remaining //= base
                    digits_by_axis[axis] = tuple(digits)
                    max_positions = max(max_positions, len(digits))
                if max_positions <= 1:
                    continue
                blocks: list[Expression] = []
                for position in range(max_positions - 1, -1, -1):
                    digit_vector = Vector(tuple(
                        VectorComponent(
                            component.axis,
                            digits_by_axis[component.axis][position]
                            if position < len(digits_by_axis[component.axis]) else 0,
                        )
                        for component in expression.right.components
                    ))
                    blocks.append(make_product(
                        IntegerLiteral(base ** position),
                        DotProduct(expression.left, digit_vector),
                    ))
                candidates.append(RuleCandidate(
                    make_sum(tuple(blocks)),
                    f"Expand right-vector entries in base {base} and group equal digit positions.",
                    RadixDigitTransposeWitness(
                        base, expression.left.axes, tuple(range(max_positions - 1, -1, -1)),
                    ),
                ))
            return tuple(candidates)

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
        candidates = []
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
            if max_positions <= 1:
                continue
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
                blocks.append(make_product(IntegerLiteral(base ** position), block))
            candidates.append(RuleCandidate(
                make_sum(tuple(blocks)),
                f"Expand coefficients in base {base} and group equal digit positions.",
            ))
        return tuple(candidates)
