from __future__ import annotations

import pytest
from cost_models import OperandAwareModel, UndeclaredModel, constant_profile

from gorith_rex.best_first import optimize_best_first
from gorith_rex.costs import CostLocality, CostModel, CostProfile, expression_cost
from gorith_rex.domain import LinearForm
from gorith_rex.expression import expression_from_linear_form
from gorith_rex.optimizer import (
    OptimizationResult,
    SearchLimits,
    SearchStopReason,
    optimize,
    optimize_linear_form,
)
from gorith_rex.rules import default_catalogue

# The first form's default optimum is a leaf of the depth-3 horizon.
LEAF_OPTIMAL = ((3, 3), (5, 2), (6, 1))
THREE_PAIRS = ((2, 5), (3, 2), (7, 4))
FOUR_PAIRS = ((1, 3), (2, 2), (5, 4), (9, 1))


def _expression(pairs: tuple[tuple[int, int], ...]):  # type: ignore[no-untyped-def]
    return expression_from_linear_form(LinearForm.from_pairs(pairs))


def _models(cost_profile: CostProfile) -> list[CostModel]:
    return [
        cost_profile,
        OperandAwareModel(),
        constant_profile("tie-one", "1", "1", cost_profile),
        constant_profile("tie-quarter", "0.25", "0.25", cost_profile),
        constant_profile("free-rewrites", "0", "1", cost_profile),
        UndeclaredModel(cost_profile),
    ]


@pytest.mark.parametrize(
    ("pairs", "max_rewrites", "model_count"),
    [
        (LEAF_OPTIMAL, 3, 6),
        (THREE_PAIRS, 3, 6),
        (FOUR_PAIRS, 3, 6),
        (THREE_PAIRS, 4, 2),  # the default horizon
    ],
)
def test_best_first_reaches_the_same_optimal_total_as_the_exact_search(
    cost_profile: CostProfile,
    pairs: tuple[tuple[int, int], ...],
    max_rewrites: int,
    model_count: int,
) -> None:
    expression = _expression(pairs)
    limits = SearchLimits(max_expansions=100_000, max_rewrites=max_rewrites, max_applications=500_000)
    for model in _models(cost_profile)[:model_count]:
        exact = optimize(expression, default_catalogue(), model, limits)
        best_first = optimize_best_first(expression, default_catalogue(), model, limits)
        assert best_first.plan.total_cost == exact.plan.total_cost, model.identity
        assert best_first.baseline_cost == exact.baseline_cost
        assert best_first.stop_reason is exact.stop_reason is SearchStopReason.COMPLETE
        assert best_first.plan.cost_model_identity == model.identity
        # The recorded terminal cost is the exact one, whatever shortcut ordered the search.
        assert best_first.plan.evaluation_cost == expression_cost(best_first.plan.result, model)
        for step in best_first.plan.steps:
            assert step.cost == model.rewrite_cost(step.application)


def test_a_truncated_best_first_search_returns_a_valid_plan_and_says_why_it_stopped(
    cost_profile: CostProfile,
) -> None:
    expression = _expression(FOUR_PAIRS)
    optimum = optimize(expression, default_catalogue(), cost_profile, SearchLimits(max_applications=500_000))
    for budget in (1, 25, 120):
        result = optimize_best_first(
            expression, default_catalogue(), cost_profile, SearchLimits(max_applications=budget),
        )
        assert result.stop_reason is SearchStopReason.APPLICATION_LIMIT
        assert result.generated_applications == budget
        assert optimum.plan.total_cost <= result.plan.total_cost <= result.baseline_cost
    capped = optimize_best_first(
        expression, default_catalogue(), cost_profile, SearchLimits(max_expansions=2),
    )
    assert capped.stop_reason is SearchStopReason.EXPANSION_LIMIT
    assert capped.expanded_states == 2


@pytest.mark.parametrize("pairs", [LEAF_OPTIMAL, THREE_PAIRS, FOUR_PAIRS])
def test_under_a_small_application_budget_best_first_is_never_worse_than_the_exact_search(
    cost_profile: CostProfile,
    pairs: tuple[tuple[int, int], ...],
) -> None:
    expression = _expression(pairs)
    for budget in (30, 120, 300):
        limits = SearchLimits(max_applications=budget)
        exact = optimize(expression, default_catalogue(), cost_profile, limits)
        best_first = optimize_best_first(expression, default_catalogue(), cost_profile, limits)
        assert best_first.plan.total_cost <= exact.plan.total_cost


def test_best_first_finds_the_optimum_within_a_budget_the_exact_search_cannot_use(
    cost_profile: CostProfile,
) -> None:
    expression = _expression(LEAF_OPTIMAL)
    limits = SearchLimits(max_applications=120)
    optimum = optimize(expression, default_catalogue(), cost_profile, SearchLimits(max_applications=500_000))
    best_first = optimize_best_first(expression, default_catalogue(), cost_profile, limits)
    exact = optimize(expression, default_catalogue(), cost_profile, limits)
    assert best_first.plan.total_cost == optimum.plan.total_cost
    assert exact.plan.total_cost > optimum.plan.total_cost


def test_a_zero_rewrite_horizon_returns_the_baseline_as_a_complete_search(cost_profile: CostProfile) -> None:
    result = optimize_best_first(
        _expression(THREE_PAIRS), default_catalogue(), cost_profile, SearchLimits(max_rewrites=0),
    )
    assert result.plan.steps == ()
    assert result.stop_reason is SearchStopReason.COMPLETE
    assert not result.improved


def test_best_first_refuses_the_same_inputs_and_models_as_the_exact_search(cost_profile: CostProfile) -> None:
    class NonLocalModel(OperandAwareModel):
        cost_locality = CostLocality.NON_LOCAL

    expression = _expression(THREE_PAIRS)
    with pytest.raises(ValueError, match="non-local model"):
        optimize_best_first(expression, default_catalogue(), NonLocalModel())
    with pytest.raises(ValueError, match="maximum expression size"):
        optimize_best_first(expression, default_catalogue(), cost_profile, SearchLimits(max_expression_nodes=1))


def test_best_first_can_be_injected_as_the_linear_form_strategy(cost_profile: CostProfile) -> None:
    form = LinearForm.from_pairs(THREE_PAIRS)
    result = optimize_linear_form(form, default_catalogue(), cost_profile, optimizer=optimize_best_first)
    assert isinstance(result, OptimizationResult)
    assert result.plan.total_cost == optimize_linear_form(form, default_catalogue(), cost_profile).plan.total_cost


def test_best_first_dominance_prunes_reversible_transposition_cycles(cost_profile: CostProfile) -> None:
    from gorith_rex.costs import Cost
    from gorith_rex.domain import IntegerLiteral, Product
    from gorith_rex.rules import LocalFactorTranspositionRule, RewriteCatalogue

    transposition_costs = CostProfile(
        identity="transposition-only",
        rewrite_costs=(("local_factor_transposition", Cost.parse(0.35)),),
        primitive_costs=cost_profile.primitive_costs,
    )
    result = optimize_best_first(
        Product(IntegerLiteral(3), IntegerLiteral(8)),
        RewriteCatalogue((LocalFactorTranspositionRule(),)),
        transposition_costs,
        SearchLimits(max_rewrites=4),
    )

    assert result.search_complete
    assert result.expanded_states == 2
    assert result.generated_applications == 2
    assert result.plan.steps == ()
