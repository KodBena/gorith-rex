"""Source-identified n-term evaluation trees and bounded regrouping search."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Iterator, TypeAlias, get_args

from .addition_procedures import (
    AdditionMethod, ColumnAdditionExecution, DirectAdditionRetrieval,
    NearDoubleAdditionExecution, addition_method_candidates,
)
from .fluency import (
    ArithmeticFluencyProfile,
    ArithmeticPatternKey,
    ArithmeticPatternKind,
    EstimatedFallbackPattern,
    MeasuredPatternFluency,
    ProceduralOnlyPattern,
)
from .strategy_catalogue import ArithmeticDigitPosition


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


@dataclass(frozen=True, slots=True)
class PlaceValueGroupRecognition:
    """Recognize two source addends that are one digit at the same non-units place."""

    left_identity: SumAddendIdentity
    right_identity: SumAddendIdentity
    left_value: int
    right_value: int
    place: ArithmeticDigitPosition

    def __post_init__(self) -> None:
        _validate_recognized_pair(
            self.left_identity, self.right_identity, self.left_value, self.right_value,
        )
        if not isinstance(self.place, ArithmeticDigitPosition):
            raise TypeError("place-value recognition requires an ArithmeticDigitPosition")
        if self.place.value == 0:
            raise ValueError("place-value grouping requires a non-units decimal place")
        scale = 10 ** self.place.value
        left_coefficient, left_remainder = divmod(self.left_value, scale)
        right_coefficient, right_remainder = divmod(self.right_value, scale)
        if left_remainder != 0 or right_remainder != 0:
            raise ValueError("place-value operands must have zero digits below the selected place")
        if not (1 <= left_coefficient <= 9 and 1 <= right_coefficient <= 9):
            raise ValueError(
                "place-value operands must each be exactly one nonzero digit at the selected place"
            )


SumPairRecognition: TypeAlias = (
    NoPairRecognition
    | ComplementToTenRecognition
    | DoubleRecognition
    | NearDoubleRecognition
    | PlaceValueGroupRecognition
)


class SumPatternKind(StrEnum):
    COMPLEMENT_TO_TEN = "complement_to_ten"
    DOUBLE = "double"
    NEAR_DOUBLE = "near_double"
    PLACE_VALUE_GROUP = "place_value_group"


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
                PlaceValueGroupRecognition,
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


@dataclass(frozen=True, slots=True)
class MultiPairRegroupingWitness:
    """One bounded reorganization that groups multiple disjoint original source pairs."""

    original_order: tuple[SumAddendIdentity, ...]
    evaluation_order: tuple[SumAddendIdentity, ...]
    selected_pairs: tuple[tuple[SumAddendIdentity, SumAddendIdentity], ...]

    def __post_init__(self) -> None:
        _validate_source_permutation(self.original_order, self.evaluation_order)
        _validate_disjoint_identity_pairs(self.selected_pairs, minimum_pairs=2)
        positions = {identity: index for index, identity in enumerate(self.original_order)}
        previous_left_position = -1
        for left_identity, right_identity in self.selected_pairs:
            if left_identity not in positions or right_identity not in positions:
                raise ValueError("multi-pair regrouping contains an unknown source identity")
            left_position = positions[left_identity]
            right_position = positions[right_identity]
            if left_position >= right_position:
                raise ValueError("multi-pair regrouping must preserve each pair's source order")
            if left_position <= previous_left_position:
                raise ValueError("multi-pair regrouping pairs must be in canonical source order")
            previous_left_position = left_position


SumReorganizationWitness: TypeAlias = (
    OriginalOrderEvaluation | PairRegroupingWitness | MultiPairRegroupingWitness
)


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


@dataclass(frozen=True, slots=True)
class MultiPairGroupingSelectionEvidence:
    """Selection evidence for one grouping of multiple disjoint source pairs."""

    pairs_examined: int
    recognized_pair_count: int
    groupings_examined: int
    selected_pairs: tuple[tuple[SumAddendIdentity, SumAddendIdentity], ...]

    def __post_init__(self) -> None:
        if type(self.pairs_examined) is not int or self.pairs_examined < 1:
            raise ValueError("multi-pair selection must examine at least one source pair")
        if type(self.recognized_pair_count) is not int or not (
            2 <= self.recognized_pair_count <= self.pairs_examined
        ):
            raise ValueError("multi-pair selection requires at least two recognized source pairs")
        if type(self.groupings_examined) is not int or not 1 <= self.groupings_examined <= 256:
            raise ValueError("multi-pair selection probe count must be between 1 and 256")
        _validate_disjoint_identity_pairs(self.selected_pairs, minimum_pairs=2)
        if len(self.selected_pairs) > self.recognized_pair_count:
            raise ValueError("multi-pair selection cannot select more pairs than were recognized")


SumSelectionEvidence: TypeAlias = (
    ExpressionOrderSelectionEvidence
    | PairGroupingSelectionEvidence
    | MultiPairGroupingSelectionEvidence
)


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
        if not isinstance(self.selection, get_args(SumSelectionEvidence)):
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
            selected_nodes = tuple(
                node for node in _sum_addition_nodes(self.root)
                if node.source_ids == self.reorganization.selected_pair
                and not isinstance(node.recognition, NoPairRecognition)
            )
            if len(selected_nodes) != 1:
                raise ValueError("regrouping witness must identify exactly one recognized pair node")
        elif isinstance(self.reorganization, MultiPairRegroupingWitness):
            if self.reorganization.original_order != original_ids:
                raise ValueError("multi-pair regrouping witness does not match the source order")
            if not isinstance(self.selection, MultiPairGroupingSelectionEvidence):
                raise ValueError("multi-pair regrouping requires multi-pair selection evidence")
            if self.selection.selected_pairs != self.reorganization.selected_pairs:
                raise ValueError("multi-pair selection and regrouping witnesses disagree")
            recognized_pairs = tuple(
                node.source_ids
                for node in _sum_addition_nodes(self.root)
                if not isinstance(node.recognition, NoPairRecognition)
            )
            if recognized_pairs != self.reorganization.selected_pairs:
                raise ValueError(
                    "multi-pair regrouping witness must identify every recognized source-pair node"
                )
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


@dataclass(frozen=True, slots=True)
class TriangularSequenceRecognition:
    """Evidence that identified addends are exactly a permutation of 1..n."""

    pattern_key: ArithmeticPatternKey
    source_addends: tuple[SumAddend, ...]
    fluency: MeasuredPatternFluency | EstimatedFallbackPattern

    def __post_init__(self) -> None:
        if not isinstance(self.pattern_key, ArithmeticPatternKey):
            raise TypeError("triangular recognition requires an ArithmeticPatternKey")
        if self.pattern_key.kind is not ArithmeticPatternKind.TRIANGULAR_SEQUENCE:
            raise ValueError("triangular recognition requires the triangular-sequence pattern")
        if not isinstance(self.source_addends, tuple) or len(self.source_addends) < 3:
            raise ValueError("triangular recognition requires at least three source addends")
        if any(not isinstance(item, SumAddend) for item in self.source_addends):
            raise TypeError("triangular recognition requires identified SumAddend values")
        identities = tuple(item.identity for item in self.source_addends)
        if len(set(identities)) != len(identities):
            raise ValueError("triangular recognition requires unique source identities")
        expected_values = tuple(range(1, len(self.source_addends) + 1))
        if tuple(sorted(item.value for item in self.source_addends)) != expected_values:
            raise ValueError("triangular recognition requires an exact permutation of 1..n")
        if self.pattern_key.sequence_length != len(self.source_addends):
            raise ValueError("triangular pattern length does not match the source sequence")
        if not isinstance(self.fluency, (MeasuredPatternFluency, EstimatedFallbackPattern)):
            raise TypeError("triangular recognition requires measured or estimated pattern fluency")
        if self.fluency.key != self.pattern_key:
            raise ValueError("triangular fluency evidence does not match the recognized pattern")

    @property
    def source_order(self) -> tuple[SumAddendIdentity, ...]:
        return tuple(item.identity for item in self.source_addends)


@dataclass(frozen=True, slots=True)
class TriangularFormulaExecution:
    """Exact execution witness for T(n)=n(n+1)/2 over the recognized sources."""

    sequence_length: int
    source_order: tuple[SumAddendIdentity, ...]
    successor: int
    product: int
    result: int

    def __post_init__(self) -> None:
        if type(self.sequence_length) is not int or self.sequence_length < 3:
            raise ValueError("triangular formula length must be at least three")
        if not isinstance(self.source_order, tuple) or any(
            not isinstance(item, SumAddendIdentity) for item in self.source_order
        ):
            raise TypeError("triangular formula execution requires an immutable source order")
        if len(self.source_order) != self.sequence_length:
            raise ValueError("triangular formula source order must contain exactly n identities")
        if len(set(self.source_order)) != len(self.source_order):
            raise ValueError("triangular formula source identities must be unique")
        if type(self.successor) is not int or self.successor != self.sequence_length + 1:
            raise ValueError("triangular formula successor must be n+1")
        expected_product = self.sequence_length * self.successor
        if type(self.product) is not int or self.product != expected_product:
            raise ValueError("triangular formula product must equal n(n+1)")
        if type(self.result) is not int or self.result != self.product // 2:
            raise ValueError("triangular formula result must equal n(n+1)/2")

    @property
    def source_ids(self) -> tuple[SumAddendIdentity, ...]:
        return self.source_order

    @property
    def value(self) -> int:
        return self.result


@dataclass(frozen=True, slots=True)
class TriangularPatternSelectionEvidence:
    """Auditable choice of the triangular route from generated sum strategies."""

    pattern_key: ArithmeticPatternKey
    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool

    def __post_init__(self) -> None:
        if not isinstance(self.pattern_key, ArithmeticPatternKey):
            raise TypeError("triangular strategy selection requires an ArithmeticPatternKey")
        if self.pattern_key.kind is not ArithmeticPatternKind.TRIANGULAR_SEQUENCE:
            raise ValueError("triangular strategy selection requires a triangular pattern key")
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("triangular selection requires at least one generated candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("triangular selection requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("triangular candidate completeness must be boolean")


@dataclass(frozen=True, slots=True)
class TriangularFormulaStrategyPlan:
    """A pattern-recognition route with separate formula-execution evidence."""

    strategy_id: str
    source_addends: tuple[SumAddend, ...]
    recognition: TriangularSequenceRecognition
    execution: TriangularFormulaExecution
    selection: TriangularPatternSelectionEvidence

    def __post_init__(self) -> None:
        if not isinstance(self.strategy_id, str) or not self.strategy_id.strip():
            raise ValueError("triangular strategy identity must not be empty")
        if not isinstance(self.source_addends, tuple) or len(self.source_addends) < 3:
            raise ValueError("triangular strategy requires at least three immutable source addends")
        if any(not isinstance(item, SumAddend) for item in self.source_addends):
            raise TypeError("triangular strategy source terms must be SumAddend values")
        identities = tuple(item.identity for item in self.source_addends)
        if len(set(identities)) != len(identities):
            raise ValueError("triangular strategy source identities must be unique")
        if not isinstance(self.recognition, TriangularSequenceRecognition):
            raise TypeError("triangular strategy requires sequence-recognition evidence")
        if self.recognition.source_addends != self.source_addends:
            raise ValueError("triangular recognition does not describe the strategy's source addends")
        if not isinstance(self.execution, TriangularFormulaExecution):
            raise TypeError("triangular strategy requires a formula-execution witness")
        if self.execution.sequence_length != len(self.source_addends):
            raise ValueError("triangular formula length does not match the source addends")
        if self.execution.source_order != identities:
            raise ValueError("triangular formula execution does not preserve source identity/order")
        if self.execution.result != sum(item.value for item in self.source_addends):
            raise ValueError("triangular formula does not preserve the exact source sum")
        if not isinstance(self.selection, TriangularPatternSelectionEvidence):
            raise TypeError("triangular strategy requires pattern-selection evidence")
        if self.selection.pattern_key != self.recognition.pattern_key:
            raise ValueError("triangular selection does not match its recognition evidence")
        if self.selection.selected_strategy_id != self.strategy_id:
            raise ValueError("triangular selection names a different selected strategy")

    @property
    def result(self) -> int:
        return self.execution.result


SumStrategyCandidate: TypeAlias = SumStrategyPlan | TriangularFormulaStrategyPlan


def recognize_triangular_sequence(
    addends: tuple[SumAddend, ...],
    profile: ArithmeticFluencyProfile,
) -> TriangularSequenceRecognition | None:
    """Recognize an exact 1..n permutation only when the profile permits retrieval."""
    if not isinstance(addends, tuple):
        raise TypeError("triangular recognition requires immutable source addends")
    if any(not isinstance(item, SumAddend) for item in addends):
        raise TypeError("triangular recognition accepts only SumAddend values")
    if not isinstance(profile, ArithmeticFluencyProfile):
        raise TypeError("triangular recognition requires an ArithmeticFluencyProfile")
    sequence_length = len(addends)
    if sequence_length < 3:
        return None
    expected_values = tuple(range(1, sequence_length + 1))
    if tuple(sorted(item.value for item in addends)) != expected_values:
        return None
    pattern_key = ArithmeticPatternKey(
        ArithmeticPatternKind.TRIANGULAR_SEQUENCE,
        sequence_length,
    )
    fluency = profile.lookup_pattern(pattern_key)
    if isinstance(fluency, ProceduralOnlyPattern):
        return None
    return TriangularSequenceRecognition(pattern_key, addends, fluency)


class SumStrategyTruncationReason(StrEnum):
    ADDEND_LIMIT = "addend_limit"
    PAIR_PROBE_LIMIT = "pair_probe_limit"
    CANDIDATE_LIMIT = "candidate_limit"
    MULTI_PAIR_PROBE_LIMIT = "multi_pair_probe_limit"


@dataclass(frozen=True, slots=True)
class SumStrategyLimits:
    """Deterministic budgets for pair recognition and procedure combinations."""

    max_pair_probes: int = 256
    max_candidates: int = 256
    max_addends: int = 64
    max_multi_pair_probes: int = 256

    def __post_init__(self) -> None:
        if type(self.max_pair_probes) is not int or self.max_pair_probes < 1:
            raise ValueError("sum pair-probe limit must be positive")
        if type(self.max_candidates) is not int or self.max_candidates < 1:
            raise ValueError("sum candidate limit must be positive")
        if type(self.max_addends) is not int or self.max_addends < 2:
            raise ValueError("sum addend limit must be at least two")
        if (
            type(self.max_multi_pair_probes) is not int
            or not 1 <= self.max_multi_pair_probes <= 256
        ):
            raise ValueError("multi-pair grouping probe limit must be between 1 and 256")


@dataclass(frozen=True, slots=True)
class SumStrategyGenerationComplete:
    candidates: tuple[SumStrategyCandidate, ...]
    pairs_examined: int
    multi_pair_groupings_examined: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple) or not self.candidates:
            raise ValueError("complete sum-strategy generation requires at least one candidate")
        if any(not isinstance(item, (SumStrategyPlan, TriangularFormulaStrategyPlan)) for item in self.candidates):
            raise TypeError("complete sum-strategy generation contains an invalid candidate")
        identities = tuple(item.strategy_id for item in self.candidates)
        if len(set(identities)) != len(identities):
            raise ValueError("sum-strategy generation contains duplicate strategy identities")
        for item in self.candidates:
            if isinstance(item, TriangularFormulaStrategyPlan):
                if item.selection.candidate_count != len(self.candidates):
                    raise ValueError("triangular selection candidate count must match the generated set")
                if not item.selection.candidate_generation_complete:
                    raise ValueError("complete generation cannot contain incomplete triangular selection evidence")
        if type(self.pairs_examined) is not int or self.pairs_examined < 0:
            raise ValueError("sum pair-probe count must be non-negative")
        _validate_multi_pair_grouping_probe_count(self.multi_pair_groupings_examined)
        _validate_generation_multi_pair_evidence(
            self.candidates, self.multi_pair_groupings_examined,
        )


@dataclass(frozen=True, slots=True)
class SumStrategyGenerationTruncated:
    candidates: tuple[SumStrategyCandidate, ...]
    pairs_examined: int
    reasons: tuple[SumStrategyTruncationReason, ...]
    multi_pair_groupings_examined: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple):
            raise TypeError("truncated sum-strategy candidates must be immutable")
        if any(not isinstance(item, (SumStrategyPlan, TriangularFormulaStrategyPlan)) for item in self.candidates):
            raise TypeError("truncated sum-strategy generation contains an invalid candidate")
        identities = tuple(item.strategy_id for item in self.candidates)
        if len(set(identities)) != len(identities):
            raise ValueError("sum-strategy generation contains duplicate strategy identities")
        for item in self.candidates:
            if isinstance(item, TriangularFormulaStrategyPlan):
                if item.selection.candidate_count != len(self.candidates):
                    raise ValueError("triangular selection candidate count must match the generated set")
                if item.selection.candidate_generation_complete:
                    raise ValueError("truncated generation cannot contain complete triangular selection evidence")
        if type(self.pairs_examined) is not int or self.pairs_examined < 0:
            raise ValueError("sum pair-probe count must be non-negative")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("truncated sum-strategy generation must name its truncation reason")
        if any(not isinstance(reason, SumStrategyTruncationReason) for reason in self.reasons):
            raise TypeError("sum-strategy truncation reasons must be typed")
        _validate_multi_pair_grouping_probe_count(self.multi_pair_groupings_examined)
        _validate_generation_multi_pair_evidence(
            self.candidates, self.multi_pair_groupings_examined,
        )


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


@dataclass(frozen=True, slots=True)
class _RecognizedSourcePair:
    """A recognized pair whose ordered indices refer to the original source tuple."""

    left_index: int
    right_index: int
    recognition: (
        ComplementToTenRecognition
        | DoubleRecognition
        | NearDoubleRecognition
        | PlaceValueGroupRecognition
    )

    def __post_init__(self) -> None:
        if type(self.left_index) is not int or self.left_index < 0:
            raise ValueError("recognized source-pair left index must be non-negative")
        if type(self.right_index) is not int or self.right_index <= self.left_index:
            raise ValueError("recognized source-pair indices must be strictly ordered")
        if not isinstance(
            self.recognition,
            (
                ComplementToTenRecognition,
                DoubleRecognition,
                NearDoubleRecognition,
                PlaceValueGroupRecognition,
            ),
        ):
            raise TypeError("recognized source pair requires positive typed recognition evidence")


def _enumerate_disjoint_pair_groupings(
    matches: tuple[_RecognizedSourcePair, ...],
    max_probes: int,
) -> tuple[tuple[tuple[_RecognizedSourcePair, ...], ...], int, bool]:
    """Enumerate pair combinations, never source-term permutations, under a hard probe cap."""
    groupings: list[tuple[_RecognizedSourcePair, ...]] = []
    selected: list[_RecognizedSourcePair] = []
    used_indices: set[int] = set()
    groupings_examined = 0
    probe_limit_exceeded = False

    def visit(start: int) -> None:
        nonlocal groupings_examined, probe_limit_exceeded
        for match_index in range(start, len(matches)):
            match = matches[match_index]
            if match.left_index in used_indices or match.right_index in used_indices:
                continue
            selected.append(match)
            used_indices.add(match.left_index)
            used_indices.add(match.right_index)
            if len(selected) >= 2:
                if groupings_examined >= max_probes:
                    probe_limit_exceeded = True
                    used_indices.remove(match.left_index)
                    used_indices.remove(match.right_index)
                    selected.pop()
                    return
                groupings_examined += 1
                groupings.append(tuple(selected))
            visit(match_index + 1)
            used_indices.remove(match.left_index)
            used_indices.remove(match.right_index)
            selected.pop()
            if probe_limit_exceeded:
                return

    visit(0)
    return tuple(groupings), groupings_examined, probe_limit_exceeded


def _multi_pair_grouping_blueprint(
    addends: tuple[SumAddend, ...],
    grouping: tuple[_RecognizedSourcePair, ...],
) -> tuple[_SumBlueprint, tuple[tuple[SumAddendIdentity, SumAddendIdentity], ...]]:
    pair_by_left_index = {match.left_index: match for match in grouping}
    paired_right_indices = {match.right_index for match in grouping}
    pieces: list[_SumBlueprint] = []
    selected_pairs: list[tuple[SumAddendIdentity, SumAddendIdentity]] = []
    for index, addend in enumerate(addends):
        match = pair_by_left_index.get(index)
        if match is not None:
            right_addend = addends[match.right_index]
            pieces.append(_SumAdditionBlueprint(
                _SumLeafBlueprint(addend),
                _SumLeafBlueprint(right_addend),
                match.recognition,
            ))
            selected_pairs.append((addend.identity, right_addend.identity))
        elif index not in paired_right_indices:
            pieces.append(_SumLeafBlueprint(addend))
    if len(pieces) < 2:
        raise ValueError("multi-pair grouping must leave at least two grouped source pieces")
    return _left_fold_blueprint(tuple(pieces)), tuple(selected_pairs)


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
    if len(addends) > limits.max_addends:
        return SumStrategyGenerationTruncated(
            (),
            0,
            (SumStrategyTruncationReason.ADDEND_LIMIT,),
        )

    total_pairs = len(addends) * (len(addends) - 1) // 2
    matches: list[_RecognizedSourcePair] = []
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
                matches.append(_RecognizedSourcePair(
                    left_index, right_index, recognition,
                ))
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
    for match in matches:
        left_index, right_index = match.left_index, match.right_index
        pair = _SumAdditionBlueprint(
            _SumLeafBlueprint(addends[left_index]),
            _SumLeafBlueprint(addends[right_index]),
            match.recognition,
        )
        pieces: list[_SumBlueprint] = []
        for index, addend in enumerate(addends):
            if index == left_index:
                pieces.append(pair)
            elif index != right_index:
                pieces.append(_SumLeafBlueprint(addend))
        grouped_root = pieces[0] if len(pieces) == 1 else _left_fold_blueprint(tuple(pieces))
        pair_ids = (addends[left_index].identity, addends[right_index].identity)
        blueprints.append((
            grouped_root,
            PairGroupingSelectionEvidence(pairs_examined, len(matches), pair_ids),
            PairRegroupingWitness(original_order, _blueprint_order(grouped_root), pair_ids),
        ))

    multi_pair_groupings, multi_pair_groupings_examined, multi_pair_probe_limit_exceeded = (
        _enumerate_disjoint_pair_groupings(tuple(matches), limits.max_multi_pair_probes)
    )
    for grouping in multi_pair_groupings:
        grouped_root, selected_pairs = _multi_pair_grouping_blueprint(addends, grouping)
        blueprints.append((
            grouped_root,
            MultiPairGroupingSelectionEvidence(
                pairs_examined,
                len(matches),
                multi_pair_groupings_examined,
                selected_pairs,
            ),
            MultiPairRegroupingWitness(
                original_order,
                _blueprint_order(grouped_root),
                selected_pairs,
            ),
        ))

    triangular_recognition = recognize_triangular_sequence(addends, profile)
    candidates: list[SumStrategyCandidate] = []
    candidate_budget_exhausted = False
    regular_candidate_limit = limits.max_candidates - int(triangular_recognition is not None)
    for blueprint, selection, reorganization in blueprints:
        for root in _expand_sum_blueprint(blueprint, profile):
            if len(candidates) >= regular_candidate_limit:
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
    if multi_pair_probe_limit_exceeded:
        reasons.append(SumStrategyTruncationReason.MULTI_PAIR_PROBE_LIMIT)
    if candidate_budget_exhausted:
        reasons.append(SumStrategyTruncationReason.CANDIDATE_LIMIT)

    if triangular_recognition is not None:
        sequence_length = len(addends)
        strategy_id = (
            f"triangular-formula:{sequence_length}:"
            f"{tuple(identity.value for identity in identities)!r}"
        )
        execution = TriangularFormulaExecution(
            sequence_length,
            identities,
            sequence_length + 1,
            sequence_length * (sequence_length + 1),
            sequence_length * (sequence_length + 1) // 2,
        )
        triangular_selection = TriangularPatternSelectionEvidence(
            triangular_recognition.pattern_key,
            len(candidates) + 1,
            strategy_id,
            not reasons,
        )
        candidates.append(TriangularFormulaStrategyPlan(
            strategy_id,
            addends,
            triangular_recognition,
            execution,
            triangular_selection,
        ))
    if reasons:
        return SumStrategyGenerationTruncated(
            tuple(candidates),
            pairs_examined,
            tuple(reasons),
            multi_pair_groupings_examined,
        )
    return SumStrategyGenerationComplete(
        tuple(candidates),
        pairs_examined,
        multi_pair_groupings_examined,
    )



def _validate_disjoint_identity_pairs(
    selected_pairs: tuple[tuple[SumAddendIdentity, SumAddendIdentity], ...],
    *,
    minimum_pairs: int,
) -> None:
    if not isinstance(selected_pairs, tuple) or len(selected_pairs) < minimum_pairs:
        raise ValueError("multi-pair evidence requires enough immutable source pairs")
    used_identities: set[SumAddendIdentity] = set()
    for pair in selected_pairs:
        if (
            not isinstance(pair, tuple)
            or len(pair) != 2
            or any(not isinstance(identity, SumAddendIdentity) for identity in pair)
        ):
            raise TypeError("multi-pair evidence requires ordered pairs of source identities")
        left_identity, right_identity = pair
        if left_identity == right_identity:
            raise ValueError("multi-pair evidence cannot pair a source term with itself")
        if left_identity in used_identities or right_identity in used_identities:
            raise ValueError("multi-pair evidence must contain disjoint source pairs")
        used_identities.add(left_identity)
        used_identities.add(right_identity)


def _validate_multi_pair_grouping_probe_count(value: int) -> None:
    if type(value) is not int or not 0 <= value <= 256:
        raise ValueError("multi-pair grouping probe count must be between zero and 256")


def _validate_generation_multi_pair_evidence(
    candidates: tuple[SumStrategyCandidate, ...],
    groupings_examined: int,
) -> None:
    for candidate in candidates:
        if isinstance(candidate, SumStrategyPlan) and isinstance(
            candidate.reorganization, MultiPairRegroupingWitness,
        ):
            if not isinstance(candidate.selection, MultiPairGroupingSelectionEvidence):
                raise ValueError("multi-pair candidate must retain multi-pair selection evidence")
            if candidate.selection.groupings_examined != groupings_examined:
                raise ValueError("multi-pair selection must retain the generation probe count")


def _sum_addition_nodes(root: SumEvaluationNode) -> Iterator[SumAdditionNode]:
    if isinstance(root, SumAddendLeaf):
        return
    yield from _sum_addition_nodes(root.left)
    yield from _sum_addition_nodes(root.right)
    yield root


def _recognize_sum_pair(left: SumAddend, right: SumAddend) -> SumPairRecognition:
    if left.value == right.value:
        return DoubleRecognition(left.identity, right.identity, left.value, right.value)
    if left.value % 10 + right.value % 10 == 10:
        return ComplementToTenRecognition(
            left.identity, right.identity, left.value, right.value,
        )
    if abs(left.value - right.value) == 1:
        return NearDoubleRecognition(left.identity, right.identity, left.value, right.value)
    place_recognition = _recognize_place_value_group(left, right)
    return place_recognition if place_recognition is not None else NoPairRecognition()


def _recognize_place_value_group(
    left: SumAddend,
    right: SumAddend,
) -> PlaceValueGroupRecognition | None:
    """Find a non-units place at which both operands are one-digit values."""
    for place_value in range(1, 64):
        scale = 10 ** place_value
        left_coefficient, left_remainder = divmod(left.value, scale)
        right_coefficient, right_remainder = divmod(right.value, scale)
        if (
            left_remainder == 0
            and right_remainder == 0
            and 1 <= left_coefficient <= 9
            and 1 <= right_coefficient <= 9
        ):
            return PlaceValueGroupRecognition(
                left.identity,
                right.identity,
                left.value,
                right.value,
                ArithmeticDigitPosition(place_value),
            )
    return None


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
    for left in _expand_sum_blueprint(blueprint.left, profile):
        for right in _expand_sum_blueprint(blueprint.right, profile):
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
    """Identify a candidate by its source-aware tree, not only its method labels."""
    tree_identity = _sum_tree_identity(root)
    if isinstance(reorganization, OriginalOrderEvaluation):
        return f"expression-order:{tree_identity}"
    if isinstance(reorganization, MultiPairRegroupingWitness):
        return f"multi-pair-grouping:{reorganization.selected_pairs!r}:{tree_identity}"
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
    elif isinstance(pair_node.recognition, PlaceValueGroupRecognition):
        pattern = SumPatternKind.PLACE_VALUE_GROUP.value
    return (
        f"{pattern}:{pair[0].value!r}+{pair[1].value!r}:"
        f"{tree_identity}"
    )


def _sum_tree_identity(node: SumEvaluationNode) -> str:
    """Render a collision-free structural identity from typed source evidence."""
    if isinstance(node, SumAddendLeaf):
        return f"leaf({node.addend.identity.value!r})"
    recognition = type(node.recognition).__name__
    method = _addition_method_identity(node.method)
    return (
        f"node[{recognition}|{method}]("
        f"{_sum_tree_identity(node.left)},"
        f"{_sum_tree_identity(node.right)})"
    )


def _addition_method_identity(method: AdditionMethod) -> str:
    """Retain the complete nested method choice in a deterministic candidate id."""
    if isinstance(method, DirectAdditionRetrieval):
        return f"direct({method.left_operand},{method.right_operand})"
    if isinstance(method, ColumnAdditionExecution):
        return f"column({method.left_operand},{method.right_operand})"
    if isinstance(method, NearDoubleAdditionExecution):
        return (
            f"near-double("
            f"{_addition_method_identity(method.doubling)},"
            f"{_addition_method_identity(method.increment)})"
        )
    raise TypeError("unknown addition method in sum strategy identity")


def _evaluation_order(
    witness: SumReorganizationWitness,
) -> tuple[SumAddendIdentity, ...]:
    if isinstance(witness, OriginalOrderEvaluation):
        return witness.source_order
    if isinstance(witness, (PairRegroupingWitness, MultiPairRegroupingWitness)):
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


