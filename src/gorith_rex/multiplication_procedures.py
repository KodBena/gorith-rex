"""Exact multiplication procedure alternatives and bounded generation."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias

from .addition_procedures import (
    AdditionMethod, BasicAdditionMethod, ColumnAdditionExecution,
    DirectAdditionRetrieval, NearDoubleAdditionExecution, RetrievableFactFluency,
    _basic_addition_method_candidates, addition_method_candidates,
)
from .fluency import (
    ArithmeticFactKey, ArithmeticFactKind, ArithmeticFluencyProfile,
    ColumnAdditionTrace, EstimatedFallbackFact, MeasuredFactFluency,
)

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
        if type(self.anchor_factor) is not int or type(self.other_factor) is not int:
            raise TypeError("product recognition factors must be integers")
        if self.anchor_factor < 0 or self.other_factor <= 1:
            raise ValueError("product-plus-factor recognition requires anchor >= 0 and other > 1")
        if ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION, self.anchor_factor, self.other_factor,
        ) != self.target:
            raise ValueError("product recognition factors do not identify the target")
        expected = ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION,
            self.anchor_factor,
            self.other_factor - 1,
        )
        if self.base_fact != expected:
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
        if type(self.anchor_factor) is not int or type(self.even_factor) is not int:
            raise TypeError("doubling recognition factors must be integers")
        if self.anchor_factor < 0 or self.even_factor <= 0 or self.even_factor % 2:
            raise ValueError("doubling recognition requires anchor >= 0 and a positive even factor")
        if ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION, self.anchor_factor, self.even_factor,
        ) != self.target:
            raise ValueError("doubling recognition factors do not identify the target")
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
        expected_recognition: ProductRecognition
        if isinstance(self.procedure, DirectMultiplicationRetrieval):
            expected_recognition = NoPatternRecognition()
        elif isinstance(self.procedure, ProductPlusFactorDerivation):
            expected_recognition = ProductPlusFactorRecognition(
                self.target, self.procedure.anchor_factor, self.procedure.other_factor,
                self.procedure.base_fluency.key,
            )
        elif isinstance(self.procedure, ProductDoublingDerivation):
            expected_recognition = ProductDoublingRecognition(
                self.target, self.procedure.anchor_factor, self.procedure.even_factor,
                self.procedure.base_fluency.key,
            )
        elif isinstance(self.procedure, RepeatedAdditionMultiplication):
            expected_recognition = RepeatedAdditionRecognition(
                self.target, self.procedure.addend, self.procedure.repetitions,
            )
        elif isinstance(self.procedure, ZeroProductProcedure):
            expected_recognition = ZeroProductRecognition(self.target)
        else:
            expected_recognition = IdentityProductRecognition(self.target)
        if self.recognition != expected_recognition:
            raise ValueError("multiplication recognition evidence does not match its procedure")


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
        if any(not isinstance(item, MultiplicationProcedureCandidate) for item in self.candidates):
            raise TypeError("complete multiplication generation contains an invalid candidate")
        identities = tuple(item.strategy_id for item in self.candidates)
        if len(set(identities)) != len(identities):
            raise ValueError("multiplication generation contains duplicate strategy identities")


@dataclass(frozen=True, slots=True)
class MultiplicationGenerationTruncated:
    candidates: tuple[MultiplicationProcedureCandidate, ...]
    reasons: tuple[MultiplicationTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple):
            raise TypeError("truncated multiplication candidates must be immutable")
        if any(not isinstance(item, MultiplicationProcedureCandidate) for item in self.candidates):
            raise TypeError("truncated multiplication generation contains an invalid candidate")
        identities = tuple(item.strategy_id for item in self.candidates)
        if len(set(identities)) != len(identities):
            raise ValueError("multiplication generation contains duplicate strategy identities")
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
                    recognition: ProductRecognition = ProductPlusFactorRecognition(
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


