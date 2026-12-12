"""Verified addition procedures and fluent-fact candidate construction."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias

from .fluency import (
    ArithmeticFactKey, ArithmeticFactKind, ArithmeticFluencyProfile,
    ColumnAdditionTrace, EstimatedFallbackFact, FactFluencyLookup,
    MeasuredFactFluency, ProceduralOnlyFact,
)

RetrievableFactFluency: TypeAlias = MeasuredFactFluency | EstimatedFallbackFact


class AdditionMethodKind(StrEnum):
    DIRECT_FACT_RETRIEVAL = "direct_fact_retrieval"
    COLUMN_ADDITION = "column_addition"
    NEAR_DOUBLE = "near_double"


@dataclass(frozen=True, slots=True)
class DirectAdditionRetrieval:
    """Retrieve one exact addition fact directly from the person's fluency profile."""

    left_operand: int
    right_operand: int
    fluency: RetrievableFactFluency

    def __post_init__(self) -> None:
        if type(self.left_operand) is not int or type(self.right_operand) is not int:
            raise TypeError("addition operands must be integers")
        if self.left_operand < 0 or self.right_operand < 0:
            raise ValueError("addition fact operands must be non-negative")
        if not isinstance(self.fluency, (MeasuredFactFluency, EstimatedFallbackFact)):
            raise TypeError("direct addition retrieval requires a retrievable fluency outcome")
        expected = ArithmeticFactKey.of(
            ArithmeticFactKind.ADDITION, self.left_operand, self.right_operand,
        )
        if self.fluency.key != expected:
            raise ValueError("direct addition retrieval fluency does not match its operands")

    @property
    def result(self) -> int:
        return self.left_operand + self.right_operand

    @property
    def kind(self) -> AdditionMethodKind:
        return AdditionMethodKind.DIRECT_FACT_RETRIEVAL


@dataclass(frozen=True, slots=True)
class ColumnAdditionExecution:
    """Execute the conventional decimal column algorithm with item-level digit evidence."""

    trace: ColumnAdditionTrace
    digit_fluency: tuple[FactFluencyLookup, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.trace, ColumnAdditionTrace):
            raise TypeError("column addition execution requires a verified ColumnAdditionTrace")
        if not isinstance(self.digit_fluency, tuple) or len(self.digit_fluency) != len(self.trace.columns):
            raise ValueError("column addition requires one digit-fact lookup per decimal column")
        for column, lookup in zip(self.trace.columns, self.digit_fluency):
            expected = ArithmeticFactKey.of(
                ArithmeticFactKind.ADDITION, column.left_digit, column.right_digit,
            )
            if not isinstance(
                lookup,
                (MeasuredFactFluency, EstimatedFallbackFact, ProceduralOnlyFact),
            ):
                raise TypeError("column digit evidence must be a FactFluencyLookup")
            if lookup.key != expected:
                raise ValueError("column digit fluency does not match its source digits")

    @property
    def left_operand(self) -> int:
        return self.trace.left_operand

    @property
    def right_operand(self) -> int:
        return self.trace.right_operand

    @property
    def result(self) -> int:
        return self.trace.result

    @property
    def kind(self) -> AdditionMethodKind:
        return AdditionMethodKind.COLUMN_ADDITION


BasicAdditionMethod: TypeAlias = DirectAdditionRetrieval | ColumnAdditionExecution


@dataclass(frozen=True, slots=True)
class NearDoubleAdditionExecution:
    """Derive adjacent addends as a double of the smaller plus one."""

    left_operand: int
    right_operand: int
    doubling: BasicAdditionMethod
    increment: BasicAdditionMethod

    def __post_init__(self) -> None:
        if type(self.left_operand) is not int or type(self.right_operand) is not int:
            raise TypeError("near-double operands must be integers")
        if self.left_operand < 0 or self.right_operand < 0:
            raise ValueError("near-double operands must be non-negative")
        if abs(self.left_operand - self.right_operand) != 1:
            raise ValueError("near-double execution requires adjacent integer operands")
        if not isinstance(self.doubling, (DirectAdditionRetrieval, ColumnAdditionExecution)):
            raise TypeError("near-double doubling step requires a basic addition method")
        if not isinstance(self.increment, (DirectAdditionRetrieval, ColumnAdditionExecution)):
            raise TypeError("near-double increment step requires a basic addition method")
        smaller = min(self.left_operand, self.right_operand)
        doubled = smaller * 2
        if (self.doubling.left_operand, self.doubling.right_operand) != (smaller, smaller):
            raise ValueError("near-double first step must double the smaller operand")
        if (self.increment.left_operand, self.increment.right_operand) != (doubled, 1):
            raise ValueError("near-double second step must increment the double by one")

    @property
    def result(self) -> int:
        return self.left_operand + self.right_operand

    @property
    def kind(self) -> AdditionMethodKind:
        return AdditionMethodKind.NEAR_DOUBLE


AdditionMethod: TypeAlias = BasicAdditionMethod | NearDoubleAdditionExecution


def addition_method_candidates(
    left_operand: int,
    right_operand: int,
    profile: ArithmeticFluencyProfile,
    *,
    include_near_double: bool = False,
) -> tuple[AdditionMethod, ...]:
    """Enumerate viable direct, column, and optionally near-double procedures.

    A procedural-only profile outcome suppresses direct retrieval but does not
    suppress an executable column procedure. The latter records that digit
    fact's explicit procedural-only status for the injected cost model.
    """
    if not isinstance(profile, ArithmeticFluencyProfile):
        raise TypeError("addition method generation requires an ArithmeticFluencyProfile")
    basic = _basic_addition_method_candidates(left_operand, right_operand, profile)
    methods: list[AdditionMethod] = list(basic)
    if include_near_double and abs(left_operand - right_operand) == 1:
        smaller = min(left_operand, right_operand)
        doubled = smaller * 2
        doubling_methods = _basic_addition_method_candidates(smaller, smaller, profile)
        increment_methods = _basic_addition_method_candidates(doubled, 1, profile)
        methods.extend(
            NearDoubleAdditionExecution(
                left_operand, right_operand, doubling, increment,
            )
            for doubling in doubling_methods
            for increment in increment_methods
        )
    return tuple(methods)


def _basic_addition_method_candidates(
    left_operand: int,
    right_operand: int,
    profile: ArithmeticFluencyProfile,
) -> tuple[BasicAdditionMethod, ...]:
    if type(left_operand) is not int or type(right_operand) is not int:
        raise TypeError("addition method operands must be integers")
    if left_operand < 0 or right_operand < 0:
        raise ValueError("addition method operands must be non-negative")
    key = ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, left_operand, right_operand)
    lookup = profile.lookup(key)
    methods: list[BasicAdditionMethod] = []
    if isinstance(lookup, (MeasuredFactFluency, EstimatedFallbackFact)):
        methods.append(DirectAdditionRetrieval(left_operand, right_operand, lookup))
    trace = ColumnAdditionTrace.from_operands(left_operand, right_operand)
    digit_fluency = tuple(
        profile.lookup(ArithmeticFactKey.of(
            ArithmeticFactKind.ADDITION,
            column.left_digit,
            column.right_digit,
        ))
        for column in trace.columns
    )
    methods.append(ColumnAdditionExecution(trace, digit_fluency))
    return tuple(methods)


