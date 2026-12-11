"""Coalesce equal VectorSum values into an exact multiplicity dot product."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, DotProduct, Expression, Vector, VectorComponent, VectorSum
from .api import RuleCandidate
from .provenance import LocalizedCorrespondence, LocalizedFootprint, VectorAxisAddress, VectorRole

from .vector_sum_support import vector_sum_source_components, vector_sum_source_offset
from .witnesses import VectorSumMultiplicityWitness, VectorSumValueGroup


@dataclass(frozen=True, slots=True)
class VectorSumMultiplicityCoalescingRule:
    """Group equal values by frequency, preserving source and compressed axes."""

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
            VectorSumValueGroup(value, tuple(by_value[value]), AxisId(index))
            for index, value in enumerate(sorted(by_value))
        )
        multiplicities = Vector(tuple(
            VectorComponent(group.coalesced_axis, len(group.axes))
            for group in groups
        ))
        distinct_values = Vector(tuple(
            VectorComponent(group.coalesced_axis, group.value)
            for group in groups
        ))
        witness = VectorSumMultiplicityWitness(
            components,
            groups,
            vector_sum_source_offset(expression.vector),
        )
        return (RuleCandidate(
            DotProduct(multiplicities, distinct_values),
            "Coalesce equal vector-sum components into a multiplicity dot product.",
            witness,
            footprint=LocalizedFootprint(tuple(
                LocalizedCorrespondence(
                    tuple(VectorAxisAddress((), VectorRole.VECTOR, axis) for axis in group.axes),
                    (VectorAxisAddress((), VectorRole.LEFT, group.coalesced_axis), VectorAxisAddress((), VectorRole.RIGHT, group.coalesced_axis)),
                )
                for group in groups
            )),
        ),)
