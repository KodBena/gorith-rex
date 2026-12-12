"""Inspectable arithmetic procedures and bounded evaluation-strategy search.

These plans describe how a person may calculate an exact expression. They are
not algebraic rewrite derivations and are not fed into the expression-only
rewrite frontier. Costing is injected so recognition and reorganization never
acquire guessed default weights.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from itertools import islice
from typing import Iterator, Protocol, TypeAlias

from .costs import Cost
from .fluency import (
    ArithmeticFactKey,
    ArithmeticFactKind,
    ArithmeticFluencyProfile,
    ColumnAdditionTrace,
    EstimatedFallbackFact,
    FactFluencyLookup,
    MeasuredFactFluency,
    ProceduralOnlyFact,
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


class MultiplicationRecognitionKind(StrEnum):
    PLUS_ONE_FACTOR = "plus_one_factor"
    DOUBLING = "doubling"
    REPEATED_ADDITION = "repeated_addition"
    ZERO_FACTOR = "zero_factor"
    IDENTITY_FACTOR = "identity_factor"


@dataclass(frozen=True, slots=True)
class DirectMultiplicationRetrieval:
    """Retrieve one exact multiplication fact directly."""

    fluency: RetrievableFactFluency

    def __post_init__(self) -> None:
        if not isinstance(self.fluency, (MeasuredFactFluency, EstimatedFallbackFact)):
            raise TypeError("direct multiplication retrieval requires a retrievable fluency outcome")
        if self.fluency.key.kind is not ArithmeticFactKind.MULTIPLICATION:
            raise ValueError("direct multiplication retrieval requires a multiplication fact")

    @property
    def target(self) -> ArithmeticFactKey:
        return self.fluency.key

    @property
    def result(self) -> int:
        return self.target.value


@dataclass(frozen=True, slots=True)
class ProductPlusFactorDerivation:
    """Derive a*b as (a*(b-1))+a, with one directly retrieved subproduct."""

    target: ArithmeticFactKey
    anchor_factor: int
    other_factor: int
    base_fluency: RetrievableFactFluency
    final_addition: AdditionMethod

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("product-plus-factor derivation requires a multiplication target")
        if type(self.anchor_factor) is not int or type(self.other_factor) is not int:
            raise TypeError("product derivation factors must be integers")
        if self.anchor_factor < 0 or self.other_factor <= 1:
            raise ValueError("product-plus-factor requires a non-negative anchor and other factor > 1")
        if ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION, self.anchor_factor, self.other_factor,
        ) != self.target:
            raise ValueError("product-plus-factor factors do not identify the target")
        if not isinstance(self.base_fluency, (MeasuredFactFluency, EstimatedFallbackFact)):
            raise TypeError("product-plus-factor requires a retrievable subproduct")
        base_key = ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION,
            self.anchor_factor,
            self.other_factor - 1,
        )
        if self.base_fluency.key != base_key:
            raise ValueError("product-plus-factor subproduct does not match its identity")
        if not isinstance(
            self.final_addition,
            (DirectAdditionRetrieval, ColumnAdditionExecution, NearDoubleAdditionExecution),
        ):
            raise TypeError("product-plus-factor requires a verified final addition method")
        if (
            self.final_addition.left_operand,
            self.final_addition.right_operand,
        ) != (base_key.value, self.anchor_factor):
            raise ValueError("product-plus-factor final addition does not match its subproduct")

    @property
    def result(self) -> int:
        return self.target.value


@dataclass(frozen=True, slots=True)
class ProductDoublingDerivation:
    """Derive a*b as (a*(b/2))+(a*(b/2)), retrieving the half-product."""

    target: ArithmeticFactKey
    anchor_factor: int
    even_factor: int
    base_fluency: RetrievableFactFluency
    doubling: BasicAdditionMethod

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("product-doubling derivation requires a multiplication target")
        if type(self.anchor_factor) is not int or type(self.even_factor) is not int:
            raise TypeError("product doubling factors must be integers")
        if self.anchor_factor < 0 or self.even_factor <= 0 or self.even_factor % 2:
            raise ValueError("product doubling requires a non-negative anchor and positive even factor")
        if ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION, self.anchor_factor, self.even_factor,
        ) != self.target:
            raise ValueError("product doubling factors do not identify the target")
        if not isinstance(self.base_fluency, (MeasuredFactFluency, EstimatedFallbackFact)):
            raise TypeError("product doubling requires a retrievable half-product")
        base_key = ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION,
            self.anchor_factor,
            self.even_factor // 2,
        )
        if self.base_fluency.key != base_key:
            raise ValueError("product doubling half-product does not match its identity")
        if not isinstance(self.doubling, (DirectAdditionRetrieval, ColumnAdditionExecution)):
            raise TypeError("product doubling requires a basic addition method")
        if (
            self.doubling.left_operand,
            self.doubling.right_operand,
        ) != (base_key.value, base_key.value):
            raise ValueError("product doubling addition does not double the half-product")

    @property
    def result(self) -> int:
        return self.target.value


@dataclass(frozen=True, slots=True)
class RepeatedAdditionMultiplication:
    """Derive a product by repeatedly adding one factor to an exact partial sum."""

    target: ArithmeticFactKey
    addend: int
    repetitions: int
    additions: tuple[ColumnAdditionExecution, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("repeated addition requires a multiplication target")
        if type(self.addend) is not int or self.addend < 0:
            raise ValueError("repeated-addition addend must be non-negative")
        if type(self.repetitions) is not int or self.repetitions < 1:
            raise ValueError("repeated-addition repetition count must be positive")
        if self.addend * self.repetitions != self.target.value:
            raise ValueError("repeated-addition operands do not reproduce the target")
        if not isinstance(self.additions, tuple) or len(self.additions) != self.repetitions - 1:
            raise ValueError("repeated addition requires exactly repetitions - 1 addition traces")
        partial = self.addend
        for execution in self.additions:
            if not isinstance(execution, ColumnAdditionExecution):
                raise TypeError("repeated-addition steps must be column addition executions")
            if (
                execution.left_operand != partial
                or execution.right_operand != self.addend
            ):
                raise ValueError("repeated-addition trace does not continue the preceding partial sum")
            partial += self.addend
        if partial != self.target.value:
            raise ValueError("repeated-addition trace does not reach the target product")

    @property
    def result(self) -> int:
        return self.target.value


@dataclass(frozen=True, slots=True)
class ZeroProductProcedure:
    """Use the zero-factor identity to establish a product without retrieval."""

    target: ArithmeticFactKey

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("zero-product procedure requires a multiplication target")
        if self.target.left_operand != 0 and self.target.right_operand != 0:
            raise ValueError("zero-product procedure requires a zero factor")

    @property
    def result(self) -> int:
        return 0


@dataclass(frozen=True, slots=True)
class IdentityProductProcedure:
    """Use the multiplicative identity when one factor is one."""

    target: ArithmeticFactKey

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("identity-product procedure requires a multiplication target")
        if self.target.left_operand != 1 and self.target.right_operand != 1:
            raise ValueError("identity-product procedure requires a factor equal to one")

    @property
    def result(self) -> int:
        return self.target.value


MultiplicationProcedure: TypeAlias = (
    DirectMultiplicationRetrieval
    | ProductPlusFactorDerivation
    | ProductDoublingDerivation
    | RepeatedAdditionMultiplication
    | ZeroProductProcedure
    | IdentityProductProcedure
)


@dataclass(frozen=True, slots=True)
class NoPatternRecognition:
    """No arithmetic identity beyond the direct procedure was selected."""


@dataclass(frozen=True, slots=True)
class ProductPlusFactorRecognition:
    target: ArithmeticFactKey
    anchor_factor: int
    other_factor: int
    base_fact: ArithmeticFactKey

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or not isinstance(
            self.base_fact, ArithmeticFactKey,
        ):
            raise TypeError("product recognition requires typed fact keys")
        if self.target.kind is not ArithmeticFactKind.MULTIPLICATION:
            raise ValueError("product recognition target must be a multiplication fact")
        expected = ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION,
            self.anchor_factor,
            self.other_factor - 1,
        )
        if self.other_factor <= 1 or self.base_fact != expected:
            raise ValueError("product-plus-factor recognition evidence is inconsistent")


@dataclass(frozen=True, slots=True)
class ProductDoublingRecognition:
    target: ArithmeticFactKey
    anchor_factor: int
    even_factor: int
    base_fact: ArithmeticFactKey

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or not isinstance(
            self.base_fact, ArithmeticFactKey,
        ):
            raise TypeError("doubling recognition requires typed fact keys")
        if self.target.kind is not ArithmeticFactKind.MULTIPLICATION:
            raise ValueError("doubling recognition target must be a multiplication fact")
        if self.even_factor <= 0 or self.even_factor % 2:
            raise ValueError("doubling recognition requires a positive even factor")
        expected = ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION,
            self.anchor_factor,
            self.even_factor // 2,
        )
        if self.base_fact != expected:
            raise ValueError("product-doubling recognition evidence is inconsistent")


@dataclass(frozen=True, slots=True)
class RepeatedAdditionRecognition:
    target: ArithmeticFactKey
    addend: int
    repetitions: int

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("repeated-addition recognition requires a multiplication target")
        if type(self.addend) is not int or type(self.repetitions) is not int:
            raise TypeError("repeated-addition recognition fields must be integers")
        if self.addend * self.repetitions != self.target.value or self.repetitions < 2:
            raise ValueError("repeated-addition recognition does not reproduce the target")


@dataclass(frozen=True, slots=True)
class ZeroProductRecognition:
    target: ArithmeticFactKey

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("zero-product recognition requires a multiplication target")
        if self.target.value != 0:
            raise ValueError("zero-product recognition requires a zero result")


@dataclass(frozen=True, slots=True)
class IdentityProductRecognition:
    target: ArithmeticFactKey

    def __post_init__(self) -> None:
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("identity-product recognition requires a multiplication target")
        if self.target.left_operand != 1 and self.target.right_operand != 1:
            raise ValueError("identity-product recognition requires a factor equal to one")


ProductRecognition: TypeAlias = (
    NoPatternRecognition
    | ProductPlusFactorRecognition
    | ProductDoublingRecognition
    | RepeatedAdditionRecognition
    | ZeroProductRecognition
    | IdentityProductRecognition
)


@dataclass(frozen=True, slots=True)
class MultiplicationProcedureCandidate:
    """One exact route for evaluating a multiplication fact."""

    strategy_id: str
    target: ArithmeticFactKey
    procedure: MultiplicationProcedure
    recognition: ProductRecognition

    def __post_init__(self) -> None:
        if not isinstance(self.strategy_id, str) or not self.strategy_id.strip():
            raise ValueError("multiplication strategy identity must not be empty")
        if not isinstance(self.target, ArithmeticFactKey) or (
            self.target.kind is not ArithmeticFactKind.MULTIPLICATION
        ):
            raise TypeError("multiplication procedure candidate requires a multiplication key")
        if not isinstance(
            self.procedure,
            (
                DirectMultiplicationRetrieval,
                ProductPlusFactorDerivation,
                ProductDoublingDerivation,
                RepeatedAdditionMultiplication,
                ZeroProductProcedure,
                IdentityProductProcedure,
            ),
        ):
            raise TypeError("multiplication candidate requires a known arithmetic procedure")
        if self.procedure.target != self.target:
            raise ValueError("multiplication procedure target differs from its candidate")
        if self.procedure.result != self.target.value:
            raise ValueError("multiplication procedure does not reproduce the exact target")
        if not isinstance(
            self.recognition,
            (
                NoPatternRecognition,
                ProductPlusFactorRecognition,
                ProductDoublingRecognition,
                RepeatedAdditionRecognition,
                ZeroProductRecognition,
                IdentityProductRecognition,
            ),
        ):
            raise TypeError("multiplication candidate requires typed recognition evidence")


class MultiplicationTruncationReason(StrEnum):
    CANDIDATE_LIMIT = "candidate_limit"
    REPEATED_ADDITION_LIMIT = "repeated_addition_limit"


@dataclass(frozen=True, slots=True)
class MultiplicationStrategyLimits:
    """Deterministic bounds for generated multiplication procedures."""

    max_candidates: int = 128
    max_repeated_additions: int = 32

    def __post_init__(self) -> None:
        if type(self.max_candidates) is not int or self.max_candidates < 1:
            raise ValueError("multiplication candidate limit must be positive")
        if type(self.max_repeated_additions) is not int or self.max_repeated_additions < 1:
            raise ValueError("repeated-addition limit must be positive")


@dataclass(frozen=True, slots=True)
class MultiplicationGenerationComplete:
    candidates: tuple[MultiplicationProcedureCandidate, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple) or not self.candidates:
            raise ValueError("complete multiplication generation requires at least one candidate")


@dataclass(frozen=True, slots=True)
class MultiplicationGenerationTruncated:
    candidates: tuple[MultiplicationProcedureCandidate, ...]
    reasons: tuple[MultiplicationTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple):
            raise TypeError("truncated multiplication candidates must be immutable")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("truncated multiplication generation must name its truncation reason")
        if any(not isinstance(reason, MultiplicationTruncationReason) for reason in self.reasons):
            raise TypeError("multiplication truncation reasons must be typed")


MultiplicationGenerationResult: TypeAlias = (
    MultiplicationGenerationComplete | MultiplicationGenerationTruncated
)


def generate_multiplication_procedures(
    target: ArithmeticFactKey,
    profile: ArithmeticFluencyProfile,
    limits: MultiplicationStrategyLimits = MultiplicationStrategyLimits(),
) -> MultiplicationGenerationResult:
    """Generate direct, near-fact, doubling, and bounded repeated-addition routes."""
    if not isinstance(target, ArithmeticFactKey) or (
        target.kind is not ArithmeticFactKind.MULTIPLICATION
    ):
        raise TypeError("multiplication procedure generation requires a multiplication fact key")
    if not isinstance(profile, ArithmeticFluencyProfile):
        raise TypeError("multiplication procedure generation requires a fluency profile")
    if not isinstance(limits, MultiplicationStrategyLimits):
        raise TypeError("multiplication procedure generation requires typed limits")

    a, b = target.left_operand, target.right_operand
    repeated_limit_exceeded = min(a, b) > limits.max_repeated_additions
    candidates: list[MultiplicationProcedureCandidate] = []
    seen: set[str] = set()

    def add(candidate: MultiplicationProcedureCandidate) -> bool:
        if candidate.strategy_id in seen:
            return True
        if len(candidates) >= limits.max_candidates:
            return False
        seen.add(candidate.strategy_id)
        candidates.append(candidate)
        return True

    direct_lookup = profile.lookup(target)
    if isinstance(direct_lookup, (MeasuredFactFluency, EstimatedFallbackFact)):
        if not add(MultiplicationProcedureCandidate(
            "direct-fact-retrieval",
            target,
            DirectMultiplicationRetrieval(direct_lookup),
            NoPatternRecognition(),
        )):
            return MultiplicationGenerationTruncated(
                tuple(candidates), (MultiplicationTruncationReason.CANDIDATE_LIMIT,),
            )

    if a == 0 or b == 0:
        if not add(MultiplicationProcedureCandidate(
            "zero-factor", target, ZeroProductProcedure(target), ZeroProductRecognition(target),
        )):
            return MultiplicationGenerationTruncated(
                tuple(candidates), (MultiplicationTruncationReason.CANDIDATE_LIMIT,),
            )
    if a == 1 or b == 1:
        if not add(MultiplicationProcedureCandidate(
            "identity-factor",
            target,
            IdentityProductProcedure(target),
            IdentityProductRecognition(target),
        )):
            return MultiplicationGenerationTruncated(
                tuple(candidates), (MultiplicationTruncationReason.CANDIDATE_LIMIT,),
            )

    orientations = tuple(dict.fromkeys(((a, b), (b, a))))
    for anchor, other in orientations:
        if other > 2:
            base_key = ArithmeticFactKey.of(
                ArithmeticFactKind.MULTIPLICATION, anchor, other - 1,
            )
            base_lookup = profile.lookup(base_key)
            if isinstance(base_lookup, (MeasuredFactFluency, EstimatedFallbackFact)):
                for addition in addition_method_candidates(
                    base_key.value, anchor, profile, include_near_double=True,
                ):
                    recognition = ProductPlusFactorRecognition(
                        target, anchor, other, base_key,
                    )
                    candidate = MultiplicationProcedureCandidate(
                        f"product-plus-factor:{anchor}:{other}:{addition.kind.value}",
                        target,
                        ProductPlusFactorDerivation(
                            target, anchor, other, base_lookup, addition,
                        ),
                        recognition,
                    )
                    if not add(candidate):
                        return MultiplicationGenerationTruncated(
                            tuple(candidates), (MultiplicationTruncationReason.CANDIDATE_LIMIT,),
                        )

        if other > 2 and other % 2 == 0:
            base_key = ArithmeticFactKey.of(
                ArithmeticFactKind.MULTIPLICATION, anchor, other // 2,
            )
            base_lookup = profile.lookup(base_key)
            if isinstance(base_lookup, (MeasuredFactFluency, EstimatedFallbackFact)):
                for addition in _basic_addition_method_candidates(
                    base_key.value, base_key.value, profile,
                ):
                    recognition = ProductDoublingRecognition(
                        target, anchor, other, base_key,
                    )
                    candidate = MultiplicationProcedureCandidate(
                        f"product-doubling:{anchor}:{other}:{addition.kind.value}",
                        target,
                        ProductDoublingDerivation(
                            target, anchor, other, base_lookup, addition,
                        ),
                        recognition,
                    )
                    if not add(candidate):
                        return MultiplicationGenerationTruncated(
                            tuple(candidates), (MultiplicationTruncationReason.CANDIDATE_LIMIT,),
                        )

    if min(a, b) >= 2 and not repeated_limit_exceeded:
        repetitions = min(a, b)
        addend = max(a, b)
        partial = addend
        additions: list[ColumnAdditionExecution] = []
        for _ in range(repetitions - 1):
            trace = ColumnAdditionTrace.from_operands(partial, addend)
            digit_fluency = tuple(
                profile.lookup(ArithmeticFactKey.of(
                    ArithmeticFactKind.ADDITION,
                    column.left_digit,
                    column.right_digit,
                ))
                for column in trace.columns
            )
            additions.append(ColumnAdditionExecution(trace, digit_fluency))
            partial += addend
        repeated = RepeatedAdditionMultiplication(target, addend, repetitions, tuple(additions))
        recognition = RepeatedAdditionRecognition(target, addend, repetitions)
        if not add(MultiplicationProcedureCandidate(
            f"repeated-addition:{addend}:{repetitions}",
            target,
            repeated,
            recognition,
        )):
            return MultiplicationGenerationTruncated(
                tuple(candidates), (MultiplicationTruncationReason.CANDIDATE_LIMIT,),
            )

    reasons: list[MultiplicationTruncationReason] = []
    if repeated_limit_exceeded:
        reasons.append(MultiplicationTruncationReason.REPEATED_ADDITION_LIMIT)
    if not candidates:
        # The repeated-addition bound is the only route omitted for a positive,
        # non-identity target when no person-specific retrieval seed is available.
        if not reasons:
            raise RuntimeError("multiplication generation produced no candidate without a refusal reason")
    if reasons:
        return MultiplicationGenerationTruncated(tuple(candidates), tuple(reasons))
    return MultiplicationGenerationComplete(tuple(candidates))


@dataclass(frozen=True, slots=True, order=True)
class SumAddendIdentity:
    """Stable identity of one source term, independent of its numeric value."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("sum addend identity must not be empty")


@dataclass(frozen=True, slots=True)
class SumAddend:
    identity: SumAddendIdentity
    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.identity, SumAddendIdentity):
            raise TypeError("sum addend requires a SumAddendIdentity")
        if type(self.value) is not int or self.value < 0:
            raise ValueError("sum addend value must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class NoPairRecognition:
    """This addition node was not selected as a recognizable source-term pair."""


@dataclass(frozen=True, slots=True)
class ComplementToTenRecognition:
    left_identity: SumAddendIdentity
    right_identity: SumAddendIdentity
    left_value: int
    right_value: int

    def __post_init__(self) -> None:
        _validate_recognized_pair(
            self.left_identity, self.right_identity, self.left_value, self.right_value,
        )
        if self.left_value % 10 + self.right_value % 10 != 10:
            raise ValueError("complement-to-ten recognition requires units digits summing to ten")


@dataclass(frozen=True, slots=True)
class DoubleRecognition:
    left_identity: SumAddendIdentity
    right_identity: SumAddendIdentity
    left_value: int
    right_value: int

    def __post_init__(self) -> None:
        _validate_recognized_pair(
            self.left_identity, self.right_identity, self.left_value, self.right_value,
        )
        if self.left_value != self.right_value:
            raise ValueError("double recognition requires equal addends")


@dataclass(frozen=True, slots=True)
class NearDoubleRecognition:
    left_identity: SumAddendIdentity
    right_identity: SumAddendIdentity
    left_value: int
    right_value: int

    def __post_init__(self) -> None:
        _validate_recognized_pair(
            self.left_identity, self.right_identity, self.left_value, self.right_value,
        )
        if abs(self.left_value - self.right_value) != 1:
            raise ValueError("near-double recognition requires adjacent integer addends")


SumPairRecognition: TypeAlias = (
    NoPairRecognition
    | ComplementToTenRecognition
    | DoubleRecognition
    | NearDoubleRecognition
)


class SumPatternKind(StrEnum):
    COMPLEMENT_TO_TEN = "complement_to_ten"
    DOUBLE = "double"
    NEAR_DOUBLE = "near_double"


@dataclass(frozen=True, slots=True)
class SumAddendLeaf:
    addend: SumAddend

    def __post_init__(self) -> None:
        if not isinstance(self.addend, SumAddend):
            raise TypeError("sum evaluation leaf requires a SumAddend")

    @property
    def value(self) -> int:
        return self.addend.value

    @property
    def source_ids(self) -> tuple[SumAddendIdentity, ...]:
        return (self.addend.identity,)


@dataclass(frozen=True, slots=True)
class SumAdditionNode:
    """One exact binary addition preserving its child source-term identities."""

    left: SumEvaluationNode
    right: SumEvaluationNode
    method: AdditionMethod
    recognition: SumPairRecognition

    def __post_init__(self) -> None:
        if not isinstance(self.left, (SumAddendLeaf, SumAdditionNode)) or not isinstance(
            self.right, (SumAddendLeaf, SumAdditionNode),
        ):
            raise TypeError("sum addition children must be evaluation nodes")
        if not isinstance(
            self.method,
            (
                DirectAdditionRetrieval,
                ColumnAdditionExecution,
                NearDoubleAdditionExecution,
            ),
        ):
            raise TypeError("sum addition node requires a typed arithmetic method")
        if (self.method.left_operand, self.method.right_operand) != (
            self.left.value, self.right.value,
        ):
            raise ValueError("sum addition method operands do not match its child nodes")
        if not isinstance(
            self.recognition,
            (
                NoPairRecognition,
                ComplementToTenRecognition,
                DoubleRecognition,
                NearDoubleRecognition,
            ),
        ):
            raise TypeError("sum addition node requires typed pair-recognition evidence")
        if not isinstance(self.recognition, NoPairRecognition):
            if not isinstance(self.left, SumAddendLeaf) or not isinstance(self.right, SumAddendLeaf):
                raise ValueError("source-pair recognition must attach to two original addend leaves")
            if (
                self.recognition.left_identity != self.left.addend.identity
                or self.recognition.right_identity != self.right.addend.identity
                or self.recognition.left_value != self.left.value
                or self.recognition.right_value != self.right.value
            ):
                raise ValueError("sum pair-recognition evidence does not match its source leaves")

    @property
    def value(self) -> int:
        return self.method.result

    @property
    def source_ids(self) -> tuple[SumAddendIdentity, ...]:
        return self.left.source_ids + self.right.source_ids


SumEvaluationNode: TypeAlias = SumAddendLeaf | SumAdditionNode


@dataclass(frozen=True, slots=True)
class OriginalOrderEvaluation:
    source_order: tuple[SumAddendIdentity, ...]

    def __post_init__(self) -> None:
        _validate_source_permutation(self.source_order, self.source_order)


@dataclass(frozen=True, slots=True)
class PairRegroupingWitness:
    original_order: tuple[SumAddendIdentity, ...]
    evaluation_order: tuple[SumAddendIdentity, ...]
    selected_pair: tuple[SumAddendIdentity, SumAddendIdentity]

    def __post_init__(self) -> None:
        _validate_source_permutation(self.original_order, self.evaluation_order)
        if (
            not isinstance(self.selected_pair, tuple)
            or len(self.selected_pair) != 2
            or any(not isinstance(item, SumAddendIdentity) for item in self.selected_pair)
        ):
            raise TypeError("sum regrouping witness requires an identified source pair")
        if self.selected_pair[0] == self.selected_pair[1]:
            raise ValueError("sum regrouping pair must contain two distinct source terms")
        if not set(self.selected_pair).issubset(set(self.original_order)):
            raise ValueError("sum regrouping pair contains an unknown source term")


SumReorganizationWitness: TypeAlias = OriginalOrderEvaluation | PairRegroupingWitness


@dataclass(frozen=True, slots=True)
class ExpressionOrderSelectionEvidence:
    pairs_examined: int
    recognized_pair_count: int

    def __post_init__(self) -> None:
        if type(self.pairs_examined) is not int or self.pairs_examined < 0:
            raise ValueError("pair scan count must be non-negative")
        if (
            type(self.recognized_pair_count) is not int
            or not 0 <= self.recognized_pair_count <= self.pairs_examined
        ):
            raise ValueError("recognized-pair count must be within the examined-pair count")


@dataclass(frozen=True, slots=True)
class PairGroupingSelectionEvidence:
    pairs_examined: int
    recognized_pair_count: int
    selected_pair: tuple[SumAddendIdentity, SumAddendIdentity]

    def __post_init__(self) -> None:
        if type(self.pairs_examined) is not int or self.pairs_examined < 1:
            raise ValueError("pair grouping selection must examine at least one pair")
        if (
            type(self.recognized_pair_count) is not int
            or not 1 <= self.recognized_pair_count <= self.pairs_examined
        ):
            raise ValueError("pair grouping selection must name a recognized pair")
        if (
            not isinstance(self.selected_pair, tuple)
            or len(self.selected_pair) != 2
            or any(not isinstance(item, SumAddendIdentity) for item in self.selected_pair)
            or self.selected_pair[0] == self.selected_pair[1]
        ):
            raise TypeError("pair grouping selection requires two distinct source identities")


SumSelectionEvidence: TypeAlias = ExpressionOrderSelectionEvidence | PairGroupingSelectionEvidence


@dataclass(frozen=True, slots=True)
class SumStrategyPlan:
    """One replayable evaluation tree, distinct from the source Expression and rewrite plan."""

    strategy_id: str
    source_addends: tuple[SumAddend, ...]
    root: SumEvaluationNode
    selection: SumSelectionEvidence
    reorganization: SumReorganizationWitness

    def __post_init__(self) -> None:
        if not isinstance(self.strategy_id, str) or not self.strategy_id.strip():
            raise ValueError("sum strategy identity must not be empty")
        if not isinstance(self.source_addends, tuple) or len(self.source_addends) < 2:
            raise ValueError("sum strategy requires at least two immutable source addends")
        if any(not isinstance(addend, SumAddend) for addend in self.source_addends):
            raise TypeError("sum strategy source terms must be SumAddend values")
        original_ids = tuple(addend.identity for addend in self.source_addends)
        if len(set(original_ids)) != len(original_ids):
            raise ValueError("sum strategy source identities must be unique")
        if not isinstance(self.root, (SumAddendLeaf, SumAdditionNode)):
            raise TypeError("sum strategy root must be an evaluation node")
        if not isinstance(
            self.selection, (ExpressionOrderSelectionEvidence, PairGroupingSelectionEvidence),
        ):
            raise TypeError("sum strategy requires explicit selection evidence")
        if isinstance(self.reorganization, OriginalOrderEvaluation):
            if self.reorganization.source_order != original_ids:
                raise ValueError("original-order witness does not match the source terms")
        elif isinstance(self.reorganization, PairRegroupingWitness):
            if self.reorganization.original_order != original_ids:
                raise ValueError("regrouping witness does not match the original source order")
            if not isinstance(self.selection, PairGroupingSelectionEvidence):
                raise ValueError("pair regrouping requires pair-selection evidence")
            if self.selection.selected_pair != self.reorganization.selected_pair:
                raise ValueError("pair-selection and regrouping witnesses disagree")
        else:
            raise TypeError("sum strategy requires a recognized reorganization witness")
        if self.root.source_ids != _evaluation_order(self.reorganization):
            raise ValueError("evaluation tree order does not match its reorganization witness")
        if set(self.root.source_ids) != set(original_ids) or len(self.root.source_ids) != len(original_ids):
            raise ValueError("sum strategy must consume every source addend exactly once")
        expected = sum(addend.value for addend in self.source_addends)
        if self.root.value != expected:
            raise ValueError("sum strategy does not preserve the exact source sum")

    @property
    def result(self) -> int:
        return self.root.value


class SumStrategyTruncationReason(StrEnum):
    PAIR_PROBE_LIMIT = "pair_probe_limit"
    CANDIDATE_LIMIT = "candidate_limit"


@dataclass(frozen=True, slots=True)
class SumStrategyLimits:
    """Deterministic budgets for pair recognition and procedure combinations."""

    max_pair_probes: int = 256
    max_candidates: int = 256

    def __post_init__(self) -> None:
        if type(self.max_pair_probes) is not int or self.max_pair_probes < 1:
            raise ValueError("sum pair-probe limit must be positive")
        if type(self.max_candidates) is not int or self.max_candidates < 1:
            raise ValueError("sum candidate limit must be positive")


@dataclass(frozen=True, slots=True)
class SumStrategyGenerationComplete:
    candidates: tuple[SumStrategyPlan, ...]
    pairs_examined: int

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple) or not self.candidates:
            raise ValueError("complete sum-strategy generation requires at least one candidate")
        if type(self.pairs_examined) is not int or self.pairs_examined < 0:
            raise ValueError("sum pair-probe count must be non-negative")


@dataclass(frozen=True, slots=True)
class SumStrategyGenerationTruncated:
    candidates: tuple[SumStrategyPlan, ...]
    pairs_examined: int
    reasons: tuple[SumStrategyTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple):
            raise TypeError("truncated sum-strategy candidates must be immutable")
        if type(self.pairs_examined) is not int or self.pairs_examined < 0:
            raise ValueError("sum pair-probe count must be non-negative")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("truncated sum-strategy generation must name its truncation reason")
        if any(not isinstance(reason, SumStrategyTruncationReason) for reason in self.reasons):
            raise TypeError("sum-strategy truncation reasons must be typed")


SumStrategyGenerationResult: TypeAlias = (
    SumStrategyGenerationComplete | SumStrategyGenerationTruncated
)


@dataclass(frozen=True, slots=True)
class _SumLeafBlueprint:
    addend: SumAddend


@dataclass(frozen=True, slots=True)
class _SumAdditionBlueprint:
    left: _SumBlueprint
    right: _SumBlueprint
    recognition: SumPairRecognition


_SumBlueprint: TypeAlias = _SumLeafBlueprint | _SumAdditionBlueprint


def generate_sum_strategies(
    addends: tuple[SumAddend, ...],
    profile: ArithmeticFluencyProfile,
    limits: SumStrategyLimits = SumStrategyLimits(),
) -> SumStrategyGenerationResult:
    """Compare expression order with bounded complement, double, and near-double groups.

    Pair scanning is deterministic in source order. The generator reports
    incomplete whenever either the pair-probe budget or candidate budget
    prevents exhaustive consideration of the declared strategy families.
    """
    if not isinstance(addends, tuple) or len(addends) < 2:
        raise ValueError("sum strategy generation requires at least two immutable addends")
    if any(not isinstance(addend, SumAddend) for addend in addends):
        raise TypeError("sum strategy generation accepts only SumAddend values")
    identities = tuple(addend.identity for addend in addends)
    if len(set(identities)) != len(identities):
        raise ValueError("sum strategy source identities must be unique")
    if not isinstance(profile, ArithmeticFluencyProfile):
        raise TypeError("sum strategy generation requires an ArithmeticFluencyProfile")
    if not isinstance(limits, SumStrategyLimits):
        raise TypeError("sum strategy generation requires typed limits")

    total_pairs = len(addends) * (len(addends) - 1) // 2
    matches: list[tuple[int, int, SumPairRecognition]] = []
    pairs_examined = 0
    pair_budget_exhausted = False
    for left_index in range(len(addends)):
        for right_index in range(left_index + 1, len(addends)):
            if pairs_examined >= limits.max_pair_probes:
                pair_budget_exhausted = True
                break
            pairs_examined += 1
            left, right = addends[left_index], addends[right_index]
            recognition = _recognize_sum_pair(left, right)
            if not isinstance(recognition, NoPairRecognition):
                matches.append((left_index, right_index, recognition))
        if pair_budget_exhausted:
            break

    original_order = identities
    blueprints: list[tuple[_SumBlueprint, SumSelectionEvidence, SumReorganizationWitness]] = []
    expression_root = _left_fold_blueprint(tuple(_SumLeafBlueprint(item) for item in addends))
    blueprints.append((
        expression_root,
        ExpressionOrderSelectionEvidence(pairs_examined, len(matches)),
        OriginalOrderEvaluation(original_order),
    ))
    for left_index, right_index, recognition in matches:
        pair = _SumAdditionBlueprint(
            _SumLeafBlueprint(addends[left_index]),
            _SumLeafBlueprint(addends[right_index]),
            recognition,
        )
        pieces: list[_SumBlueprint] = []
        for index, addend in enumerate(addends):
            if index == left_index:
                pieces.append(pair)
            elif index != right_index:
                pieces.append(_SumLeafBlueprint(addend))
        grouped_root = _left_fold_blueprint(tuple(pieces))
        pair_ids = (addends[left_index].identity, addends[right_index].identity)
        blueprints.append((
            grouped_root,
            PairGroupingSelectionEvidence(pairs_examined, len(matches), pair_ids),
            PairRegroupingWitness(original_order, _blueprint_order(grouped_root), pair_ids),
        ))

    candidates: list[SumStrategyPlan] = []
    candidate_budget_exhausted = False
    for blueprint, selection, reorganization in blueprints:
        for root in _expand_sum_blueprint(blueprint, profile):
            if len(candidates) >= limits.max_candidates:
                candidate_budget_exhausted = True
                break
            strategy_id = _sum_strategy_identity(root, reorganization)
            candidates.append(SumStrategyPlan(
                strategy_id,
                addends,
                root,
                selection,
                reorganization,
            ))
        if candidate_budget_exhausted:
            break

    reasons: list[SumStrategyTruncationReason] = []
    if pair_budget_exhausted or pairs_examined < total_pairs:
        reasons.append(SumStrategyTruncationReason.PAIR_PROBE_LIMIT)
    if candidate_budget_exhausted:
        reasons.append(SumStrategyTruncationReason.CANDIDATE_LIMIT)
    if reasons:
        return SumStrategyGenerationTruncated(tuple(candidates), pairs_examined, tuple(reasons))
    return SumStrategyGenerationComplete(tuple(candidates), pairs_examined)


class StrategySelectionKind(StrEnum):
    EXPRESSION_ORDER = "expression_order"
    PAIR_GROUPING = "pair_grouping"
    MULTIPLICATION_PROCEDURE = "multiplication_procedure"


@dataclass(frozen=True, slots=True)
class MultiplicationChoiceSelectionEvidence:
    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool

    def __post_init__(self) -> None:
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("multiplication choice requires at least one generated candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("multiplication choice requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("multiplication candidate completeness must be boolean")


StrategySelectionEvidence: TypeAlias = (
    ExpressionOrderSelectionEvidence
    | PairGroupingSelectionEvidence
    | MultiplicationChoiceSelectionEvidence
)


@dataclass(frozen=True, slots=True)
class NoReorganization:
    """The arithmetic procedure does not reorder source addends."""


StrategyReorganizationEvidence: TypeAlias = (
    NoReorganization | OriginalOrderEvaluation | PairRegroupingWitness
)


@dataclass(frozen=True, slots=True)
class WorkingMemoryFootprint:
    """Plan-wide count of distinct intermediates and peak simultaneously live values."""

    distinct_intermediate_count: int
    peak_live_intermediate_count: int

    def __post_init__(self) -> None:
        if (
            type(self.distinct_intermediate_count) is not int
            or self.distinct_intermediate_count < 0
        ):
            raise ValueError("distinct intermediate count must be non-negative")
        if (
            type(self.peak_live_intermediate_count) is not int
            or not 0 <= self.peak_live_intermediate_count <= self.distinct_intermediate_count
        ):
            raise ValueError("peak live intermediates must be within the distinct intermediate count")


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyCostBreakdown:
    """Auditable decomposition; retrieval and working memory remain separate quantities."""

    retrieval: Cost
    procedure_execution: Cost
    recognition: Cost
    selection: Cost
    reorganization: Cost
    working_memory: Cost

    def __post_init__(self) -> None:
        if any(not isinstance(value, Cost) for value in (
            self.retrieval,
            self.procedure_execution,
            self.recognition,
            self.selection,
            self.reorganization,
            self.working_memory,
        )):
            raise TypeError("strategy cost breakdown requires Cost values for every component")

    @property
    def total(self) -> Cost:
        return (
            self.retrieval
            + self.procedure_execution
            + self.recognition
            + self.selection
            + self.reorganization
            + self.working_memory
        )


class ArithmeticStrategyCostModel(Protocol):
    """Injected, immutable cost policy for one arithmetic-strategy comparison."""

    @property
    def identity(self) -> str: ...

    def retrieval_cost(self, facts: tuple[RetrievableFactFluency, ...]) -> Cost: ...

    def procedure_execution_cost(
        self,
        column_traces: tuple[ColumnAdditionTrace, ...],
        procedural_only_facts: tuple[ProceduralOnlyFact, ...],
    ) -> Cost: ...

    def recognition_cost(self, evidence: tuple[PatternRecognitionEvidence, ...]) -> Cost: ...

    def selection_cost(self, evidence: StrategySelectionEvidence) -> Cost: ...

    def reorganization_cost(self, evidence: StrategyReorganizationEvidence) -> Cost: ...

    def working_memory_cost(self, footprint: WorkingMemoryFootprint) -> Cost: ...


PatternRecognitionEvidence: TypeAlias = (
    ComplementToTenRecognition
    | DoubleRecognition
    | NearDoubleRecognition
    | ProductPlusFactorRecognition
    | ProductDoublingRecognition
    | RepeatedAdditionRecognition
    | ZeroProductRecognition
    | IdentityProductRecognition
)


@dataclass(frozen=True, slots=True)
class CostedSumStrategy:
    strategy: SumStrategyPlan
    breakdown: ArithmeticStrategyCostBreakdown


@dataclass(frozen=True, slots=True)
class SumStrategyRankingComplete:
    ranked: tuple[CostedSumStrategy, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple) or not self.ranked:
            raise ValueError("complete sum-strategy ranking requires at least one candidate")
        _require_sorted_costs(tuple(
            (item.strategy.strategy_id, item.breakdown.total) for item in self.ranked
        ))


@dataclass(frozen=True, slots=True)
class SumStrategyRankingIncomplete:
    ranked: tuple[CostedSumStrategy, ...]
    reasons: tuple[SumStrategyTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple):
            raise TypeError("incomplete sum-strategy ranking must contain an immutable tuple")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("incomplete sum-strategy ranking must preserve truncation reasons")
        _require_sorted_costs(tuple(
            (item.strategy.strategy_id, item.breakdown.total) for item in self.ranked
        ))


SumStrategyRanking: TypeAlias = SumStrategyRankingComplete | SumStrategyRankingIncomplete


@dataclass(frozen=True, slots=True)
class CostedMultiplicationProcedure:
    candidate: MultiplicationProcedureCandidate
    breakdown: ArithmeticStrategyCostBreakdown


@dataclass(frozen=True, slots=True)
class MultiplicationStrategyRankingComplete:
    ranked: tuple[CostedMultiplicationProcedure, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple) or not self.ranked:
            raise ValueError("complete multiplication ranking requires at least one candidate")
        _require_sorted_costs(tuple(
            (item.candidate.strategy_id, item.breakdown.total) for item in self.ranked
        ))


@dataclass(frozen=True, slots=True)
class MultiplicationStrategyRankingIncomplete:
    ranked: tuple[CostedMultiplicationProcedure, ...]
    reasons: tuple[MultiplicationTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple):
            raise TypeError("incomplete multiplication ranking must contain an immutable tuple")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("incomplete multiplication ranking must preserve truncation reasons")
        _require_sorted_costs(tuple(
            (item.candidate.strategy_id, item.breakdown.total) for item in self.ranked
        ))


MultiplicationStrategyRanking: TypeAlias = (
    MultiplicationStrategyRankingComplete | MultiplicationStrategyRankingIncomplete
)


def price_sum_strategies(
    generation: SumStrategyGenerationResult,
    cost_model: ArithmeticStrategyCostModel,
) -> SumStrategyRanking:
    """Price every generated sum plan and preserve its complete/incomplete status."""
    if not isinstance(
        generation, (SumStrategyGenerationComplete, SumStrategyGenerationTruncated),
    ):
        raise TypeError("sum strategy pricing requires a generation result")
    _validate_strategy_cost_model(cost_model)
    ranked = tuple(sorted(
        (
            CostedSumStrategy(plan, _price_sum_strategy(plan, generation, cost_model))
            for plan in generation.candidates
        ),
        key=lambda item: (item.breakdown.total.amount, item.strategy.strategy_id),
    ))
    if isinstance(generation, SumStrategyGenerationTruncated):
        return SumStrategyRankingIncomplete(ranked, generation.reasons)
    return SumStrategyRankingComplete(ranked)


def price_multiplication_procedures(
    generation: MultiplicationGenerationResult,
    cost_model: ArithmeticStrategyCostModel,
) -> MultiplicationStrategyRanking:
    """Price all multiplication routes and preserve candidate-search truncation."""
    if not isinstance(generation, (MultiplicationGenerationComplete, MultiplicationGenerationTruncated)):
        raise TypeError("multiplication strategy pricing requires a generation result")
    _validate_strategy_cost_model(cost_model)
    is_complete = isinstance(generation, MultiplicationGenerationComplete)
    candidates = generation.candidates
    ranked = tuple(sorted(
        (
            CostedMultiplicationProcedure(
                candidate,
                _price_multiplication_candidate(
                    candidate,
                    cost_model,
                    MultiplicationChoiceSelectionEvidence(
                        len(candidates), candidate.strategy_id, is_complete,
                    ),
                ),
            )
            for candidate in candidates
        ),
        key=lambda item: (item.breakdown.total.amount, item.candidate.strategy_id),
    ))
    if isinstance(generation, MultiplicationGenerationTruncated):
        return MultiplicationStrategyRankingIncomplete(ranked, generation.reasons)
    return MultiplicationStrategyRankingComplete(ranked)


def _price_sum_strategy(
    strategy: SumStrategyPlan,
    generation: SumStrategyGenerationResult,
    cost_model: ArithmeticStrategyCostModel,
) -> ArithmeticStrategyCostBreakdown:
    retrieval: list[RetrievableFactFluency] = []
    procedural_only: list[ProceduralOnlyFact] = []
    traces: list[ColumnAdditionTrace] = []
    recognition: list[PatternRecognitionEvidence] = []
    for node in _sum_addition_nodes(strategy.root):
        if not isinstance(node.recognition, NoPairRecognition):
            recognition.append(node.recognition)
        _collect_addition_method(node.method, retrieval, procedural_only, traces)
    footprint = _sum_working_memory_footprint(strategy.root)
    selection = strategy.selection
    if isinstance(generation, SumStrategyGenerationTruncated):
        # The per-candidate evidence records the search that actually ran; the
        # truncation reason remains on the ranking result for the caller.
        pass
    return ArithmeticStrategyCostBreakdown(
        cost_model.retrieval_cost(tuple(retrieval)),
        cost_model.procedure_execution_cost(tuple(traces), tuple(procedural_only)),
        cost_model.recognition_cost(tuple(recognition)),
        cost_model.selection_cost(selection),
        cost_model.reorganization_cost(strategy.reorganization),
        cost_model.working_memory_cost(footprint),
    )


def _price_multiplication_candidate(
    candidate: MultiplicationProcedureCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection: MultiplicationChoiceSelectionEvidence,
) -> ArithmeticStrategyCostBreakdown:
    retrieval: list[RetrievableFactFluency] = []
    procedural_only: list[ProceduralOnlyFact] = []
    traces: list[ColumnAdditionTrace] = []
    recognitions: tuple[PatternRecognitionEvidence, ...] = (
        () if isinstance(candidate.recognition, NoPatternRecognition)
        else (candidate.recognition,)
    )
    _collect_multiplication_procedure(
        candidate.procedure, retrieval, procedural_only, traces,
    )
    footprint = _multiplication_working_memory_footprint(candidate.procedure)
    return ArithmeticStrategyCostBreakdown(
        cost_model.retrieval_cost(tuple(retrieval)),
        cost_model.procedure_execution_cost(tuple(traces), tuple(procedural_only)),
        cost_model.recognition_cost(recognitions),
        cost_model.selection_cost(selection),
        cost_model.reorganization_cost(NoReorganization()),
        cost_model.working_memory_cost(footprint),
    )


def _collect_addition_method(
    method: AdditionMethod,
    retrieval: list[RetrievableFactFluency],
    procedural_only: list[ProceduralOnlyFact],
    traces: list[ColumnAdditionTrace],
) -> None:
    if isinstance(method, DirectAdditionRetrieval):
        retrieval.append(method.fluency)
    elif isinstance(method, ColumnAdditionExecution):
        traces.append(method.trace)
        _split_digit_fluency(method.digit_fluency, retrieval, procedural_only)
    elif isinstance(method, NearDoubleAdditionExecution):
        _collect_addition_method(method.doubling, retrieval, procedural_only, traces)
        _collect_addition_method(method.increment, retrieval, procedural_only, traces)
    else:
        raise TypeError("unknown addition method")


def _collect_multiplication_procedure(
    procedure: MultiplicationProcedure,
    retrieval: list[RetrievableFactFluency],
    procedural_only: list[ProceduralOnlyFact],
    traces: list[ColumnAdditionTrace],
) -> None:
    if isinstance(procedure, DirectMultiplicationRetrieval):
        retrieval.append(procedure.fluency)
    elif isinstance(procedure, ProductPlusFactorDerivation):
        retrieval.append(procedure.base_fluency)
        _collect_addition_method(
            procedure.final_addition, retrieval, procedural_only, traces,
        )
    elif isinstance(procedure, ProductDoublingDerivation):
        retrieval.append(procedure.base_fluency)
        _collect_addition_method(procedure.doubling, retrieval, procedural_only, traces)
    elif isinstance(procedure, RepeatedAdditionMultiplication):
        for addition in procedure.additions:
            traces.append(addition.trace)
            _split_digit_fluency(addition.digit_fluency, retrieval, procedural_only)
    elif isinstance(procedure, (ZeroProductProcedure, IdentityProductProcedure)):
        return
    else:
        raise TypeError("unknown multiplication procedure")


def _split_digit_fluency(
    lookups: tuple[FactFluencyLookup, ...],
    retrieval: list[RetrievableFactFluency],
    procedural_only: list[ProceduralOnlyFact],
) -> None:
    for lookup in lookups:
        if isinstance(lookup, (MeasuredFactFluency, EstimatedFallbackFact)):
            retrieval.append(lookup)
        elif isinstance(lookup, ProceduralOnlyFact):
            procedural_only.append(lookup)
        else:
            raise TypeError("unknown fact-fluency lookup variant")


def _sum_working_memory_footprint(root: SumEvaluationNode) -> WorkingMemoryFootprint:
    nodes = tuple(_sum_addition_nodes(root))
    return WorkingMemoryFootprint(
        distinct_intermediate_count=len(set(nodes)),
        peak_live_intermediate_count=_peak_live_sum_intermediates(root),
    )


def _peak_live_sum_intermediates(root: SumEvaluationNode) -> int:
    if isinstance(root, SumAddendLeaf):
        return 0
    left_peak = _peak_live_sum_intermediates(root.left)
    right_peak = _peak_live_sum_intermediates(root.right)
    # The left result remains live while the right subtree is evaluated; both
    # child results are live immediately before their parent addition.
    return max(left_peak, 1 + right_peak, 2)


def _multiplication_working_memory_footprint(
    procedure: MultiplicationProcedure,
) -> WorkingMemoryFootprint:
    if isinstance(procedure, DirectMultiplicationRetrieval):
        return WorkingMemoryFootprint(0, 0)
    if isinstance(procedure, (ProductPlusFactorDerivation, ProductDoublingDerivation)):
        return WorkingMemoryFootprint(1, 1)
    if isinstance(procedure, RepeatedAdditionMultiplication):
        count = len(procedure.additions)
        return WorkingMemoryFootprint(count, 2 if count else 0)
    if isinstance(procedure, (ZeroProductProcedure, IdentityProductProcedure)):
        return WorkingMemoryFootprint(0, 0)
    raise TypeError("unknown multiplication procedure")


def _sum_addition_nodes(root: SumEvaluationNode) -> Iterator[SumAdditionNode]:
    if isinstance(root, SumAddendLeaf):
        return
    yield from _sum_addition_nodes(root.left)
    yield from _sum_addition_nodes(root.right)
    yield root


def _recognize_sum_pair(left: SumAddend, right: SumAddend) -> SumPairRecognition:
    if left.value % 10 + right.value % 10 == 10:
        return ComplementToTenRecognition(
            left.identity, right.identity, left.value, right.value,
        )
    if left.value == right.value:
        return DoubleRecognition(left.identity, right.identity, left.value, right.value)
    if abs(left.value - right.value) == 1:
        return NearDoubleRecognition(left.identity, right.identity, left.value, right.value)
    return NoPairRecognition()


def _left_fold_blueprint(terms: tuple[_SumBlueprint, ...]) -> _SumBlueprint:
    if len(terms) < 2:
        raise ValueError("sum blueprint requires at least two terms")
    result = _SumAdditionBlueprint(terms[0], terms[1], NoPairRecognition())
    for term in terms[2:]:
        result = _SumAdditionBlueprint(result, term, NoPairRecognition())
    return result


def _expand_sum_blueprint(
    blueprint: _SumBlueprint,
    profile: ArithmeticFluencyProfile,
) -> Iterator[SumEvaluationNode]:
    if isinstance(blueprint, _SumLeafBlueprint):
        yield SumAddendLeaf(blueprint.addend)
        return
    left_nodes = tuple(_expand_sum_blueprint(blueprint.left, profile))
    right_nodes = tuple(_expand_sum_blueprint(blueprint.right, profile))
    for left in left_nodes:
        for right in right_nodes:
            methods = addition_method_candidates(
                left.value,
                right.value,
                profile,
                include_near_double=isinstance(blueprint.recognition, NearDoubleRecognition),
            )
            for method in methods:
                yield SumAdditionNode(left, right, method, blueprint.recognition)


def _blueprint_order(blueprint: _SumBlueprint) -> tuple[SumAddendIdentity, ...]:
    if isinstance(blueprint, _SumLeafBlueprint):
        return (blueprint.addend.identity,)
    return _blueprint_order(blueprint.left) + _blueprint_order(blueprint.right)


def _sum_strategy_identity(
    root: SumEvaluationNode,
    reorganization: SumReorganizationWitness,
) -> str:
    methods = ",".join(node.method.kind.value for node in _sum_addition_nodes(root))
    if isinstance(reorganization, OriginalOrderEvaluation):
        return f"expression-order:{methods}"
    pair = reorganization.selected_pair
    pattern = "grouped-pair"
    pair_node = next(
        node for node in _sum_addition_nodes(root)
        if node.source_ids == pair
    )
    if isinstance(pair_node.recognition, ComplementToTenRecognition):
        pattern = SumPatternKind.COMPLEMENT_TO_TEN.value
    elif isinstance(pair_node.recognition, DoubleRecognition):
        pattern = SumPatternKind.DOUBLE.value
    elif isinstance(pair_node.recognition, NearDoubleRecognition):
        pattern = SumPatternKind.NEAR_DOUBLE.value
    return f"{pattern}:{pair[0].value}+{pair[1].value}:{methods}"


def _evaluate_sum_node(root: SumEvaluationNode) -> int:
    if isinstance(root, SumAddendLeaf):
        return root.value
    return _evaluate_sum_node(root.left) + _evaluate_sum_node(root.right)


def _evaluation_order(
    witness: SumReorganizationWitness,
) -> tuple[SumAddendIdentity, ...]:
    if isinstance(witness, OriginalOrderEvaluation):
        return witness.source_order
    if isinstance(witness, PairRegroupingWitness):
        return witness.evaluation_order
    raise TypeError("unknown sum reorganization witness")


def _validate_recognized_pair(
    left_identity: SumAddendIdentity,
    right_identity: SumAddendIdentity,
    left_value: int,
    right_value: int,
) -> None:
    if not isinstance(left_identity, SumAddendIdentity) or not isinstance(
        right_identity, SumAddendIdentity,
    ):
        raise TypeError("recognized pair must retain both source identities")
    if left_identity == right_identity:
        raise ValueError("recognized pair must contain distinct source identities")
    if (
        type(left_value) is not int or left_value < 0
        or type(right_value) is not int or right_value < 0
    ):
        raise ValueError("recognized pair values must be non-negative integers")


def _validate_source_permutation(
    original_order: tuple[SumAddendIdentity, ...],
    evaluation_order: tuple[SumAddendIdentity, ...],
) -> None:
    if not isinstance(original_order, tuple) or not isinstance(evaluation_order, tuple):
        raise TypeError("source-term orders must be immutable tuples")
    if not original_order or any(not isinstance(item, SumAddendIdentity) for item in original_order):
        raise ValueError("original source order must contain identified terms")
    if any(not isinstance(item, SumAddendIdentity) for item in evaluation_order):
        raise TypeError("evaluation order must contain SumAddendIdentity values")
    if len(set(original_order)) != len(original_order):
        raise ValueError("original source identities must be unique")
    if len(evaluation_order) != len(original_order) or set(evaluation_order) != set(original_order):
        raise ValueError("evaluation order must preserve every source identity exactly once")


def _validate_strategy_cost_model(cost_model: ArithmeticStrategyCostModel) -> None:
    if not isinstance(cost_model.identity, str) or not cost_model.identity.strip():
        raise ValueError("arithmetic strategy cost model identity must not be empty")


def _require_sorted_costs(items: tuple[tuple[str, Cost], ...]) -> None:
    expected = tuple(sorted(items, key=lambda item: (item[1].amount, item[0])))
    if items != expected:
        raise ValueError("strategy ranking must be sorted by total cost and stable identity")
