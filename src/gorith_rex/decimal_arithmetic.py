"""Shared exact bounded decimal-radix arithmetic helpers."""
from __future__ import annotations

from typing import cast


MAX_DECIMAL_RADIX_EXPONENT = 64


def decimal_power_of_ten(exponent: int) -> int:
    """Return 10**exponent exactly for the repository's bounded decimal primitives."""
    if type(exponent) is not int:
        raise TypeError("decimal power exponent must be an exact integer")
    if not 0 <= exponent <= MAX_DECIMAL_RADIX_EXPONENT:
        raise ValueError(
            f"decimal power exponent must be between 0 and {MAX_DECIMAL_RADIX_EXPONENT}"
        )
    return cast(int, 10 ** exponent)
