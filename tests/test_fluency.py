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
    ColumnSubtractionColumn,
    ColumnSubtractionTrace,
    DecimalShiftDirection,
    DecimalShiftPlaces,
    DecimalShiftTrace,
    SignedColumnSubtractionTrace,
    SignedSubtractionMagnitudeAddition,
    SignedSubtractionMagnitudeDifference,
    SignedSubtractionResultSign,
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



def _reference_column_subtraction(
    minuend: int,
    subtrahend: int,
) -> tuple[int, int]:
    """Independent decimal reference: result and number of outgoing borrows."""
    remaining_minuend = minuend
    remaining_subtrahend = subtrahend
    borrow = 0
    result = 0
    place = 1
    borrow_count = 0
    first_column = True
    while (
        first_column or remaining_minuend or remaining_subtrahend or borrow
    ):
        first_column = False
        difference = (
            remaining_minuend % 10
            - remaining_subtrahend % 10
            - borrow
        )
        borrow = int(difference < 0)
        borrow_count += borrow
        result += (difference % 10) * place
        remaining_minuend //= 10
        remaining_subtrahend //= 10
        place *= 10
    return result, borrow_count


def test_column_subtraction_trace_replays_a_multi_column_borrow_chain() -> None:
    trace = ColumnSubtractionTrace.from_operands(1000, 1)
    assert trace.result == 999
    assert trace.replay() == 999
    assert tuple(column.index for column in trace.columns) == (0, 1, 2, 3)
    assert tuple(column.minuend_digit for column in trace.columns) == (0, 0, 0, 1)
    assert tuple(column.subtrahend_digit for column in trace.columns) == (1, 0, 0, 0)
    assert tuple(column.incoming_borrow for column in trace.columns) == (0, 1, 1, 1)
    assert tuple(column.column_difference for column in trace.columns) == (-1, -1, -1, 0)
    assert tuple(column.result_digit for column in trace.columns) == (9, 9, 9, 0)
    assert tuple(column.outgoing_borrow for column in trace.columns) == (1, 1, 1, 0)


def test_column_subtraction_trace_includes_one_column_for_zero_minus_zero() -> None:
    trace = ColumnSubtractionTrace.from_operands(0, 0)
    assert trace.result == 0
    assert trace.columns == (ColumnSubtractionColumn(0, 0, 0, 0, 0, 0, 0),)


def test_column_subtraction_trace_matches_exhaustive_two_digit_reference() -> None:
    for minuend in range(100):
        for subtrahend in range(minuend + 1):
            trace = ColumnSubtractionTrace.from_operands(minuend, subtrahend)
            expected_result, expected_borrows = _reference_column_subtraction(
                minuend, subtrahend,
            )
            assert trace.result == expected_result
            assert trace.replay() == expected_result
            assert sum(column.outgoing_borrow for column in trace.columns) == expected_borrows
            assert trace.columns[-1].outgoing_borrow == 0


def test_column_subtraction_transition_rejects_invalid_or_tampered_state() -> None:
    with pytest.raises(ValueError, match="incoming borrow"):
        ColumnSubtractionColumn(0, 0, 0, 2, -2, 8, 1)
    with pytest.raises(ValueError, match="column difference"):
        ColumnSubtractionColumn(0, 0, 1, 0, 0, 9, 1)
    with pytest.raises(ValueError, match="outgoing borrow"):
        ColumnSubtractionColumn(0, 0, 1, 0, -1, 9, 0)

    trace = ColumnSubtractionTrace.from_operands(89, 11)
    inconsistent_first = ColumnSubtractionColumn(0, 8, 1, 0, 7, 7, 0)
    with pytest.raises(ValueError, match="exact operands"):
        ColumnSubtractionTrace(89, 11, (inconsistent_first, *trace.columns[1:]))
    with pytest.raises(ValueError, match="exact operands"):
        ColumnSubtractionTrace(89, 11, trace.columns[:-1])


def test_column_subtraction_trace_rejects_unsupported_domains_and_widths() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        ColumnSubtractionTrace.from_operands(-1, 0)
    with pytest.raises(ValueError, match="minuend >= subtrahend"):
        ColumnSubtractionTrace.from_operands(3, 4)
    with pytest.raises(TypeError, match="exact integers"):
        ColumnSubtractionTrace.from_operands(True, 0)
    with pytest.raises(ValueError, match="within 64 digits"):
        ColumnSubtractionTrace.from_operands(10 ** 64, 0)

    maximum = ColumnSubtractionTrace.from_operands(10 ** 64 - 1, 1)
    assert len(maximum.columns) == 64
    assert maximum.replay() == 10 ** 64 - 2



def test_signed_column_subtraction_selects_exact_magnitude_branches() -> None:
    cases = (
        (-37, 58, -95, SignedSubtractionMagnitudeAddition),
        (37, -58, 95, SignedSubtractionMagnitudeAddition),
        (5, 8, -3, SignedSubtractionMagnitudeDifference),
        (-8, -5, -3, SignedSubtractionMagnitudeDifference),
        (-5, -8, 3, SignedSubtractionMagnitudeDifference),
        (0, 5, -5, SignedSubtractionMagnitudeDifference),
        (5, 0, 5, SignedSubtractionMagnitudeDifference),
        (0, -5, 5, SignedSubtractionMagnitudeDifference),
        (-5, 0, -5, SignedSubtractionMagnitudeDifference),
        (0, 0, 0, SignedSubtractionMagnitudeDifference),
    )
    for minuend, subtrahend, expected, operation_type in cases:
        trace = SignedColumnSubtractionTrace.from_operands(minuend, subtrahend)
        assert trace.result == expected
        assert trace.replay() == expected
        assert trace.result_sign is (
            SignedSubtractionResultSign.NEGATIVE if expected < 0
            else SignedSubtractionResultSign.POSITIVE if expected > 0
            else SignedSubtractionResultSign.ZERO
        )
        assert isinstance(trace.magnitude_operation, operation_type)


def test_signed_column_subtraction_replays_exhaustive_small_integer_domain() -> None:
    for minuend in range(-99, 100):
        for subtrahend in range(-99, 100):
            trace = SignedColumnSubtractionTrace.from_operands(minuend, subtrahend)
            expected = minuend - subtrahend
            assert trace.result == expected
            assert trace.replay() == expected
            opposite_nonzero_signs = (
                (minuend < 0 < subtrahend)
                or (subtrahend < 0 < minuend)
            )
            if opposite_nonzero_signs:
                assert isinstance(
                    trace.magnitude_operation,
                    SignedSubtractionMagnitudeAddition,
                )
                assert trace.magnitude_operation.trace.left_operand == abs(minuend)
                assert trace.magnitude_operation.trace.right_operand == abs(subtrahend)
            else:
                assert isinstance(
                    trace.magnitude_operation,
                    SignedSubtractionMagnitudeDifference,
                )
                assert trace.magnitude_operation.trace.minuend == max(
                    abs(minuend), abs(subtrahend),
                )
                assert trace.magnitude_operation.trace.subtrahend == min(
                    abs(minuend), abs(subtrahend),
                )


def test_signed_column_subtraction_allows_a_carry_output_beyond_source_width() -> None:
    operand = 10 ** 64 - 1
    trace = SignedColumnSubtractionTrace.from_operands(-operand, operand)
    assert isinstance(trace.magnitude_operation, SignedSubtractionMagnitudeAddition)
    assert trace.result == -(2 * operand)
    assert trace.replay() == -(2 * operand)
    assert len(trace.magnitude_operation.trace.columns) == 65


def test_signed_column_subtraction_refuses_tampered_branches_and_out_of_bound_inputs() -> None:
    magnitude_difference = ColumnSubtractionTrace.from_operands(8, 5)
    wrong_branch = SignedSubtractionMagnitudeDifference(magnitude_difference)
    with pytest.raises(TypeError, match="opposite-sign subtraction requires"):
        SignedColumnSubtractionTrace(-5, 8, wrong_branch)

    magnitude_addition = ColumnAdditionTrace.from_operands(5, 8)
    wrong_addition_order = SignedSubtractionMagnitudeAddition(
        ColumnAdditionTrace.from_operands(8, 5),
    )
    with pytest.raises(ValueError, match="ordered source magnitudes"):
        SignedColumnSubtractionTrace(-5, 8, wrong_addition_order)

    with pytest.raises(TypeError, match="same-sign or zero subtraction requires"):
        SignedColumnSubtractionTrace(5, 8, SignedSubtractionMagnitudeAddition(
            magnitude_addition,
        ))
    with pytest.raises(ValueError, match="within 64 magnitude digits"):
        SignedColumnSubtractionTrace.from_operands(-(10 ** 64), 0)
    with pytest.raises(TypeError, match="exact integers"):
        SignedColumnSubtractionTrace.from_operands(True, 0)



def test_decimal_shift_trace_preserves_signed_direction_and_exact_replay() -> None:
    cases = (
        (123, 2, 12300, DecimalShiftDirection.LEFT),
        (-123, 2, -12300, DecimalShiftDirection.LEFT),
        (12300, -2, 123, DecimalShiftDirection.RIGHT),
        (-12300, -2, -123, DecimalShiftDirection.RIGHT),
        (0, -64, 0, DecimalShiftDirection.RIGHT),
        (7, 0, 7, DecimalShiftDirection.IDENTITY),
        (-45, 1, -450, DecimalShiftDirection.LEFT),
    )
    for source_value, places_value, expected, direction in cases:
        trace = DecimalShiftTrace.from_operands(
            source_value, DecimalShiftPlaces(places_value),
        )
        assert trace.result == expected
        assert trace.replay() == expected
        assert trace.direction is direction


def test_decimal_shift_trace_exhaustively_matches_signed_small_integer_reference() -> None:
    for source_value in range(-99, 100):
        for places_value in range(-2, 3):
            places = DecimalShiftPlaces(places_value)
            if places_value < 0:
                divisor = 10 ** (-places_value)
                if source_value % divisor != 0:
                    with pytest.raises(ValueError, match="exact divisibility"):
                        DecimalShiftTrace.from_operands(source_value, places)
                    continue
                expected = source_value // divisor
            else:
                expected = source_value * (10 ** places_value)
            trace = DecimalShiftTrace.from_operands(source_value, places)
            assert trace.result == expected
            assert trace.replay() == expected


def test_decimal_shift_trace_enforces_source_place_and_result_bounds() -> None:
    maximum_source = 10 ** 64 - 1
    trace = DecimalShiftTrace.from_operands(
        maximum_source, DecimalShiftPlaces(64),
    )
    assert trace.result == maximum_source * (10 ** 64)
    assert len(str(trace.result)) == 128
    assert trace.replay() == trace.result

    with pytest.raises(ValueError, match="within ±64"):
        DecimalShiftPlaces(65)
    with pytest.raises(TypeError, match="exact integer"):
        DecimalShiftPlaces(True)
    with pytest.raises(ValueError, match="64 magnitude digits"):
        DecimalShiftTrace.from_operands(10 ** 64, DecimalShiftPlaces(0))
    with pytest.raises(TypeError, match="exact integer"):
        DecimalShiftTrace.from_operands(True, DecimalShiftPlaces(0))
    with pytest.raises(ValueError, match="exact divisibility"):
        DecimalShiftTrace.from_operands(-123, DecimalShiftPlaces(-1))
