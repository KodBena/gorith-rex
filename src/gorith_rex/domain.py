"""Immutable input and expression values for exact integer arithmetic."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias


@dataclass(frozen=True, slots=True, order=True)
class PositiveInteger:
    """A strictly positive integer; booleans are not integers at this boundary."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or self.value <= 0:
            raise ValueError("positive integer values must be strictly positive integers")


@dataclass(frozen=True, slots=True)
class LinearTerm:
    """One positive weight/coefficient pair in a sparse linear form."""

    weight: PositiveInteger
    coefficient: PositiveInteger

    def __post_init__(self) -> None:
        if not isinstance(self.weight, PositiveInteger):
            raise TypeError("linear-term weight must be a PositiveInteger")
        if not isinstance(self.coefficient, PositiveInteger):
            raise TypeError("linear-term coefficient must be a PositiveInteger")


@dataclass(frozen=True, slots=True)
class LinearForm:
    """A non-empty sparse positive integer linear form with unique ordered weights."""

    terms: tuple[LinearTerm, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.terms, tuple) or not self.terms:
            raise ValueError("a linear form requires a non-empty tuple of terms")
        if any(not isinstance(term, LinearTerm) for term in self.terms):
            raise TypeError("linear forms contain only LinearTerm values")
        if any(
            left.weight.value >= right.weight.value
            for left, right in zip(self.terms, self.terms[1:])
        ):
            raise ValueError("linear-form weights must be strictly increasing")

    @classmethod
    def from_pairs(cls, pairs: tuple[tuple[int, int], ...]) -> LinearForm:
        """Translate primitive pairs through the validated domain constructors."""
        return cls(tuple(
            LinearTerm(PositiveInteger(weight), PositiveInteger(coefficient))
            for weight, coefficient in pairs
        ))

    @property
    def value(self) -> int:
        """The exact value of the form, derived from its terms."""
        return sum(
            term.weight.value * term.coefficient.value
            for term in self.terms
        )


@dataclass(frozen=True, slots=True)
class IntegerLiteral:
    """An exact signed integer literal in an arithmetic expression."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("integer literals require an int, not a bool or numeric proxy")


@dataclass(frozen=True, slots=True)
class Sum:
    """A left-associated sum of at least two expressions."""

    terms: tuple[Expression, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.terms, tuple) or len(self.terms) < 2:
            raise ValueError("a Sum requires at least two expression terms")
        if any(not isinstance(term, EXPRESSION_TYPES) for term in self.terms):
            raise TypeError("Sum terms must be arithmetic expressions")


@dataclass(frozen=True, slots=True)
class Difference:
    """Exact subtraction; negative intermediate values are permitted."""

    minuend: Expression
    subtrahend: Expression

    def __post_init__(self) -> None:
        _require_expressions((self.minuend, self.subtrahend))


@dataclass(frozen=True, slots=True)
class Product:
    """A displayed multiplication; operand order is retained for human presentation."""

    left: Expression
    right: Expression

    def __post_init__(self) -> None:
        _require_expressions((self.left, self.right))


@dataclass(frozen=True, slots=True)
class ExactQuotient:
    """Integer division whose denominator is non-zero and divides exactly."""

    numerator: Expression
    denominator: Expression

    def __post_init__(self) -> None:
        _require_expressions((self.numerator, self.denominator))
        numerator = expression_value(self.numerator)
        denominator = expression_value(self.denominator)
        if denominator == 0:
            raise ValueError("exact quotient denominator must not be zero")
        if numerator % denominator != 0:
            raise ValueError("exact quotient numerator must be divisible by denominator")


@dataclass(frozen=True, slots=True)
class Power:
    """An integer power with a non-negative, explicit exponent."""

    base: Expression
    exponent: int

    def __post_init__(self) -> None:
        _require_expressions((self.base,))
        if type(self.exponent) is not int or self.exponent < 0:
            raise ValueError("power exponent must be a non-negative integer")
        if self.exponent == 0 and expression_value(self.base) == 0:
            raise ValueError("zero to the zero power is not defined in this expression language")


Expression: TypeAlias = (
    IntegerLiteral | Sum | Difference | Product | ExactQuotient | Power
)
EXPRESSION_TYPES = (IntegerLiteral, Sum, Difference, Product, ExactQuotient, Power)


def _require_expressions(values: tuple[object, ...]) -> None:
    if any(not isinstance(value, EXPRESSION_TYPES) for value in values):
        raise TypeError("arithmetic operands must be Expression values")


def expression_value(expression: Expression) -> int:
    """Evaluate an expression using Python's exact, arbitrary-precision integers."""
    if isinstance(expression, IntegerLiteral):
        return expression.value
    if isinstance(expression, Sum):
        return sum(expression_value(term) for term in expression.terms)
    if isinstance(expression, Difference):
        return expression_value(expression.minuend) - expression_value(expression.subtrahend)
    if isinstance(expression, Product):
        return expression_value(expression.left) * expression_value(expression.right)
    if isinstance(expression, ExactQuotient):
        return expression_value(expression.numerator) // expression_value(expression.denominator)
    if isinstance(expression, Power):
        return expression_value(expression.base) ** expression.exponent
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")
