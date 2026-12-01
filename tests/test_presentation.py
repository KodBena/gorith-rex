from __future__ import annotations

from gorith_rex.costs import CostProfile
from gorith_rex.domain import IntegerLiteral, Power, Product, Sum, expression_value
from gorith_rex.expression import render
from gorith_rex.optimizer import optimize
from gorith_rex.presentation import render_optimization
from gorith_rex.rules import default_catalogue


def test_power_renderer_groups_compound_bases() -> None:
    base = Product(IntegerLiteral(2), IntegerLiteral(3))
    expression = Power(base, 2)
    assert render(expression) == "(2 × 3)^2"
    assert expression_value(expression) == 36


def test_power_renderer_groups_nested_power_bases() -> None:
    expression = Power(Power(IntegerLiteral(2), 2), 3)
    assert render(expression) == "(2^2)^3"
    assert expression_value(expression) == 64


def test_power_renderer_groups_negative_integer_bases() -> None:
    expression = Power(IntegerLiteral(-2), 2)
    assert render(expression) == "(-2)^2"
    assert expression_value(expression) == 4


def test_render_optimization_explains_the_selected_derivation(
    cost_profile: CostProfile,
) -> None:
    from gorith_rex.domain import LinearForm
    from gorith_rex.expression import expression_from_linear_form

    expression = expression_from_linear_form(LinearForm.from_pairs(((3, 5), (7, 6), (10, 5))))
    result = optimize(expression, default_catalogue(), cost_profile)
    rendered = render_optimization(result)
    assert "Original: 3 × 5 + 7 × 6 + 10 × 5" in rendered
    assert "[minimum_baseline_peeling]" in rendered
    assert "Recommended evaluation: 5 × (3 + 7 + 10) + 7" in rendered
    assert "Exact value: 107" in rendered
    assert "Search: complete" in rendered
