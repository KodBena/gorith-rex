"""R13: transpose coefficient digits into a sum grouped by radix position."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum, Vector, VectorComponent
from ..expression import make_product, make_sum
from .api import RuleCandidate
from .provenance import whole_envelope_footprint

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
            vector_pairs = expression.axis_pairs
            if any(weight <= 0 or coefficient <= 0 for _, weight, coefficient in vector_pairs):
                return ()
            vector_candidates: list[RuleCandidate] = []
            for base in self.bases:
                digits_by_axis: dict[AxisId, tuple[int, ...]] = {}
                max_positions = 0
                for axis, _, coefficient in vector_pairs:
                    coefficient_digits: list[int] = []
                    remaining = coefficient
                    while remaining:
                        coefficient_digits.append(remaining % base)
                        remaining //= base
                    digits_by_axis[axis] = tuple(coefficient_digits)
                    max_positions = max(max_positions, len(coefficient_digits))
                if max_positions <= 1:
                    continue
                vector_blocks: list[Expression] = []
                for position in range(max_positions - 1, -1, -1):
                    digit_vector = Vector(tuple(
                        VectorComponent(
                            component.axis,
                            digits_by_axis[component.axis][position]
                            if position < len(digits_by_axis[component.axis]) else 0,
                        )
                        for component in expression.right.components
                    ))
                    vector_blocks.append(make_product(
                        IntegerLiteral(base ** position),
                        DotProduct(expression.left, digit_vector),
                    ))
                vector_candidates.append(RuleCandidate(
                    make_sum(tuple(vector_blocks)),
                    f"Expand right-vector entries in base {base} and group equal digit positions.",
                    RadixDigitTransposeWitness(
                        base, expression.left.axes, tuple(range(max_positions - 1, -1, -1)),
                    ),
                    footprint=whole_envelope_footprint("Coefficient digits are expanded and regrouped across all source axes by radix position."),
                ))
            return tuple(vector_candidates)

        if not isinstance(expression, Sum):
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
        scalar_candidates: list[RuleCandidate] = []
        for base in self.bases:
            digits_by_position: list[tuple[int, ...]] = []
            for _, coefficient in scalar_pairs:
                term_digits: list[int] = []
                remaining = coefficient
                while remaining:
                    term_digits.append(remaining % base)
                    remaining //= base
                digits_by_position.append(tuple(term_digits))
            max_positions = max(len(digits) for digits in digits_by_position)
            if max_positions <= 1:
                continue
            scalar_blocks: list[Expression] = []
            for position in range(max_positions - 1, -1, -1):
                digit_terms = tuple(
                    make_product(IntegerLiteral(weight), IntegerLiteral(digits[position] if position < len(digits) else 0))
                    for (weight, _), digits in zip(scalar_pairs, digits_by_position)
                    if position < len(digits) and digits[position] != 0
                )
                if not digit_terms:
                    continue
                block = make_sum(digit_terms)
                scalar_blocks.append(make_product(IntegerLiteral(base ** position), block))
            scalar_candidates.append(RuleCandidate(
                make_sum(tuple(scalar_blocks)),
                f"Expand coefficients in base {base} and group equal digit positions.",
                footprint=whole_envelope_footprint("All scalar coefficients are digit-expanded and regrouped by radix position."),
            ))
        return tuple(scalar_candidates)
