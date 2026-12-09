"""R2: coalesce terms with equal coefficients (right-hand factors)."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum, VectorSum
from ..expression import make_product, make_sum
from .api import RuleCandidate
from .witnesses import EqualCoefficientCoalescingWitness


@dataclass(frozen=True, slots=True)
class EqualCoefficientCoalescingRule:
    """Group products sharing a coefficient, preserving weight/coefficient roles."""

    @property
    def rule_id(self) -> str:
        return "equal_coefficient_coalescing"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if isinstance(expression, DotProduct):
            groups: dict[int, list[AxisId]] = {}
            for axis, _, coefficient in expression.axis_pairs:
                groups.setdefault(coefficient, []).append(axis)
            vector_candidates: list[RuleCandidate] = []
            for coefficient, axes_list in groups.items():
                if len(axes_list) < 2:
                    continue
                grouped_axes = tuple(axes_list)
                grouped_axis_set = set(grouped_axes)
                remaining_axes = tuple(
                    axis for axis in expression.left.axes if axis not in grouped_axis_set
                )
                grouped = Product(
                    IntegerLiteral(coefficient),
                    VectorSum(expression.left.select(grouped_axes)),
                )
                if remaining_axes:
                    replacement: Expression = Sum((
                        grouped,
                        DotProduct(
                            expression.left.select(remaining_axes),
                            expression.right.select(remaining_axes),
                        ),
                    ))
                else:
                    replacement = grouped
                source_offset = (
                    expression.right.offset
                    if isinstance(expression.right, ShiftedVector)
                    else None
                )
                vector_candidates.append(RuleCandidate(
                    replacement,
                    f"Collect coefficient {coefficient} across axes "
                    f"{tuple(axis.value for axis in grouped_axes)}.",
                    EqualCoefficientCoalescingWitness(
                        coefficient, grouped_axes, remaining_axes, source_offset,
                    ),
                ))
            return tuple(vector_candidates)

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
        sum_candidates: list[RuleCandidate] = []
        for coefficient_value in coefficients:
            coefficient_literal = IntegerLiteral(coefficient_value)
            matched = tuple(
                (index, term.left)
                for index, term in enumerate(expression.terms)
                if isinstance(term, Product) and term.right == coefficient_literal
            )
            if len(matched) < 2:
                continue
            first_index = matched[0][0]
            combined = make_product(
                make_sum(tuple(weight for _, weight in matched)),
                coefficient_literal,
            )
            matched_indices = {index for index, _ in matched}
            output: list[Expression] = []
            for index, term in enumerate(expression.terms):
                if index == first_index:
                    output.append(combined)
                elif index not in matched_indices:
                    output.append(term)
            sum_candidates.append(RuleCandidate(
                make_sum(tuple(output)),
                f"Collect the equal coefficient {coefficient_value} from {len(matched)} terms.",
            ))
        return tuple(sum_candidates)
