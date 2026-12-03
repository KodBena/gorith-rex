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
