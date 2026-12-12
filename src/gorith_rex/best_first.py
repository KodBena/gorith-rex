"""Best-first (anytime) search over the same rewrite graph and objective as ``optimize``.

``optimize`` orders its queue by accumulated rewrite cost, which proves optimality
but reaches good plans late.  This strategy orders by the *projected total*: the
accumulated rewrite cost plus the state's own terminal cost, i.e. what the plan
would cost if the search stopped there.  Every generated state is itself a valid
plan, so it is evaluated as a candidate the moment it is generated.

Contracts shared with ``optimize``: the same objective, the same state identity
and ``(depth, accumulated cost)`` dominance, the same limits and stop reasons,
and the same refusal of inputs and models.  A search that runs to completion
returns a plan with the same optimal total as ``optimize``; among plans that tie
exactly it may return a different one, because discovery order differs.  A
truncated search returns the best plan found so far and says why it stopped, as
``optimize`` does.
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass
from decimal import Decimal
from itertools import count

from .costs import ZERO_COST, Cost, CostLocality
from .domain import Expression
from .evaluation import EvaluationPlanner, default_evaluation_planner
from .expression import node_count
from .locality import ReplacementCosts, exceeds_incumbent
from .optimizer import (
    CostedRewrite,
    OptimizationResult,
    RewritePlan,
    SearchLimits,
    SearchStopReason,
    check_search_inputs,
    OptimizationCostModel,
    _price_terminal,
)
from .rules.api import RewriteCatalogue, applications_for
from .terminal_evaluation import ProcedureAwareCostModel


@dataclass(frozen=True, slots=True)
class _Node:
    expression: Expression
    steps: tuple[CostedRewrite, ...]
    depth: int
    accumulated: Cost
    # Terminal cost of ``expression``: exact for the initial expression, and derived
    # from the parent by cost locality below it.  It orders the queue and seeds the
    # children; every plan that is recorded is re-costed exactly.
    terminal: Decimal


def optimize_best_first(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: OptimizationCostModel,
    limits: SearchLimits = SearchLimits(),
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
) -> OptimizationResult:
    """Find a cheap plan quickly, and the cheapest in the bounded graph if run to completion.

    Only states strictly cheaper in accumulated rewrite cost than the incumbent total
    can improve on it, so the rest are skipped; because every state that passes is
    eventually expanded, a search that is not truncated is exhaustive.  A state at
    the rewrite-depth limit is evaluated when generated and never queued.
    """
    locality = check_search_inputs(expression, catalogue, cost_model, limits)
    local = locality is CostLocality.LOCAL
    cost_model_identity = cost_model.identity

    baseline_terminal, baseline_evaluation_plan, baseline_terminal_evaluation = _price_terminal(
        expression, cost_model, evaluation_planner,
    )
    baseline_plan = RewritePlan(
        initial=expression,
        steps=(),
        result=expression,
        evaluation_cost=baseline_terminal,
        evaluation_plan=baseline_evaluation_plan,
        cost_model_identity=cost_model_identity,
        terminal_evaluation=baseline_terminal_evaluation,
    )
    best_plan = baseline_plan
    best_total = baseline_plan.total_cost

    queue: list[tuple[Decimal, int, int, _Node]] = []
    sequence = count()
    initial_node = _Node(expression, (), 0, ZERO_COST, baseline_terminal.amount)
    heapq.heappush(queue, (baseline_terminal.amount, 0, next(sequence), initial_node))
    frontier_by_expression: dict[Expression, list[tuple[int, Cost]]] = {
        expression: [(0, ZERO_COST)],
    }
    expanded = 0
    generated_applications = 0
    stop_reason = SearchStopReason.COMPLETE

    while queue:
        _, _, _, node = heapq.heappop(queue)
        if (node.depth, node.accumulated) not in frontier_by_expression.get(node.expression, []):
            continue
        # The queue is not ordered by accumulated cost, so this skips; it cannot stop the search.
        if node.accumulated >= best_total:
            continue
        if expanded >= limits.max_expansions:
            stop_reason = SearchStopReason.EXPANSION_LIMIT
            break
        expanded += 1
        if node.depth >= limits.max_rewrites:
            continue

        if isinstance(cost_model, ProcedureAwareCostModel):
            replacement_costs = None
        elif local:
            replacement_costs = ReplacementCosts(node.terminal, cost_model)
        else:
            replacement_costs = None
        application_iterator = iter(applications_for(node.expression, catalogue))
        while True:
            if generated_applications >= limits.max_applications:
                stop_reason = SearchStopReason.APPLICATION_LIMIT
                break
            try:
                application = next(application_iterator)
            except StopIteration:
                break
            generated_applications += 1
            if node_count(application.after_expression) > limits.max_expression_nodes:
                continue
            step_cost = cost_model.rewrite_cost(application)
            accumulated = node.accumulated + step_cost
            if accumulated >= best_total:
                continue
            next_depth = node.depth + 1
            next_expression = application.after_expression
            labels = frontier_by_expression.setdefault(next_expression, [])
            if any(
                known_depth <= next_depth and known_cost <= accumulated
                for known_depth, known_cost in labels
            ):
                continue
            labels[:] = [
                (known_depth, known_cost)
                for known_depth, known_cost in labels
                if not (next_depth <= known_depth and accumulated <= known_cost)
            ]
            labels.append((next_depth, accumulated))

            exact_pricing = None
            if replacement_costs is not None:
                terminal = replacement_costs.after(application)
            else:
                exact_pricing = _price_terminal(
                    next_expression, cost_model, evaluation_planner,
                )
                terminal = exact_pricing[0].amount
            projected = accumulated.amount + terminal
            costed_step = CostedRewrite(application, step_cost)
            if not exceeds_incumbent(projected, best_total):
                # The locality shortcut may only project the terminal cost. A
                # candidate that can win is always decided with an exact price.
                if exact_pricing is None:
                    exact_pricing = _price_terminal(
                        next_expression, cost_model, evaluation_planner,
                    )
                exact_terminal, exact_evaluation_plan, exact_terminal_evaluation = exact_pricing
                if accumulated + exact_terminal < best_total:
                    best_total = accumulated + exact_terminal
                    best_plan = RewritePlan(
                        initial=expression,
                        steps=node.steps + (costed_step,),
                        result=next_expression,
                        evaluation_cost=exact_terminal,
                        evaluation_plan=exact_evaluation_plan,
                        cost_model_identity=cost_model_identity,
                        terminal_evaluation=exact_terminal_evaluation,
                    )
            if next_depth < limits.max_rewrites:
                heapq.heappush(
                    queue,
                    (
                        projected,
                        next_depth,
                        next(sequence),
                        _Node(
                            expression=next_expression,
                            steps=node.steps + (costed_step,),
                            depth=next_depth,
                            accumulated=accumulated,
                            terminal=terminal,
                        ),
                    ),
                )
        if stop_reason is SearchStopReason.APPLICATION_LIMIT:
            break

    return OptimizationResult(
        plan=best_plan,
        baseline_cost=baseline_plan.total_cost,
        stop_reason=stop_reason,
        expanded_states=expanded,
        generated_applications=generated_applications,
    )
