from __future__ import annotations

import pytest

from gorith_rex.decimal_arithmetic import decimal_power_of_ten
from gorith_rex.decimal_concatenation import (
    DecimalConcatenationTrace,
    DecimalConcatenationWidth,
)


def test_decimal_power_of_ten_is_an_exact_bounded_integer_helper() -> None:
    assert decimal_power_of_ten(0) == 1
    assert decimal_power_of_ten(64) == 10 ** 64
    with pytest.raises(TypeError, match="exact integer"):
        decimal_power_of_ten(True)
    with pytest.raises(ValueError, match="between 0 and 64"):
        decimal_power_of_ten(65)


def test_decimal_concatenation_trace_preserves_explicit_suffix_width() -> None:
    cases = (
        (12, 34, 2, 1234),
        (12, 4, 2, 1204),
        (7, 0, 2, 700),
        (0, 7, 3, 7),
        (0, 0, 1, 0),
        (99, 99, 2, 9999),
    )
    for prefix, suffix, width, expected in cases:
        trace = DecimalConcatenationTrace.from_operands(
            prefix, suffix, DecimalConcatenationWidth(width),
        )
        assert trace.result == expected
        assert trace.replay() == expected
        assert trace.suffix_width.value == width


def test_decimal_concatenation_trace_exhaustively_matches_small_width_reference() -> None:
    for width in (1, 2):
        for prefix in range(100):
            for suffix in range(10 ** width):
                trace = DecimalConcatenationTrace.from_operands(
                    prefix, suffix, DecimalConcatenationWidth(width),
                )
                assert trace.result == prefix * (10 ** width) + suffix
                assert trace.replay() == trace.result


def test_decimal_concatenation_trace_enforces_the_128_digit_result_bound() -> None:
    maximum_block = 10 ** 64 - 1
    trace = DecimalConcatenationTrace.from_operands(
        maximum_block,
        maximum_block,
        DecimalConcatenationWidth(64),
    )
    assert trace.result == 10 ** 128 - 1
    assert len(str(trace.result)) == 128
    assert trace.replay() == trace.result


def test_decimal_concatenation_trace_refuses_unsafe_or_untyped_blocks() -> None:
    width = DecimalConcatenationWidth(2)
    with pytest.raises(ValueError, match="between 1 and 64"):
        DecimalConcatenationWidth(0)
    with pytest.raises(ValueError, match="between 1 and 64"):
        DecimalConcatenationWidth(65)
    with pytest.raises(TypeError, match="exact integer"):
        DecimalConcatenationWidth(True)
    with pytest.raises(ValueError, match="prefix must be non-negative"):
        DecimalConcatenationTrace.from_operands(-1, 2, width)
    with pytest.raises(ValueError, match="suffix must be non-negative"):
        DecimalConcatenationTrace.from_operands(1, -2, width)
    with pytest.raises(ValueError, match="prefix must fit within 64 digits"):
        DecimalConcatenationTrace.from_operands(10 ** 64, 0, width)
    with pytest.raises(ValueError, match="less than 10"):
        DecimalConcatenationTrace.from_operands(1, 100, width)
    with pytest.raises(TypeError, match="exact integers"):
        DecimalConcatenationTrace.from_operands(True, 0, width)
    with pytest.raises(TypeError, match="DecimalConcatenationWidth"):
        DecimalConcatenationTrace.from_operands(1, 2, 2)  # type: ignore[arg-type]
