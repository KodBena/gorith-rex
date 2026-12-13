from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from gorith_rex import (
    ArithmeticDigitPosition,
    ArithmeticFactKey,
    ArithmeticProcedureExecutionWitness,
    ArithmeticFactKind,
    ArithmeticFluencyProfile,
    ArithmeticPatternKey,
    ArithmeticPatternKind,
    ArithmeticFluencyProfileId,
    EstimatedFallbackPattern,
    ArithmeticFluencyProfileVersion,
    ArithmeticPersonId,
    ColumnAdditionExecution,
    ColumnAdditionTrace,
    Cost,
    DirectAdditionRetrieval,
    DirectMultiplicationRetrieval,
    EstimatedFactFallbackPolicy,
    EstimatedPatternFallbackPolicy,
    FactFallbackReason,
    FactFluencyEstimate,
    LatencyInterval,
    MeasuredFactFluency,
    MeasuredPatternFluency,
    MultiplicationGenerationTruncated,
    MultiplicationStrategyLimits,
    MultiPairGroupingSelectionEvidence,
    MultiPairRegroupingWitness,
    ProductPairRegroupingWitness,
    NearDoubleAdditionExecution,
    PairRegroupingWitness,
    PlaceValueGroupRecognition,
    ProceduralOnlyFactFallbackPolicy,
    PatternFallbackReason,
    ProceduralOnlyPatternFallbackPolicy,
    ProductDoublingDerivation,
    ProductPlusFactorDerivation,
    RepeatedAdditionMultiplication,
    ReliabilityInterval,
    SumAddend,
    SumAddendIdentity,
    SumAddendLeaf,
    SumStrategyGenerationComplete,
    SumStrategyGenerationTruncated,
    SumStrategyLimits,
    SumStrategyTruncationReason,
    SumStrategyRankingComplete,
    SumStrategyRankingIncomplete,
    TriangularFormulaExecution,
    TriangularFormulaStrategyPlan,
    TriangularSequenceRecognition,
    WorkingMemoryFootprint,
    addition_method_candidates,
    generate_multiplication_procedures,
    generate_sum_strategies,
    price_multiplication_procedures,
    price_sum_strategies,
    recognize_triangular_sequence,
)
from gorith_rex.multiplication_procedures import NoPatternRecognition
from gorith_rex.sum_strategies import (
    ComplementToTenRecognition,
    DoubleRecognition,
    NearDoubleRecognition,
    NoPairRecognition,
)


def estimate() -> FactFluencyEstimate:
    return FactFluencyEstimate(
        LatencyInterval(
            Decimal("70"), Decimal("100"), Decimal("140"), Decimal("0.95"),
        ),
        ReliabilityInterval(
            Decimal("0.88"), Decimal("0.96"), Decimal("0.995"), Decimal("0.95"),
        ),
    )


def fact(kind: ArithmeticFactKind, left: int, right: int) -> ArithmeticFactKey:
    return ArithmeticFactKey.of(kind, left, right)


def profile(
    keys: tuple[ArithmeticFactKey, ...] = (),
    *,
    procedural_only: bool = False,
) -> ArithmeticFluencyProfile:
    entries = tuple(
        MeasuredFactFluency(key, estimate(), 20, "test-calibration-v1")
        for key in sorted(set(keys), key=lambda item: item.sort_key())
    )
    fallback = (
        ProceduralOnlyFactFallbackPolicy(FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT)
        if procedural_only
        else EstimatedFactFallbackPolicy(estimate(), FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT)
    )
    return ArithmeticFluencyProfile(
        ArithmeticPersonId("test-person"),
        ArithmeticFluencyProfileId("test-profile"),
        ArithmeticFluencyProfileVersion(1),
        entries,
        fallback,
        (),
        ProceduralOnlyPatternFallbackPolicy(PatternFallbackReason.NOT_MEASURED_IN_SNAPSHOT),
    )



def triangular_profile(sequence_length: int) -> ArithmeticFluencyProfile:
    selected = profile()
    key = ArithmeticPatternKey(ArithmeticPatternKind.TRIANGULAR_SEQUENCE, sequence_length)
    measured = MeasuredPatternFluency(key, estimate(), 20, "test-pattern-calibration-v1")
    return replace(selected, patterns=(measured,))


def test_triangular_recognition_requires_an_exact_permutation_and_profile_support() -> None:
    addends = (
        SumAddend(SumAddendIdentity("third"), 3),
        SumAddend(SumAddendIdentity("first"), 1),
        SumAddend(SumAddendIdentity("second"), 2),
    )

    recognition = recognize_triangular_sequence(addends, triangular_profile(3))

    assert isinstance(recognition, TriangularSequenceRecognition)
    assert recognition.source_order == tuple(item.identity for item in addends)
    assert isinstance(recognition.fluency, MeasuredPatternFluency)
    assert recognition.fluency.sample_count == 20
    assert recognize_triangular_sequence(addends, profile()) is None
    estimated_profile = replace(
        profile(),
        unmeasured_pattern_fallback=EstimatedPatternFallbackPolicy(
            estimate(), PatternFallbackReason.NOT_MEASURED_IN_SNAPSHOT,
        ),
    )
    estimated_recognition = recognize_triangular_sequence(addends, estimated_profile)
    assert isinstance(estimated_recognition, TriangularSequenceRecognition)
    assert isinstance(estimated_recognition.fluency, EstimatedFallbackPattern)
    assert recognize_triangular_sequence(
        (
            SumAddend(SumAddendIdentity("one"), 1),
            SumAddend(SumAddendIdentity("two"), 2),
            SumAddend(SumAddendIdentity("four"), 4),
        ),
        triangular_profile(3),
    ) is None


def test_triangular_formula_candidate_preserves_permuted_sources_and_bounds() -> None:
    addends = (
        SumAddend(SumAddendIdentity("third"), 3),
        SumAddend(SumAddendIdentity("first"), 1),
        SumAddend(SumAddendIdentity("second"), 2),
    )

    generation = generate_sum_strategies(addends, triangular_profile(3))
    assert isinstance(generation, SumStrategyGenerationComplete)
    formula = next(
        item for item in generation.candidates
        if isinstance(item, TriangularFormulaStrategyPlan)
    )

    assert formula.result == 6
    assert formula.execution == TriangularFormulaExecution(
        3,
        tuple(item.identity for item in addends),
        4,
        12,
        6,
    )
    assert formula.recognition.source_addends == addends
    assert formula.selection.candidate_count == len(generation.candidates)
    assert formula.selection.candidate_generation_complete

    bounded = generate_sum_strategies(
        addends,
        triangular_profile(3),
        SumStrategyLimits(max_candidates=1),
    )
    assert isinstance(bounded, SumStrategyGenerationTruncated)
    bounded_formula = next(
        item for item in bounded.candidates
        if isinstance(item, TriangularFormulaStrategyPlan)
    )
    assert bounded_formula.selection.candidate_generation_complete is False


def test_triangular_formula_pricing_separates_recognition_and_execution() -> None:
    addends = (
        SumAddend(SumAddendIdentity("one"), 1),
        SumAddend(SumAddendIdentity("two"), 2),
        SumAddend(SumAddendIdentity("three"), 3),
    )
    generation = generate_sum_strategies(addends, triangular_profile(3))
    ranked = price_sum_strategies(generation, DeterministicStrategyCosts())
    formula = next(
        item for item in ranked.ranked
        if isinstance(item.strategy, TriangularFormulaStrategyPlan)
    )

    assert formula.breakdown.retrieval.amount == 0
    assert formula.breakdown.procedure_execution.amount == 3
    assert formula.breakdown.recognition.amount == 2
    assert formula.breakdown.selection.amount == 1
    assert formula.breakdown.reorganization.amount == 0
    assert formula.breakdown.working_memory.amount == 1


def test_addition_candidates_separate_direct_retrieval_from_column_procedure() -> None:
    known = profile((fact(ArithmeticFactKind.ADDITION, 6, 4),))
    candidates = addition_method_candidates(6, 4, known)

    assert len(candidates) == 2
    assert isinstance(candidates[0], DirectAdditionRetrieval)
    assert isinstance(candidates[1], ColumnAdditionExecution)
    assert candidates[0].result == candidates[1].result == 10
    assert candidates[1].trace == ColumnAdditionTrace.from_operands(6, 4)


def test_procedural_only_fact_never_becomes_a_direct_retrieval_candidate() -> None:
    selected = profile(procedural_only=True)
    candidates = addition_method_candidates(7, 8, selected)

    assert len(candidates) == 1
    assert isinstance(candidates[0], ColumnAdditionExecution)


def test_near_double_is_a_composition_of_two_exact_addition_methods() -> None:
    selected = profile((
        fact(ArithmeticFactKind.ADDITION, 6, 6),
        fact(ArithmeticFactKind.ADDITION, 12, 1),
    ))
    candidates = addition_method_candidates(6, 7, selected, include_near_double=True)

    near_doubles = [
        item for item in candidates if isinstance(item, NearDoubleAdditionExecution)
    ]
    assert len(near_doubles) == 4  # direct/column choices for each of the two steps
    assert {
        (type(item.doubling).__name__, type(item.increment).__name__)
        for item in near_doubles
    } == {
        ("DirectAdditionRetrieval", "DirectAdditionRetrieval"),
        ("DirectAdditionRetrieval", "ColumnAdditionExecution"),
        ("ColumnAdditionExecution", "DirectAdditionRetrieval"),
        ("ColumnAdditionExecution", "ColumnAdditionExecution"),
    }
    assert all(item.doubling.result == 12 for item in near_doubles)
    assert all(item.increment.result == 13 for item in near_doubles)
    assert all(item.result == 13 for item in near_doubles)


def test_multiplication_candidates_include_direct_and_two_derived_fact_routes() -> None:
    selected = profile((
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 8),
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 7),
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 4),
        fact(ArithmeticFactKind.ADDITION, 49, 7),
        fact(ArithmeticFactKind.ADDITION, 28, 28),
    ))
    result = generate_multiplication_procedures(
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 8),
        selected,
    )

    assert not isinstance(result, MultiplicationGenerationTruncated)
    assert any(isinstance(item.procedure, DirectMultiplicationRetrieval) for item in result.candidates)
    assert any(isinstance(item.procedure, ProductPlusFactorDerivation) for item in result.candidates)
    assert any(isinstance(item.procedure, ProductDoublingDerivation) for item in result.candidates)
    assert any(isinstance(item.procedure, RepeatedAdditionMultiplication) for item in result.candidates)
    assert all(item.procedure.result == 56 for item in result.candidates)


def test_multiplication_can_derive_a_fact_without_directly_retrieving_the_target() -> None:
    selected = profile((
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 7),
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 4),
        fact(ArithmeticFactKind.ADDITION, 49, 7),
        fact(ArithmeticFactKind.ADDITION, 28, 28),
    ), procedural_only=True)
    result = generate_multiplication_procedures(
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 8),
        selected,
    )

    assert not isinstance(result, MultiplicationGenerationTruncated)
    assert not any(isinstance(item.procedure, DirectMultiplicationRetrieval) for item in result.candidates)
    assert any(isinstance(item.procedure, ProductPlusFactorDerivation) for item in result.candidates)
    assert any(isinstance(item.procedure, ProductDoublingDerivation) for item in result.candidates)


def test_multiplication_generation_surfaces_each_exhausted_bound() -> None:
    target = fact(ArithmeticFactKind.MULTIPLICATION, 7, 8)
    selected = profile()
    repeated_limited = generate_multiplication_procedures(
        target, selected, MultiplicationStrategyLimits(max_repeated_additions=3),
    )
    assert isinstance(repeated_limited, MultiplicationGenerationTruncated)
    assert repeated_limited.reasons

    candidate_limited = generate_multiplication_procedures(
        target, selected, MultiplicationStrategyLimits(max_candidates=1),
    )
    assert isinstance(candidate_limited, MultiplicationGenerationTruncated)


def test_multiplication_candidate_cannot_carry_unrelated_recognition_evidence() -> None:
    selected = profile((
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 7),
        fact(ArithmeticFactKind.ADDITION, 49, 7),
    ), procedural_only=True)
    result = generate_multiplication_procedures(
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 8), selected,
    )
    candidate = next(
        item for item in result.candidates
        if isinstance(item.procedure, ProductPlusFactorDerivation)
    )
    with pytest.raises(ValueError, match="does not match its procedure"):
        replace(candidate, recognition=NoPatternRecognition())


def test_sum_strategy_generation_preserves_source_identity_and_exact_value() -> None:
    selected = profile()
    addends = (
        SumAddend(SumAddendIdentity("term-a"), 6),
        SumAddend(SumAddendIdentity("term-b"), 3),
        SumAddend(SumAddendIdentity("term-c"), 4),
    )

    result = generate_sum_strategies(addends, selected)

    assert isinstance(result, SumStrategyGenerationComplete)
    assert result.pairs_examined == 3
    assert len(result.candidates) > 1
    assert any(isinstance(item.reorganization, PairRegroupingWitness) for item in result.candidates)
    for candidate in result.candidates:
        assert candidate.result == 13
        assert set(candidate.root.source_ids) == {
            SumAddendIdentity("term-a"),
            SumAddendIdentity("term-b"),
            SumAddendIdentity("term-c"),
        }
        assert len(candidate.root.source_ids) == 3


def test_sum_regrouping_witness_records_the_selected_complement_pair() -> None:
    addends = (
        SumAddend(SumAddendIdentity("six"), 6),
        SumAddend(SumAddendIdentity("three"), 3),
        SumAddend(SumAddendIdentity("four"), 4),
    )
    result = generate_sum_strategies(addends, profile())
    grouped = [
        item for item in result.candidates
        if isinstance(item.reorganization, PairRegroupingWitness)
        and item.reorganization.selected_pair == (
            SumAddendIdentity("six"), SumAddendIdentity("four"),
        )
    ]

    assert grouped
    assert all(item.reorganization.evaluation_order == (
        SumAddendIdentity("six"), SumAddendIdentity("four"), SumAddendIdentity("three"),
    ) for item in grouped)
    assert all(
        any(isinstance(node.recognition, ComplementToTenRecognition) for node in _walk(item.root))
        for item in grouped
    )


def test_sum_generation_groups_same_decimal_place_value_pair() -> None:
    addends = (
        SumAddend(SumAddendIdentity("three-hundreds"), 300),
        SumAddend(SumAddendIdentity("seven-units"), 7),
        SumAddend(SumAddendIdentity("four-hundreds"), 400),
    )
    generated = generate_sum_strategies(addends, profile())
    assert isinstance(generated, SumStrategyGenerationComplete)

    selected = next(
        item for item in generated.candidates
        if isinstance(item.reorganization, PairRegroupingWitness)
        and item.reorganization.selected_pair == (
            SumAddendIdentity("three-hundreds"),
            SumAddendIdentity("four-hundreds"),
        )
    )
    pair_node = next(
        node for node in _walk(selected.root)
        if isinstance(node.recognition, PlaceValueGroupRecognition)
    )
    assert pair_node.recognition.place == ArithmeticDigitPosition(2)
    assert pair_node.recognition.left_value == 300
    assert pair_node.recognition.right_value == 400
    assert pair_node.value == 700
    assert selected.reorganization.evaluation_order == (
        SumAddendIdentity("three-hundreds"),
        SumAddendIdentity("four-hundreds"),
        SumAddendIdentity("seven-units"),
    )
    assert selected.root.method.left_operand == 700
    assert selected.root.method.right_operand == 7
    assert selected.root.method.result == selected.result == 707


def test_place_value_recognition_refuses_ambiguous_or_unbounded_shapes() -> None:
    left = SumAddendIdentity("left")
    right = SumAddendIdentity("right")
    with pytest.raises(ValueError, match="non-units"):
        PlaceValueGroupRecognition(left, right, 30, 40, ArithmeticDigitPosition(0))
    with pytest.raises(ValueError, match="zero digits below"):
        PlaceValueGroupRecognition(left, right, 31, 40, ArithmeticDigitPosition(1))
    with pytest.raises(ValueError, match="exactly one nonzero digit"):
        PlaceValueGroupRecognition(left, right, 3000, 4000, ArithmeticDigitPosition(2))
    with pytest.raises(TypeError, match="requires an ArithmeticDigitPosition"):
        PlaceValueGroupRecognition(left, right, 300, 400, 2)  # type: ignore[arg-type]


def test_place_value_group_recognition_is_priced_by_injected_cost_model() -> None:
    addends = (
        SumAddend(SumAddendIdentity("three-hundreds"), 300),
        SumAddend(SumAddendIdentity("seven-units"), 7),
        SumAddend(SumAddendIdentity("four-hundreds"), 400),
    )
    generation = generate_sum_strategies(addends, profile())
    assert isinstance(generation, SumStrategyGenerationComplete)

    # The injected model's recognition charge is synthetic, not a calibrated coefficient.
    ranked = price_sum_strategies(generation, DeterministicStrategyCosts())
    assert isinstance(ranked, SumStrategyRankingComplete)
    selected = next(
        item for item in ranked.ranked
        if isinstance(item.strategy.reorganization, PairRegroupingWitness)
        and any(
            isinstance(node.recognition, PlaceValueGroupRecognition)
            for node in _walk(item.strategy.root)
        )
    )
    assert selected.strategy.result == 707
    assert selected.breakdown.recognition == Cost.parse(2)
    assert selected.breakdown.reorganization == Cost.parse(1)


def test_sum_generation_groups_multiple_disjoint_source_pairs() -> None:
    addends = (
        SumAddend(SumAddendIdentity("six"), 6),
        SumAddend(SumAddendIdentity("one-a"), 1),
        SumAddend(SumAddendIdentity("four"), 4),
        SumAddend(SumAddendIdentity("one-b"), 1),
    )
    generated = generate_sum_strategies(addends, profile())
    assert isinstance(generated, SumStrategyGenerationComplete)
    assert generated.multi_pair_groupings_examined == 1

    selected = next(
        item for item in generated.candidates
        if isinstance(item.reorganization, MultiPairRegroupingWitness)
    )
    assert isinstance(selected.selection, MultiPairGroupingSelectionEvidence)
    assert selected.reorganization.selected_pairs == (
        (SumAddendIdentity("six"), SumAddendIdentity("four")),
        (SumAddendIdentity("one-a"), SumAddendIdentity("one-b")),
    )
    assert selected.selection.selected_pairs == selected.reorganization.selected_pairs
    assert selected.selection.groupings_examined == generated.multi_pair_groupings_examined
    assert selected.reorganization.evaluation_order == (
        SumAddendIdentity("six"),
        SumAddendIdentity("four"),
        SumAddendIdentity("one-a"),
        SumAddendIdentity("one-b"),
    )
    assert selected.root.source_ids == selected.reorganization.evaluation_order
    assert selected.result == 12

    pair_nodes = tuple(
        node for node in _walk(selected.root)
        if not isinstance(node.recognition, NoPairRecognition)
    )
    assert tuple(node.source_ids for node in pair_nodes) == selected.reorganization.selected_pairs
    assert tuple(node.value for node in pair_nodes) == (10, 2)
    assert selected.root.method.left_operand == 10
    assert selected.root.method.right_operand == 2
    assert selected.root.method.result == 12


def test_sum_multi_pair_probe_budget_is_explicit_and_truncates() -> None:
    addends = (
        SumAddend(SumAddendIdentity("six"), 6),
        SumAddend(SumAddendIdentity("zero-a"), 0),
        SumAddend(SumAddendIdentity("four"), 4),
        SumAddend(SumAddendIdentity("zero-b"), 0),
        SumAddend(SumAddendIdentity("eight"), 8),
        SumAddend(SumAddendIdentity("two"), 2),
    )
    generated = generate_sum_strategies(
        addends,
        profile(),
        SumStrategyLimits(max_multi_pair_probes=1),
    )
    assert isinstance(generated, SumStrategyGenerationTruncated)
    assert SumStrategyTruncationReason.MULTI_PAIR_PROBE_LIMIT in generated.reasons
    assert generated.multi_pair_groupings_examined == 1
    assert any(
        isinstance(item.reorganization, MultiPairRegroupingWitness)
        for item in generated.candidates
    )
    with pytest.raises(ValueError, match="between 1 and 256"):
        SumStrategyLimits(max_multi_pair_probes=0)
    with pytest.raises(ValueError, match="between 1 and 256"):
        SumStrategyLimits(max_multi_pair_probes=257)


def test_sum_recognition_prefers_double_over_units_complement() -> None:
    addends = (
        SumAddend(SumAddendIdentity("five-a"), 5),
        SumAddend(SumAddendIdentity("five-b"), 5),
    )
    result = generate_sum_strategies(addends, profile())
    assert isinstance(result, SumStrategyGenerationComplete)
    grouped = [item for item in result.candidates if isinstance(item.reorganization, PairRegroupingWitness)]
    assert grouped
    for item in grouped:
        recognized = [
            node for node in _walk(item.root)
            if not isinstance(node.recognition, NoPairRecognition)
        ]
        assert len(recognized) == 1
        assert isinstance(recognized[0].recognition, DoubleRecognition)


def test_sum_pair_types_cover_complement_double_and_near_double() -> None:
    selected = profile()
    cases = (
        ((6, 4), ComplementToTenRecognition),
        ((5, 5), DoubleRecognition),
        ((6, 7), NearDoubleRecognition),
    )
    for values, expected_type in cases:
        addends = (
            SumAddend(SumAddendIdentity("left"), values[0]),
            SumAddend(SumAddendIdentity("right"), values[1]),
        )
        result = generate_sum_strategies(addends, selected)
        grouped = [item for item in result.candidates if isinstance(item.reorganization, PairRegroupingWitness)]
        assert grouped
        assert any(
            isinstance(node.recognition, expected_type)
            for item in grouped
            for node in _walk(item.root)
        )


def test_sum_generation_bounds_are_explicit_and_never_report_complete() -> None:
    addends = tuple(
        SumAddend(SumAddendIdentity(f"term-{index}"), value)
        for index, value in enumerate((1, 2, 4, 8))
    )
    addend_limited = generate_sum_strategies(
        addends, profile(), SumStrategyLimits(max_addends=3),
    )
    assert isinstance(addend_limited, SumStrategyGenerationTruncated)
    assert addend_limited.reasons

    pair_limited = generate_sum_strategies(
        addends, profile(), SumStrategyLimits(max_pair_probes=1),
    )
    assert isinstance(pair_limited, SumStrategyGenerationTruncated)

    candidate_limited = generate_sum_strategies(
        addends[:3], profile(), SumStrategyLimits(max_candidates=1),
    )
    assert isinstance(candidate_limited, SumStrategyGenerationTruncated)


class DeterministicStrategyCosts:
    identity = "test-strategy-costs-v1"

    def retrieval_cost(self, facts: tuple[object, ...]) -> Cost:
        return Cost.parse(len(facts))

    def procedure_execution_cost(
        self,
        column_traces: tuple[ColumnAdditionTrace, ...],
        procedural_only_facts: tuple[object, ...],
    ) -> Cost:
        return Cost.parse(len(column_traces) + len(procedural_only_facts))

    def formula_execution_cost(self, execution: TriangularFormulaExecution) -> Cost:
        return Cost.parse(execution.sequence_length)

    def declarative_rule_execution_cost(
        self,
        witness: ArithmeticProcedureExecutionWitness,
    ) -> Cost:
        return Cost.parse(len(witness.operations))

    def recognition_cost(self, evidence: tuple[object, ...]) -> Cost:
        return Cost.parse(2 * len(evidence))

    def selection_cost(self, evidence: object) -> Cost:
        return Cost.parse(getattr(evidence, "pairs_examined", 1))

    def reorganization_cost(self, evidence: object) -> Cost:
        return Cost.parse(int(isinstance(
            evidence, (
                PairRegroupingWitness,
                MultiPairRegroupingWitness,
                ProductPairRegroupingWitness,
            ),
        )))

    def working_memory_cost(self, footprint: WorkingMemoryFootprint) -> Cost:
        return Cost.parse(footprint.peak_live_intermediate_count)


def _walk(root: object):
    from gorith_rex import SumAdditionNode
    if isinstance(root, SumAddendLeaf):
        return
    if isinstance(root, SumAdditionNode):
        yield from _walk(root.left)
        yield from _walk(root.right)
        yield root


def test_strategy_cost_breakdown_keeps_components_separate_and_ranked() -> None:
    addends = (
        SumAddend(SumAddendIdentity("term-a"), 6),
        SumAddend(SumAddendIdentity("term-b"), 3),
        SumAddend(SumAddendIdentity("term-c"), 4),
    )
    generation = generate_sum_strategies(addends, profile())
    assert isinstance(generation, SumStrategyGenerationComplete)

    ranked = price_sum_strategies(generation, DeterministicStrategyCosts())

    assert isinstance(ranked, SumStrategyRankingComplete)
    assert ranked.ranked
    for item in ranked.ranked:
        parts = item.breakdown
        assert parts.total == (
            parts.retrieval
            + parts.procedure_execution
            + parts.recognition
            + parts.selection
            + parts.reorganization
            + parts.working_memory
        )
    grouped = next(
        item for item in ranked.ranked
        if isinstance(item.strategy.reorganization, PairRegroupingWitness)
    )
    assert grouped.breakdown.recognition.amount > 0
    assert grouped.breakdown.reorganization.amount > 0
    assert grouped.breakdown.working_memory.amount > 0


def test_pricing_preserves_incomplete_candidate_generation_status() -> None:
    addends = (
        SumAddend(SumAddendIdentity("a"), 6),
        SumAddend(SumAddendIdentity("b"), 3),
        SumAddend(SumAddendIdentity("c"), 4),
        SumAddend(SumAddendIdentity("d"), 2),
    )
    generation = generate_sum_strategies(
        addends, profile(), SumStrategyLimits(max_pair_probes=1),
    )
    assert isinstance(generation, SumStrategyGenerationTruncated)
    ranked = price_sum_strategies(generation, DeterministicStrategyCosts())
    assert isinstance(ranked, SumStrategyRankingIncomplete)


def test_multiplication_cost_breakdown_is_available_for_generated_routes() -> None:
    selected = profile((
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 7),
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 4),
        fact(ArithmeticFactKind.ADDITION, 49, 7),
        fact(ArithmeticFactKind.ADDITION, 28, 28),
    ))
    generation = generate_multiplication_procedures(
        fact(ArithmeticFactKind.MULTIPLICATION, 7, 8), selected,
    )
    ranked = price_multiplication_procedures(generation, DeterministicStrategyCosts())
    assert ranked.ranked
    assert all(item.breakdown.total.amount >= 0 for item in ranked.ranked)


def test_two_addend_sum_has_no_retained_intermediate_result() -> None:
    addends = (
        SumAddend(SumAddendIdentity("a"), 2),
        SumAddend(SumAddendIdentity("b"), 3),
    )
    generation = generate_sum_strategies(addends, profile())
    assert isinstance(generation, SumStrategyGenerationComplete)
    ranked = price_sum_strategies(generation, DeterministicStrategyCosts())
    assert isinstance(ranked, SumStrategyRankingComplete)
    assert all(item.breakdown.working_memory.amount == 0 for item in ranked.ranked)
