"""Coalesce equal VectorSum values by exact frequency, independent of order."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, Expression, IntegerLiteral, Product, VectorSum
from ..expression import make_sum
from .api import RuleCandidate
from .vector_sum_support import vector_sum_source_components, vector_sum_source_offset
from .witnesses import VectorSumMultiplicityWitness, VectorSumValueGroup


@dataclass(frozen=True, slots=True)
class VectorSumMultiplicityCoalescingRule:
    """Group equal values by frequency while preserving their source axes in evidence."""

    @property
    def rule_id(self) -> str:
        return "vector_sum_multiplicity_coalescing"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, VectorSum):
            return ()
        components = vector_sum_source_components(expression.vector)
        by_value: dict[int, list[AxisId]] = {}
        for component in components:
            by_value.setdefault(component.value, []).append(component.axis)
        if len(by_value) < 2 or not any(len(axes) > 1 for axes in by_value.values()):
            return ()

        groups = tuple(
            VectorSumValueGroup(value, tuple(by_value[value]))
            for value in sorted(by_value)
        )
        terms: list[Expression] = []
        for group in groups:
            multiplicity = len(group.axes)
            if multiplicity == 1:
                terms.append(IntegerLiteral(group.value))
            elif group.value == 0:
                terms.append(IntegerLiteral(0))
            elif group.value == 1:
                terms.append(IntegerLiteral(multiplicity))
            elif group.value == -1:
                terms.append(IntegerLiteral(-multiplicity))
            else:
                terms.append(Product(IntegerLiteral(multiplicity), IntegerLiteral(group.value)))

        witness = VectorSumMultiplicityWitness(
            components,
            groups,
            vector_sum_source_offset(expression.vector),
        )
        return (RuleCandidate(
            make_sum(tuple(terms)),
            "Group equal vector-sum components by their multiplicities.",
            witness,
        ),)
