"""Exact bounded width-safe decimal concatenation as an arithmetic primitive."""
from __future__ import annotations

from dataclasses import dataclass

from .decimal_arithmetic import decimal_power_of_ten


MAX_DECIMAL_CONCATENATION_PREFIX_DIGITS = 64
MAX_DECIMAL_CONCATENATION_SUFFIX_WIDTH = 64
MAX_DECIMAL_CONCATENATION_RESULT_DIGITS = (
    MAX_DECIMAL_CONCATENATION_PREFIX_DIGITS
    + MAX_DECIMAL_CONCATENATION_SUFFIX_WIDTH
)


@dataclass(frozen=True, slots=True, order=True)
class DecimalConcatenationWidth:
    """Declared width of the lower decimal block, including leading zeroes."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("decimal concatenation width must be an exact integer")
        if not 1 <= self.value <= MAX_DECIMAL_CONCATENATION_SUFFIX_WIDTH:
            raise ValueError(
                "decimal concatenation width must be between 1 and "
                f"{MAX_DECIMAL_CONCATENATION_SUFFIX_WIDTH}"
            )


def _decimal_concatenation_result(
    prefix_value: int,
    suffix_value: int,
    suffix_width: DecimalConcatenationWidth,
) -> int:
    if type(prefix_value) is not int or type(suffix_value) is not int:
        raise TypeError("decimal concatenation blocks must be exact integers")
    if not isinstance(suffix_width, DecimalConcatenationWidth):
        raise TypeError("decimal concatenation requires typed DecimalConcatenationWidth")
    if prefix_value < 0:
        raise ValueError("decimal concatenation prefix must be non-negative")
    if suffix_value < 0:
        raise ValueError("decimal concatenation suffix must be non-negative")
    if prefix_value >= decimal_power_of_ten(MAX_DECIMAL_CONCATENATION_PREFIX_DIGITS):
        raise ValueError(
            "decimal concatenation prefix must fit within "
            f"{MAX_DECIMAL_CONCATENATION_PREFIX_DIGITS} digits"
        )
    suffix_limit = decimal_power_of_ten(suffix_width.value)
    if suffix_value >= suffix_limit:
        raise ValueError(
            "decimal concatenation suffix must be less than 10**declared_suffix_width"
        )
    return prefix_value * suffix_limit + suffix_value


@dataclass(frozen=True, slots=True)
class DecimalConcatenationTrace:
    """Exact concatenation of a prefix and a fixed-width non-negative suffix.

    The suffix width is retained explicitly, so leading zeroes in the lower
    block are significant. The prefix is bounded to 64 digits, the suffix is
    strictly less than 10**width, and the result is at most 128 digits.
    Negative blocks, out-of-width suffixes, and untyped widths are refused.
    """

    prefix_value: int
    suffix_value: int
    suffix_width: DecimalConcatenationWidth

    def __post_init__(self) -> None:
        _decimal_concatenation_result(
            self.prefix_value,
            self.suffix_value,
            self.suffix_width,
        )

    @classmethod
    def from_operands(
        cls,
        prefix_value: int,
        suffix_value: int,
        suffix_width: DecimalConcatenationWidth,
    ) -> DecimalConcatenationTrace:
        """Construct a canonical width-checked decimal concatenation trace."""
        return cls(prefix_value, suffix_value, suffix_width)

    @property
    def result(self) -> int:
        return _decimal_concatenation_result(
            self.prefix_value,
            self.suffix_value,
            self.suffix_width,
        )

    def replay(self) -> int:
        """Replay the exact prefix/lower-block composition."""
        return self.result
