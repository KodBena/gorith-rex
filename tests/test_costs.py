from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from gorith_rex.costs import (
    Cost,
    CostProfile,
    PrimitiveKind,
    PrimitiveOperation,
    expression_cost,
    load_cost_profile,
    load_default_cost_profile,
)
from gorith_rex.domain import Difference, ExactQuotient, IntegerLiteral, Power, Product, Sum


def test_cost_rejects_negative_non_finite_and_non_numeric_values() -> None:
    for value in (-1, float("inf"), float("nan"), True, "1.0"):
        with pytest.raises((TypeError, ValueError)):
            Cost.parse(value)  # type: ignore[arg-type]


def test_cost_retains_decimal_exactness() -> None:
    cost = Cost.parse(Decimal("0.125"))
    assert cost.amount == Decimal("0.125")
    assert cost + Cost.parse(0.25) == Cost(Decimal("0.375"))


def test_cost_profile_loads_all_primitive_and_rewrite_costs(cost_profile: CostProfile) -> None:
    assert cost_profile.identity == "provisional-relative-effort-v1"
    assert {kind for kind, _ in cost_profile.primitive_costs} == set(PrimitiveKind)
    assert "gcd_extraction" in {rule_id for rule_id, _ in cost_profile.rewrite_costs}


def test_cost_profile_rejects_string_costs_in_toml(tmp_path: Path) -> None:
    path = tmp_path / "costs.toml"
    path.write_text(
        "schema_version = 1\nidentity = 'bad'\n"
        "[rewrite]\nexample = '1.0'\n"
        "[primitive]\naddition = 1.0\nsubtraction = 1.0\n"
        "multiplication = 1.0\nexact_division = 1.0\npower = 1.0\n",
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
    assert profile.identity == "provisional-relative-effort-v1"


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
