from __future__ import annotations

import pytest

from gorith_rex.decimal_shift import (
    DecimalShiftDirection,
    DecimalShiftPlaces,
    DecimalShiftTrace,
)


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
