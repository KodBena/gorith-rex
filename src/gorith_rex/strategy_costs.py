"""Strategy-specific human-cost contracts and auditable cost breakdowns."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, TypeAlias

from .addition_procedures import (
    AdditionMethod, BasicAdditionMethod, ColumnAdditionExecution,
    DirectAdditionRetrieval, NearDoubleAdditionExecution, RetrievableFactFluency,
)
from .costs import Cost
from .fluency import (
    ColumnAdditionTrace, EstimatedFallbackFact, FactFluencyLookup,
    MeasuredFactFluency, ProceduralOnlyFact,
)
from .multiplication_procedures import (
    DirectMultiplicationRetrieval, IdentityProductProcedure, MultiplicationProcedure,
    MultiplicationProcedureCandidate, MultiplicationGenerationComplete,
    MultiplicationGenerationTruncated, MultiplicationGenerationResult,
    MultiplicationTruncationReason, ProductDoublingDerivation, ProductDoublingRecognition,
    ProductPlusFactorDerivation, ProductPlusFactorRecognition,
    RepeatedAdditionMultiplication, RepeatedAdditionRecognition, ZeroProductProcedure,
    ZeroProductRecognition, IdentityProductRecognition, NoPatternRecognition,
)
from .sum_strategies import (
    ComplementToTenRecognition, DoubleRecognition, NearDoubleRecognition,
    ExpressionOrderSelectionEvidence, PairGroupingSelectionEvidence,
    PairRegroupingWitness, OriginalOrderEvaluation, SumAdditionNode,
    SumEvaluationNode, SumPairRecognition, SumStrategyGenerationComplete,
    SumStrategyGenerationTruncated, SumStrategyGenerationResult, SumStrategyCandidate,
    SumStrategyPlan, TriangularFormulaStrategyPlan, TriangularFormulaExecution,
    TriangularSequenceRecognition, TriangularPatternSelectionEvidence,
    SumStrategyTruncationReason, NoPairRecognition, SumAddendLeaf, _sum_addition_nodes,
)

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
    | TriangularPatternSelectionEvidence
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

    def formula_execution_cost(self, execution: TriangularFormulaExecution) -> Cost: ...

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
    | TriangularSequenceRecognition
)


@dataclass(frozen=True, slots=True)
class CostedSumStrategy:
    strategy: SumStrategyCandidate
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.strategy, (SumStrategyPlan, TriangularFormulaStrategyPlan)):
            raise TypeError("costed sum strategy requires a supported sum strategy plan")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed sum strategy requires an ArithmeticStrategyCostBreakdown")


@dataclass(frozen=True, slots=True)
class SumStrategyRankingComplete:
    ranked: tuple[CostedSumStrategy, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple) or not self.ranked:
            raise ValueError("complete sum-strategy ranking requires at least one candidate")
        if any(not isinstance(item, CostedSumStrategy) for item in self.ranked):
            raise TypeError("sum-strategy ranking contains an invalid item")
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
        if any(not isinstance(item, CostedSumStrategy) for item in self.ranked):
            raise TypeError("incomplete sum-strategy ranking contains an invalid item")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("incomplete sum-strategy ranking must preserve truncation reasons")
        if any(not isinstance(reason, SumStrategyTruncationReason) for reason in self.reasons):
            raise TypeError("incomplete sum-strategy ranking reasons must be typed")
        _require_sorted_costs(tuple(
            (item.strategy.strategy_id, item.breakdown.total) for item in self.ranked
        ))


SumStrategyRanking: TypeAlias = SumStrategyRankingComplete | SumStrategyRankingIncomplete


@dataclass(frozen=True, slots=True)
class CostedMultiplicationProcedure:
    candidate: MultiplicationProcedureCandidate
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, MultiplicationProcedureCandidate):
            raise TypeError("costed multiplication procedure requires a typed candidate")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed multiplication procedure requires a cost breakdown")


@dataclass(frozen=True, slots=True)
class MultiplicationStrategyRankingComplete:
    ranked: tuple[CostedMultiplicationProcedure, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple) or not self.ranked:
            raise ValueError("complete multiplication ranking requires at least one candidate")
        if any(not isinstance(item, CostedMultiplicationProcedure) for item in self.ranked):
            raise TypeError("multiplication ranking contains an invalid item")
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
        if any(not isinstance(item, CostedMultiplicationProcedure) for item in self.ranked):
            raise TypeError("incomplete multiplication ranking contains an invalid item")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("incomplete multiplication ranking must preserve truncation reasons")
        if any(not isinstance(reason, MultiplicationTruncationReason) for reason in self.reasons):
            raise TypeError("incomplete multiplication ranking reasons must be typed")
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
            CostedSumStrategy(plan, _price_sum_strategy(plan, cost_model))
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
    if not candidates:
        if isinstance(generation, MultiplicationGenerationTruncated):
            return MultiplicationStrategyRankingIncomplete((), generation.reasons)
        raise ValueError("complete multiplication generation unexpectedly has no candidates")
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
    strategy: SumStrategyCandidate,
    cost_model: ArithmeticStrategyCostModel,
) -> ArithmeticStrategyCostBreakdown:
    if isinstance(strategy, TriangularFormulaStrategyPlan):
        return ArithmeticStrategyCostBreakdown(
            cost_model.retrieval_cost(()),
            cost_model.formula_execution_cost(strategy.execution),
            cost_model.recognition_cost((strategy.recognition,)),
            cost_model.selection_cost(strategy.selection),
            cost_model.reorganization_cost(NoReorganization()),
            cost_model.working_memory_cost(WorkingMemoryFootprint(2, 1)),
        )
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
    addition_nodes = tuple(_sum_addition_nodes(root))
    # The root result is the requested answer, not a retained intermediate.
    return WorkingMemoryFootprint(
        distinct_intermediate_count=max(0, len(set(addition_nodes)) - 1),
        peak_live_intermediate_count=_peak_live_sum_intermediates(root, is_root=True),
    )


def _peak_live_sum_intermediates(
    node: SumEvaluationNode,
    *,
    is_root: bool,
) -> int:
    if isinstance(node, SumAddendLeaf):
        return 0
    left_peak = _peak_live_sum_intermediates(node.left, is_root=False)
    right_peak = _peak_live_sum_intermediates(node.right, is_root=False)
    left_result_live = int(isinstance(node.left, SumAdditionNode))
    peak_during_children = max(left_peak, left_result_live + right_peak)
    return max(peak_during_children, int(not is_root))



def _multiplication_working_memory_footprint(
    procedure: MultiplicationProcedure,
) -> WorkingMemoryFootprint:
    if isinstance(procedure, DirectMultiplicationRetrieval):
        return WorkingMemoryFootprint(0, 0)
    if isinstance(procedure, (ProductPlusFactorDerivation, ProductDoublingDerivation)):
        return WorkingMemoryFootprint(1, 1)
    if isinstance(procedure, RepeatedAdditionMultiplication):
        retained_partials = max(0, len(procedure.additions) - 1)
        return WorkingMemoryFootprint(retained_partials, int(retained_partials > 0))
    if isinstance(procedure, (ZeroProductProcedure, IdentityProductProcedure)):
        return WorkingMemoryFootprint(0, 0)
    raise TypeError("unknown multiplication procedure")



def _validate_strategy_cost_model(cost_model: ArithmeticStrategyCostModel) -> None:
    required = (
        "retrieval_cost", "procedure_execution_cost", "formula_execution_cost",
        "recognition_cost", "selection_cost", "reorganization_cost", "working_memory_cost",
    )
    if not isinstance(cost_model.identity, str) or not cost_model.identity.strip():
        raise ValueError("arithmetic strategy cost model identity must not be empty")
    if any(not callable(getattr(cost_model, name, None)) for name in required):
        raise TypeError("arithmetic strategy cost model does not implement its full typed contract")


def _require_sorted_costs(items: tuple[tuple[str, Cost], ...]) -> None:
    expected = tuple(sorted(items, key=lambda item: (item[1].amount, item[0])))
    if items != expected:
        raise ValueError("strategy ranking must be sorted by total cost and stable identity")
