from __future__ import annotations

from gorith_rex.costs import CostProfile
from gorith_rex.domain import IntegerLiteral, Power, Product, Sum, expression_value
from gorith_rex.expression import render
from gorith_rex.optimizer import optimize
from gorith_rex.presentation import render_optimization
from gorith_rex.evaluation import EvaluationPlan, render_evaluation_plan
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
    assert "Problem:\n[ 3  7  10 ]\n[ 5  6   5 ]" in rendered
    assert "[equal_coefficient_coalescing]" in rendered
    assert "Pending operations: 5 × □t1 + □t2" in rendered
    assert "Focus t1: 3 + 10" in rendered
    assert "Focus t2: [ 7 ]\n[ 6 ]" in rendered
    assert "Exact value: 107" in rendered
    assert "Search: complete" in rendered


def test_evaluation_plan_separates_residual_task_from_pending_multiplier() -> None:
    expression = Product(
        IntegerLiteral(3),
        Sum((IntegerLiteral(8), IntegerLiteral(11), IntegerLiteral(5))),
    )
    plan = EvaluationPlan.from_expression(expression)
    assert len(plan.tasks) == 1
    assert plan.tasks[0].problem == expression.right
    assert plan.result == 72
    rendered = render_evaluation_plan(plan)
    assert "Pending operations: 3 × □t1" in rendered
    assert "Focus t1: 8 + 11 + 5" in rendered
    assert "Resolve: t1 = 24" in rendered
    assert "Pending operations: 3 × 24" in rendered


def test_evaluation_plan_supports_multiple_independent_subproblems() -> None:
    from gorith_rex.domain import DotProduct, Vector

    first = DotProduct(Vector.from_values((1, 2, 3)), Vector.from_values((4, 4, 4)))
    second = DotProduct(Vector.from_values((1, 2, 3)), Vector.from_values((7, 7, 7)))
    shifted = DotProduct(Vector.from_values((1, 1, 1)), Vector.from_values((7, 7, 7)))
    expression = Sum((first, second, Product(IntegerLiteral(5), shifted)))
    plan = EvaluationPlan.from_expression(expression)

    assert len(plan.tasks) == 3
    assert plan.result == 171
    assert "Pending operations: □t1 + □t2 + 5 × □t3" in render_evaluation_plan(plan)
    trace = plan.trace()
    assert tuple(step.task.task_id for step in trace) == ("t1", "t2", "t3")
    assert tuple(step.value for step in trace) == (24, 42, 21)
    assert "Pending operations: 24 + □t2 + 5 × □t3" in render_evaluation_plan(plan)


def test_evaluation_plan_rejects_an_assembly_with_an_unbound_hole() -> None:
    import pytest
    from gorith_rex.evaluation import EvaluationTaskRef

    with pytest.raises(ValueError, match="references must match"):
        EvaluationPlan(
            source=IntegerLiteral(3),
            tasks=(),
            assembly=EvaluationTaskRef("missing"),
            order=(),
        )


def test_vector_sum_of_shifted_vector_is_a_visible_residual_task() -> None:
    from gorith_rex.domain import ShiftedVector, Vector, VectorSum

    residual = VectorSum(ShiftedVector(Vector.from_values((1, 2, 3)), 5))
    expression = Product(IntegerLiteral(2), residual)
    plan = EvaluationPlan.from_expression(expression)
    assert len(plan.tasks) == 1
    assert plan.tasks[0].problem == residual
    assert plan.result == 42
    rendered = render_evaluation_plan(plan)
    assert "Pending operations: 2 × □t1" in rendered
    assert "Focus t1: Σ(([1 2 3] + 5 × [1 1 1]))" in rendered
