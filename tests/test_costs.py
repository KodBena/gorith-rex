from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from gorith_rex.costs import (
    Cost,
    CostProfile,
    OperationSite,
    PrimitiveKind,
    PrimitiveOperation,
    expression_cost,
    expression_operations,
    load_cost_profile,
    load_default_cost_profile,
)
from gorith_rex.decimal_shift import DecimalShiftPlaces
from gorith_rex.domain import (
    AxisId, DecimalShift, Difference, DotProduct, ExactQuotient, IntegerLiteral,
    Power, Product, Sum, Vector, expression_value,
)


def test_cost_rejects_negative_non_finite_and_non_numeric_values() -> None:
    for value in (-1, float("inf"), float("nan"), True, "1.0"):
        with pytest.raises((TypeError, ValueError)):
            Cost.parse(value)  # type: ignore[arg-type]


def test_cost_retains_decimal_exactness() -> None:
    cost = Cost.parse(Decimal("0.125"))
    assert cost.amount == Decimal("0.125")
    assert cost + Cost.parse(0.25) == Cost(Decimal("0.375"))


def test_cost_profile_loads_all_primitive_and_rewrite_costs(cost_profile: CostProfile) -> None:
    assert cost_profile.identity == "provisional-relative-effort-v4"
    assert {kind for kind, _ in cost_profile.primitive_costs} == set(PrimitiveKind)
    assert "gcd_extraction" in {rule_id for rule_id, _ in cost_profile.rewrite_costs}


def test_cost_profile_rejects_string_costs_in_toml(tmp_path: Path) -> None:
    path = tmp_path / "costs.toml"
    path.write_text(
        "schema_version = 2\nidentity = 'bad'\n"
        "[rewrite]\nexample = '1.0'\n"
        "[primitive]\naddition = 1.0\nsubtraction = 1.0\n"
        "multiplication = 1.0\nexact_division = 1.0\npower = 1.0\n"
        "decimal_shift = 0.1\n",
        encoding="utf-8",
    )
    with pytest.raises(TypeError, match="numeric"):
        load_cost_profile(path)


def test_primitive_operation_is_a_typed_two_operand_value() -> None:
    operation = PrimitiveOperation(PrimitiveKind.ADDITION, (7, -3), 4)
    assert operation.operands == (7, -3)
    with pytest.raises(TypeError):
        PrimitiveOperation(PrimitiveKind.ADDITION, (1,), 1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="does not match"):
        PrimitiveOperation(PrimitiveKind.MULTIPLICATION, (3, 7), 20)
    with pytest.raises(ValueError, match="remainder"):
        PrimitiveOperation(PrimitiveKind.EXACT_DIVISION, (10, 3), 3)


def test_expression_cost_counts_the_exact_evaluation_tree(cost_profile: CostProfile) -> None:
    expression = Sum((
        Product(IntegerLiteral(7), IntegerLiteral(16)),
        Difference(IntegerLiteral(15), IntegerLiteral(5)),
        ExactQuotient(IntegerLiteral(12), IntegerLiteral(3)),
        Power(IntegerLiteral(2), 3),
    ))
    # Four summands need three additions; the children add one multiply,
    # one subtraction, one exact division, and one power.
    expected = (
        Cost.parse(1.5) + Cost.parse(1.0) + Cost.parse(1.6) + Cost.parse(2.0)
        + Cost.parse(3.0)
    )
    assert expression_cost(expression, cost_profile) == expected


def test_default_cost_profile_is_available_without_a_repository_path() -> None:
    profile = load_default_cost_profile()
    assert profile.identity == "provisional-relative-effort-v4"


def test_cost_model_can_distinguish_primitive_contexts() -> None:
    from dataclasses import dataclass

    from gorith_rex.costs import CostModel
    from gorith_rex.rules.api import RewriteApplication

    @dataclass(frozen=True)
    class MagnitudeCostModel:
        @property
        def identity(self) -> str:
            return "magnitude-sensitive-test"

        def rewrite_cost(self, application: RewriteApplication) -> Cost:
            return Cost.parse(0)

        def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
            return Cost.parse(len(str(abs(operation.operands[0]))))

    model: CostModel = MagnitudeCostModel()
    small = expression_cost(Product(IntegerLiteral(3), IntegerLiteral(7)), model)
    large = expression_cost(Product(IntegerLiteral(12345), IntegerLiteral(7)), model)
    assert small == Cost.parse(1)
    assert large == Cost.parse(5)


def test_dot_product_primitive_operations_retain_axis_identity() -> None:
    from gorith_rex.costs import CostModel
    from gorith_rex.rules.api import RewriteApplication

    class RecordingCostModel:
        def __init__(self) -> None:
            self.sites: list[OperationSite] = []

        @property
        def identity(self) -> str:
            return "recording-axis-sites"

        def rewrite_cost(self, application: RewriteApplication) -> Cost:
            return Cost.parse(0)

        def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
            self.sites.append(operation.site)
            return Cost.parse(1)

    model: CostModel = RecordingCostModel()
    expression = DotProduct(Vector.from_values((3, 11)), Vector.from_values((8, 3)))
    total = expression_cost(expression, model)
    assert total == Cost.parse(3)  # two products and one addition
    assert [site.axis_id for site in model.sites] == [AxisId(0), AxisId(1), AxisId(1)]


def test_shifted_vector_cost_retains_per_axis_offset_operations() -> None:
    from gorith_rex.domain import ShiftedVector
    from gorith_rex.costs import VectorOperandSide

    class RecordingCostModel:
        def __init__(self) -> None:
            self.operations: list[PrimitiveOperation] = []

        @property
        def identity(self) -> str:
            return "recording-shifted-vector-operations"

        def rewrite_cost(self, application: object) -> Cost:
            return Cost.parse(0)

        def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
            self.operations.append(operation)
            return Cost.parse(1)

    model = RecordingCostModel()
    expression = DotProduct(
        ShiftedVector(Vector.from_values((1, 2, 3)), 5),
        Vector.from_values((7, 7, 7)),
    )
    assert expression_cost(expression, model) == Cost.parse(8)
    offset_operations = tuple(
        operation for operation in model.operations
        if operation.site.vector_side is VectorOperandSide.LEFT
    )
    assert tuple(operation.site.axis_id for operation in offset_operations) == (
        AxisId(0), AxisId(1), AxisId(2),
    )
    assert tuple(operation.operands for operation in offset_operations) == (
        (1, 5), (2, 5), (3, 5),
    )
    assert tuple(operation.result for operation in offset_operations) == (6, 7, 8)


def test_vector_sum_cost_preserves_shift_and_axis_operation_sites() -> None:
    from gorith_rex.domain import ShiftedVector, VectorSum
    from gorith_rex.costs import VectorOperandSide

    class RecordingCostModel:
        def __init__(self) -> None:
            self.operations: list[PrimitiveOperation] = []

        @property
        def identity(self) -> str:
            return "recording-vector-sum"

        def rewrite_cost(self, application: object) -> Cost:
            return Cost.parse(0)

        def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
            self.operations.append(operation)
            return Cost.parse(1)

    model = RecordingCostModel()
    expression = VectorSum(ShiftedVector(Vector.from_values((1, 2, 3)), 5))
    assert expression_value(expression) == 21
    assert expression_cost(expression, model) == Cost.parse(5)
    assert tuple(operation.site.axis_id for operation in model.operations) == (
        AxisId(0), AxisId(1), AxisId(1), AxisId(2), AxisId(2),
    )
    assert all(operation.site.vector_side is VectorOperandSide.VECTOR for operation in model.operations)



def test_decimal_shift_is_a_distinct_exact_primitive_and_uses_its_own_cost() -> None:
    expression = DecimalShift(IntegerLiteral(25), DecimalShiftPlaces(1))
    operations = expression_operations(expression)
    assert operations == (
        PrimitiveOperation(PrimitiveKind.DECIMAL_SHIFT, (25, 1), 250),
    )
    profile = load_default_cost_profile()
    assert expression_cost(expression, profile) == Cost.parse(0.1)
    assert dict(profile.primitive_costs)[PrimitiveKind.DECIMAL_SHIFT] == Cost.parse(0.1)


def test_decimal_shift_primitive_refuses_a_non_exact_right_shift() -> None:
    with pytest.raises(ValueError, match="exact divisibility"):
        PrimitiveOperation(PrimitiveKind.DECIMAL_SHIFT, (123, -1), 12)
    assert PrimitiveOperation(PrimitiveKind.DECIMAL_SHIFT, (-120, -1), -12).result == -12



def test_cost_profile_refuses_legacy_schema_without_a_shift_price(tmp_path: Path) -> None:
    path = tmp_path / "legacy-costs.toml"
    path.write_text(
        "schema_version = 1\nidentity = 'legacy'\n"
        "[rewrite]\nexample = 1.0\n"
        "[primitive]\naddition = 1.0\nsubtraction = 1.0\n"
        "multiplication = 1.0\nexact_division = 1.0\npower = 1.0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unsupported cost profile schema 1"):
        load_cost_profile(path)
