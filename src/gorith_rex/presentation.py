"""Presentation of a verified rewrite derivation, independent of any frontend."""
from __future__ import annotations

from .domain import expression_value
from .optimizer import OptimizationResult
from .expression import render


def render_optimization(result: OptimizationResult) -> str:
    """Render the original expression, complete derivation, and cost comparison."""
    plan = result.plan
    lines = [f"Original: {render(plan.initial)}"]
    if plan.steps:
        for index, step in enumerate(plan.steps, start=1):
            application = step.application
            lines.append(
                f"{index}. [{application.rule_id}] {application.explanation}"
            )
            lines.append(f"   {render(application.after_expression)}")
    else:
        lines.append("No rewrite was selected.")
    lines.extend((
        f"Recommended evaluation: {render(plan.result)}",
        f"Exact value: {expression_value(plan.result)}",
        f"Rewrite cost: {plan.rewrite_cost.amount}",
        f"Evaluation cost: {plan.evaluation_cost.amount}",
        f"Total estimated cost: {plan.total_cost.amount}",
        f"Original evaluation cost: {result.baseline_cost.amount}",
        f"Search: {result.stop_reason.value} ({result.expanded_states} states, "
        f"{result.generated_applications} applications)",
    ))
    return "\n".join(lines)
