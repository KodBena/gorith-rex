"""Recognize complete scaled permutations of the first n positive integers."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, Expression, IntegerLiteral, TriangularNumber, VectorSum
from ..expression import make_product
from .api import RuleCandidate
from .provenance import whole_envelope_footprint

from .vector_sum_support import vector_sum_source_components, vector_sum_source_offset
from .witnesses import VectorSumTriangularWitness


@dataclass(frozen=True, slots=True)
class VectorSumTriangularRecognitionRule:
    """Recognize k(1 + ... + n) in any component permutation, for n >= 3."""

    @property
    def rule_id(self) -> str:
        return "vector_sum_triangular_recognition"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, VectorSum):
            return ()
        components = vector_sum_source_components(expression.vector)
        count = len(components)
        if count < 3:
            return ()

        smallest = min(abs(component.value) for component in components)
        if smallest == 0:
            return ()
        pivot = next(component for component in components if abs(component.value) == smallest)
        scale = pivot.value
        axes_by_value = {component.value: component.axis for component in components}
        ordered_axes: list[AxisId] = []
        for multiplier in range(1, count + 1):
            axis = axes_by_value.get(scale * multiplier)
            if axis is None:
                return ()
            ordered_axes.append(axis)

        triangular = TriangularNumber(count)
        replacement = triangular if scale == 1 else make_product(IntegerLiteral(scale), triangular)
        witness = VectorSumTriangularWitness(
            components,
            scale,
            count,
            tuple(ordered_axes),
            vector_sum_source_offset(expression.vector),
        )
        return (RuleCandidate(
            replacement,
            f"Recognize a permutation of {scale} × (1 + … + {count}) as "
            f"{scale} × T_{count}.",
            witness,
            footprint=whole_envelope_footprint("The complete axis permutation is recognized as one scalar triangular-number expression."),
        ),)
