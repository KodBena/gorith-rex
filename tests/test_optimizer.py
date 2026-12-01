from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from gorith_rex.costs import (
    Cost, CostModel, CostProfile, PrimitiveOperation, load_cost_profile,
)
from gorith_rex.domain import (
    Expression, IntegerLiteral, LinearForm, Product, expression_value,
)
from gorith_rex.evaluation import EvaluationPlan
from gorith_rex.expression import expression_from_linear_form, render
from gorith_rex.optimizer import OptimizationResult, SearchLimits, optimize
from gorith_rex.rules import RewriteCatalogue, default_catalogue
from gorith_rex.rules.api import RewriteApplication, RuleCandidate


def test_optimizer_finds_a_cheaper_compositional_vector_plan(cost_profile: CostProfile) -> None:
    original = expression_from_linear_form(LinearForm.from_pairs(((3, 5), (7, 6), (10, 5))))
    result = optimize(original, default_catalogue(), cost_profile)

    assert result.improved
    assert result.search_complete
    assert result.plan.steps
    assert [step.application.rule_id for step in result.plan.steps] == [
        "equal_coefficient_coalescing",
    ]
    assert render(result.plan.result) == "5 × (3 + 10) + [7] · [6]"
    assert result.plan.evaluation_plan.result == 107
    assert expression_value(result.plan.result) == expression_value(original)
    assert result.plan.total_cost < result.baseline_cost


def test_optimizer_returns_baseline_if_every_rewrite_is_too_expensive(
    cost_profile: CostProfile,
) -> None:
    original = expression_from_linear_form(LinearForm.from_pairs(((3, 5), (7, 6), (10, 5))))
    expensive = CostProfile(
        identity="prohibitively-expensive-rewrites",
        rewrite_costs=tuple(
            (rule_id, type(cost).parse(1_000_000))
            for rule_id, cost in cost_profile.rewrite_costs
        ),
        primitive_costs=cost_profile.primitive_costs,
    )
    result = optimize(original, default_catalogue(), expensive)
    assert not result.improved
    assert result.plan.steps == ()
    assert result.plan.result == original


def test_optimizer_marks_state_budget_exhaustion_as_incomplete(
    cost_profile: CostProfile,
) -> None:
    original = expression_from_linear_form(LinearForm.from_pairs(((3, 5), (7, 6), (10, 5))))
    result = optimize(
        original,
        default_catalogue(),
        cost_profile,
        SearchLimits(max_expansions=1, max_rewrites=4, max_expression_nodes=200),
    )
    assert not result.search_complete
    assert result.expanded_states == 1
    assert expression_value(result.plan.result) == expression_value(original)


def test_cost_profile_refuses_incomplete_rule_cost_table(tmp_path: Path) -> None:
    path = tmp_path / "costs.toml"
    path.write_text(
        "schema_version = 1\nidentity = 'missing-rule'\n"
        "[rewrite]\ngcd_extraction = 1.0\n"
        "[primitive]\naddition = 1.0\nsubtraction = 1.0\n"
        "multiplication = 1.0\nexact_division = 1.0\npower = 1.0\n",
        encoding="utf-8",
    )
    profile = load_cost_profile(path)
    with pytest.raises(ValueError, match="missing"):
        profile.validate_catalogue(default_catalogue())


def test_optimizer_keeps_vector_transposition_as_a_distinct_derivation_step(
    cost_profile: CostProfile,
) -> None:
    original = expression_from_linear_form(LinearForm.from_pairs(((3, 8), (11, 3))))
    result = optimize(original, default_catalogue(), cost_profile)

    assert result.improved
    assert result.plan.steps
    first = result.plan.steps[0].application
    assert first.rule_id == "local_factor_transposition"
    from gorith_rex.rules.witnesses import FactorTranspositionWitness

    assert isinstance(first.witness, FactorTranspositionWitness)
    assert len(first.witness.axes) == 1
    assert expression_value(result.plan.result) == 57


def test_optimize_linear_form_is_a_typed_integration_entry_point(
    cost_profile: CostProfile,
) -> None:
    from gorith_rex import optimize_linear_form

    form = LinearForm.from_pairs(((3, 5), (7, 6), (10, 5)))
    result = optimize_linear_form(form, default_catalogue(), cost_profile)
    assert result.improved
    assert expression_value(result.plan.result) == form.value


def test_optimizer_marks_application_budget_exhaustion_as_incomplete(
    cost_profile: CostProfile,
) -> None:
    original = expression_from_linear_form(LinearForm.from_pairs(((3, 5), (7, 6), (10, 5))))
    result = optimize(
        original,
        default_catalogue(),
        cost_profile,
        SearchLimits(max_expansions=20, max_rewrites=4, max_applications=0),
    )
    from gorith_rex.optimizer import SearchStopReason

    assert result.stop_reason is SearchStopReason.APPLICATION_LIMIT
    assert not result.search_complete
    assert result.generated_applications == 0
    assert not result.improved


def test_optimizer_rejects_an_input_over_the_ast_size_budget(
    cost_profile: CostProfile,
) -> None:
    original = expression_from_linear_form(LinearForm.from_pairs(((3, 5), (7, 6))))
    with pytest.raises(ValueError, match="maximum expression size"):
        optimize(
            original,
            default_catalogue(),
            cost_profile,
            SearchLimits(max_expression_nodes=1),
        )


def test_linear_form_boundary_accepts_an_independent_optimizer_strategy(
    cost_profile: CostProfile,
) -> None:
    from gorith_rex import EvaluationPlanner, Optimizer, optimize_linear_form

    calls: list[int] = []

    def alternate_strategy(
        expression: Expression,
        catalogue: RewriteCatalogue,
        cost_model: CostModel,
        limits: SearchLimits = SearchLimits(),
        evaluation_planner: EvaluationPlanner = EvaluationPlan.from_expression,
    ) -> OptimizationResult:
        calls.append(1)
        return optimize(expression, catalogue, cost_model, limits, evaluation_planner)

    selected: Optimizer = alternate_strategy
    form = LinearForm.from_pairs(((3, 5), (7, 6), (10, 5)))
    result = optimize_linear_form(
        form, default_catalogue(), cost_profile, optimizer=selected,
    )
    assert calls == [1]
    assert result.improved


def test_optimizer_dominance_prunes_reversible_transposition_cycles(
    cost_profile: CostProfile,
) -> None:
    from gorith_rex.costs import Cost
    from gorith_rex.domain import IntegerLiteral, Product
    from gorith_rex.rules import LocalFactorTranspositionRule, RewriteCatalogue

    expression = Product(IntegerLiteral(3), IntegerLiteral(8))
    transposition_costs = CostProfile(
        identity="transposition-only",
        rewrite_costs=(("local_factor_transposition", Cost.parse(0.35)),),
        primitive_costs=cost_profile.primitive_costs,
    )
    result = optimize(
        expression,
        RewriteCatalogue((LocalFactorTranspositionRule(),)),
        transposition_costs,
        SearchLimits(max_rewrites=4),
    )

    assert result.search_complete
    assert result.expanded_states == 2
    assert result.generated_applications == 2
    assert result.plan.steps == ()


def test_evaluation_planner_is_an_independent_injected_collaborator(
    cost_profile: CostProfile,
) -> None:
    from dataclasses import replace

    from gorith_rex.domain import DotProduct, IntegerLiteral, Sum, Vector
    from gorith_rex.evaluation import EvaluationPlan
    from gorith_rex.rules import RewriteCatalogue

    expression = Sum((
        DotProduct(Vector.from_values((1, 2)), Vector.from_values((3, 3))),
        DotProduct(Vector.from_values((4, 5)), Vector.from_values((2, 2))),
    ))

    def reverse_task_order(source: Expression) -> EvaluationPlan:
        plan = EvaluationPlan.from_expression(source)
        return replace(plan, order=tuple(reversed(plan.order)))

    result = optimize(
        expression,
        RewriteCatalogue(()),
        cost_profile,
        evaluation_planner=reverse_task_order,
    )
    assert tuple(task.task_id for task in result.plan.evaluation_plan.tasks) == ("t1", "t2")
    assert result.plan.evaluation_plan.order == ("t2", "t1")
    assert result.plan.evaluation_plan.result == expression_value(expression)



def test_optimizer_prices_witness_distinct_applications_before_state_merge() -> None:
    @dataclass(frozen=True)
    class AlternativeWitness:
        rule_id: str
        alternative: int

    @dataclass(frozen=True)
    class TwoDerivations:
        @property
        def rule_id(self) -> str:
            return "two_derivations"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, Product):
                return ()
            replacement = Product(expression.right, expression.left)
            return (
                RuleCandidate(
                    replacement,
                    "first derivation",
                    AlternativeWitness(self.rule_id, 1),
                ),
                RuleCandidate(
                    replacement,
                    "second derivation",
                    AlternativeWitness(self.rule_id, 2),
                ),
            )

    @dataclass(frozen=True)
    class WitnessSensitiveCosts:
        equal_rewrite_costs: bool = False

        @property
        def identity(self) -> str:
            return "witness-sensitive-test-costs"

        def rewrite_cost(self, application: RewriteApplication) -> Cost:
            witness = application.witness
            if not isinstance(witness, AlternativeWitness):
                raise TypeError("expected an AlternativeWitness")
            if self.equal_rewrite_costs:
                return Cost.parse(0.1)
            return Cost.parse(0.5 if witness.alternative == 1 else 0.1)

        def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
            return Cost.parse(1 if operation.operands == (3, 2) else 4)

    source = Product(IntegerLiteral(2), IntegerLiteral(3))
    result = optimize(
        source,
        RewriteCatalogue((TwoDerivations(),)),
        WitnessSensitiveCosts(),
        SearchLimits(max_rewrites=1),
    )

    assert result.search_complete
    assert result.generated_applications == 2
    assert len(result.plan.steps) == 1
    selected = result.plan.steps[0]
    assert isinstance(selected.application.witness, AlternativeWitness)
    assert selected.application.witness.alternative == 2
    assert selected.cost == Cost.parse(0.1)
    assert selected.application.after_expression == Product(
        IntegerLiteral(3), IntegerLiteral(2),
    )
    assert result.plan.evaluation_cost == Cost.parse(1)
    assert result.plan.total_cost == Cost.parse(1.1)

    tied_result = optimize(
        source,
        RewriteCatalogue((TwoDerivations(),)),
        WitnessSensitiveCosts(equal_rewrite_costs=True),
        SearchLimits(max_rewrites=1),
    )
    assert len(tied_result.plan.steps) == 1
    tied_witness = tied_result.plan.steps[0].application.witness
    assert isinstance(tied_witness, AlternativeWitness)
    assert tied_witness.alternative == 1
