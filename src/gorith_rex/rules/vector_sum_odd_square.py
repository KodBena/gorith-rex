"""Recognize scaled permutations of the first n odd integers as squares."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, Expression, IntegerLiteral, Power, Product, VectorSum
from .api import RuleCandidate
from .provenance import whole_envelope_footprint

from .vector_sum_support import vector_sum_source_components, vector_sum_source_offset
from .witnesses import VectorSumOddSquareWitness


@dataclass(frozen=True, slots=True)
class VectorSumOddSquareRecognitionRule:
    """Recognize k(1 + 3 + ... + (2n-1)) in any component permutation."""

    @property
    def rule_id(self) -> str:
        return "vector_sum_odd_square_recognition"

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
        for index in range(count):
            axis = axes_by_value.get(scale * (2 * index + 1))
            if axis is None:
                return ()
            ordered_axes.append(axis)

        square = Power(IntegerLiteral(count), 2)
        replacement = square if scale == 1 else Product(IntegerLiteral(scale), square)
        witness = VectorSumOddSquareWitness(
            components,
            scale,
            count,
            tuple(ordered_axes),
            vector_sum_source_offset(expression.vector),
        )
        return (RuleCandidate(
            replacement,
            f"Recognize a permutation of {scale} × the first {count} odd integers as "
            f"{scale} × {count}².",
            witness,
            footprint=whole_envelope_footprint("The complete axis permutation is recognized as one scalar square expression."),
        ),)
