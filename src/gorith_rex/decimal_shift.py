"""Exact bounded decimal-place shifting as a first-class arithmetic primitive."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import cast


MAX_DECIMAL_SHIFT_INPUT_DIGITS = 64
MAX_DECIMAL_SHIFT_PLACES = 64
MAX_DECIMAL_SHIFT_RESULT_DIGITS = (
    MAX_DECIMAL_SHIFT_INPUT_DIGITS + MAX_DECIMAL_SHIFT_PLACES
)


class DecimalShiftDirection(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    IDENTITY = "identity"


@dataclass(frozen=True, slots=True, order=True)
class DecimalShiftPlaces:
    """Signed decimal-place displacement; positive is left, negative is right."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("decimal shift places must be an exact integer")
        if abs(self.value) > MAX_DECIMAL_SHIFT_PLACES:
            raise ValueError(
                f"decimal shift places must be within ±{MAX_DECIMAL_SHIFT_PLACES}"
            )


def _decimal_power_of_ten(places: int) -> int:
    """Return a bounded exact integer power through an explicit typing boundary."""
    return cast(int, 10 ** places)


def _decimal_shift_result(source_value: int, places: DecimalShiftPlaces) -> int:
    if type(source_value) is not int:
        raise TypeError("decimal shift source must be an exact integer")
    if not isinstance(places, DecimalShiftPlaces):
        raise TypeError("decimal shift requires typed DecimalShiftPlaces")
    if abs(source_value) >= 10 ** MAX_DECIMAL_SHIFT_INPUT_DIGITS:
        raise ValueError(
            "decimal shift source must fit within "
            f"{MAX_DECIMAL_SHIFT_INPUT_DIGITS} magnitude digits"
        )
    if places.value > 0:
        factor = _decimal_power_of_ten(places.value)
        return source_value * factor
    if places.value < 0:
        divisor = _decimal_power_of_ten(-places.value)
        if source_value % divisor != 0:
            raise ValueError(
                "right decimal shift requires exact divisibility by "
                f"10**{-places.value}"
            )
        return source_value // divisor
    return source_value


@dataclass(frozen=True, slots=True)
class DecimalShiftTrace:
    """Exact signed decimal shift with bounded source width and place displacement.

    Positive places multiply by a power of ten. Negative places divide by a
    power of ten only when the source is exactly divisible; no rounding,
    truncation, or floating-point conversion is permitted. A 64-digit source
    shifted left by the maximum 64 places may produce a 128-digit result.
    """

    source_value: int
    places: DecimalShiftPlaces

    def __post_init__(self) -> None:
        _decimal_shift_result(self.source_value, self.places)

    @classmethod
    def from_operands(
        cls,
        source_value: int,
        places: DecimalShiftPlaces,
    ) -> DecimalShiftTrace:
        """Construct a canonical exact shift trace, refusing a non-integral right shift."""
        return cls(source_value, places)

    @property
    def direction(self) -> DecimalShiftDirection:
        if self.places.value > 0:
            return DecimalShiftDirection.LEFT
        if self.places.value < 0:
            return DecimalShiftDirection.RIGHT
        return DecimalShiftDirection.IDENTITY

    @property
    def result(self) -> int:
        return _decimal_shift_result(self.source_value, self.places)

    def replay(self) -> int:
        """Replay the signed place displacement using exact integer arithmetic."""
        return self.result
