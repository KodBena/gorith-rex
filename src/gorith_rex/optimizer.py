"""Bounded cost-directed exploration of composable, value-preserving rewrites."""
from __future__ import annotations

import heapq
from dataclasses import dataclass
from enum import StrEnum
from itertools import count
from typing import Protocol, TypeAlias

from .costs import Cost, CostLocality, CostModel, RewriteCostModel, ZERO_COST, declared_cost_locality, expression_cost
from .domain import Expression, LinearForm, expression_value
from .evaluation import EvaluationPlan, EvaluationPlanner, default_evaluation_planner
from .expression import expression_from_linear_form, node_count
from .locality import ReplacementCosts, exceeds_incumbent
from .rules.api import RewriteApplication, RewriteCatalogue, applications_for
from .terminal_evaluation import ProcedureAwareCostModel, ProcedureAwareTerminalEvaluation

OptimizationCostModel: TypeAlias = CostModel | ProcedureAwareCostModel


@dataclass(frozen=True, slots=True)
class SearchLimits:
    """Explicit finite search horizon and hard state/candidate expansion bounds."""

    max_expansions: int = 10_000
    max_rewrites: int = 4
    max_expression_nodes: int = 200
    max_applications: int = 50_000

    def __post_init__(self) -> None:
        budgets = (self.max_expansions, self.max_rewrites, self.max_applications)
        if any(type(value) is not int or value < 0 for value in budgets):
            raise ValueError("rewrite, expansion, and application budgets must be non-negative integers")
        if type(self.max_expression_nodes) is not int or self.max_expression_nodes < 1:
            raise ValueError("maximum expression size must be a positive integer")


@dataclass(frozen=True, slots=True)
class CostedRewrite:
    """A checked rewrite together with the configured cost used for this plan."""

    application: RewriteApplication
    cost: Cost

    def __post_init__(self) -> None:
        if not isinstance(self.application, RewriteApplication) or not isinstance(self.cost, Cost):
            raise TypeError("costed rewrite requires a RewriteApplication and Cost")


@dataclass(frozen=True, slots=True)
class RewritePlan:
    """A replayable derivation ending in an expression with a cost snapshot."""

    initial: Expression
    steps: tuple[CostedRewrite, ...]
    result: Expression
    evaluation_cost: Cost
    evaluation_plan: EvaluationPlan
    cost_model_identity: str
    terminal_evaluation: ProcedureAwareTerminalEvaluation | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.steps, tuple) or any(not isinstance(step, CostedRewrite) for step in self.steps):
            raise TypeError("rewrite plan steps must be an immutable tuple of CostedRewrite values")
        if not isinstance(self.evaluation_cost, Cost):
            raise TypeError("rewrite plan evaluation cost must be a Cost")
        if not isinstance(self.evaluation_plan, EvaluationPlan):
            raise TypeError("rewrite plan requires a compositional EvaluationPlan")
        if self.evaluation_plan.source != self.result:
            raise ValueError("evaluation plan source must be the terminal rewrite expression")
        if not isinstance(self.cost_model_identity, str) or not self.cost_model_identity.strip():
            raise ValueError("rewrite plan must identify its cost model")
        if self.terminal_evaluation is not None:
            if not isinstance(self.terminal_evaluation, ProcedureAwareTerminalEvaluation):
                raise TypeError("rewrite plan terminal evaluation must be typed")
            if self.terminal_evaluation.expression != self.result:
                raise ValueError("rewrite plan terminal evaluation must price its exact result expression")
            if self.terminal_evaluation.evaluation_plan != self.evaluation_plan:
                raise ValueError("rewrite plan terminal evaluation must retain its exact EvaluationPlan")
            if self.terminal_evaluation.cost != self.evaluation_cost:
                raise ValueError("rewrite plan evaluation cost must equal its typed terminal evaluation")
        current = self.initial
        for step in self.steps:
            if step.application.before_expression != current:
                raise ValueError("rewrite plan steps do not form a continuous derivation")
            current = step.application.after_expression
        if current != self.result:
            raise ValueError("rewrite plan result does not match its final step")
        if expression_value(self.initial) != expression_value(self.result):
            raise ValueError("rewrite plan does not preserve the initial value")

    @property
    def rewrite_cost(self) -> Cost:
        total = ZERO_COST
        for step in self.steps:
            total += step.cost
        return total

    @property
    def total_cost(self) -> Cost:
        return self.rewrite_cost + self.evaluation_cost


class SearchStopReason(StrEnum):
    COMPLETE = "complete"
    EXPANSION_LIMIT = "expansion_limit"
    APPLICATION_LIMIT = "application_limit"


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    """Best known plan and an honest statement about configured search completion."""

    plan: RewritePlan
    baseline_cost: Cost
    stop_reason: SearchStopReason
    expanded_states: int
    generated_applications: int

    def __post_init__(self) -> None:
        if not isinstance(self.plan, RewritePlan) or not isinstance(self.baseline_cost, Cost):
            raise TypeError("optimization result requires a RewritePlan and baseline Cost")
        if not isinstance(self.stop_reason, SearchStopReason):
            raise TypeError("optimization result requires a SearchStopReason")
        if any(type(value) is not int or value < 0 for value in (self.expanded_states, self.generated_applications)):
            raise ValueError("optimization result counters must be non-negative integers")

    @property
    def search_complete(self) -> bool:
        return self.stop_reason is SearchStopReason.COMPLETE

    @property
    def improved(self) -> bool:
        return self.plan.total_cost < self.baseline_cost


class Optimizer(Protocol):
    """Injectable optimization strategy over the shared expression/rule/cost contracts."""

    def __call__(
        self,
        expression: Expression,
        catalogue: RewriteCatalogue,
        cost_model: OptimizationCostModel,
        limits: SearchLimits = SearchLimits(),
        evaluation_planner: EvaluationPlanner = default_evaluation_planner,
    ) -> OptimizationResult:
        ...


@dataclass(frozen=True, slots=True)
class _SearchNode:
    expression: Expression
    steps: tuple[CostedRewrite, ...]
    depth: int


class _LeafFloor:
    """Provable bounds on the total of a leaf reached by one more rewrite.

    A leaf is a state at the rewrite-depth limit: it is never expanded, so its
    total is exact and a leaf strictly worse than the incumbent cannot matter.  The
    bounds come from cost locality (see ``locality.py``): dropping the replacement's
    own, non-negative cost gives a floor that needs no costing of the replacement.
    """

    __slots__ = ("_costs",)

    def __init__(self, parent_terminal: Cost, cost_model: CostModel) -> None:
        self._costs = ReplacementCosts(parent_terminal.amount, cost_model)

    def cannot_win(
        self,
        application: RewriteApplication,
        rewrite_cost: Cost,
        incumbent: Cost,
    ) -> bool:
        """True when the leaf this application reaches is strictly worse than the incumbent."""
        if exceeds_incumbent(rewrite_cost.amount + self._costs.outside(application), incumbent):
            return True
        return exceeds_incumbent(rewrite_cost.amount + self._costs.after(application), incumbent)


def check_search_inputs(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: RewriteCostModel,
    limits: SearchLimits,
) -> CostLocality | None:
    """Refuse inputs no strategy can search soundly; return the model's declared locality.

    Every ``Optimizer`` strategy calls this first, so all strategies reject the same
    inputs in the same way.
    """
    if node_count(expression) > limits.max_expression_nodes:
        raise ValueError("input expression exceeds the configured maximum expression size")
    cost_model_identity = cost_model.identity
    if not isinstance(cost_model_identity, str) or not cost_model_identity.strip():
        raise ValueError("cost model identity must be a non-empty string")
    validate_catalogue = getattr(cost_model, "validate_catalogue", None)
    if callable(validate_catalogue):
        validate_catalogue(catalogue)
    locality = declared_cost_locality(cost_model)
    if locality is CostLocality.NON_LOCAL:
        raise ValueError(
            "this optimizer prices operations and applications one at a time and supports cost "
            "models that are local or declare nothing; a non-local model needs the extended "
            "search state or plan-level pricing described in docs/architecture.md",
        )
    return locality


def _price_terminal(
    expression: Expression,
    cost_model: OptimizationCostModel,
    evaluation_planner: EvaluationPlanner,
) -> tuple[Cost, EvaluationPlan, ProcedureAwareTerminalEvaluation | None]:
    evaluation_plan = evaluation_planner(expression)
    if isinstance(cost_model, ProcedureAwareCostModel):
        terminal = cost_model.terminal_evaluation(expression, evaluation_plan)
        return terminal.cost, evaluation_plan, terminal
    return expression_cost(expression, cost_model), evaluation_plan, None


def optimize(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: OptimizationCostModel,
    limits: SearchLimits = SearchLimits(),
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
) -> OptimizationResult:
    """Find the cheapest plan in the configured bounded rewrite graph.

    The queue is ordered by accumulated rewrite cost (Dijkstra). Because all
    rewrite and terminal-operation costs are non-negative, a node whose rewrite
    cost already reaches the incumbent total cannot lead to a strictly cheaper
    plan. A state cap returns the best plan found but marks the result incomplete.

    A state at the rewrite-depth limit is never expanded, so its total is known
    when it is generated.  One that is provably strictly worse than the incumbent
    is not queued (see ``_LeafFloor``) when the cost model declares ``CostLocality.LOCAL``;
    otherwise no leaf is dropped.  ``expanded_states`` counts only states actually
    dequeued and evaluated.
    """
    locality = check_search_inputs(expression, catalogue, cost_model, limits)
    cost_model_identity = cost_model.identity
    # Leaf pruning is sound only when the model declares locality (see _LeafFloor).
    prune_leaves = locality is CostLocality.LOCAL

    baseline_evaluation_cost, baseline_evaluation_plan, baseline_terminal_evaluation = _price_terminal(
        expression, cost_model, evaluation_planner,
    )
    baseline_plan = RewritePlan(
        initial=expression,
        steps=(),
        result=expression,
        evaluation_cost=baseline_evaluation_cost,
        evaluation_plan=baseline_evaluation_plan,
        cost_model_identity=cost_model_identity,
        terminal_evaluation=baseline_terminal_evaluation,
    )
    best_plan = baseline_plan
    best_total = baseline_plan.total_cost
    queue: list[tuple[Cost, int, int, _SearchNode]] = []
    sequence = count()
    initial_node = _SearchNode(expression, (), 0)
    heapq.heappush(queue, (ZERO_COST, 0, next(sequence), initial_node))
    # For one expression, retain only the Pareto frontier of (rewrite depth,
    # accumulated cost). A label dominated on both axes can never unlock a
    # continuation the shallower, no-more-expensive label cannot also explore.
    frontier_by_expression: dict[Expression, list[tuple[int, Cost]]] = {
        expression: [(0, ZERO_COST)],
    }
    expanded = 0
    stop_reason = SearchStopReason.COMPLETE
    generated_applications = 0

    while queue:
        accumulated_cost, _, _, node = heapq.heappop(queue)
        live_labels = frontier_by_expression.get(node.expression, [])
        if (node.depth, accumulated_cost) not in live_labels:
            continue
        if accumulated_cost >= best_total:
            break
        if expanded >= limits.max_expansions:
            stop_reason = SearchStopReason.EXPANSION_LIMIT
            break
        expanded += 1

        terminal_cost, terminal_evaluation_plan, terminal_evaluation = _price_terminal(
            node.expression, cost_model, evaluation_planner,
        )
        total_cost = accumulated_cost + terminal_cost
        if total_cost < best_total:
            best_total = total_cost
            best_plan = RewritePlan(
                initial=expression,
                steps=node.steps,
                result=node.expression,
                evaluation_cost=terminal_cost,
                evaluation_plan=terminal_evaluation_plan,
                cost_model_identity=cost_model_identity,
                terminal_evaluation=terminal_evaluation,
            )

        if node.depth >= limits.max_rewrites:
            continue

        if isinstance(cost_model, ProcedureAwareCostModel):
            leaf_floor = None
        elif prune_leaves:
            leaf_floor = _LeafFloor(terminal_cost, cost_model)
        else:
            leaf_floor = None
        application_iterator = iter(applications_for(node.expression, catalogue))
        while True:
            # Check before requesting the next lazy application: no application
            # beyond the configured budget is constructed or value-checked.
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
            next_rewrite_cost = accumulated_cost + step_cost
            if next_rewrite_cost >= best_total:
                continue
            next_depth = node.depth + 1
            if (
                leaf_floor is not None
                and next_depth >= limits.max_rewrites
                and leaf_floor.cannot_win(application, next_rewrite_cost, best_total)
            ):
                continue
            next_expression = application.after_expression
            labels = frontier_by_expression.setdefault(next_expression, [])
            if any(
                known_depth <= next_depth and known_cost <= next_rewrite_cost
                for known_depth, known_cost in labels
            ):
                continue
            labels[:] = [
                (known_depth, known_cost)
                for known_depth, known_cost in labels
                if not (
                    next_depth <= known_depth
                    and next_rewrite_cost <= known_cost
                )
            ]
            labels.append((next_depth, next_rewrite_cost))
            costed_step = CostedRewrite(application, step_cost)
            next_node = _SearchNode(
                expression=next_expression,
                steps=node.steps + (costed_step,),
                depth=next_depth,
            )
            heapq.heappush(
                queue,
                (next_rewrite_cost, next_depth, next(sequence), next_node),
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


def optimize_linear_form(
    form: LinearForm,
    catalogue: RewriteCatalogue,
    cost_model: OptimizationCostModel,
    limits: SearchLimits = SearchLimits(),
    optimizer: Optimizer = optimize,
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
) -> OptimizationResult:
    """Translate the sparse input and inject independent search and evaluation planners."""
    return optimizer(
        expression_from_linear_form(form), catalogue, cost_model, limits, evaluation_planner,
    )
