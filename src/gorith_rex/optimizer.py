"""Bounded cost-directed exploration of composable, value-preserving rewrites."""
from __future__ import annotations

import heapq
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from itertools import count
from typing import Protocol

from .costs import Cost, CostLocality, CostModel, ZERO_COST, declared_cost_locality, expression_cost
from .domain import Expression, LinearForm, expression_value
from .evaluation import EvaluationPlan, EvaluationPlanner, default_evaluation_planner
from .expression import expression_from_linear_form, node_count
from .rules.api import RewriteApplication, RewriteCatalogue, applications_for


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
        cost_model: CostModel,
        limits: SearchLimits = SearchLimits(),
        evaluation_planner: EvaluationPlanner = default_evaluation_planner,
    ) -> OptimizationResult:
        ...


@dataclass(frozen=True, slots=True)
class _SearchNode:
    expression: Expression
    steps: tuple[CostedRewrite, ...]
    depth: int


# A leaf is discarded only when its provable floor exceeds the incumbent by this
# relative margin, which is vastly larger than the rounding of 28-digit Decimal
# sums.  A discarded leaf is therefore strictly worse than the incumbent in exact
# arithmetic and can neither win nor tie.
_LEAF_PRUNE_MARGIN = Decimal("1e-12")


class _LeafFloor:
    """Provable lower bounds on the total of a state reached by one more rewrite.

    Costs are local to the subtree a rewrite replaces.  Every primitive
    operation is priced from that operation alone, and a value-preserving rewrite
    leaves every operand and result outside the replaced subtree, and every path
    to it, unchanged.  So the terminal cost after a rewrite at ``path`` equals
    ``T(before) - T(subtree at path) + T(replacement at path)``, each subtree
    costed at its own path.  Dropping the last (non-negative) term gives a floor
    that needs no costing of the replacement.

    A leaf is a state at the rewrite-depth limit: it is never expanded, so its
    total is exact and a leaf strictly worse than the incumbent cannot matter.
    """

    __slots__ = ("_parent_terminal", "_cost_model", "_outside_by_path")

    def __init__(self, parent_terminal: Cost, cost_model: CostModel) -> None:
        self._parent_terminal = parent_terminal.amount
        self._cost_model = cost_model
        self._outside_by_path: dict[tuple[int, ...], Decimal] = {}

    def _outside(self, application: RewriteApplication) -> Decimal:
        outside = self._outside_by_path.get(application.path)
        if outside is None:
            replaced = expression_cost(
                application.before_subexpression, self._cost_model, application.path,
            )
            outside = self._parent_terminal - replaced.amount
            self._outside_by_path[application.path] = outside
        return outside

    def cannot_win(
        self,
        application: RewriteApplication,
        rewrite_cost: Cost,
        incumbent: Cost,
    ) -> bool:
        """True when the leaf this application reaches is strictly worse than the incumbent."""
        bar = incumbent.amount + max(incumbent.amount, Decimal(1)) * _LEAF_PRUNE_MARGIN
        floor = rewrite_cost.amount + self._outside(application)
        if floor > bar:
            return True
        floor += expression_cost(
            application.after_subexpression, self._cost_model, application.path,
        ).amount
        return floor > bar


def optimize(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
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
    # Leaf pruning is sound only when the model declares locality (see _LeafFloor).
    prune_leaves = locality is CostLocality.LOCAL

    baseline_evaluation_cost = expression_cost(expression, cost_model)
    baseline_plan = RewritePlan(
        initial=expression,
        steps=(),
        result=expression,
        evaluation_cost=baseline_evaluation_cost,
        evaluation_plan=evaluation_planner(expression),
        cost_model_identity=cost_model_identity,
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

        terminal_cost = expression_cost(node.expression, cost_model)
        total_cost = accumulated_cost + terminal_cost
        if total_cost < best_total:
            best_total = total_cost
            best_plan = RewritePlan(
                initial=expression,
                steps=node.steps,
                result=node.expression,
                evaluation_cost=terminal_cost,
                evaluation_plan=evaluation_planner(node.expression),
                cost_model_identity=cost_model_identity,
            )

        if node.depth >= limits.max_rewrites:
            continue

        leaf_floor = _LeafFloor(terminal_cost, cost_model) if prune_leaves else None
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
    cost_model: CostModel,
    limits: SearchLimits = SearchLimits(),
    optimizer: Optimizer = optimize,
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
) -> OptimizationResult:
    """Translate the sparse input and inject independent search and evaluation planners."""
    return optimizer(
        expression_from_linear_form(form), catalogue, cost_model, limits, evaluation_planner,
    )
