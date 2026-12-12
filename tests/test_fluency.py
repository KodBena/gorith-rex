from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from gorith_rex.fluency import (
    ArithmeticFactKey,
    ArithmeticFactKind,
    ArithmeticPatternKey,
    ArithmeticPatternKind,
    ArithmeticFluencyProfile,
    ArithmeticFluencyProfileId,
    ArithmeticFluencyProfileVersion,
    ArithmeticPersonId,
    ColumnAdditionColumn,
    ColumnAdditionTrace,
    EstimatedFactFallbackPolicy,
    EstimatedFallbackFact,
    FactFallbackReason,
    FactFluencyEstimate,
    LatencyInterval,
    MeasuredFactFluency,
    MeasuredPatternFluency,
    ProceduralOnlyFact,
    ProceduralOnlyPattern,
    ProceduralOnlyFactFallbackPolicy,
    ProceduralOnlyPatternFallbackPolicy,
    PatternFallbackReason,
    ReliabilityInterval,
)


def estimate() -> FactFluencyEstimate:
    return FactFluencyEstimate(
        LatencyInterval(
            Decimal("80"),
            Decimal("100"),
            Decimal("130"),
            Decimal("0.95"),
        ),
        ReliabilityInterval(
            Decimal("0.92"),
            Decimal("0.97"),
            Decimal("0.99"),
            Decimal("0.95"),
        ),
    )


def measured(key: ArithmeticFactKey) -> MeasuredFactFluency:
    return MeasuredFactFluency(key, estimate(), 24, "calibration-2026-12")


def profile(
    facts: tuple[MeasuredFactFluency, ...] = (),
    *,
    fallback: EstimatedFactFallbackPolicy | ProceduralOnlyFactFallbackPolicy | None = None,
) -> ArithmeticFluencyProfile:
    selected_fallback = fallback or EstimatedFactFallbackPolicy(
        estimate(),
        FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT,
    )
    return ArithmeticFluencyProfile(
        ArithmeticPersonId("person-opaque-1"),
        ArithmeticFluencyProfileId("fluency-profile-1"),
        ArithmeticFluencyProfileVersion(1),
        facts,
        selected_fallback,
        (),
        ProceduralOnlyPatternFallbackPolicy(PatternFallbackReason.NOT_MEASURED_IN_SNAPSHOT),
    )


def test_commutative_fact_keys_have_one_canonical_identity() -> None:
    assert ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, 6, 4) == (
        ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, 4, 6)
    )
    assert ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, 8, 7) == (
        ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, 7, 8)
    )
    assert ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, 4, 6).value == 10
    assert ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, 7, 8).value == 56


def test_non_commutative_fact_keys_preserve_operand_order() -> None:
    assert ArithmeticFactKey.of(ArithmeticFactKind.SUBTRACTION, 9, 4) != (
        ArithmeticFactKey.of(ArithmeticFactKind.SUBTRACTION, 4, 9)
    )
    assert ArithmeticFactKey.of(ArithmeticFactKind.SUBTRACTION, 4, 9).value == -5
    assert ArithmeticFactKey.of(ArithmeticFactKind.EXACT_DIVISION, 12, 3).value == 4


def test_fact_key_rejects_noncanonical_direct_construction() -> None:
    with pytest.raises(ValueError, match="canonicalized"):
        ArithmeticFactKey(ArithmeticFactKind.ADDITION, 6, 4)
    with pytest.raises(TypeError, match="integers"):
        ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, True, 8)
    with pytest.raises(ValueError, match="non-negative"):
        ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, -1, 8)
    with pytest.raises(ValueError, match="denominator"):
        ArithmeticFactKey.of(ArithmeticFactKind.EXACT_DIVISION, 12, 0)
    with pytest.raises(ValueError, match="integer result"):
        ArithmeticFactKey.of(ArithmeticFactKind.EXACT_DIVISION, 10, 3)


def test_profile_lookup_distinguishes_measured_from_estimated_fallback() -> None:
    key = ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, 6, 4)
    profile_snapshot = profile((measured(key),))
    measured_lookup = profile_snapshot.lookup(ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, 4, 6))
    fallback_lookup = profile_snapshot.lookup(
        ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, 7, 8)
    )
    assert isinstance(measured_lookup, MeasuredFactFluency)
    assert measured_lookup.sample_count == 24
    assert measured_lookup.calibration_id == "calibration-2026-12"
    assert isinstance(fallback_lookup, EstimatedFallbackFact)
    assert fallback_lookup.reason is FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT
    assert fallback_lookup.estimate.latency.median_ms == Decimal("100")


def test_profile_can_refuse_to_assume_direct_retrieval_for_unmeasured_facts() -> None:
    selected = profile(
        fallback=ProceduralOnlyFactFallbackPolicy(FactFallbackReason.OUTSIDE_CALIBRATION_SCOPE),
    )
    lookup = selected.lookup(ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, 7, 8))
    assert isinstance(lookup, ProceduralOnlyFact)
    assert lookup.reason is FactFallbackReason.OUTSIDE_CALIBRATION_SCOPE


def test_profile_rejects_duplicate_canonical_facts() -> None:
    key = ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, 6, 4)
    entry = measured(key)
    with pytest.raises(ValueError, match="duplicate canonical"):
        profile((entry, entry))


def test_profile_requires_canonical_order_for_deterministic_snapshots() -> None:
    early = measured(ArithmeticFactKey.of(ArithmeticFactKind.ADDITION, 1, 2))
    late = measured(ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, 2, 3))
    with pytest.raises(ValueError, match="canonical key order"):
        profile((late, early))


def test_fluency_intervals_reject_invalid_bounds_and_confidence() -> None:
    with pytest.raises(ValueError, match="latency interval"):
        LatencyInterval(Decimal("120"), Decimal("100"), Decimal("130"), Decimal("0.95"))
    with pytest.raises(ValueError, match="reliability interval"):
        ReliabilityInterval(
            Decimal("0.8"), Decimal("0.7"), Decimal("0.9"), Decimal("0.95")
        )
    with pytest.raises(ValueError, match="confidence level"):
        LatencyInterval(Decimal("80"), Decimal("100"), Decimal("130"), Decimal("1"))


def test_measured_fact_requires_observations_and_provenance() -> None:
    key = ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, 7, 8)
    with pytest.raises(ValueError, match="at least one observation"):
        MeasuredFactFluency(key, estimate(), 0, "calibration-2026-12")
    with pytest.raises(ValueError, match="provenance"):
        MeasuredFactFluency(key, estimate(), 1, " ")


def test_column_addition_trace_propagates_a_multi_column_carry_chain() -> None:
    trace = ColumnAdditionTrace.from_operands(999, 1)
    assert trace.result == 1000
    assert trace.replay() == 1000
    assert tuple(column.index for column in trace.columns) == (0, 1, 2, 3)
    assert tuple(column.left_digit for column in trace.columns) == (9, 9, 9, 0)
    assert tuple(column.right_digit for column in trace.columns) == (1, 0, 0, 0)
    assert tuple(column.incoming_carry for column in trace.columns) == (0, 1, 1, 1)
    assert tuple(column.column_total for column in trace.columns) == (10, 10, 10, 1)
    assert tuple(column.result_digit for column in trace.columns) == (0, 0, 0, 1)
    assert tuple(column.outgoing_carry for column in trace.columns) == (1, 1, 1, 0)


def test_column_addition_trace_includes_one_column_for_zero_plus_zero() -> None:
    trace = ColumnAdditionTrace.from_operands(0, 0)
    assert trace.result == 0
    assert trace.columns == (ColumnAdditionColumn(0, 0, 0, 0, 0, 0, 0),)


def test_column_addition_trace_rejects_tampered_or_incomplete_evidence() -> None:
    trace = ColumnAdditionTrace.from_operands(89, 11)
    with pytest.raises(ValueError, match="result digit"):
        replace(trace.columns[0], result_digit=1)
    # This alternative is locally valid arithmetic but not evidence for 89 + 11.
    inconsistent_first = ColumnAdditionColumn(0, 8, 2, 0, 10, 0, 1)
    with pytest.raises(ValueError, match="exact operands"):
        ColumnAdditionTrace(89, 11, (inconsistent_first, *trace.columns[1:]))
    with pytest.raises(ValueError, match="exact operands"):
        ColumnAdditionTrace(89, 11, trace.columns[:-1])


def test_column_addition_trace_rejects_negative_and_boolean_operands() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        ColumnAdditionTrace.from_operands(-1, 1)
    with pytest.raises(TypeError, match="integers"):
        ColumnAdditionTrace.from_operands(True, 1)


def test_profile_lookup_distinguishes_measured_pattern_from_fallback() -> None:
    key = ArithmeticPatternKey(ArithmeticPatternKind.TRIANGULAR_SEQUENCE, 5)
    measured_pattern = MeasuredPatternFluency(key, estimate(), 18, "patterns-v1")
    snapshot = ArithmeticFluencyProfile(
        ArithmeticPersonId("person-opaque-1"),
        ArithmeticFluencyProfileId("fluency-profile-2"),
        ArithmeticFluencyProfileVersion(1),
        (),
        EstimatedFactFallbackPolicy(estimate(), FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT),
        (measured_pattern,),
        ProceduralOnlyPatternFallbackPolicy(PatternFallbackReason.NOT_MEASURED_IN_SNAPSHOT),
    )
    assert snapshot.lookup_pattern(key) == measured_pattern
    fallback = snapshot.lookup_pattern(
        ArithmeticPatternKey(ArithmeticPatternKind.TRIANGULAR_SEQUENCE, 7)
    )
    assert isinstance(fallback, ProceduralOnlyPattern)


def test_pattern_keys_and_profile_snapshots_reject_invalid_pattern_states() -> None:
    with pytest.raises(ValueError, match="at least three"):
        ArithmeticPatternKey(ArithmeticPatternKind.TRIANGULAR_SEQUENCE, 2)
    key = ArithmeticPatternKey(ArithmeticPatternKind.TRIANGULAR_SEQUENCE, 5)
    entry = MeasuredPatternFluency(key, estimate(), 18, "patterns-v1")
    args = (
        ArithmeticPersonId("person-opaque-1"),
        ArithmeticFluencyProfileId("fluency-profile-3"),
        ArithmeticFluencyProfileVersion(1),
        (),
        EstimatedFactFallbackPolicy(estimate(), FactFallbackReason.NOT_MEASURED_IN_SNAPSHOT),
    )
    with pytest.raises(ValueError, match="duplicate canonical pattern"):
        ArithmeticFluencyProfile(
            *args,
            (entry, entry),
            ProceduralOnlyPatternFallbackPolicy(PatternFallbackReason.NOT_MEASURED_IN_SNAPSHOT),
        )
