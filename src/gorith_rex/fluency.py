"""Immutable, person-specific arithmetic fluency snapshots and verified procedures.

The profile stores observations and explicit fallback semantics. It does not
choose a strategy or convert measurements into relative cost coefficients.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import TypeAlias, cast


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticPersonId:
    """Opaque, preferably pseudonymous identity of the person being calibrated."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("arithmetic person identity must not be empty")


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticFluencyProfileId:
    """Stable identity shared by successive immutable calibration snapshots."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("arithmetic fluency profile identity must not be empty")


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticFluencyProfileVersion:
    """Positive, monotonically assigned version of one person's profile snapshot."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or self.value < 1:
            raise ValueError("arithmetic fluency profile version must be a positive integer")


class ArithmeticFactKind(StrEnum):
    """Binary arithmetic fact families with explicit operand-order semantics."""

    ADDITION = "addition"
    SUBTRACTION = "subtraction"
    MULTIPLICATION = "multiplication"
    EXACT_DIVISION = "exact_division"

    @property
    def is_commutative(self) -> bool:
        return self in (ArithmeticFactKind.ADDITION, ArithmeticFactKind.MULTIPLICATION)


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticFactKey:
    """Canonical identity of one exact binary arithmetic fact.

    Addition and multiplication operands are stored in ascending order.
    Subtraction and exact division retain operand order.
    """

    kind: ArithmeticFactKind
    left_operand: int
    right_operand: int

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ArithmeticFactKind):
            raise TypeError("arithmetic fact key requires an ArithmeticFactKind")
        if type(self.left_operand) is not int or type(self.right_operand) is not int:
            raise TypeError("arithmetic fact operands must be integers, not booleans or proxies")
        if self.left_operand < 0 or self.right_operand < 0:
            raise ValueError("arithmetic fact operands must be non-negative")
        if self.kind.is_commutative and self.left_operand > self.right_operand:
            raise ValueError("commutative arithmetic fact operands must be canonicalized")
        if self.kind is ArithmeticFactKind.EXACT_DIVISION:
            if self.right_operand == 0:
                raise ValueError("exact-division fact denominator must not be zero")
            if self.left_operand % self.right_operand != 0:
                raise ValueError("exact-division fact must have an integer result")

    @classmethod
    def of(
        cls,
        kind: ArithmeticFactKind,
        left_operand: int,
        right_operand: int,
    ) -> ArithmeticFactKey:
        """Construct a canonical key, normalizing only commutative operations."""
        if not isinstance(kind, ArithmeticFactKind):
            raise TypeError("arithmetic fact key requires an ArithmeticFactKind")
        if type(left_operand) is not int or type(right_operand) is not int:
            raise TypeError("arithmetic fact operands must be integers")
        if kind.is_commutative and right_operand < left_operand:
            left_operand, right_operand = right_operand, left_operand
        return cls(kind, left_operand, right_operand)

    @property
    def value(self) -> int:
        """Return the exact value identified by this fact key."""
        if self.kind is ArithmeticFactKind.ADDITION:
            return self.left_operand + self.right_operand
        if self.kind is ArithmeticFactKind.SUBTRACTION:
            return self.left_operand - self.right_operand
        if self.kind is ArithmeticFactKind.MULTIPLICATION:
            return self.left_operand * self.right_operand
        return self.left_operand // self.right_operand

    def sort_key(self) -> tuple[str, int, int]:
        """Stable ordering used by immutable profile snapshots."""
        return (self.kind.value, self.left_operand, self.right_operand)


@dataclass(frozen=True, slots=True)
class LatencyInterval:
    """Uncertainty interval for median direct-retrieval latency, in milliseconds."""

    lower_ms: Decimal
    median_ms: Decimal
    upper_ms: Decimal
    confidence_level: Decimal

    def __post_init__(self) -> None:
        values = (self.lower_ms, self.median_ms, self.upper_ms, self.confidence_level)
        if any(not isinstance(value, Decimal) or not value.is_finite() for value in values):
            raise TypeError("latency interval values must be finite Decimal values")
        if self.lower_ms <= 0 or self.lower_ms > self.median_ms or self.median_ms > self.upper_ms:
            raise ValueError("latency interval must satisfy 0 < lower <= median <= upper")
        if not Decimal(0) < self.confidence_level < Decimal(1):
            raise ValueError("latency interval confidence level must be between zero and one")


@dataclass(frozen=True, slots=True)
class ReliabilityInterval:
    """Uncertainty interval for probability of a correct direct retrieval."""

    lower_probability: Decimal
    estimate_probability: Decimal
    upper_probability: Decimal
    confidence_level: Decimal

    def __post_init__(self) -> None:
        values = (
            self.lower_probability,
            self.estimate_probability,
            self.upper_probability,
            self.confidence_level,
        )
        if any(not isinstance(value, Decimal) or not value.is_finite() for value in values):
            raise TypeError("reliability interval values must be finite Decimal values")
        if not (
            Decimal(0)
            <= self.lower_probability
            <= self.estimate_probability
            <= self.upper_probability
            <= Decimal(1)
        ):
            raise ValueError("reliability interval must satisfy 0 <= lower <= estimate <= upper <= 1")
        if not Decimal(0) < self.confidence_level < Decimal(1):
            raise ValueError("reliability interval confidence level must be between zero and one")


@dataclass(frozen=True, slots=True)
class FactFluencyEstimate:
    """Separate latency and correctness estimates for direct retrieval of one fact."""

    latency: LatencyInterval
    reliability: ReliabilityInterval

    def __post_init__(self) -> None:
        if not isinstance(self.latency, LatencyInterval):
            raise TypeError("fact fluency estimate requires a LatencyInterval")
        if not isinstance(self.reliability, ReliabilityInterval):
            raise TypeError("fact fluency estimate requires a ReliabilityInterval")


@dataclass(frozen=True, slots=True)
class MeasuredFactFluency:
    """Item-specific estimate supported by observations in a named calibration set."""

    key: ArithmeticFactKey
    estimate: FactFluencyEstimate
    sample_count: int
    calibration_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.key, ArithmeticFactKey):
            raise TypeError("measured fact fluency requires an ArithmeticFactKey")
        if not isinstance(self.estimate, FactFluencyEstimate):
            raise TypeError("measured fact fluency requires a FactFluencyEstimate")
        if type(self.sample_count) is not int or self.sample_count < 1:
            raise ValueError("measured fact fluency requires at least one observation")
        if not isinstance(self.calibration_id, str) or not self.calibration_id.strip():
            raise ValueError("measured fact fluency requires calibration provenance")


class FactFallbackReason(StrEnum):
    NOT_MEASURED_IN_SNAPSHOT = "not_measured_in_snapshot"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    OUTSIDE_CALIBRATION_SCOPE = "outside_calibration_scope"


@dataclass(frozen=True, slots=True)
class EstimatedFactFallbackPolicy:
    """Use an explicitly uncertain prior estimate for facts absent from the snapshot."""

    estimate: FactFluencyEstimate
    reason: FactFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.estimate, FactFluencyEstimate):
            raise TypeError("estimated fallback requires a FactFluencyEstimate")
        if not isinstance(self.reason, FactFallbackReason):
            raise TypeError("estimated fallback requires a FactFallbackReason")


@dataclass(frozen=True, slots=True)
class ProceduralOnlyFactFallbackPolicy:
    """Do not assume direct retrieval for an unmeasured fact; require a procedure."""

    reason: FactFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.reason, FactFallbackReason):
            raise TypeError("procedural-only fallback requires a FactFallbackReason")


FactFallbackPolicy: TypeAlias = EstimatedFactFallbackPolicy | ProceduralOnlyFactFallbackPolicy


@dataclass(frozen=True, slots=True)
class EstimatedFallbackFact:
    """Lookup result using the profile's explicitly declared unmeasured-fact estimate."""

    key: ArithmeticFactKey
    estimate: FactFluencyEstimate
    reason: FactFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.key, ArithmeticFactKey):
            raise TypeError("estimated fallback fact requires an ArithmeticFactKey")
        if not isinstance(self.estimate, FactFluencyEstimate):
            raise TypeError("estimated fallback fact requires a FactFluencyEstimate")
        if not isinstance(self.reason, FactFallbackReason):
            raise TypeError("estimated fallback fact requires a FactFallbackReason")


@dataclass(frozen=True, slots=True)
class ProceduralOnlyFact:
    """Lookup result stating that no direct-retrieval estimate is available for this fact."""

    key: ArithmeticFactKey
    reason: FactFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.key, ArithmeticFactKey):
            raise TypeError("procedural-only fact requires an ArithmeticFactKey")
        if not isinstance(self.reason, FactFallbackReason):
            raise TypeError("procedural-only fact requires a FactFallbackReason")


FactFluencyLookup: TypeAlias = MeasuredFactFluency | EstimatedFallbackFact | ProceduralOnlyFact



class ArithmeticPatternKind(StrEnum):
    """Pattern-level cognitive operations, distinct from atomic arithmetic facts."""

    TRIANGULAR_SEQUENCE = "triangular_sequence"


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticPatternKey:
    """Identity of a recognizable arithmetic pattern for one specific item size."""

    kind: ArithmeticPatternKind
    sequence_length: int

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ArithmeticPatternKind):
            raise TypeError("arithmetic pattern key requires an ArithmeticPatternKind")
        if type(self.sequence_length) is not int or self.sequence_length < 3:
            raise ValueError("arithmetic pattern sequence length must be at least three")

    def sort_key(self) -> tuple[str, int]:
        return (self.kind.value, self.sequence_length)


@dataclass(frozen=True, slots=True)
class MeasuredPatternFluency:
    """Observed recognition latency and reliability for one pattern identity."""

    key: ArithmeticPatternKey
    estimate: FactFluencyEstimate
    sample_count: int
    calibration_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.key, ArithmeticPatternKey):
            raise TypeError("measured pattern fluency requires an ArithmeticPatternKey")
        if not isinstance(self.estimate, FactFluencyEstimate):
            raise TypeError("measured pattern fluency requires a fluency estimate")
        if type(self.sample_count) is not int or self.sample_count < 1:
            raise ValueError("measured pattern fluency requires at least one observation")
        if not isinstance(self.calibration_id, str) or not self.calibration_id.strip():
            raise ValueError("measured pattern fluency requires calibration provenance")


class PatternFallbackReason(StrEnum):
    NOT_MEASURED_IN_SNAPSHOT = "not_measured_in_snapshot"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    OUTSIDE_CALIBRATION_SCOPE = "outside_calibration_scope"


@dataclass(frozen=True, slots=True)
class EstimatedPatternFallbackPolicy:
    estimate: FactFluencyEstimate
    reason: PatternFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.estimate, FactFluencyEstimate):
            raise TypeError("estimated pattern fallback requires a fluency estimate")
        if not isinstance(self.reason, PatternFallbackReason):
            raise TypeError("estimated pattern fallback requires a PatternFallbackReason")


@dataclass(frozen=True, slots=True)
class ProceduralOnlyPatternFallbackPolicy:
    reason: PatternFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.reason, PatternFallbackReason):
            raise TypeError("procedural-only pattern fallback requires a PatternFallbackReason")


PatternFallbackPolicy: TypeAlias = (
    EstimatedPatternFallbackPolicy | ProceduralOnlyPatternFallbackPolicy
)


@dataclass(frozen=True, slots=True)
class EstimatedFallbackPattern:
    key: ArithmeticPatternKey
    estimate: FactFluencyEstimate
    reason: PatternFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.key, ArithmeticPatternKey):
            raise TypeError("estimated fallback pattern requires an ArithmeticPatternKey")
        if not isinstance(self.estimate, FactFluencyEstimate):
            raise TypeError("estimated fallback pattern requires a fluency estimate")
        if not isinstance(self.reason, PatternFallbackReason):
            raise TypeError("estimated fallback pattern requires a PatternFallbackReason")


@dataclass(frozen=True, slots=True)
class ProceduralOnlyPattern:
    key: ArithmeticPatternKey
    reason: PatternFallbackReason

    def __post_init__(self) -> None:
        if not isinstance(self.key, ArithmeticPatternKey):
            raise TypeError("procedural-only pattern requires an ArithmeticPatternKey")
        if not isinstance(self.reason, PatternFallbackReason):
            raise TypeError("procedural-only pattern requires a PatternFallbackReason")


PatternFluencyLookup: TypeAlias = (
    MeasuredPatternFluency | EstimatedFallbackPattern | ProceduralOnlyPattern
)


@dataclass(frozen=True, slots=True)
class ArithmeticFluencyProfile:
    """Immutable, person-specific calibration snapshot for one optimization run.

    Facts are stored once in canonical order. Lookup of an absent fact returns
    one of the explicit fallback variants; it never silently invents a measured
    estimate or treats absence as a memorized/not-memorized boolean.
    """

    person_id: ArithmeticPersonId
    profile_id: ArithmeticFluencyProfileId
    version: ArithmeticFluencyProfileVersion
    facts: tuple[MeasuredFactFluency, ...]
    unmeasured_fallback: FactFallbackPolicy
    patterns: tuple[MeasuredPatternFluency, ...]
    unmeasured_pattern_fallback: PatternFallbackPolicy

    def __post_init__(self) -> None:
        if not isinstance(self.person_id, ArithmeticPersonId):
            raise TypeError("arithmetic fluency profile requires an ArithmeticPersonId")
        if not isinstance(self.profile_id, ArithmeticFluencyProfileId):
            raise TypeError("arithmetic fluency profile requires an ArithmeticFluencyProfileId")
        if not isinstance(self.version, ArithmeticFluencyProfileVersion):
            raise TypeError("arithmetic fluency profile requires an ArithmeticFluencyProfileVersion")
        if not isinstance(self.facts, tuple) or any(
            not isinstance(fact, MeasuredFactFluency) for fact in self.facts
        ):
            raise TypeError("arithmetic fluency profile facts must be an immutable tuple of measured facts")
        if not isinstance(
            self.unmeasured_fallback,
            (EstimatedFactFallbackPolicy, ProceduralOnlyFactFallbackPolicy),
        ):
            raise TypeError("arithmetic fluency profile requires an explicit unmeasured-fact policy")
        sort_keys = tuple(fact.key.sort_key() for fact in self.facts)
        if len(set(sort_keys)) != len(sort_keys):
            raise ValueError("arithmetic fluency profile contains duplicate canonical fact keys")
        if sort_keys != tuple(sorted(sort_keys)):
            raise ValueError("arithmetic fluency profile facts must be in canonical key order")
        if not isinstance(self.patterns, tuple) or any(
            not isinstance(pattern, MeasuredPatternFluency) for pattern in self.patterns
        ):
            raise TypeError("arithmetic fluency profile patterns must be an immutable tuple of measured patterns")
        if not isinstance(
            self.unmeasured_pattern_fallback,
            (EstimatedPatternFallbackPolicy, ProceduralOnlyPatternFallbackPolicy),
        ):
            raise TypeError("arithmetic fluency profile requires an explicit unmeasured-pattern policy")
        pattern_keys = tuple(pattern.key.sort_key() for pattern in self.patterns)
        if len(set(pattern_keys)) != len(pattern_keys):
            raise ValueError("arithmetic fluency profile contains duplicate canonical pattern keys")
        if pattern_keys != tuple(sorted(pattern_keys)):
            raise ValueError("arithmetic fluency profile patterns must be in canonical key order")

    def lookup(self, key: ArithmeticFactKey) -> FactFluencyLookup:
        """Resolve an item against this snapshot without changing the snapshot."""
        if not isinstance(key, ArithmeticFactKey):
            raise TypeError("arithmetic fluency lookup requires an ArithmeticFactKey")
        for fact in self.facts:
            if fact.key == key:
                return fact
        fallback = self.unmeasured_fallback
        if isinstance(fallback, EstimatedFactFallbackPolicy):
            return EstimatedFallbackFact(key, fallback.estimate, fallback.reason)
        return ProceduralOnlyFact(key, fallback.reason)

    def lookup_pattern(self, key: ArithmeticPatternKey) -> PatternFluencyLookup:
        """Resolve a cognitive pattern against this immutable profile snapshot."""
        if not isinstance(key, ArithmeticPatternKey):
            raise TypeError("pattern fluency lookup requires an ArithmeticPatternKey")
        for pattern in self.patterns:
            if pattern.key == key:
                return pattern
        fallback = self.unmeasured_pattern_fallback
        if isinstance(fallback, EstimatedPatternFallbackPolicy):
            return EstimatedFallbackPattern(key, fallback.estimate, fallback.reason)
        return ProceduralOnlyPattern(key, fallback.reason)


@dataclass(frozen=True, slots=True)
class ColumnAdditionColumn:
    """Verified decimal-column evidence, indexed from the units column at zero."""

    index: int
    left_digit: int
    right_digit: int
    incoming_carry: int
    column_total: int
    result_digit: int
    outgoing_carry: int

    def __post_init__(self) -> None:
        values = (
            self.index,
            self.left_digit,
            self.right_digit,
            self.incoming_carry,
            self.column_total,
            self.result_digit,
            self.outgoing_carry,
        )
        if any(type(value) is not int for value in values):
            raise TypeError("column-addition evidence fields must be integers")
        if self.index < 0:
            raise ValueError("column index must be non-negative")
        if not (0 <= self.left_digit <= 9 and 0 <= self.right_digit <= 9):
            raise ValueError("column input digits must be between zero and nine")
        if self.incoming_carry not in (0, 1):
            raise ValueError("decimal addition incoming carry must be zero or one")
        expected_total = self.left_digit + self.right_digit + self.incoming_carry
        if self.column_total != expected_total:
            raise ValueError("column total does not match its input digits and incoming carry")
        if self.result_digit != expected_total % 10:
            raise ValueError("column result digit does not match the column total")
        if self.outgoing_carry != expected_total // 10:
            raise ValueError("column outgoing carry does not match the column total")


@dataclass(frozen=True, slots=True)
class ColumnAdditionTrace:
    """Replayable conventional decimal addition for two exact non-negative operands."""

    left_operand: int
    right_operand: int
    columns: tuple[ColumnAdditionColumn, ...]

    def __post_init__(self) -> None:
        if type(self.left_operand) is not int or type(self.right_operand) is not int:
            raise TypeError("column-addition operands must be integers")
        if self.left_operand < 0 or self.right_operand < 0:
            raise ValueError("column addition is defined here for non-negative operands")
        if not isinstance(self.columns, tuple) or not self.columns or any(
            not isinstance(column, ColumnAdditionColumn) for column in self.columns
        ):
            raise TypeError("column-addition trace requires a non-empty immutable column tuple")
        expected = _column_addition_columns(self.left_operand, self.right_operand)
        if self.columns != expected:
            raise ValueError("column-addition trace does not match the exact operands")
        if self.replay() != self.result:
            raise ValueError("column-addition trace does not reproduce the exact sum")

    @classmethod
    def from_operands(cls, left_operand: int, right_operand: int) -> ColumnAdditionTrace:
        """Generate the complete least-significant-column-first trace."""
        return cls(
            left_operand,
            right_operand,
            _column_addition_columns(left_operand, right_operand),
        )

    @property
    def result(self) -> int:
        """The exact sum, derived from the source operands."""
        return self.left_operand + self.right_operand

    def replay(self) -> int:
        """Reconstruct the result from the witnessed output digits."""
        return sum(column.result_digit * (10 ** column.index) for column in self.columns)


def _column_addition_columns(
    left_operand: int,
    right_operand: int,
) -> tuple[ColumnAdditionColumn, ...]:
    """Build the unique conventional decimal trace for already validated operands."""
    if type(left_operand) is not int or type(right_operand) is not int:
        raise TypeError("column-addition operands must be integers")
    if left_operand < 0 or right_operand < 0:
        raise ValueError("column addition is defined here for non-negative operands")
    left_remaining = left_operand
    right_remaining = right_operand
    incoming_carry = 0
    index = 0
    columns: list[ColumnAdditionColumn] = []
    while index == 0 or left_remaining or right_remaining or incoming_carry:
        left_digit = left_remaining % 10
        right_digit = right_remaining % 10
        column_total = left_digit + right_digit + incoming_carry
        result_digit = column_total % 10
        outgoing_carry = column_total // 10
        columns.append(ColumnAdditionColumn(
            index,
            left_digit,
            right_digit,
            incoming_carry,
            column_total,
            result_digit,
            outgoing_carry,
        ))
        left_remaining //= 10
        right_remaining //= 10
        incoming_carry = outgoing_carry
        index += 1
    return tuple(columns)



MAX_COLUMN_SUBTRACTION_DIGITS = 64


@dataclass(frozen=True, slots=True)
class ColumnSubtractionColumn:
    """One exact units-first decimal subtraction transition."""

    index: int
    minuend_digit: int
    subtrahend_digit: int
    incoming_borrow: int
    column_difference: int
    result_digit: int
    outgoing_borrow: int

    def __post_init__(self) -> None:
        values = (
            self.index,
            self.minuend_digit,
            self.subtrahend_digit,
            self.incoming_borrow,
            self.column_difference,
            self.result_digit,
            self.outgoing_borrow,
        )
        if any(type(value) is not int for value in values):
            raise TypeError("column-subtraction evidence fields must be integers")
        if self.index < 0:
            raise ValueError("column index must be non-negative")
        if not (0 <= self.minuend_digit <= 9 and 0 <= self.subtrahend_digit <= 9):
            raise ValueError("column input digits must be between zero and nine")
        if self.incoming_borrow not in (0, 1):
            raise ValueError("decimal subtraction incoming borrow must be zero or one")
        expected_difference = (
            self.minuend_digit - self.subtrahend_digit - self.incoming_borrow
        )
        if self.column_difference != expected_difference:
            raise ValueError("column difference does not match its digits and incoming borrow")
        if self.result_digit != expected_difference % 10:
            raise ValueError("column result digit does not match the column difference")
        if self.outgoing_borrow != int(expected_difference < 0):
            raise ValueError("column outgoing borrow does not match the column difference")


@dataclass(frozen=True, slots=True)
class ColumnSubtractionTrace:
    """Replayable bounded decimal subtraction for minuend >= subtrahend >= 0.

    The trace is least-significant-column first. Its hard 64-digit ceiling is
    independent of any narrower strategy guard that consumes this evidence.
    """

    minuend: int
    subtrahend: int
    columns: tuple[ColumnSubtractionColumn, ...]

    def __post_init__(self) -> None:
        if type(self.minuend) is not int or type(self.subtrahend) is not int:
            raise TypeError("column-subtraction operands must be exact integers")
        if self.minuend < 0 or self.subtrahend < 0:
            raise ValueError("column subtraction is defined here for non-negative operands")
        if self.minuend < self.subtrahend:
            raise ValueError("column subtraction requires minuend >= subtrahend")
        width_limit = 10 ** MAX_COLUMN_SUBTRACTION_DIGITS
        if self.minuend >= width_limit or self.subtrahend >= width_limit:
            raise ValueError(
                f"column subtraction operands must fit within {MAX_COLUMN_SUBTRACTION_DIGITS} digits"
            )
        if not isinstance(self.columns, tuple) or not self.columns or any(
            not isinstance(column, ColumnSubtractionColumn) for column in self.columns
        ):
            raise TypeError(
                "column-subtraction trace requires a non-empty immutable column tuple"
            )
        expected = _column_subtraction_columns(self.minuend, self.subtrahend)
        if self.columns != expected:
            raise ValueError("column-subtraction trace does not match the exact operands")
        if self.replay() != self.result:
            raise ValueError("column-subtraction trace does not reproduce the exact difference")

    @classmethod
    def from_operands(
        cls,
        minuend: int,
        subtrahend: int,
    ) -> ColumnSubtractionTrace:
        """Generate the complete least-significant-column-first borrow trace."""
        return cls(
            minuend,
            subtrahend,
            _column_subtraction_columns(minuend, subtrahend),
        )

    @property
    def result(self) -> int:
        """The exact non-negative difference derived from the source operands."""
        return self.minuend - self.subtrahend

    def replay(self) -> int:
        """Reconstruct the exact difference from the witnessed output digits."""
        result = 0
        for column in self.columns:
            result += column.result_digit * (10 ** column.index)
        return result


def _column_subtraction_columns(
    minuend: int,
    subtrahend: int,
) -> tuple[ColumnSubtractionColumn, ...]:
    """Build the unique conventional decimal trace for bounded validated operands."""
    if type(minuend) is not int or type(subtrahend) is not int:
        raise TypeError("column-subtraction operands must be exact integers")
    if minuend < 0 or subtrahend < 0:
        raise ValueError("column subtraction is defined here for non-negative operands")
    if minuend < subtrahend:
        raise ValueError("column subtraction requires minuend >= subtrahend")
    width_limit = 10 ** MAX_COLUMN_SUBTRACTION_DIGITS
    if minuend >= width_limit or subtrahend >= width_limit:
        raise ValueError(
            f"column subtraction operands must fit within {MAX_COLUMN_SUBTRACTION_DIGITS} digits"
        )

    minuend_remaining = minuend
    subtrahend_remaining = subtrahend
    incoming_borrow = 0
    index = 0
    columns: list[ColumnSubtractionColumn] = []
    while index == 0 or minuend_remaining or subtrahend_remaining or incoming_borrow:
        minuend_digit = minuend_remaining % 10
        subtrahend_digit = subtrahend_remaining % 10
        column_difference = minuend_digit - subtrahend_digit - incoming_borrow
        result_digit = column_difference % 10
        outgoing_borrow = int(column_difference < 0)
        columns.append(ColumnSubtractionColumn(
            index,
            minuend_digit,
            subtrahend_digit,
            incoming_borrow,
            column_difference,
            result_digit,
            outgoing_borrow,
        ))
        minuend_remaining //= 10
        subtrahend_remaining //= 10
        incoming_borrow = outgoing_borrow
        index += 1
    return tuple(columns)



class SignedSubtractionResultSign(StrEnum):
    NEGATIVE = "negative"
    ZERO = "zero"
    POSITIVE = "positive"


class SignedSubtractionBranch(StrEnum):
    MAGNITUDE_ADDITION = "magnitude_addition"
    MAGNITUDE_DIFFERENCE = "magnitude_difference"


def _signed_subtraction_result_sign(value: int) -> SignedSubtractionResultSign:
    if value < 0:
        return SignedSubtractionResultSign.NEGATIVE
    if value > 0:
        return SignedSubtractionResultSign.POSITIVE
    return SignedSubtractionResultSign.ZERO


@dataclass(frozen=True, slots=True)
class SignedSubtractionMagnitudeAddition:
    """Opposite-sign subtraction represented by an exact magnitude addition."""

    trace: ColumnAdditionTrace

    def __post_init__(self) -> None:
        if not isinstance(self.trace, ColumnAdditionTrace):
            raise TypeError("signed magnitude addition requires a ColumnAdditionTrace")


@dataclass(frozen=True, slots=True)
class SignedSubtractionMagnitudeDifference:
    """Same-sign/zero subtraction: subtract the smaller magnitude from the larger."""

    trace: ColumnSubtractionTrace

    def __post_init__(self) -> None:
        if not isinstance(self.trace, ColumnSubtractionTrace):
            raise TypeError("signed magnitude difference requires a ColumnSubtractionTrace")


SignedSubtractionMagnitudeOperation: TypeAlias = (
    SignedSubtractionMagnitudeAddition | SignedSubtractionMagnitudeDifference
)


@dataclass(frozen=True, slots=True)
class SignedColumnSubtractionTrace:
    """Exact bounded decimal execution of subtraction over signed integer operands.

    Strictly opposite nonzero signs select magnitude addition; all other sign
    combinations select ordered magnitude subtraction. Original operand order
    and the sign of the final result are retained separately from the child
    magnitude trace. Each source operand is bounded to 64 decimal magnitude
    digits; an opposite-sign sum may therefore produce a 65-digit result.
    """

    minuend: int
    subtrahend: int
    magnitude_operation: SignedSubtractionMagnitudeOperation

    def __post_init__(self) -> None:
        if type(self.minuend) is not int or type(self.subtrahend) is not int:
            raise TypeError("signed column-subtraction operands must be exact integers")
        magnitude_limit = 10 ** MAX_COLUMN_SUBTRACTION_DIGITS
        if abs(self.minuend) >= magnitude_limit or abs(self.subtrahend) >= magnitude_limit:
            raise ValueError(
                "signed column-subtraction source operands must fit within "
                f"{MAX_COLUMN_SUBTRACTION_DIGITS} magnitude digits"
            )

        opposite_nonzero_signs = (
            (self.minuend < 0 < self.subtrahend)
            or (self.subtrahend < 0 < self.minuend)
        )
        if opposite_nonzero_signs:
            if not isinstance(self.magnitude_operation, SignedSubtractionMagnitudeAddition):
                raise TypeError(
                    "opposite-sign subtraction requires the magnitude-addition branch"
                )
            expected_addition_trace = ColumnAdditionTrace.from_operands(
                abs(self.minuend), abs(self.subtrahend),
            )
            if self.magnitude_operation.trace != expected_addition_trace:
                raise ValueError(
                    "signed magnitude-addition trace does not match the ordered source magnitudes"
                )
        else:
            if not isinstance(self.magnitude_operation, SignedSubtractionMagnitudeDifference):
                raise TypeError(
                    "same-sign or zero subtraction requires the magnitude-difference branch"
                )
            expected_difference_trace = ColumnSubtractionTrace.from_operands(
                max(abs(self.minuend), abs(self.subtrahend)),
                min(abs(self.minuend), abs(self.subtrahend)),
            )
            if self.magnitude_operation.trace != expected_difference_trace:
                raise ValueError(
                    "signed magnitude-difference trace does not match the ordered source magnitudes"
                )

        if self.replay() != self.result:
            raise ValueError("signed column-subtraction trace does not reproduce the exact difference")

    @classmethod
    def from_operands(
        cls,
        minuend: int,
        subtrahend: int,
    ) -> SignedColumnSubtractionTrace:
        """Generate the canonical bounded sign/magnitude branch and exact decimal trace."""
        if type(minuend) is not int or type(subtrahend) is not int:
            raise TypeError("signed column-subtraction operands must be exact integers")
        magnitude_limit = 10 ** MAX_COLUMN_SUBTRACTION_DIGITS
        if abs(minuend) >= magnitude_limit or abs(subtrahend) >= magnitude_limit:
            raise ValueError(
                "signed column-subtraction source operands must fit within "
                f"{MAX_COLUMN_SUBTRACTION_DIGITS} magnitude digits"
            )
        opposite_nonzero_signs = (
            (minuend < 0 < subtrahend)
            or (subtrahend < 0 < minuend)
        )
        if opposite_nonzero_signs:
            operation: SignedSubtractionMagnitudeOperation = SignedSubtractionMagnitudeAddition(
                ColumnAdditionTrace.from_operands(abs(minuend), abs(subtrahend)),
            )
        else:
            operation = SignedSubtractionMagnitudeDifference(
                ColumnSubtractionTrace.from_operands(
                    max(abs(minuend), abs(subtrahend)),
                    min(abs(minuend), abs(subtrahend)),
                ),
            )
        return cls(minuend, subtrahend, operation)

    @property
    def branch(self) -> SignedSubtractionBranch:
        if isinstance(self.magnitude_operation, SignedSubtractionMagnitudeAddition):
            return SignedSubtractionBranch.MAGNITUDE_ADDITION
        return SignedSubtractionBranch.MAGNITUDE_DIFFERENCE

    @property
    def result_sign(self) -> SignedSubtractionResultSign:
        """Derive sign from the ordered signed source operands, never the magnitude alone."""
        return _signed_subtraction_result_sign(self.minuend - self.subtrahend)

    @property
    def magnitude(self) -> int:
        return self.magnitude_operation.trace.result

    @property
    def result(self) -> int:
        if self.result_sign is SignedSubtractionResultSign.NEGATIVE:
            return -self.magnitude
        if self.result_sign is SignedSubtractionResultSign.ZERO:
            return 0
        return self.magnitude

    def replay(self) -> int:
        """Replay the retained magnitude trace and apply its validated result sign."""
        magnitude_result = self.magnitude_operation.trace.replay()
        if self.result_sign is SignedSubtractionResultSign.NEGATIVE:
            return -magnitude_result
        if self.result_sign is SignedSubtractionResultSign.ZERO:
            return 0
        return magnitude_result



MAX_DECIMAL_SHIFT_INPUT_DIGITS = 64
MAX_DECIMAL_SHIFT_PLACES = 64
MAX_DECIMAL_SHIFT_RESULT_DIGITS = (
    MAX_DECIMAL_SHIFT_INPUT_DIGITS + MAX_DECIMAL_SHIFT_PLACES
)


class DecimalShiftDirection(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    IDENTITY = "identity"


@dataclass(frozen=True, slots=True, order=True)
class DecimalShiftPlaces:
    """Signed decimal-place displacement; positive is left, negative is right."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("decimal shift places must be an exact integer")
        if abs(self.value) > MAX_DECIMAL_SHIFT_PLACES:
            raise ValueError(
                f"decimal shift places must be within ±{MAX_DECIMAL_SHIFT_PLACES}"
            )


def _decimal_power_of_ten(places: int) -> int:
    """Return a bounded exact integer power through an explicit typing boundary."""
    return cast(int, 10 ** places)


def _decimal_shift_result(source_value: int, places: DecimalShiftPlaces) -> int:
    if type(source_value) is not int:
        raise TypeError("decimal shift source must be an exact integer")
    if not isinstance(places, DecimalShiftPlaces):
        raise TypeError("decimal shift requires typed DecimalShiftPlaces")
    if abs(source_value) >= 10 ** MAX_DECIMAL_SHIFT_INPUT_DIGITS:
        raise ValueError(
            "decimal shift source must fit within "
            f"{MAX_DECIMAL_SHIFT_INPUT_DIGITS} magnitude digits"
        )
    if places.value > 0:
        factor = _decimal_power_of_ten(places.value)
        return source_value * factor
    if places.value < 0:
        divisor = _decimal_power_of_ten(-places.value)
        if source_value % divisor != 0:
            raise ValueError(
                "right decimal shift requires exact divisibility by "
                f"10**{-places.value}"
            )
        return source_value // divisor
    return source_value


@dataclass(frozen=True, slots=True)
class DecimalShiftTrace:
    """Exact signed decimal shift with bounded source width and place displacement.

    Positive places multiply by a power of ten. Negative places divide by a
    power of ten only when the source is exactly divisible; no rounding,
    truncation, or floating-point conversion is permitted. A 64-digit source
    shifted left by the maximum 64 places may produce a 128-digit result.
    """

    source_value: int
    places: DecimalShiftPlaces

    def __post_init__(self) -> None:
        _decimal_shift_result(self.source_value, self.places)

    @classmethod
    def from_operands(
        cls,
        source_value: int,
        places: DecimalShiftPlaces,
    ) -> DecimalShiftTrace:
        """Construct a canonical exact shift trace, refusing a non-integral right shift."""
        return cls(source_value, places)

    @property
    def direction(self) -> DecimalShiftDirection:
        if self.places.value > 0:
            return DecimalShiftDirection.LEFT
        if self.places.value < 0:
            return DecimalShiftDirection.RIGHT
        return DecimalShiftDirection.IDENTITY

    @property
    def result(self) -> int:
        return _decimal_shift_result(self.source_value, self.places)

    def replay(self) -> int:
        """Replay the signed place displacement using exact integer arithmetic."""
        return self.result
