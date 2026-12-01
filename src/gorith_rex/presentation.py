"""Human-facing presentation of problems, derivations, and evaluation plans."""
from __future__ import annotations

from .domain import (
    DotProduct,
    Expression,
    IntegerLiteral,
    Product,
    Sum,
    expression_value,
)
from .evaluation import render_evaluation_plan
from .expression import render, render_problem
from .optimizer import OptimizationResult


def render_state(expression: Expression) -> str:
    """Render vector problems as paired rows and retain their enclosing operations."""
    if isinstance(expression, DotProduct):
        return render_problem(expression)
    if isinstance(expression, Product):
        if isinstance(expression.left, DotProduct) and isinstance(expression.right, IntegerLiteral):
            return f"{expression.right.value} ×\n{render_problem(expression.left)}"
        if isinstance(expression.right, DotProduct) and isinstance(expression.left, IntegerLiteral):
            return f"{expression.left.value} ×\n{render_problem(expression.right)}"
        if isinstance(expression.left, DotProduct):
            return f"{render_problem(expression.left)} × ({render_state(expression.right)})"
        if isinstance(expression.right, DotProduct):
            return f"({render_state(expression.left)}) ×\n{render_problem(expression.right)}"
        return render(expression)
    if isinstance(expression, Sum):
        return " +\n".join(render_state(term) for term in expression.terms)
    return render(expression)


def render_optimization(result: OptimizationResult) -> str:
    """Render the original paired-vector problem, justified rewrites, and human evaluation."""
    plan = result.plan
    lines = ["Problem:", render_state(plan.initial), "", "Derivation:"]
    if plan.steps:
        for index, step in enumerate(plan.steps, start=1):
            application = step.application
            lines.append(
                f"{index}. [{application.rule_id}] {application.explanation}"
            )
            lines.append(render_state(application.after_expression))
    else:
        lines.append("No rewrite was selected.")
    lines.extend((
        "",
        "Recommended evaluation:",
        render_state(plan.result),
        "",
        render_evaluation_plan(plan.evaluation_plan),
        "",
        f"Exact value: {expression_value(plan.result)}",
        f"Rewrite cost: {plan.rewrite_cost.amount}",
        f"Evaluation cost: {plan.evaluation_cost.amount}",
        f"Total estimated cost: {plan.total_cost.amount}",
        f"Original evaluation cost: {result.baseline_cost.amount}",
        f"Search: {result.stop_reason.value} ({result.expanded_states} states, "
        f"{result.generated_applications} applications)",
    ))
    return "\n".join(lines)
