"""Typed, machine-readable witnesses for rewrite applications.

A witness is deliberately richer than a human explanation. It preserves the
structural facts a future cost interpreter may inspect without reconstructing
them from the resulting expression or parsing prose.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from ..domain import AxisId


class RuleWitness(Protocol):
    """Evidence attached to a rewrite, with a stable owning rule identity."""

    @property
    def rule_id(self) -> str:
        ...


@dataclass(frozen=True, slots=True)
class AlgebraicRewriteWitness:
    """Generic typed identity witness for rules without additional structural data."""

    rule_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.rule_id, str) or not self.rule_id.strip():
            raise ValueError("rewrite witness requires a non-empty rule id")


@dataclass(frozen=True, slots=True)
class FactorTranspositionWitness:
    """The exact axes on which paired factors were transposed."""

    axes: tuple[AxisId, ...]

    @property
    def rule_id(self) -> str:
        return "local_factor_transposition"

    def __post_init__(self) -> None:
        if not isinstance(self.axes, tuple) or not self.axes:
            raise ValueError("factor transposition witness requires at least one axis")
        if any(not isinstance(axis, AxisId) for axis in self.axes):
            raise TypeError("factor transposition witness axes must be AxisId values")
        if len(set(self.axes)) != len(self.axes):
            raise ValueError("factor transposition witness axes must be unique")


@dataclass(frozen=True, slots=True)
class VectorGcdExtractionWitness:
    """The independent GCDs extracted from each side of a paired-vector problem."""

    left_gcd: int
    right_gcd: int
    axes: tuple[AxisId, ...]

    @property
    def rule_id(self) -> str:
        return "gcd_extraction"

    def __post_init__(self) -> None:
        if type(self.left_gcd) is not int or self.left_gcd <= 0:
            raise ValueError("left GCD must be a positive integer")
        if type(self.right_gcd) is not int or self.right_gcd <= 0:
            raise ValueError("right GCD must be a positive integer")
        if not isinstance(self.axes, tuple) or not self.axes or any(
            not isinstance(axis, AxisId) for axis in self.axes
        ):
            raise TypeError("GCD witness requires a non-empty tuple of AxisId values")
        if len(set(self.axes)) != len(self.axes):
            raise ValueError("GCD witness axes must be unique")


class VectorSide(StrEnum):
    LEFT = "left"
    RIGHT = "right"


@dataclass(frozen=True, slots=True)
class UniformVectorOffsetDistributionWitness:
    """The vector side, shared offset, and axis universe distributed over a dot product."""

    side: VectorSide
    offset: int
    axes: tuple[AxisId, ...]

    @property
    def rule_id(self) -> str:
        return "uniform_vector_offset_distribution"

    def __post_init__(self) -> None:
        if not isinstance(self.side, VectorSide):
            raise TypeError("uniform offset witness requires a VectorSide")
        if type(self.offset) is not int or self.offset == 0:
            raise ValueError("uniform offset witness requires a non-zero integer offset")
        if not isinstance(self.axes, tuple) or not self.axes or any(
            not isinstance(axis, AxisId) for axis in self.axes
        ):
            raise TypeError("uniform offset witness requires a non-empty tuple of AxisId values")
        if len(set(self.axes)) != len(self.axes):
            raise ValueError("uniform offset witness axes must be unique")


@dataclass(frozen=True, slots=True)
class EqualCoefficientCoalescingWitness:
    """The coefficient level and axis subset grouped by a vector coalescing step."""

    coefficient: int
    grouped_axes: tuple[AxisId, ...]
    remaining_axes: tuple[AxisId, ...]
    source_right_offset: int | None = None

    @property
    def rule_id(self) -> str:
        return "equal_coefficient_coalescing"

    def __post_init__(self) -> None:
        if type(self.coefficient) is not int:
            raise TypeError("coalesced coefficient must be an integer")
        if not isinstance(self.grouped_axes, tuple) or len(self.grouped_axes) < 2:
            raise ValueError("coalescing witness requires at least two grouped axes")
        if any(not isinstance(axis, AxisId) for axis in self.grouped_axes + self.remaining_axes):
            raise TypeError("coalescing witness axes must be AxisId values")
        if len(set(self.grouped_axes + self.remaining_axes)) != len(self.grouped_axes + self.remaining_axes):
            raise ValueError("coalescing witness axes must be disjoint and unique")
        if self.source_right_offset is not None and type(self.source_right_offset) is not int:
            raise TypeError("source coefficient-vector offset must be an integer or None")


@dataclass(frozen=True, slots=True)
class UnitCoefficientExtractionWitness:
    """The axis and vector side from which one unit factor was extracted."""

    axis: AxisId
    extracted_value: int
    side: VectorSide

    @property
    def rule_id(self) -> str:
        return "unit_coefficient_extraction"

    def __post_init__(self) -> None:
        if not isinstance(self.axis, AxisId):
            raise TypeError("unit extraction axis must be an AxisId")
        if type(self.extracted_value) is not int or self.extracted_value <= 0:
            raise ValueError("unit extraction value must be a positive integer")
        if not isinstance(self.side, VectorSide):
            raise TypeError("unit extraction side must be a VectorSide")


@dataclass(frozen=True, slots=True)
class OnesVectorReductionWitness:
    """Which side was the all-ones vector and which original axes were reduced."""

    ones_side: VectorSide
    axes: tuple[AxisId, ...]

    @property
    def rule_id(self) -> str:
        return "ones_vector_reduction"

    def __post_init__(self) -> None:
        if not isinstance(self.ones_side, VectorSide):
            raise TypeError("ones reduction side must be a VectorSide")
        if not isinstance(self.axes, tuple) or not self.axes or any(
            not isinstance(axis, AxisId) for axis in self.axes
        ):
            raise TypeError("ones reduction witness requires a non-empty tuple of AxisId values")
        if len(set(self.axes)) != len(self.axes):
            raise ValueError("ones reduction witness axes must be unique")


@dataclass(frozen=True, slots=True)
class ConstantCoefficientBlockSplitWitness:
    """Contiguous equal-coefficient blocks split from one dot product."""

    blocks: tuple[tuple[AxisId, ...], ...]
    coefficients: tuple[int, ...]
    weight_offsets: tuple[int | None, ...]

    @property
    def rule_id(self) -> str:
        return "constant_coefficient_block_split"

    def __post_init__(self) -> None:
        if not isinstance(self.blocks, tuple) or len(self.blocks) < 2:
            raise ValueError("block split witness requires at least two blocks")
        if not isinstance(self.coefficients, tuple) or len(self.coefficients) != len(self.blocks):
            raise ValueError("block split witness requires one coefficient per block")
        if not isinstance(self.weight_offsets, tuple) or len(self.weight_offsets) != len(self.blocks):
            raise ValueError("block split witness requires one weight offset per block")
        if any(value is not None and type(value) is not int for value in self.weight_offsets):
            raise TypeError("block split weight offsets must be integers or None")
        if any(not block or any(not isinstance(axis, AxisId) for axis in block) for block in self.blocks):
            raise TypeError("block split witness axes must be non-empty AxisId tuples")
        if any(type(value) is not int for value in self.coefficients):
            raise TypeError("block split witness coefficients must be integers")
        flattened = tuple(axis for block in self.blocks for axis in block)
        if len(set(flattened)) != len(flattened):
            raise ValueError("block split witness cannot repeat axes")


@dataclass(frozen=True, slots=True)
class AbelSuffixWitness:
    """The axis order and successive weight increments used in an Abel rewrite."""

    axes: tuple[AxisId, ...]
    increments: tuple[int, ...]

    @property
    def rule_id(self) -> str:
        return "abel_suffix_transformation"

    def __post_init__(self) -> None:
        if not isinstance(self.axes, tuple) or not self.axes or len(self.axes) != len(self.increments):
            raise ValueError("Abel witness requires matching non-empty axes and increments")
        if any(not isinstance(axis, AxisId) for axis in self.axes):
            raise TypeError("Abel witness axes must be AxisId values")
        if len(set(self.axes)) != len(self.axes):
            raise ValueError("Abel witness axes must be unique")
        if any(type(value) is not int or value <= 0 for value in self.increments):
            raise ValueError("Abel increments must be positive integers")


@dataclass(frozen=True, slots=True)
class MinimumBaselineWitness:
    """The coefficient baseline, axis universe, and prior affine offset."""

    baseline: int
    axes: tuple[AxisId, ...]
    original_right_offset: int | None = None

    @property
    def rule_id(self) -> str:
        return "minimum_baseline_peeling"

    def __post_init__(self) -> None:
        if type(self.baseline) is not int or self.baseline <= 0:
            raise ValueError("baseline witness value must be positive")
        if self.original_right_offset is not None and type(self.original_right_offset) is not int:
            raise TypeError("baseline witness offset must be an integer or None")
        if not isinstance(self.axes, tuple) or not self.axes or any(
            not isinstance(axis, AxisId) for axis in self.axes
        ):
            raise TypeError("baseline witness requires a non-empty tuple of AxisId values")
        if len(set(self.axes)) != len(self.axes):
            raise ValueError("baseline witness axes must be unique")


@dataclass(frozen=True, slots=True)
class RadixDigitTransposeWitness:
    """The radix, affected axes, and digit positions exposed by a transpose."""

    base: int
    axes: tuple[AxisId, ...]
    positions: tuple[int, ...]

    @property
    def rule_id(self) -> str:
        return "radix_digit_transpose"

    def __post_init__(self) -> None:
        if type(self.base) is not int or self.base < 2:
            raise ValueError("radix witness base must be an integer greater than one")
        if not isinstance(self.axes, tuple) or not self.axes or any(
            not isinstance(axis, AxisId) for axis in self.axes
        ):
            raise TypeError("radix witness requires a non-empty tuple of AxisId values")
        if not isinstance(self.positions, tuple) or not self.positions or any(
            type(position) is not int or position < 0 for position in self.positions
        ):
            raise ValueError("radix witness positions must be non-negative integers")


@dataclass(frozen=True, slots=True)
class VectorSumSourceComponent:
    """One VectorSum value paired with its stable source axis."""

    axis: AxisId
    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.axis, AxisId):
            raise TypeError("VectorSum source component requires an AxisId")
        if type(self.value) is not int:
            raise TypeError("VectorSum source component value must be an integer")


def _validate_vector_sum_source(
    components: tuple[VectorSumSourceComponent, ...],
    source_offset: int | None,
) -> tuple[AxisId, ...]:
    if not isinstance(components, tuple) or not components:
        raise ValueError("VectorSum witness requires non-empty source components")
    if any(not isinstance(component, VectorSumSourceComponent) for component in components):
        raise TypeError("VectorSum witness source must contain VectorSumSourceComponent values")
    axes = tuple(component.axis for component in components)
    if len(set(axes)) != len(axes):
        raise ValueError("VectorSum witness source axes must be unique")
    if source_offset is not None and type(source_offset) is not int:
        raise TypeError("VectorSum source offset must be an integer or None")
    return axes


@dataclass(frozen=True, slots=True)
class VectorSumTriangularWitness:
    """The scaled integer progression and axis permutation recognized as T_n."""

    source_components: tuple[VectorSumSourceComponent, ...]
    scale: int
    count: int
    ordered_axes: tuple[AxisId, ...]
    source_offset: int | None = None

    @property
    def rule_id(self) -> str:
        return "vector_sum_triangular_recognition"

    def __post_init__(self) -> None:
        axes = _validate_vector_sum_source(self.source_components, self.source_offset)
        if type(self.scale) is not int or self.scale == 0:
            raise ValueError("triangular recognition scale must be a non-zero integer")
        if type(self.count) is not int or self.count < 3:
            raise ValueError("triangular recognition requires at least three terms")
        if not isinstance(self.ordered_axes, tuple) or len(self.ordered_axes) != self.count:
            raise ValueError("triangular witness must retain one ordered axis per term")
        if set(self.ordered_axes) != set(axes) or len(set(self.ordered_axes)) != self.count:
            raise ValueError("triangular witness order must be a permutation of source axes")
        values = {component.axis: component.value for component in self.source_components}
        if any(values[axis] != self.scale * (index + 1) for index, axis in enumerate(self.ordered_axes)):
            raise ValueError("triangular witness axes do not encode the claimed scaled progression")


@dataclass(frozen=True, slots=True)
class VectorSumOddSquareWitness:
    """The scaled first-odd-number progression and its canonical axis order."""

    source_components: tuple[VectorSumSourceComponent, ...]
    scale: int
    count: int
    ordered_axes: tuple[AxisId, ...]
    source_offset: int | None = None

    @property
    def rule_id(self) -> str:
        return "vector_sum_odd_square_recognition"

    def __post_init__(self) -> None:
        axes = _validate_vector_sum_source(self.source_components, self.source_offset)
        if type(self.scale) is not int or self.scale == 0:
            raise ValueError("odd-square recognition scale must be a non-zero integer")
        if type(self.count) is not int or self.count < 3:
            raise ValueError("odd-square recognition requires at least three terms")
        if not isinstance(self.ordered_axes, tuple) or len(self.ordered_axes) != self.count:
            raise ValueError("odd-square witness must retain one ordered axis per term")
        if set(self.ordered_axes) != set(axes) or len(set(self.ordered_axes)) != self.count:
            raise ValueError("odd-square witness order must be a permutation of source axes")
        values = {component.axis: component.value for component in self.source_components}
        if any(values[axis] != self.scale * (2 * index + 1) for index, axis in enumerate(self.ordered_axes)):
            raise ValueError("odd-square witness axes do not encode the claimed scaled odd progression")


@dataclass(frozen=True, slots=True)
class VectorSumPeriodicBlockWitness:
    """The exact shortest period, repetition count, tail, and original axis sequence."""

    source_components: tuple[VectorSumSourceComponent, ...]
    period_length: int
    repetitions: int
    tail_length: int
    source_offset: int | None = None

    @property
    def rule_id(self) -> str:
        return "vector_sum_periodic_block_reduction"

    def __post_init__(self) -> None:
        _validate_vector_sum_source(self.source_components, self.source_offset)
        count = len(self.source_components)
        if type(self.period_length) is not int or self.period_length < 2:
            raise ValueError("periodic reduction requires a period of at least two terms")
        if type(self.repetitions) is not int or self.repetitions < 2:
            raise ValueError("periodic reduction requires at least two complete repetitions")
        if type(self.tail_length) is not int or not 0 <= self.tail_length < self.period_length:
            raise ValueError("periodic reduction tail must be shorter than its period")
        if self.period_length * self.repetitions + self.tail_length != count:
            raise ValueError("periodic witness lengths do not partition the source")
        values = tuple(component.value for component in self.source_components)
        if len(set(values[:self.period_length])) < 2:
            raise ValueError("periodic reduction must retain a non-constant motif")
        if any(value != values[index % self.period_length] for index, value in enumerate(values)):
            raise ValueError("periodic witness does not match the repeated source sequence")
        if any(
            len(set(values[:candidate])) > 1
            and all(value == values[index % candidate] for index, value in enumerate(values))
            for candidate in range(2, self.period_length)
        ):
            raise ValueError("periodic witness must record the shortest qualifying period")


@dataclass(frozen=True, slots=True)
class VectorSumValueGroup:
    """One value class and its source axes and compressed dot-product coordinate."""

    value: int
    axes: tuple[AxisId, ...]
    coalesced_axis: AxisId

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("VectorSum group value must be an integer")
        if not isinstance(self.axes, tuple) or not self.axes:
            raise ValueError("VectorSum value group requires source axes")
        if any(not isinstance(axis, AxisId) for axis in self.axes):
            raise TypeError("VectorSum group axes must be AxisId values")
        if len(set(self.axes)) != len(self.axes):
            raise ValueError("VectorSum group axes must be unique")
        if not isinstance(self.coalesced_axis, AxisId):
            raise TypeError("VectorSum group coalesced axis must be an AxisId")


@dataclass(frozen=True, slots=True)
class VectorSumMultiplicityWitness:
    """Source-axis partition and coordinate mapping for the compressed dot product."""

    source_components: tuple[VectorSumSourceComponent, ...]
    groups: tuple[VectorSumValueGroup, ...]
    source_offset: int | None = None

    @property
    def rule_id(self) -> str:
        return "vector_sum_multiplicity_coalescing"

    def __post_init__(self) -> None:
        source_axes = _validate_vector_sum_source(self.source_components, self.source_offset)
        if not isinstance(self.groups, tuple) or len(self.groups) < 2:
            raise ValueError("multiplicity witness requires at least two distinct value groups")
        if any(not isinstance(group, VectorSumValueGroup) for group in self.groups):
            raise TypeError("multiplicity witness groups must be VectorSumValueGroup values")
        values = tuple(group.value for group in self.groups)
        if tuple(sorted(values)) != values or len(set(values)) != len(values):
            raise ValueError("multiplicity groups must be strictly sorted by value")
        coalesced_axes = tuple(group.coalesced_axis for group in self.groups)
        if coalesced_axes != tuple(AxisId(index) for index in range(len(self.groups))):
            raise ValueError("multiplicity groups must use canonical compressed coordinates")
        source_values = {component.axis: component.value for component in self.source_components}
        grouped_axes = tuple(axis for group in self.groups for axis in group.axes)
        if len(set(grouped_axes)) != len(grouped_axes) or set(grouped_axes) != set(source_axes):
            raise ValueError("multiplicity groups must partition every source axis exactly once")
        if any(source_values[axis] != group.value for group in self.groups for axis in group.axes):
            raise ValueError("multiplicity group values must match their source components")
        if not any(len(group.axes) > 1 for group in self.groups):
            raise ValueError("multiplicity witness requires at least one repeated value")
