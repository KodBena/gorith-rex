"""Configurable rewrite and primitive-operation cost models."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from typing import Protocol

from .decimal_shift import DecimalShiftPlaces, DecimalShiftTrace
from .domain import (
    AxisId,
    DecimalShift,
    ShiftedVector,
    Difference,
    DotProduct,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    TriangularNumber,
    Power,
    Product,
    Sum,
    VectorSum,
    expression_value,
)
from .rules.api import RewriteApplication, RewriteCatalogue


class VectorOperandSide(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    VECTOR = "vector"


class PrimitiveKind(StrEnum):
    ADDITION = "addition"
    SUBTRACTION = "subtraction"
    MULTIPLICATION = "multiplication"
    EXACT_DIVISION = "exact_division"
    POWER = "power"
    DECIMAL_SHIFT = "decimal_shift"


class CostLocality(StrEnum):
    """What a cost model's prices may depend on, which fixes which search shortcuts are sound.

    ``LOCAL``: each primitive operation is priced from its own ``PrimitiveOperation``
    alone, and each rewrite from its own ``RewriteApplication`` alone.  Terminal cost
    is then additive over operations, so a value-preserving rewrite changes the total
    only inside the subtree it replaces.

    ``NON_LOCAL``: prices depend on context beyond one operation or one application.
    That is either the derivation so far (cumulative axis bookkeeping) or the whole
    expression and its evaluation plan (live intermediate results, task scheduling).
    These need different extensions, both described in ``docs/architecture.md``, and
    the current optimizer refuses such a model.
    """

    LOCAL = "local"
    NON_LOCAL = "non_local"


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
class OperationSite:
    """Structural location of one primitive operation, including paired-vector axis."""

    expression_path: tuple[int, ...] = ()
    axis_id: AxisId | None = None
    vector_side: VectorOperandSide | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.expression_path, tuple) or any(
            type(index) is not int or index < 0 for index in self.expression_path
        ):
            raise ValueError("operation site path must contain non-negative integer indices")
        if self.axis_id is not None and not isinstance(self.axis_id, AxisId):
            raise TypeError("operation site axis must be an AxisId")
        if self.vector_side is not None and not isinstance(self.vector_side, VectorOperandSide):
            raise TypeError("operation site vector side must be a VectorOperandSide")


@dataclass(frozen=True, slots=True)
class PrimitiveOperation:
    """One concrete exact arithmetic operation in a proposed final evaluation."""

    kind: PrimitiveKind
    operands: tuple[int, int]
    result: int
    site: OperationSite = OperationSite()

    def __post_init__(self) -> None:
        if not isinstance(self.kind, PrimitiveKind):
            raise TypeError("primitive operation requires a PrimitiveKind")
        if not isinstance(self.site, OperationSite):
            raise TypeError("primitive operation requires a typed OperationSite")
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
        elif self.kind is PrimitiveKind.POWER:
            if right < 0 or (left == 0 and right == 0):
                raise ValueError("power operation requires a non-negative, defined exponent")
            expected = left ** right
        else:
            expected = DecimalShiftTrace.from_operands(
                left, DecimalShiftPlaces(right),
            ).result
        if self.result != expected:
            raise ValueError("primitive operation result does not match its operands and kind")


class RewriteCostModel(Protocol):
    """Shared rewrite-edge pricing contract for optimizer objective variants."""

    @property
    def identity(self) -> str:
        ...

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        ...


class CostModel(RewriteCostModel, Protocol):
    """Legacy objective: rewrite costs plus primitive-operation costs.

    Procedure-aware terminal objectives are a separate optimizer input variant;
    they do not implement this protocol because supported arithmetic prices are
    supplied by replayable terminal procedures.
    """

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

    @property
    def cost_locality(self) -> CostLocality:
        """A flat per-kind table prices every operation and rewrite from its own facts alone."""
        return CostLocality.LOCAL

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
    if type(data["schema_version"]) is not int or data["schema_version"] != 2:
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


def declared_cost_locality(model: RewriteCostModel) -> CostLocality | None:
    """The model's declared ``CostLocality``, or ``None`` if it declares nothing."""
    declared = getattr(model, "cost_locality", None)
    if declared is None or isinstance(declared, CostLocality):
        return declared
    raise TypeError("a cost model's cost_locality must be a CostLocality or absent")



def expression_operations(
    expression: Expression,
    path: tuple[int, ...] = (),
) -> tuple[PrimitiveOperation, ...]:
    """Return the canonical primitive-operation trace, including every OperationSite."""
    if isinstance(expression, (IntegerLiteral, TriangularNumber)):
        return ()
    if isinstance(expression, VectorSum):
        vector_operations: list[PrimitiveOperation] = []
        vector_accumulator: int | None = None
        for component in expression.vector.components:
            value = component.value
            if isinstance(expression.vector, ShiftedVector) and expression.vector.offset != 0:
                base_value = expression.vector.base.value_at(component.axis)
                vector_operations.append(PrimitiveOperation(
                    PrimitiveKind.ADDITION,
                    (base_value, expression.vector.offset),
                    value,
                    OperationSite(path, component.axis, VectorOperandSide.VECTOR),
                ))
            if vector_accumulator is None:
                vector_accumulator = value
            else:
                result = vector_accumulator + value
                vector_operations.append(PrimitiveOperation(
                    PrimitiveKind.ADDITION,
                    (vector_accumulator, value),
                    result,
                    OperationSite(path, component.axis, VectorOperandSide.VECTOR),
                ))
                vector_accumulator = result
        return tuple(vector_operations)
    if isinstance(expression, DotProduct):
        dot_operations: list[PrimitiveOperation] = []
        dot_accumulator: int | None = None
        for axis, left, right in expression.axis_pairs:
            if isinstance(expression.left, ShiftedVector) and expression.left.offset != 0:
                base_value = expression.left.base.value_at(axis)
                dot_operations.append(PrimitiveOperation(
                    PrimitiveKind.ADDITION,
                    (base_value, expression.left.offset),
                    left,
                    OperationSite(path, axis, VectorOperandSide.LEFT),
                ))
            if isinstance(expression.right, ShiftedVector) and expression.right.offset != 0:
                base_value = expression.right.base.value_at(axis)
                dot_operations.append(PrimitiveOperation(
                    PrimitiveKind.ADDITION,
                    (base_value, expression.right.offset),
                    right,
                    OperationSite(path, axis, VectorOperandSide.RIGHT),
                ))
            product_value = left * right
            dot_operations.append(PrimitiveOperation(
                PrimitiveKind.MULTIPLICATION,
                (left, right),
                product_value,
                OperationSite(path, axis),
            ))
            if dot_accumulator is not None:
                result = dot_accumulator + product_value
                dot_operations.append(PrimitiveOperation(
                    PrimitiveKind.ADDITION,
                    (dot_accumulator, product_value),
                    result,
                    OperationSite(path, axis),
                ))
                dot_accumulator = result
            else:
                dot_accumulator = product_value
        return tuple(dot_operations)
    if isinstance(expression, Sum):
        first_term = expression.terms[0]
        sum_accumulator = expression_value(first_term)
        sum_operations = list(expression_operations(first_term, path + (0,)))
        for index, term in enumerate(expression.terms[1:], start=1):
            sum_operations.extend(expression_operations(term, path + (index,)))
            value = expression_value(term)
            result = sum_accumulator + value
            sum_operations.append(PrimitiveOperation(
                PrimitiveKind.ADDITION,
                (sum_accumulator, value),
                result,
                OperationSite(path + (index,)),
            ))
            sum_accumulator = result
        return tuple(sum_operations)
    if isinstance(expression, Difference):
        left = expression_value(expression.minuend)
        right = expression_value(expression.subtrahend)
        return (
            *expression_operations(expression.minuend, path + (0,)),
            *expression_operations(expression.subtrahend, path + (1,)),
            PrimitiveOperation(
                PrimitiveKind.SUBTRACTION,
                (left, right),
                left - right,
                OperationSite(path),
            ),
        )
    if isinstance(expression, Product):
        left = expression_value(expression.left)
        right = expression_value(expression.right)
        return (
            *expression_operations(expression.left, path + (0,)),
            *expression_operations(expression.right, path + (1,)),
            PrimitiveOperation(
                PrimitiveKind.MULTIPLICATION,
                (left, right),
                left * right,
                OperationSite(path),
            ),
        )
    if isinstance(expression, ExactQuotient):
        numerator = expression_value(expression.numerator)
        denominator = expression_value(expression.denominator)
        return (
            *expression_operations(expression.numerator, path + (0,)),
            *expression_operations(expression.denominator, path + (1,)),
            PrimitiveOperation(
                PrimitiveKind.EXACT_DIVISION,
                (numerator, denominator),
                numerator // denominator,
                OperationSite(path),
            ),
        )
    if isinstance(expression, DecimalShift):
        operand = expression_value(expression.operand)
        return (
            *expression_operations(expression.operand, path + (0,)),
            PrimitiveOperation(
                PrimitiveKind.DECIMAL_SHIFT,
                (operand, expression.places.value),
                expression_value(expression),
                OperationSite(path),
            ),
        )
    if isinstance(expression, Power):
        base = expression_value(expression.base)
        return (
            *expression_operations(expression.base, path + (0,)),
            PrimitiveOperation(
                PrimitiveKind.POWER,
                (base, expression.exponent),
                base ** expression.exponent,
                OperationSite(path),
            ),
        )
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")


def expression_cost(
    expression: Expression,
    model: CostModel,
    path: tuple[int, ...] = (),
) -> Cost:
    """Price the canonical syntax-tree operation trace without erasing its provenance."""
    total = ZERO_COST
    for operation in expression_operations(expression, path):
        total += model.primitive_cost(operation)
    return total
