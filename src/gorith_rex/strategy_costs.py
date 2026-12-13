"""Strategy-specific human-cost contracts and auditable cost breakdowns."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, TypeAlias

from .addition_procedures import (
    AdditionMethod, BasicAdditionMethod, ColumnAdditionExecution,
    DirectAdditionRetrieval, NearDoubleAdditionExecution, RetrievableFactFluency,
)
from .costs import Cost
from .domain import Difference, ExactQuotient, Expression, IntegerLiteral, Product, Sum
from .strategy_catalogue import (
    ArithmeticProcedureExecutionWitness,
    ArithmeticStrategyCandidate,
    ArithmeticStrategyRuleRef,
)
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
    MultiPairGroupingSelectionEvidence, PairRegroupingWitness,
    MultiPairRegroupingWitness, OriginalOrderEvaluation, SumAdditionNode,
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


StrategySelectionDetail: TypeAlias = (
    ExpressionOrderSelectionEvidence
    | PairGroupingSelectionEvidence
    | MultiPairGroupingSelectionEvidence
    | MultiplicationChoiceSelectionEvidence
    | TriangularPatternSelectionEvidence
    | ArithmeticStrategyRuleRef
)


@dataclass(frozen=True, slots=True)
class TerminalStrategyChoiceEvidence:
    """One selection event over all terminal candidates for this source operation."""

    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool
    source_evidence: StrategySelectionDetail

    def __post_init__(self) -> None:
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("terminal strategy choice requires at least one candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("terminal strategy choice requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("terminal candidate completeness must be boolean")
        if not isinstance(self.source_evidence, (
            ExpressionOrderSelectionEvidence,
            PairGroupingSelectionEvidence,
            MultiPairGroupingSelectionEvidence,
            MultiplicationChoiceSelectionEvidence,
            TriangularPatternSelectionEvidence,
            ArithmeticStrategyRuleRef,
        )):
            raise TypeError("terminal strategy choice requires typed source selection evidence")


StrategySelectionEvidence: TypeAlias = StrategySelectionDetail | TerminalStrategyChoiceEvidence


@dataclass(frozen=True, slots=True)
class NoReorganization:
    """The arithmetic procedure does not reorder source addends."""


StrategyReorganizationEvidence: TypeAlias = (
    NoReorganization
    | OriginalOrderEvaluation
    | PairRegroupingWitness
    | MultiPairRegroupingWitness
)


@dataclass(frozen=True, slots=True)
class WorkingMemoryFootprint:
    """One bounded candidate strategy tree's intermediates; not plan-wide EvaluationPlan liveness."""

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


@dataclass(frozen=True, slots=True)
class ArithmeticRuleRecognition:
    """Recognition/candidate evidence for one admitted user-authored procedure."""

    witness: ArithmeticProcedureExecutionWitness

    def __post_init__(self) -> None:
        if not isinstance(self.witness, ArithmeticProcedureExecutionWitness):
            raise TypeError("arithmetic-rule recognition requires a verified execution witness")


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

    def declarative_rule_execution_cost(
        self,
        witness: ArithmeticProcedureExecutionWitness,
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
    | TriangularSequenceRecognition
    | ArithmeticRuleRecognition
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
class CostedDeclarativeArithmeticStrategy:
    candidate: ArithmeticStrategyCandidate
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, ArithmeticStrategyCandidate):
            raise TypeError("costed declarative strategy requires a verified strategy candidate")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed declarative strategy requires a cost breakdown")

    @property
    def strategy_id(self) -> str:
        return self.candidate.strategy_id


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
            price_sum_strategy_candidate(plan, cost_model, plan.selection)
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
            price_multiplication_procedure_candidate(
                candidate,
                cost_model,
                MultiplicationChoiceSelectionEvidence(
                    len(candidates), candidate.strategy_id, is_complete,
                ),
            )
            for candidate in candidates
        ),
        key=lambda item: (item.breakdown.total.amount, item.candidate.strategy_id),
    ))
    if isinstance(generation, MultiplicationGenerationTruncated):
        return MultiplicationStrategyRankingIncomplete(ranked, generation.reasons)
    return MultiplicationStrategyRankingComplete(ranked)


def price_sum_strategy_candidate(
    strategy: SumStrategyCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> CostedSumStrategy:
    """Price one replayable sum plan with the terminal candidate-family choice."""
    if not isinstance(strategy, (SumStrategyPlan, TriangularFormulaStrategyPlan)):
        raise TypeError("sum strategy pricing requires a typed sum plan")
    _validate_strategy_cost_model(cost_model)
    return CostedSumStrategy(
        strategy,
        _price_sum_strategy(strategy, cost_model, selection_evidence),
    )


def price_multiplication_procedure_candidate(
    candidate: MultiplicationProcedureCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> CostedMultiplicationProcedure:
    """Price one exact multiplication route with the combined terminal selection."""
    if not isinstance(candidate, MultiplicationProcedureCandidate):
        raise TypeError("multiplication strategy pricing requires a typed candidate")
    _validate_strategy_cost_model(cost_model)
    return CostedMultiplicationProcedure(
        candidate,
        _price_multiplication_candidate(candidate, cost_model, selection_evidence),
    )


def price_declarative_arithmetic_strategy(
    candidate: ArithmeticStrategyCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> CostedDeclarativeArithmeticStrategy:
    """Price a Stage-0 candidate without treating its operations as fact retrieval."""
    if not isinstance(candidate, ArithmeticStrategyCandidate):
        raise TypeError("declarative strategy pricing requires a verified candidate")
    _validate_strategy_cost_model(cost_model)
    witness = candidate.witness
    return CostedDeclarativeArithmeticStrategy(
        candidate,
        ArithmeticStrategyCostBreakdown(
            cost_model.retrieval_cost(()),
            cost_model.declarative_rule_execution_cost(witness),
            cost_model.recognition_cost((ArithmeticRuleRecognition(witness),)),
            cost_model.selection_cost(selection_evidence),
            cost_model.reorganization_cost(NoReorganization()),
            cost_model.working_memory_cost(_procedure_working_memory_footprint(witness)),
        ),
    )


def _price_sum_strategy(
    strategy: SumStrategyCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> ArithmeticStrategyCostBreakdown:
    if isinstance(strategy, TriangularFormulaStrategyPlan):
        return ArithmeticStrategyCostBreakdown(
            cost_model.retrieval_cost(()),
            cost_model.formula_execution_cost(strategy.execution),
            cost_model.recognition_cost((strategy.recognition,)),
            cost_model.selection_cost(selection_evidence),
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
    return ArithmeticStrategyCostBreakdown(
        cost_model.retrieval_cost(tuple(retrieval)),
        cost_model.procedure_execution_cost(tuple(traces), tuple(procedural_only)),
        cost_model.recognition_cost(tuple(recognition)),
        cost_model.selection_cost(selection_evidence),
        cost_model.reorganization_cost(strategy.reorganization),
        cost_model.working_memory_cost(footprint),
    )


def _price_multiplication_candidate(
    candidate: MultiplicationProcedureCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection: StrategySelectionEvidence,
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



def _procedure_working_memory_footprint(
    witness: ArithmeticProcedureExecutionWitness,
) -> WorkingMemoryFootprint:
    """Derive intermediate count and peak liveness from the exact procedure tree."""
    return WorkingMemoryFootprint(
        distinct_intermediate_count=max(0, len(witness.operations) - 1),
        peak_live_intermediate_count=_peak_live_procedure_values(
            witness.expression, is_root=True,
        ),
    )


def _peak_live_procedure_values(
    expression: Expression,
    *,
    is_root: bool,
) -> int:
    """Evaluate the procedure tree left-to-right and count retained subresults."""
    if isinstance(expression, IntegerLiteral):
        return 0
    if isinstance(expression, Sum):
        accumulator_is_intermediate = not isinstance(expression.terms[0], IntegerLiteral)
        peak = _peak_live_procedure_values(expression.terms[0], is_root=False)
        for index, term in enumerate(expression.terms[1:], start=1):
            term_peak = _peak_live_procedure_values(term, is_root=False)
            peak = max(peak, int(accumulator_is_intermediate) + term_peak)
            is_last_operation = index == len(expression.terms) - 1
            accumulator_is_intermediate = not is_last_operation or not is_root
        return max(peak, int(not is_root))
    if isinstance(expression, Difference):
        left = expression.minuend
        right = expression.subtrahend
    elif isinstance(expression, Product):
        left = expression.left
        right = expression.right
    elif isinstance(expression, ExactQuotient):
        left = expression.numerator
        right = expression.denominator
    else:
        raise TypeError(
            f"unsupported expression in arithmetic procedure witness: {type(expression).__name__}"
        )
    left_peak = _peak_live_procedure_values(left, is_root=False)
    right_peak = _peak_live_procedure_values(right, is_root=False)
    left_result_live = int(not isinstance(left, IntegerLiteral))
    return max(left_peak, left_result_live + right_peak, int(not is_root))
    raise TypeError(
        f"unsupported expression in arithmetic procedure witness: {type(expression).__name__}"
    )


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
        "declarative_rule_execution_cost", "recognition_cost", "selection_cost",
        "reorganization_cost", "working_memory_cost",
    )
    if not isinstance(cost_model.identity, str) or not cost_model.identity.strip():
        raise ValueError("arithmetic strategy cost model identity must not be empty")
    if any(not callable(getattr(cost_model, name, None)) for name in required):
        raise TypeError("arithmetic strategy cost model does not implement its full typed contract")


def _require_sorted_costs(items: tuple[tuple[str, Cost], ...]) -> None:
    expected = tuple(sorted(items, key=lambda item: (item[1].amount, item[0])))
    if items != expected:
        raise ValueError("strategy ranking must be sorted by total cost and stable identity")
