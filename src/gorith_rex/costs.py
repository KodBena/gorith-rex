"""Configurable rewrite and primitive-operation cost models."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from typing import Protocol

from .domain import (
    Difference,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    Power,
    Product,
    Sum,
    expression_value,
)
from .rules.api import RewriteApplication, RewriteCatalogue


class PrimitiveKind(StrEnum):
    ADDITION = "addition"
    SUBTRACTION = "subtraction"
    MULTIPLICATION = "multiplication"
    EXACT_DIVISION = "exact_division"
    POWER = "power"


@dataclass(frozen=True, slots=True, order=True)
class Cost:
    """A finite, non-negative quantity in the profile's declared cost unit."""

    amount: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal) or not self.amount.is_finite() or self.amount < 0:
            raise ValueError("costs must be finite, non-negative Decimal values")

    @classmethod
    def parse(cls, value: int | float | Decimal) -> Cost:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise TypeError("costs must be numeric values, not booleans or strings")
        try:
            amount = value if isinstance(value, Decimal) else Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"invalid cost value {value!r}") from exc
        return cls(amount)

    def __add__(self, other: Cost) -> Cost:
        return Cost(self.amount + other.amount)


ZERO_COST = Cost(Decimal(0))


@dataclass(frozen=True, slots=True)
class PrimitiveOperation:
    """One concrete exact arithmetic operation in a proposed final evaluation."""

    kind: PrimitiveKind
    operands: tuple[int, int]
    result: int

    def __post_init__(self) -> None:
        if not isinstance(self.kind, PrimitiveKind):
            raise TypeError("primitive operation requires a PrimitiveKind")
        if (
            not isinstance(self.operands, tuple)
            or len(self.operands) != 2
            or any(type(value) is not int for value in self.operands)
        ):
            raise TypeError("primitive operation requires exactly two integer operands")
        if type(self.result) is not int:
            raise TypeError("primitive operation result must be an integer")
        left, right = self.operands
        if self.kind is PrimitiveKind.ADDITION:
            expected = left + right
        elif self.kind is PrimitiveKind.SUBTRACTION:
            expected = left - right
        elif self.kind is PrimitiveKind.MULTIPLICATION:
            expected = left * right
        elif self.kind is PrimitiveKind.EXACT_DIVISION:
            if right == 0:
                raise ValueError("exact-division operation denominator must not be zero")
            if left % right != 0:
                raise ValueError("exact-division operation must divide without a remainder")
            expected = left // right
        else:
            if right < 0 or (left == 0 and right == 0):
                raise ValueError("power operation requires a non-negative, defined exponent")
            expected = left ** right
        if self.result != expected:
            raise ValueError("primitive operation result does not match its operands and kind")


class CostModel(Protocol):
    """Pure, stable policy for rewrite and primitive-operation costs.

    One optimization call assumes identical inputs receive identical costs.
    Empirical implementations therefore provide an immutable calibration
    snapshot, rather than a live model that can change while search is running.
    """

    @property
    def identity(self) -> str:
        ...

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        ...

    def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
        ...


@dataclass(frozen=True, slots=True)
class CostProfile:
    """Static, replaceable cost table; estimates can later be learned from exercises."""

    identity: str
    rewrite_costs: tuple[tuple[str, Cost], ...]
    primitive_costs: tuple[tuple[PrimitiveKind, Cost], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.identity, str) or not self.identity.strip():
            raise ValueError("cost profile identity must not be empty")
        if not isinstance(self.rewrite_costs, tuple) or any(
            not isinstance(rule_id, str) or not isinstance(cost, Cost)
            for rule_id, cost in self.rewrite_costs
        ):
            raise TypeError("rewrite costs must be an immutable tuple of (rule id, Cost) pairs")
        if not isinstance(self.primitive_costs, tuple) or any(
            not isinstance(kind, PrimitiveKind) or not isinstance(cost, Cost)
            for kind, cost in self.primitive_costs
        ):
            raise TypeError("primitive costs must be an immutable tuple of (PrimitiveKind, Cost) pairs")
        rewrite_ids = tuple(rule_id for rule_id, _ in self.rewrite_costs)
        if any(not rule_id.strip() for rule_id in rewrite_ids):
            raise ValueError("rewrite cost rule ids must not be empty")
        if len(set(rewrite_ids)) != len(rewrite_ids):
            raise ValueError("rewrite cost profile contains duplicate rule ids")
        primitive_kinds = tuple(kind for kind, _ in self.primitive_costs)
        if len(set(primitive_kinds)) != len(primitive_kinds):
            raise ValueError("primitive cost profile contains duplicate operation kinds")
        missing = set(PrimitiveKind) - set(primitive_kinds)
        extra = set(primitive_kinds) - set(PrimitiveKind)
        if missing or extra:
            raise ValueError(f"primitive cost profile mismatch; missing={missing}, extra={extra}")

    def validate_catalogue(self, catalogue: RewriteCatalogue) -> None:
        configured = {rule_id for rule_id, _ in self.rewrite_costs}
        required = {rule.rule_id for rule in catalogue.rules}
        missing = required - configured
        if missing:
            raise ValueError(f"rewrite cost profile is missing costs for {sorted(missing)}")

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        for rule_id, cost in self.rewrite_costs:
            if rule_id == application.rule_id:
                return cost
        raise KeyError(f"cost profile {self.identity!r} has no cost for rule {application.rule_id!r}")

    def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
        for kind, cost in self.primitive_costs:
            if kind is operation.kind:
                return cost
        raise KeyError(f"cost profile {self.identity!r} has no cost for {operation.kind.value!r}")


def load_cost_profile(path: Path) -> CostProfile:
    """Strictly load a TOML cost profile from an explicit filesystem path."""
    with path.open("rb") as stream:
        return _decode_cost_profile(tomllib.load(stream))


def load_default_cost_profile() -> CostProfile:
    """Load the packaged provisional profile, independent of the working directory."""
    source = files("gorith_rex").joinpath("default-costs.toml")
    return _decode_cost_profile(tomllib.loads(source.read_text(encoding="utf-8")))


def _decode_cost_profile(data: dict[str, object]) -> CostProfile:
    """Translate untrusted TOML values into a validated immutable profile."""
    if set(data) != {"schema_version", "identity", "rewrite", "primitive"}:
        raise ValueError("cost profile must contain exactly schema_version, identity, rewrite, and primitive")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError(f"unsupported cost profile schema {data['schema_version']!r}")
    identity = data["identity"]
    rewrite_data = data["rewrite"]
    primitive_data = data["primitive"]
    if not isinstance(identity, str) or not isinstance(rewrite_data, dict) or not isinstance(primitive_data, dict):
        raise TypeError("cost profile identity and cost tables have invalid types")
    if any(not isinstance(rule_id, str) for rule_id in rewrite_data):
        raise TypeError("rewrite cost keys must be strings")
    if set(primitive_data) != {kind.value for kind in PrimitiveKind}:
        raise ValueError("primitive cost table must define every supported primitive exactly once")
    rewrite_costs = tuple(sorted(
        (rule_id, _parse_toml_cost(value))
        for rule_id, value in rewrite_data.items()
    ))
    primitive_costs = tuple(
        (kind, _parse_toml_cost(primitive_data[kind.value])) for kind in PrimitiveKind
    )
    return CostProfile(identity, rewrite_costs, primitive_costs)


def _parse_toml_cost(value: object) -> Cost:
    """Require a TOML numeric token; never coerce strings or booleans."""
    if type(value) is int:
        return Cost.parse(value)
    if type(value) is float:
        return Cost.parse(value)
    raise TypeError("TOML cost entries must be numeric values, not booleans or strings")


def expression_cost(expression: Expression, model: CostModel) -> Cost:
    """Price the exact primitive operations used to evaluate an expression tree."""
    if isinstance(expression, IntegerLiteral):
        return ZERO_COST
    if isinstance(expression, Sum):
        accumulator = expression_value(expression.terms[0])
        total = expression_cost(expression.terms[0], model)
        for term in expression.terms[1:]:
            value = expression_value(term)
            total += expression_cost(term, model)
            result = accumulator + value
            total += model.primitive_cost(PrimitiveOperation(
                PrimitiveKind.ADDITION, (accumulator, value), result,
            ))
            accumulator = result
        return total
    if isinstance(expression, Difference):
        left = expression_value(expression.minuend)
        right = expression_value(expression.subtrahend)
        return (
            expression_cost(expression.minuend, model)
            + expression_cost(expression.subtrahend, model)
            + model.primitive_cost(PrimitiveOperation(
                PrimitiveKind.SUBTRACTION, (left, right), left - right,
            ))
        )
    if isinstance(expression, Product):
        left = expression_value(expression.left)
        right = expression_value(expression.right)
        return (
            expression_cost(expression.left, model)
            + expression_cost(expression.right, model)
            + model.primitive_cost(PrimitiveOperation(
                PrimitiveKind.MULTIPLICATION, (left, right), left * right,
            ))
        )
    if isinstance(expression, ExactQuotient):
        numerator = expression_value(expression.numerator)
        denominator = expression_value(expression.denominator)
        return (
            expression_cost(expression.numerator, model)
            + expression_cost(expression.denominator, model)
            + model.primitive_cost(PrimitiveOperation(
                PrimitiveKind.EXACT_DIVISION,
                (numerator, denominator), numerator // denominator,
            ))
        )
    if isinstance(expression, Power):
        base = expression_value(expression.base)
        return (
            expression_cost(expression.base, model)
            + model.primitive_cost(PrimitiveOperation(
                PrimitiveKind.POWER, (base, expression.exponent), base ** expression.exponent,
            ))
        )
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")
