from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from typing import assert_never

import pytest

import gorith_rex.terminal_evaluation as terminal_evaluation_module
from gorith_rex import (
    ArithmeticBindingName,
    AlwaysApplicable,
    ArithmeticFactKey,
    ArithmeticFactKind,
    ArithmeticFluencyProfile,
    ArithmeticFluencyProfileId,
    ArithmeticFluencyProfileVersion,
    ArithmeticIntegerDomain,
    ArithmeticOperationKind,
    ArithmeticPersonId,
    ArithmeticProcedureExecutionWitness,
    ArithmeticProcedureTemplate,
    ArithmeticSourcePattern,
    ArithmeticStrategyCatalogue,
    ArithmeticStrategyGenerationComplete,
    ArithmeticStrategyGenerationTruncated,
    CostedDeclarativeArithmeticStrategy,
    CostedDotProductTree,
    CostedMultiplicationProcedure,
    CostedProductTree,
    DotProductAdditionNode,
    DotProductNodeProcedureRefusal,
    DotProductOriginalOrderEvaluation,
    DotProductPairRegroupingWitness,
    DotProductTerm,
    DotProductTermLeaf,
    DotProductTreeGenerationComplete,
    DotProductTreeGenerationTruncated,
    DotProductTreeLimits,
    DotProductTreeTruncationReason,
    ProductNodeProcedureRefusal,
    CostedSumStrategy,
    ArithmeticStrategyCostModel,
    ArithmeticStrategyLimits,
    ArithmeticStrategyRepertoire,
    ArithmeticStrategyRule,
    ArithmeticStrategyRuleId,
    ArithmeticStrategyRuleVersion,
    ArithmeticTemplateApply,
    ArithmeticTemplateConstant,
    ArithmeticTemplateOperator,
    AxisId,
    BoundOperandReference,
    ColumnAdditionExecution,
    ColumnAdditionTrace,
    Cost,
    CostLocality,
    CostProfile,
    DecimalShift,
    DecimalShiftPlaces,
    Difference,
    DotProduct,
    IntegerLiteral,
    EstimatedFactFallbackPolicy,
    FactFallbackReason,
    FactFluencyEstimate,
    LatencyInterval,
    MeasuredFactFluency,
    MultiPairRegroupingWitness,
    MultiplicationGenerationTruncated,
    MultiplicationStrategyLimits,
    MultiplicationTruncationReason,
    ProductFactorIdentity,
    ProductOriginalOrderEvaluation,
    ProductPairRegroupingWitness,
    ProductTreeGenerationComplete,
    ProductTreeGenerationTruncated,
    ProductTreeLimits,
    ProductEvaluationNode,
    ShiftedVector,
    ProductFactorLeaf,
    ProductMultiplicationNode,
    NoReorganization,
    OperandDomainGuard,
    PatternFallbackReason,
    ProceduralOnlyFact,
    ProceduralOnlyFactFallbackPolicy,
    ProceduralOnlyPatternFallbackPolicy,
    Product,
    PrimitiveKind,
    PrimitiveOperation,
    ReliabilityInterval,
    Sum,
    SumAdditionNode,
    SumAddendLeaf,
    SumAddendIdentity,
    SumAddend,
    SumStrategyGenerationTruncated,
    SumStrategyLimits,
    SumStrategyPlan,
    SumStrategyTruncationReason,
    SumEvaluationNode,
    TriangularFormulaExecution,
    ProcedureAwareTerminalEvaluation,
    TerminalOperationPricing,
    TerminalPrimitiveFallback,
    TerminalStrategyChoiceEvidence,
    Vector,
    VectorComponent,
    VectorOperandSide,
    VectorSum,
    WorkingMemoryFootprint,
    default_catalogue,
    expression_cost,
    expression_operations,
    expression_value,
    default_evaluation_planner,
    load_default_cost_profile,
    optimize,
    optimize_best_first,
    ProcedureAwareCostModel,
)
from gorith_rex.addition_procedures import DirectAdditionRetrieval, RetrievableFactFluency
from gorith_rex.multiplication_procedures import (
    DirectMultiplicationRetrieval,
    ProductPlusFactorDerivation,
)
from gorith_rex.strategy_costs import (
    ArithmeticStrategyCostBreakdown,
    PatternRecognitionEvidence,
    StrategyReorganizationEvidence,
    StrategySelectionEvidence,
)
from gorith_rex.sum_strategies import (
    MultiPairRegroupingWitness,
    NoPairRecognition,
    PairRegroupingWitness,
    OriginalOrderEvaluation,
)
from gorith_rex.rules.api import RewriteApplication


def _estimate() -> FactFluencyEstimate:
    return FactFluencyEstimate(
        LatencyInterval(
            Decimal("70"), Decimal("100"), Decimal("140"), Decimal("0.95"),
        ),
        ReliabilityInterval(
            Decimal("0.88"), Decimal("0.96"), Decimal("0.995"), Decimal("0.95"),
        ),
    )


def _fact(kind: ArithmeticFactKind, left: int, right: int) -> ArithmeticFactKey:
    return ArithmeticFactKey.of(kind, left, right)


def _profile(
    keys: tuple[ArithmeticFactKey, ...] = (),
    *,
    procedural_only: bool = False,
) -> ArithmeticFluencyProfile:
    entries = tuple(
        MeasuredFactFluency(key, _estimate(), 20, "terminal-synthetic-v1")
        for key in sorted(set(keys), key=lambda item: item.sort_key())
    )
    fallback = (
        ProceduralOnlyFactFallbackPolicy(FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT)
        if procedural_only
        else EstimatedFactFallbackPolicy(
            _estimate(), FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT,
        )
    )
    return ArithmeticFluencyProfile(
        ArithmeticPersonId("synthetic-person"),
        ArithmeticFluencyProfileId("synthetic-profile"),
        ArithmeticFluencyProfileVersion(3),
        entries,
        fallback,
        (),
        ProceduralOnlyPatternFallbackPolicy(PatternFallbackReason.NOT_MEASURED_IN_SNAPSHOT),
    )


class SyntheticStrategyCosts(ArithmeticStrategyCostModel):
    """Deterministic test policy; these are not calibrated default coefficients."""

    @property
    def identity(self) -> str:
        return "synthetic-terminal-costs-v1"

    def retrieval_cost(self, facts: tuple[RetrievableFactFluency, ...]) -> Cost:
        total = 0
        for fact in facts:
            key = fact.key
            if key.kind is ArithmeticFactKind.MULTIPLICATION:
                total += 5
            elif key.left_operand >= 10 or key.right_operand >= 10:
                total += 10
            else:
                total += 2
        return Cost.parse(total)

    def procedure_execution_cost(
        self,
        column_traces: tuple[ColumnAdditionTrace, ...],
        procedural_only_facts: tuple[ProceduralOnlyFact, ...],
    ) -> Cost:
        return Cost.parse(
            sum(
                len(trace.columns)
                + 5 * sum(column.outgoing_carry for column in trace.columns)
                + sum(
                    column.left_digit + 2 * column.right_digit
                    for column in trace.columns
                )
                for trace in column_traces
            )
            + len(procedural_only_facts)
        )

    def formula_execution_cost(self, execution: TriangularFormulaExecution) -> Cost:
        return Cost.parse(0)

    def declarative_rule_execution_cost(
        self,
        witness: ArithmeticProcedureExecutionWitness,
    ) -> Cost:
        return Cost.parse(len(witness.operations))

    def recognition_cost(
        self,
        evidence: tuple[PatternRecognitionEvidence, ...],
    ) -> Cost:
        return Cost.parse(2 * len(evidence))

    def selection_cost(self, evidence: StrategySelectionEvidence) -> Cost:
        if isinstance(evidence, TerminalStrategyChoiceEvidence):
            return Cost.parse(1 + evidence.candidate_count)
        return Cost.parse(1)

    def reorganization_cost(self, evidence: StrategyReorganizationEvidence) -> Cost:
        if isinstance(evidence, ProductPairRegroupingWitness):
            return Cost.parse(2)
        if isinstance(evidence, ProductOriginalOrderEvaluation):
            return Cost.parse(0)
        if isinstance(evidence, DotProductPairRegroupingWitness):
            return Cost.parse(2)
        if isinstance(evidence, DotProductOriginalOrderEvaluation):
            return Cost.parse(0)
        if isinstance(evidence, MultiPairRegroupingWitness):
            return Cost.parse(2 * len(evidence.selected_pairs))
        if isinstance(evidence, PairRegroupingWitness):
            return Cost.parse(2)
        if isinstance(evidence, (NoReorganization, OriginalOrderEvaluation)):
            return Cost.parse(0)
        assert_never(evidence)

    def working_memory_cost(self, footprint: WorkingMemoryFootprint) -> Cost:
        return Cost.parse(footprint.peak_live_intermediate_count)


def _model(
    profile: ArithmeticFluencyProfile,
    *,
    catalogue: ArithmeticStrategyCatalogue = ArithmeticStrategyCatalogue(()),
    repertoire: ArithmeticStrategyRepertoire = ArithmeticStrategyRepertoire(()),
    strategy_limits: ArithmeticStrategyLimits = ArithmeticStrategyLimits(),
    sum_limits: SumStrategyLimits = SumStrategyLimits(),
    product_tree_limits: ProductTreeLimits = ProductTreeLimits(),
    dot_product_tree_limits: DotProductTreeLimits = DotProductTreeLimits(),
) -> ProcedureAwareCostModel:
    return ProcedureAwareCostModel(
        load_default_cost_profile(),
        profile,
        SyntheticStrategyCosts(),
        catalogue,
        repertoire,
        strategy_limits=strategy_limits,
        sum_limits=sum_limits,
        product_tree_limits=product_tree_limits,
        dot_product_tree_limits=dot_product_tree_limits,
    )


def _only_operation(
    result: ProcedureAwareTerminalEvaluation,
    kind: PrimitiveKind | None = None,
) -> TerminalOperationPricing:
    decisions = result.decisions
    operations = tuple(item for item in decisions if isinstance(item, TerminalOperationPricing))
    if kind is not None:
        operations = tuple(item for item in operations if item.kind is kind)
    assert len(operations) == 1
    return operations[0]


def _walk_sum(root: SumEvaluationNode) -> Iterator[SumAdditionNode]:
    if isinstance(root, SumAddendLeaf):
        return
    if not isinstance(root, SumAdditionNode):
        raise TypeError("sum evaluation tree contains an unsupported node")
    yield from _walk_sum(root.left)
    yield from _walk_sum(root.right)
    yield root


def _sum_plan_for(
    operation: TerminalOperationPricing,
    reorganization: (
        type[OriginalOrderEvaluation]
        | type[PairRegroupingWitness]
        | type[MultiPairRegroupingWitness]
    ),
    selected_pair: tuple[SumAddendIdentity, SumAddendIdentity] | None = None,
) -> tuple[SumStrategyPlan, ArithmeticStrategyCostBreakdown]:
    ranked = tuple(
        (item.strategy, item.breakdown)
        for item in operation.alternatives
        if isinstance(item, CostedSumStrategy)
        and isinstance(item.strategy, SumStrategyPlan)
        and isinstance(item.strategy.reorganization, reorganization)
        and (
            selected_pair is None
            or (
                isinstance(item.strategy.reorganization, PairRegroupingWitness)
                and item.strategy.reorganization.selected_pair == selected_pair
            )
        )
    )
    assert ranked
    strategy, breakdown = ranked[0]
    return strategy, breakdown


def test_37_plus_58_retains_retrieval_and_exact_verified_carry_trace() -> None:
    profile = _profile((_fact(ArithmeticFactKind.ADDITION, 37, 58),))
    expression = Sum((IntegerLiteral(37), IntegerLiteral(58)))
    terminal = _model(profile).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    operation = _only_operation(terminal)

    direct = next(
        item for item in operation.alternatives
        if hasattr(item, "strategy")
        and isinstance(item.strategy, SumStrategyPlan)
        and isinstance(item.strategy.root.method, DirectAdditionRetrieval)
    )
    column = next(
        item for item in operation.alternatives
        if hasattr(item, "strategy")
        and isinstance(item.strategy, SumStrategyPlan)
        and isinstance(item.strategy.root.method, ColumnAdditionExecution)
    )
    trace = column.strategy.root.method.trace

    assert direct.breakdown.retrieval.amount > 0
    assert column.breakdown.procedure_execution.amount > 0
    assert trace == ColumnAdditionTrace.from_operands(37, 58)
    assert tuple(
        (item.left_digit, item.right_digit, item.incoming_carry,
         item.column_total, item.result_digit, item.outgoing_carry)
        for item in trace.columns
    ) == ((7, 8, 0, 15, 5, 1), (3, 5, 1, 9, 9, 0))
    assert trace.replay() == 95
    assert terminal.value == 95
    assert terminal.profile_person_id == ArithmeticPersonId("synthetic-person")
    assert terminal.profile_id == ArithmeticFluencyProfileId("synthetic-profile")
    assert terminal.profile_version == ArithmeticFluencyProfileVersion(3)
    assert terminal.cost == terminal.breakdown.total
    assert terminal.breakdown.legacy_primitive_operations == Cost.parse(0)


def test_7_times_8_compares_direct_and_derived_routes_without_inventing_retrieval() -> None:
    keys = (
        _fact(ArithmeticFactKind.MULTIPLICATION, 7, 8),
        _fact(ArithmeticFactKind.MULTIPLICATION, 7, 7),
        _fact(ArithmeticFactKind.ADDITION, 49, 7),
    )
    expression = Product(
        IntegerLiteral(7),
        IntegerLiteral(8),
    )
    direct_terminal = _model(_profile(keys, procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    direct_operation = _only_operation(direct_terminal)
    assert any(
        isinstance(item.candidate.procedure, DirectMultiplicationRetrieval)
        for item in direct_operation.alternatives
        if hasattr(item, "candidate")
    )
    assert any(
        isinstance(item.candidate.procedure, ProductPlusFactorDerivation)
        for item in direct_operation.alternatives
        if hasattr(item, "candidate")
    )

    procedural_terminal = _model(_profile(
        keys[1:], procedural_only=True,
    )).terminal_evaluation(expression, default_evaluation_planner(expression))
    procedural_operation = _only_operation(procedural_terminal)
    assert not any(
        isinstance(item.candidate.procedure, DirectMultiplicationRetrieval)
        for item in procedural_operation.alternatives
        if hasattr(item, "candidate")
    )
    derived = next(
        item for item in procedural_operation.alternatives
        if hasattr(item, "candidate")
        and isinstance(item.candidate.procedure, ProductPlusFactorDerivation)
    )
    assert derived.candidate.procedure.result == 56
    assert procedural_terminal.value == 56


def _walk_product_nodes(
    root: ProductEvaluationNode,
    tree_path: tuple[int, ...] = (),
) -> Iterator[tuple[tuple[int, ...], ProductMultiplicationNode]]:
    if isinstance(root, ProductFactorLeaf):
        return
    assert isinstance(root, ProductMultiplicationNode)
    yield from _walk_product_nodes(root.left, tree_path + (0,))
    yield from _walk_product_nodes(root.right, tree_path + (1,))
    yield tree_path, root


def test_terminal_product_trees_price_each_internal_node_at_its_actual_operands() -> None:
    expression = Product(
        Product(IntegerLiteral(2), IntegerLiteral(3)),
        IntegerLiteral(4),
    )
    terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    operation = _only_operation(terminal, PrimitiveKind.MULTIPLICATION)
    assert operation.operands == (2, 3, 4)
    assert operation.result == terminal.value == 24
    assert isinstance(operation.candidate_generation[0], ProductTreeGenerationComplete)
    assert all(isinstance(item, CostedProductTree) for item in operation.alternatives)

    original = next(
        item for item in operation.alternatives
        if isinstance(item, CostedProductTree)
        and isinstance(item.candidate.reorganization, ProductOriginalOrderEvaluation)
    )
    assert tuple(
        (item.node.left_operand, item.node.right_operand, item.node.value)
        for item in original.node_pricings
    ) == ((2, 3, 6), (6, 4, 24))
    assert tuple(item.node.source_factors for item in original.node_pricings) == (
        (ProductFactorIdentity((0, 0)), ProductFactorIdentity((0, 1))),
        (ProductFactorIdentity((0, 0)), ProductFactorIdentity((0, 1)), ProductFactorIdentity((1,))),
    )
    assert all(
        ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, *alternative.operands)
        == ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION,
            node.node.left_operand,
            node.node.right_operand,
        )
        and alternative.result == node.node.value
        for node in original.node_pricings
        for alternative in node.alternatives
    )

    grouped = next(
        item for item in operation.alternatives
        if isinstance(item, CostedProductTree)
        and isinstance(item.candidate.reorganization, ProductPairRegroupingWitness)
        and item.candidate.reorganization.selected_pair == (
            ProductFactorIdentity((0, 0)),
            ProductFactorIdentity((1,)),
        )
    )
    assert tuple(
        (item.node.left_operand, item.node.right_operand, item.node.value)
        for item in grouped.node_pricings
    ) == ((2, 4, 8), (8, 3, 24))
    assert grouped.breakdown.reorganization == Cost.parse(2)
    assert grouped.breakdown.working_memory.amount > 0
    assert grouped.breakdown.procedure_execution.amount > 0
    assert terminal.breakdown.strategy_cost == sum(
        (decision.selected.breakdown.total for decision in terminal.decisions
         if isinstance(decision, TerminalOperationPricing)),
        Cost.parse(0),
    )


def test_product_tree_node_refusal_preserves_generation_evidence_and_falls_back() -> None:
    expression = Product(
        Product(IntegerLiteral(100), IntegerLiteral(100)),
        IntegerLiteral(2),
    )
    terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    fallbacks = tuple(
        decision for decision in terminal.decisions
        if isinstance(decision, TerminalPrimitiveFallback)
    )
    assert len(fallbacks) == 1
    refusal = next(
        item for item in fallbacks[0].candidate_generation
        if isinstance(item, ProductNodeProcedureRefusal)
    )
    assert refusal.node.left_operand == 100
    assert refusal.node.right_operand == 100
    assert refusal.tree_path == (0,)
    assert refusal.candidate_generation[0].candidates == ()
    assert refusal.candidate_generation[1].candidates == ()
    assert len(fallbacks[0].operations) == 2
    assert terminal.breakdown.legacy_primitive_operations.amount > 0


def test_product_tree_generation_and_node_pricing_truncation_survive_terminal_evaluation() -> None:
    expression = Product(
        Product(IntegerLiteral(2), IntegerLiteral(3)),
        IntegerLiteral(4),
    )
    terminal = _model(
        _profile(procedural_only=True),
        product_tree_limits=ProductTreeLimits(max_node_pricing_probes=4),
    ).terminal_evaluation(expression, default_evaluation_planner(expression))
    operation = _only_operation(terminal, PrimitiveKind.MULTIPLICATION)
    assert isinstance(operation.candidate_generation[0], ProductTreeGenerationTruncated)
    assert not operation.candidate_generation_complete
    assert not terminal.candidate_generation_complete
    assert len(operation.alternatives) == 2


def test_product_tree_limits_are_part_of_procedure_aware_model_identity() -> None:
    profile = _profile(procedural_only=True)
    first = _model(profile)
    second = _model(profile, product_tree_limits=ProductTreeLimits(max_pair_probes=1))
    assert first.identity != second.identity


def test_sum_6_5_4_prices_distinct_replayable_evaluation_trees() -> None:
    expression = Sum(tuple(IntegerLiteral(value) for value in (6, 5, 4)))
    terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    operation = _only_operation(terminal)

    left_fold, left_cost = _sum_plan_for(operation, OriginalOrderEvaluation)
    regrouped, regrouped_cost = _sum_plan_for(
        operation,
        PairRegroupingWitness,
        (
            SumAddendIdentity("expression:root:addition:term:0"),
            SumAddendIdentity("expression:root:addition:term:2"),
        ),
    )
    left_nodes = tuple(_walk_sum(left_fold.root))
    grouped_nodes = tuple(_walk_sum(regrouped.root))

    assert tuple((node.method.left_operand, node.method.right_operand) for node in left_nodes) == (
        (6, 5), (11, 4),
    )
    assert tuple((node.method.left_operand, node.method.right_operand) for node in grouped_nodes) == (
        (6, 4), (10, 5),
    )
    first_left_trace = next(
        node.method.trace for node in left_nodes
        if isinstance(node.method, ColumnAdditionExecution)
        and (node.method.left_operand, node.method.right_operand) == (6, 5)
    )
    first_grouped_trace = next(
        node.method.trace for node in grouped_nodes
        if isinstance(node.method, ColumnAdditionExecution)
        and (node.method.left_operand, node.method.right_operand) == (6, 4)
    )
    assert (
        first_left_trace.columns[0].column_total,
        first_left_trace.columns[0].result_digit,
        first_left_trace.columns[0].outgoing_carry,
    ) == (11, 1, 1)
    assert (
        first_grouped_trace.columns[0].column_total,
        first_grouped_trace.columns[0].result_digit,
        first_grouped_trace.columns[0].outgoing_carry,
    ) == (10, 0, 1)
    assert left_cost.procedure_execution != regrouped_cost.procedure_execution
    assert left_fold.result == regrouped.result == terminal.value == 15
    assert left_cost.total != regrouped_cost.total


def test_terminal_sum_pricing_retains_multi_pair_witness_and_cost() -> None:
    expression = Sum(tuple(
        IntegerLiteral(value) for value in (6, 1, 4, 1)
    ))
    terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    operation = _only_operation(terminal)
    grouped, breakdown = _sum_plan_for(operation, MultiPairRegroupingWitness)

    assert grouped.result == terminal.value == 12
    assert grouped.reorganization.selected_pairs == (
        (
            SumAddendIdentity("expression:root:addition:term:0"),
            SumAddendIdentity("expression:root:addition:term:2"),
        ),
        (
            SumAddendIdentity("expression:root:addition:term:1"),
            SumAddendIdentity("expression:root:addition:term:3"),
        ),
    )
    assert breakdown.reorganization.amount == 4
    pair_nodes = tuple(
        node for node in _walk_sum(grouped.root)
        if not isinstance(node.recognition, NoPairRecognition)
    )
    assert tuple(node.value for node in pair_nodes) == (10, 2)
    assert (grouped.root.method.left_operand, grouped.root.method.right_operand) == (10, 2)
    assert grouped.root.method.result == 12


def test_multi_digit_n_term_sum_prices_every_intermediate_binary_operation() -> None:
    from gorith_rex import IntegerLiteral
    source = (123, 456, 789, 101)
    expression = Sum(tuple(IntegerLiteral(value) for value in source))
    terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    operation = _only_operation(terminal)
    left_fold, breakdown = _sum_plan_for(operation, OriginalOrderEvaluation)
    nodes = tuple(_walk_sum(left_fold.root))
    observed = tuple(
        (node.method.left_operand, node.method.right_operand, node.value)
        for node in nodes
    )

    assert observed == (
        (123, 456, 579),
        (579, 789, 1368),
        (1368, 101, 1469),
    )
    assert all(
        isinstance(node.method, ColumnAdditionExecution)
        and node.method.trace == ColumnAdditionTrace.from_operands(
            node.method.left_operand, node.method.right_operand,
        )
        for node in nodes
    )
    assert breakdown.procedure_execution.amount > 0
    assert left_fold.result == terminal.value == sum(source)


def test_dot_product_terminal_tree_preserves_axis_pairing_and_prices_actual_sums() -> None:
    left = Vector((
        VectorComponent(AxisId(5), 2),
        VectorComponent(AxisId(1), 5),
        VectorComponent(AxisId(9), 2),
    ))
    # The right-hand storage order differs; axis_pairs, not tuple position, owns pairing.
    right = Vector((
        VectorComponent(AxisId(9), 2),
        VectorComponent(AxisId(5), 3),
        VectorComponent(AxisId(1), 1),
    ))
    expression = DotProduct(left, right)
    profile = _profile(procedural_only=True)
    terminal = _model(profile).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    operations = tuple(
        item for item in terminal.decisions if isinstance(item, TerminalOperationPricing)
    )
    products = tuple(item for item in operations if item.kind is PrimitiveKind.MULTIPLICATION)
    accumulations = tuple(
        item for item in operations
        if item.kind is PrimitiveKind.ADDITION
        and any(isinstance(alternative, CostedDotProductTree) for alternative in item.alternatives)
    )

    assert tuple((item.site.axis_id, item.operands, item.result) for item in products) == (
        (AxisId(5), (2, 3), 6),
        (AxisId(1), (5, 1), 5),
        (AxisId(9), (2, 2), 4),
    )
    assert len(accumulations) == 1
    operation = accumulations[0]
    assert operation.site.axis_id is None
    assert operation.operands == (6, 5, 4)
    assert operation.result == terminal.value == 15
    assert isinstance(operation.candidate_generation[0], DotProductTreeGenerationComplete)

    baseline = next(
        item for item in operation.alternatives
        if isinstance(item, CostedDotProductTree)
        and isinstance(item.candidate.reorganization, DotProductOriginalOrderEvaluation)
    )
    regrouped = next(
        item for item in operation.alternatives
        if isinstance(item, CostedDotProductTree)
        and isinstance(item.candidate.reorganization, DotProductPairRegroupingWitness)
        and item.candidate.reorganization.selected_pair == (AxisId(5), AxisId(9))
    )
    assert baseline.candidate.source_terms == (
        DotProductTerm(AxisId(5), 2, 3),
        DotProductTerm(AxisId(1), 5, 1),
        DotProductTerm(AxisId(9), 2, 2),
    )
    assert tuple(
        (item.node.left_operand, item.node.right_operand, item.node.value)
        for item in baseline.node_pricings
    ) == ((6, 5, 11), (11, 4, 15))
    assert tuple(
        (item.node.left_operand, item.node.right_operand, item.node.value)
        for item in regrouped.node_pricings
    ) == ((6, 4, 10), (10, 5, 15))
    assert baseline.candidate.root.source_axes == (
        AxisId(5), AxisId(1), AxisId(9),
    )
    assert regrouped.candidate.root.source_axes == (
        AxisId(5), AxisId(9), AxisId(1),
    )
    assert baseline.candidate.root.value == regrouped.candidate.root.value == terminal.value
    assert baseline.breakdown.total != regrouped.breakdown.total
    assert all(
        node_pricing.selected.selection_evidence.left_axes == node_pricing.node.left.source_axes
        and node_pricing.selected.selection_evidence.right_axes == node_pricing.node.right.source_axes
        and node_pricing.selected.breakdown.total == node_pricing.selected.candidate.breakdown.total
        for tree in (baseline, regrouped)
        for node_pricing in tree.node_pricings
    )
    assert terminal.primitive_operations == ()
    assert terminal.breakdown.legacy_primitive_operations == Cost.parse(0)
    assert terminal.profile_id == ArithmeticFluencyProfileId("synthetic-profile")

    swapped_pairing = DotProduct(
        Vector((
            VectorComponent(AxisId(5), 3),
            VectorComponent(AxisId(1), 1),
            VectorComponent(AxisId(9), 2),
        )),
        Vector((
            VectorComponent(AxisId(9), 2),
            VectorComponent(AxisId(5), 2),
            VectorComponent(AxisId(1), 5),
        )),
    )
    assert expression_value(swapped_pairing) == terminal.value
    with pytest.raises(ValueError, match="source AxisId/factor terms"):
        replace(
            terminal,
            expression=swapped_pairing,
            evaluation_plan=default_evaluation_planner(swapped_pairing),
        )

    nested_expression = Sum((IntegerLiteral(2), expression))
    nested_terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        nested_expression, default_evaluation_planner(nested_expression),
    )
    nested_dot_pricing = next(
        item for item in nested_terminal.decisions
        if isinstance(item, TerminalOperationPricing)
        and any(isinstance(alternative, CostedDotProductTree) for alternative in item.alternatives)
    )
    assert nested_terminal.value == 17
    assert nested_dot_pricing.expression_path == (1,)
    assert nested_dot_pricing.operands == (6, 5, 4)


def test_dot_product_shift_adjustments_keep_side_and_axis_operation_sites() -> None:
    left = ShiftedVector(Vector((
        VectorComponent(AxisId(4), 2),
        VectorComponent(AxisId(8), 4),
    )), 1)
    right = ShiftedVector(Vector((
        VectorComponent(AxisId(8), 3),
        VectorComponent(AxisId(4), 5),
    )), 2)
    expression = DotProduct(left, right)
    terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    operations = tuple(
        item for item in terminal.decisions if isinstance(item, TerminalOperationPricing)
    )
    shifts = tuple(item for item in operations if item.site.vector_side is not None)
    products = tuple(
        item for item in operations
        if item.kind is PrimitiveKind.MULTIPLICATION
    )
    accumulation = next(
        item for item in operations
        if item.kind is PrimitiveKind.ADDITION
        and item.site.axis_id is None
        and any(isinstance(alternative, CostedDotProductTree) for alternative in item.alternatives)
    )

    assert tuple(
        (item.site.axis_id, item.site.vector_side, item.operands, item.result)
        for item in shifts
    ) == (
        (AxisId(4), VectorOperandSide.LEFT, (2, 1), 3),
        (AxisId(4), VectorOperandSide.RIGHT, (5, 2), 7),
        (AxisId(8), VectorOperandSide.LEFT, (4, 1), 5),
        (AxisId(8), VectorOperandSide.RIGHT, (3, 2), 5),
    )
    assert tuple(
        (item.site.axis_id, item.operands, item.result) for item in products
    ) == (
        (AxisId(4), (3, 7), 21),
        (AxisId(8), (5, 5), 25),
    )
    assert accumulation.operands == (21, 25)
    assert accumulation.result == terminal.value == 46
    assert len(shifts) == 4
    assert terminal.primitive_operations == ()


def test_dot_product_signed_and_over_axis_inputs_keep_sequential_accumulation() -> None:
    signed = DotProduct(
        Vector((
            VectorComponent(AxisId(0), -2),
            VectorComponent(AxisId(1), 3),
        )),
        Vector((
            VectorComponent(AxisId(0), 4),
            VectorComponent(AxisId(1), 5),
        )),
    )
    signed_result = _model(_profile(procedural_only=True)).terminal_evaluation(
        signed, default_evaluation_planner(signed),
    )
    assert signed_result.value == 7
    assert not any(
        isinstance(alternative, CostedDotProductTree)
        for decision in signed_result.decisions
        if isinstance(decision, TerminalOperationPricing)
        for alternative in decision.alternatives
    )
    signed_fallbacks = tuple(
        decision for decision in signed_result.decisions
        if isinstance(decision, TerminalPrimitiveFallback)
    )
    assert tuple(
        operation.kind for fallback in signed_fallbacks for operation in fallback.operations
    ) == (PrimitiveKind.MULTIPLICATION, PrimitiveKind.ADDITION)
    assert tuple(
        operation.site.axis_id for fallback in signed_fallbacks for operation in fallback.operations
    ) == (AxisId(0), AxisId(1))

    over_bound = DotProduct(
        Vector((
            VectorComponent(AxisId(0), 2),
            VectorComponent(AxisId(1), 4),
            VectorComponent(AxisId(2), 6),
        )),
        Vector((
            VectorComponent(AxisId(2), 7),
            VectorComponent(AxisId(0), 3),
            VectorComponent(AxisId(1), 5),
        )),
    )
    model = _model(
        _profile(procedural_only=True),
        dot_product_tree_limits=DotProductTreeLimits(max_axes=2),
    )
    over_bound_result = model.terminal_evaluation(
        over_bound, default_evaluation_planner(over_bound),
    )
    over_bound_additions = tuple(
        decision for decision in over_bound_result.decisions
        if isinstance(decision, TerminalOperationPricing)
        and decision.kind is PrimitiveKind.ADDITION
    )
    assert over_bound_result.value == 2 * 3 + 4 * 5 + 6 * 7
    assert tuple(
        (item.site.axis_id, item.operands, item.result) for item in over_bound_additions
    ) == (
        (AxisId(1), (6, 20), 26),
        (AxisId(2), (26, 42), 68),
    )
    assert not any(
        isinstance(generation, (DotProductTreeGenerationComplete, DotProductTreeGenerationTruncated))
        for decision in over_bound_result.decisions
        if isinstance(decision, (TerminalOperationPricing, TerminalPrimitiveFallback))
        for generation in decision.candidate_generation
    )


def test_dot_product_candidate_truncation_and_node_pricing_truncation_are_terminal_evidence() -> None:
    expression = DotProduct(
        Vector((
            VectorComponent(AxisId(2), 2),
            VectorComponent(AxisId(5), 5),
            VectorComponent(AxisId(8), 2),
        )),
        Vector((
            VectorComponent(AxisId(8), 2),
            VectorComponent(AxisId(2), 3),
            VectorComponent(AxisId(5), 1),
        )),
    )
    limited_model = _model(
        _profile(procedural_only=True),
        dot_product_tree_limits=DotProductTreeLimits(max_pair_probes=1),
    )
    default_model = _model(_profile(procedural_only=True))
    terminal = limited_model.terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    accumulation = next(
        item for item in terminal.decisions
        if isinstance(item, TerminalOperationPricing)
        and any(isinstance(alternative, CostedDotProductTree) for alternative in item.alternatives)
    )
    assert isinstance(accumulation.candidate_generation[0], DotProductTreeGenerationTruncated)
    assert not accumulation.candidate_generation_complete
    assert not terminal.candidate_generation_complete
    assert limited_model.identity != default_model.identity

    pair_expression = DotProduct(
        Vector((
            VectorComponent(AxisId(0), 2),
            VectorComponent(AxisId(1), 5),
        )),
        Vector((
            VectorComponent(AxisId(1), 1),
            VectorComponent(AxisId(0), 3),
        )),
    )
    node_limited = _model(
        _profile(procedural_only=True),
        sum_limits=SumStrategyLimits(max_candidates=1),
    ).terminal_evaluation(
        pair_expression, default_evaluation_planner(pair_expression),
    )
    node_accumulation = next(
        item for item in node_limited.decisions
        if isinstance(item, TerminalOperationPricing)
        and any(isinstance(alternative, CostedDotProductTree) for alternative in item.alternatives)
    )
    assert isinstance(node_accumulation.candidate_generation[0], DotProductTreeGenerationComplete)
    assert any(
        isinstance(item, SumStrategyGenerationTruncated)
        for item in node_accumulation.candidate_generation
    )
    assert not node_accumulation.candidate_generation_complete
    assert not node_limited.candidate_generation_complete

    node_probe_limited_model = _model(
        _profile(procedural_only=True),
        dot_product_tree_limits=DotProductTreeLimits(max_node_pricing_probes=2),
    )
    node_probe_limited = node_probe_limited_model.terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    node_probe_accumulation = next(
        item for item in node_probe_limited.decisions
        if isinstance(item, TerminalOperationPricing)
        and any(isinstance(alternative, CostedDotProductTree) for alternative in item.alternatives)
    )
    assert isinstance(
        node_probe_accumulation.candidate_generation[0],
        DotProductTreeGenerationTruncated,
    )
    assert DotProductTreeTruncationReason.NODE_PRICING_LIMIT in (
        node_probe_accumulation.candidate_generation[0].reasons
    )
    assert not node_probe_accumulation.candidate_generation_complete
    assert node_probe_limited_model.identity != default_model.identity


def test_dot_product_node_refusal_preserves_evidence_and_does_not_reprice_products(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_rule_generator = terminal_evaluation_module.generate_arithmetic_strategy_candidates

    def refuse_component_multiplication(
        target: ArithmeticFactKey,
        profile: ArithmeticFluencyProfile,
        limits: MultiplicationStrategyLimits,
    ) -> MultiplicationGenerationTruncated:
        return MultiplicationGenerationTruncated(
            (), (MultiplicationTruncationReason.CANDIDATE_LIMIT,),
        )

    def refuse_sum_generation(
        addends: tuple[SumAddend, ...],
        profile: ArithmeticFluencyProfile,
        limits: SumStrategyLimits,
    ) -> SumStrategyGenerationTruncated:
        return SumStrategyGenerationTruncated(
            (), 0, (SumStrategyTruncationReason.ADDEND_LIMIT,),
        )

    def refuse_only_addition_rules(
        catalogue: ArithmeticStrategyCatalogue,
        repertoire: ArithmeticStrategyRepertoire,
        operation: ArithmeticOperationKind,
        left: int,
        right: int,
        limits: ArithmeticStrategyLimits,
    ) -> ArithmeticStrategyGenerationComplete | ArithmeticStrategyGenerationTruncated:
        if operation is ArithmeticOperationKind.ADDITION:
            return ArithmeticStrategyGenerationComplete((), 0, ())
        return original_rule_generator(catalogue, repertoire, operation, left, right, limits)

    monkeypatch.setattr(
        terminal_evaluation_module, "generate_sum_strategies", refuse_sum_generation,
    )
    monkeypatch.setattr(
        terminal_evaluation_module,
        "generate_multiplication_procedures",
        refuse_component_multiplication,
    )
    monkeypatch.setattr(
        terminal_evaluation_module,
        "generate_arithmetic_strategy_candidates",
        refuse_only_addition_rules,
    )
    expression = DotProduct(
        Vector((
            VectorComponent(AxisId(0), 2),
            VectorComponent(AxisId(1), 3),
            VectorComponent(AxisId(2), 4),
        )),
        Vector((
            VectorComponent(AxisId(2), 5),
            VectorComponent(AxisId(0), 3),
            VectorComponent(AxisId(1), 5),
        )),
    )
    terminal = _model(_profile(procedural_only=True)).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    refusals = tuple(
        generation
        for decision in terminal.decisions
        if isinstance(decision, (TerminalOperationPricing, TerminalPrimitiveFallback))
        for generation in decision.candidate_generation
        if isinstance(generation, DotProductNodeProcedureRefusal)
    )
    fallbacks = tuple(
        decision for decision in terminal.decisions
        if isinstance(decision, TerminalPrimitiveFallback)
    )
    fallback_operations = tuple(
        operation for fallback in fallbacks for operation in fallback.operations
    )
    product_fallbacks = tuple(
        operation for operation in fallback_operations
        if operation.kind is PrimitiveKind.MULTIPLICATION
    )
    addition_fallbacks = tuple(
        operation for operation in fallback_operations
        if operation.kind is PrimitiveKind.ADDITION
    )

    assert terminal.value == 2 * 3 + 3 * 5 + 4 * 5
    assert refusals
    assert all(
        refusal.candidate_generation[0].candidates == ()
        and refusal.candidate_generation[1].candidates == ()
        for refusal in refusals
    )
    assert tuple(
        (operation.site.axis_id, operation.operands, operation.result)
        for operation in product_fallbacks
    ) == (
        (AxisId(0), (2, 3), 6),
        (AxisId(1), (3, 5), 15),
        (AxisId(2), (4, 5), 20),
    )
    assert tuple(
        (operation.site.axis_id, operation.operands, operation.result)
        for operation in addition_fallbacks
    ) == (
        (AxisId(1), (6, 15), 21),
        (AxisId(2), (21, 20), 41),
    )
    assert len(product_fallbacks) == 3
    assert len(addition_fallbacks) == 2
    assert terminal.primitive_operations == fallback_operations


def test_user_authored_rule_catalogue_is_composed_but_not_merged_with_rewrite_rules() -> None:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    rule = ArithmeticStrategyRule(
        ArithmeticStrategyRuleId("person.factor-increment"),
        ArithmeticStrategyRuleVersion(1),
        ArithmeticSourcePattern(ArithmeticOperationKind.MULTIPLICATION, left, right),
        OperandDomainGuard(right, ArithmeticIntegerDomain.POSITIVE),
        ArithmeticProcedureTemplate(ArithmeticTemplateApply(
            ArithmeticTemplateOperator.ADDITION,
            ArithmeticTemplateApply(
                ArithmeticTemplateOperator.MULTIPLICATION,
                BoundOperandReference(left),
                ArithmeticTemplateApply(
                    ArithmeticTemplateOperator.SUBTRACTION,
                    BoundOperandReference(right),
                    ArithmeticTemplateConstant(1),
                ),
            ),
            BoundOperandReference(left),
        )),
    )
    catalogue = ArithmeticStrategyCatalogue((rule,))
    repertoire = ArithmeticStrategyRepertoire((rule.reference,))
    expression = Product(
        IntegerLiteral(7),
        IntegerLiteral(8),
    )
    terminal = _model(
        _profile(procedural_only=True),
        catalogue=catalogue,
        repertoire=repertoire,
    ).terminal_evaluation(expression, default_evaluation_planner(expression))
    operation = _only_operation(terminal)
    declarative = next(
        item for item in operation.alternatives
        if hasattr(item, "candidate")
        and item.candidate.strategy_id == "person.factor-increment@1"
    )

    assert declarative.candidate.witness.replay() == 56
    assert declarative.breakdown.procedure_execution == Cost.parse(3)
    assert declarative.breakdown.working_memory == Cost.parse(1)
    assert declarative.breakdown.retrieval == Cost.parse(0)
    assert catalogue.rules == (rule,)
    assert default_catalogue().rules != catalogue.rules


def test_legacy_primitive_costs_are_retained_only_for_unintegrated_operations() -> None:
    from gorith_rex import IntegerLiteral
    expression = Difference(IntegerLiteral(37), IntegerLiteral(5))
    terminal = _model(_profile()).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )

    assert terminal.breakdown.legacy_primitive_operations == Cost.parse(1)
    assert terminal.breakdown.strategy_cost == Cost.parse(0)
    assert len(terminal.primitive_operations) == 1
    assert not hasattr(_model(_profile()), "primitive_cost")


def test_optimizer_preserves_terminal_evidence_and_dijkstra_best_first_differential() -> None:
    from gorith_rex import LinearForm, expression_from_linear_form
    expression = expression_from_linear_form(
        LinearForm.from_pairs(((3, 5), (7, 6), (10, 5))),
    )
    model = _model(_profile(procedural_only=True))
    catalogue = default_catalogue()

    dijkstra = optimize(expression, catalogue, model)
    best_first = optimize_best_first(expression, catalogue, model)

    assert dijkstra.plan.terminal_evaluation is not None
    assert best_first.plan.terminal_evaluation is not None
    assert dijkstra.plan.terminal_evaluation.profile_version == ArithmeticFluencyProfileVersion(3)
    assert best_first.plan.terminal_evaluation.profile_id == ArithmeticFluencyProfileId("synthetic-profile")
    assert dijkstra.plan.total_cost == best_first.plan.total_cost
    assert dijkstra.plan.terminal_evaluation.value == best_first.plan.terminal_evaluation.value
    assert dijkstra.search_complete and best_first.search_complete



def test_repertoire_order_is_canonical_for_model_identity_and_bounded_pricing() -> None:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    source = ArithmeticSourcePattern(ArithmeticOperationKind.MULTIPLICATION, left, right)
    product = ArithmeticTemplateApply(
        ArithmeticTemplateOperator.MULTIPLICATION,
        BoundOperandReference(left),
        BoundOperandReference(right),
    )
    simple = ArithmeticStrategyRule(
        ArithmeticStrategyRuleId("user.multiply.a"),
        ArithmeticStrategyRuleVersion(1),
        source,
        AlwaysApplicable(),
        ArithmeticProcedureTemplate(product),
    )
    with_zero = ArithmeticStrategyRule(
        ArithmeticStrategyRuleId("user.multiply.b"),
        ArithmeticStrategyRuleVersion(1),
        source,
        AlwaysApplicable(),
        ArithmeticProcedureTemplate(ArithmeticTemplateApply(
            ArithmeticTemplateOperator.ADDITION,
            product,
            ArithmeticTemplateConstant(0),
        )),
    )
    catalogue = ArithmeticStrategyCatalogue((simple, with_zero))
    forward = ArithmeticStrategyRepertoire((with_zero.reference, simple.reference))
    reverse = ArithmeticStrategyRepertoire((simple.reference, with_zero.reference))
    limits = ArithmeticStrategyLimits(max_rules_examined=1, max_candidates=8)
    forward_model = _model(
        _profile(procedural_only=True),
        catalogue=catalogue,
        repertoire=forward,
        strategy_limits=limits,
    )
    reverse_model = _model(
        _profile(procedural_only=True),
        catalogue=catalogue,
        repertoire=reverse,
        strategy_limits=limits,
    )
    expression = Product(IntegerLiteral(7), IntegerLiteral(8))

    assert forward_model.repertoire.available_rules == (simple.reference, with_zero.reference)
    assert forward_model.identity == reverse_model.identity
    assert forward_model.identity.startswith("procedure-aware-terminal-v4|")

    forward_result = forward_model.terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    reverse_result = reverse_model.terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    forward_operation = _only_operation(forward_result, PrimitiveKind.MULTIPLICATION)
    reverse_operation = _only_operation(reverse_result, PrimitiveKind.MULTIPLICATION)

    assert forward_result.decisions == reverse_result.decisions
    assert forward_result.cost == reverse_result.cost
    forward_generation = forward_operation.candidate_generation[1]
    reverse_generation = reverse_operation.candidate_generation[1]
    assert isinstance(forward_generation, ArithmeticStrategyGenerationTruncated)
    assert isinstance(reverse_generation, ArithmeticStrategyGenerationTruncated)
    assert forward_generation == reverse_generation
    assert tuple(item.witness.rule for item in forward_generation.candidates) == (simple,)


def test_sum_fallback_operation_sites_and_site_sensitive_prices_match_legacy_trace() -> None:
    class SiteSensitiveCostModel:
        @property
        def identity(self) -> str:
            return "site-sensitive-test-v1"

        @property
        def cost_locality(self) -> CostLocality:
            return CostLocality.LOCAL

        def __init__(self) -> None:
            self.operations: list[PrimitiveOperation] = []

        def rewrite_cost(self, application: RewriteApplication) -> Cost:
            return Cost.parse(0)

        def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
            self.operations.append(operation)
            return Cost.parse(
                10 + sum(
                    (index + 1) * path_index
                    for index, path_index in enumerate(operation.site.expression_path)
                ),
            )

    expression = Sum((
        IntegerLiteral(-3),
        IntegerLiteral(5),
        IntegerLiteral(4),
    ))
    legacy_base = SiteSensitiveCostModel()
    legacy_cost = expression_cost(expression, legacy_base)
    terminal_base = SiteSensitiveCostModel()
    terminal_model = ProcedureAwareCostModel(
        terminal_base,
        _profile(procedural_only=True),
        SyntheticStrategyCosts(),
        ArithmeticStrategyCatalogue(()),
        ArithmeticStrategyRepertoire(()),
    )
    terminal = terminal_model.terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )
    canonical_trace = expression_operations(
        Sum(tuple(IntegerLiteral(value) for value in (-3, 5, 4))),
    )

    assert tuple(operation.site.expression_path for operation in terminal.primitive_operations) == (
        (1,), (2,),
    )
    assert terminal.primitive_operations == tuple(legacy_base.operations) == tuple(terminal_base.operations)
    assert terminal.primitive_operations == canonical_trace
    assert terminal.breakdown.legacy_primitive_operations == legacy_cost == Cost.parse(23)


def test_composed_cost_model_has_no_locality_shortcut_and_refuses_nonlocal_base() -> None:
    from dataclasses import dataclass
    from gorith_rex import IntegerLiteral, RewriteApplication, PrimitiveKind, PrimitiveOperation

    model = _model(_profile())
    assert not hasattr(model, "cost_locality")
    assert model.base_cost_model.cost_locality is CostLocality.LOCAL

    @dataclass(frozen=True)
    class NonLocalModel:
        @property
        def identity(self) -> str:
            return "non-local-test"

        @property
        def cost_locality(self) -> CostLocality:
            return CostLocality.NON_LOCAL

        def rewrite_cost(self, application: RewriteApplication) -> Cost:
            return Cost.parse(0)

        def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
            return Cost.parse(1)

    with pytest.raises(ValueError, match="non-local base CostModel"):
        ProcedureAwareCostModel(
            NonLocalModel(),
            _profile(),
            SyntheticStrategyCosts(),
            ArithmeticStrategyCatalogue(()),
            ArithmeticStrategyRepertoire(()),
        )


def test_terminal_candidate_generation_retains_truncation_status() -> None:
    from gorith_rex import IntegerLiteral, SumStrategyLimits
    expression = Sum(tuple(IntegerLiteral(value) for value in (6, 5, 4, 3)))
    model = ProcedureAwareCostModel(
        load_default_cost_profile(),
        _profile(procedural_only=True),
        SyntheticStrategyCosts(),
        ArithmeticStrategyCatalogue(()),
        ArithmeticStrategyRepertoire(()),
        sum_limits=SumStrategyLimits(max_pair_probes=1),
    )
    terminal = model.terminal_evaluation(expression, default_evaluation_planner(expression))
    operation = _only_operation(terminal)
    assert not operation.candidate_generation_complete
    assert not terminal.candidate_generation_complete



def test_single_component_vector_sum_has_no_phantom_primitive_operation() -> None:
    expression = VectorSum(Vector((VectorComponent(AxisId(9), 12),)))
    terminal = _model(_profile()).terminal_evaluation(
        expression, default_evaluation_planner(expression),
    )

    assert terminal.value == 12
    assert terminal.decisions == ()
    assert terminal.primitive_operations == ()
    assert terminal.cost == Cost.parse(0)



def test_decimal_shift_is_retained_and_costed_as_a_distinct_terminal_primitive() -> None:
    expression = DecimalShift(IntegerLiteral(25), DecimalShiftPlaces(1))
    model = ProcedureAwareCostModel(
        load_default_cost_profile(),
        _profile(procedural_only=True),
        SyntheticStrategyCosts(),
        ArithmeticStrategyCatalogue(()),
        ArithmeticStrategyRepertoire(()),
    )
    terminal = model.terminal_evaluation(
        expression,
        default_evaluation_planner(expression),
    )
    assert terminal.value == 250
    assert terminal.primitive_operations == (
        PrimitiveOperation(
            PrimitiveKind.DECIMAL_SHIFT,
            (25, 1),
            250,
        ),
    )
    assert isinstance(terminal.decisions[0], TerminalPrimitiveFallback)
    assert terminal.breakdown.legacy_primitive_operations == Cost.parse(0.1)
