"""Shared source projection for exact VectorSum recognition rules."""
from __future__ import annotations

from ..domain import AxisId, VectorExpression
from .witnesses import VectorSumSourceComponent


def vector_sum_source_components(
    vector: VectorExpression,
) -> tuple[VectorSumSourceComponent, ...]:
    """Capture effective values and stable axes in the vector's source order."""
    return tuple(
        VectorSumSourceComponent(component.axis, component.value)
        for component in vector.components
    )


def vector_sum_source_offset(vector: VectorExpression) -> int | None:
    """Retain a source affine offset in the rewrite witness, when one exists."""
    from ..domain import ShiftedVector

    return vector.offset if isinstance(vector, ShiftedVector) else None


def select_vector_axes(
    vector: VectorExpression,
    axes: tuple[AxisId, ...],
) -> VectorExpression:
    """Select source axes while preserving the literal/shifted vector constructor."""
    return vector.select(axes)
