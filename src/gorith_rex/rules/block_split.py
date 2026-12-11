"""Split adjacent constant-coefficient runs into independent dot-product blocks."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, DotProduct, Expression, ShiftedVector, Sum, Vector, VectorComponent
from .api import RuleCandidate
from .provenance import (
    LocalizedCorrespondence, LocalizedFootprint, VectorAxisAddress, VectorRole,
)
from .witnesses import ConstantCoefficientBlockSplitWitness


@dataclass(frozen=True, slots=True)
class ConstantCoefficientBlockSplitRule:
    """Expose contiguous equal-coefficient runs as independently resolvable dot products."""

    @property
    def rule_id(self) -> str:
        return "constant_coefficient_block_split"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, DotProduct):
            return ()
        pairs = expression.axis_pairs
        blocks: list[list[tuple[AxisId, int, int]]] = []
        for pair in pairs:
            if not blocks or blocks[-1][-1][2] != pair[2]:
                blocks.append([pair])
            else:
                blocks[-1].append(pair)
        if len(blocks) < 2 or any(len(block) < 2 for block in blocks):
            return ()
        replacements: list[Expression] = []
        block_axes: list[tuple[AxisId, ...]] = []
        coefficients: list[int] = []
        weight_offsets: list[int | None] = []
        base_block = blocks[0]
        base_effective_values = tuple(pair[1] for pair in base_block)
        base_values = tuple(
            expression.left.base.value_at(pair[0])
            if isinstance(expression.left, ShiftedVector)
            else pair[1]
            for pair in base_block
        )
        for block in blocks:
            axes = tuple(pair[0] for pair in block)
            block_axes.append(axes)
            coefficients.append(block[0][2])
            if len(block) == len(base_block):
                offsets = tuple(
                    pair[1] - base_value
                    for pair, base_value in zip(block, base_effective_values)
                )
                offset = offsets[0] if len(set(offsets)) == 1 else None
            else:
                offset = None
            weight_offsets.append(offset)
            if offset is None:
                weights = expression.left.select(axes)
            elif isinstance(expression.left, ShiftedVector):
                block_base = Vector(tuple(
                    VectorComponent(axis, base_value)
                    for axis, base_value in zip(axes, base_values)
                ))
                total_offset = expression.left.offset + offset
                weights = block_base if total_offset == 0 else ShiftedVector(block_base, total_offset)
            else:
                block_base = Vector(tuple(
                    VectorComponent(axis, base_value)
                    for axis, base_value in zip(axes, base_values)
                ))
                weights = block_base if offset == 0 else ShiftedVector(block_base, offset)
            replacements.append(DotProduct(
                weights,
                expression.right.select(axes),
            ))
        witness = ConstantCoefficientBlockSplitWitness(
            tuple(block_axes), tuple(coefficients), tuple(weight_offsets),
        )
        return (RuleCandidate(
            Sum(tuple(replacements)),
            f"Split the paired vectors into {len(blocks)} contiguous constant-coefficient blocks; preserve uniform weight offsets.",
            witness,
            footprint=LocalizedFootprint(tuple(
                LocalizedCorrespondence(
                    (VectorAxisAddress((), VectorRole.LEFT, axis), VectorAxisAddress((), VectorRole.RIGHT, axis)),
                    (VectorAxisAddress((block_index,), VectorRole.LEFT, axis), VectorAxisAddress((block_index,), VectorRole.RIGHT, axis)),
                )
                for block_index, block in enumerate(block_axes)
                for axis in block
            )),
        ),)
