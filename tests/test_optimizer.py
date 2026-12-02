from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pytest

from gorith_rex.costs import (
    Cost, CostLocality, CostModel, CostProfile, PrimitiveKind, PrimitiveOperation, expression_cost,
    load_cost_profile,
)
from gorith_rex.domain import (
    Expression, IntegerLiteral, LinearForm, Product, expression_value,
)
from gorith_rex.evaluation import EvaluationPlan
from gorith_rex.expression import expression_from_linear_form, render
from gorith_rex.optimizer import OptimizationResult, SearchLimits, SearchStopReason, _LeafFloor, optimize
from gorith_rex.rules import RewriteCatalogue, default_catalogue
from gorith_rex.rules.api import RewriteApplication, RuleCandidate, applications_for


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


class _OperandAwareModel:
    """A non-flat cost model: operand sizes, axis ids and expression paths all change prices."""

    identity = "operand-aware"
    cost_locality = CostLocality.LOCAL

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        return Cost(Decimal(1) + Decimal(len(application.path)) / 4 + Decimal(len(application.rule_id)) / 64)

    def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
        digits = sum(len(str(abs(value))) for value in operation.operands)
        axis = 0 if operation.site.axis_id is None else operation.site.axis_id.value
        factor = {
            PrimitiveKind.ADDITION: 1,
            PrimitiveKind.SUBTRACTION: 1,
            PrimitiveKind.MULTIPLICATION: 3,
            PrimitiveKind.EXACT_DIVISION: 4,
            PrimitiveKind.POWER: 5,
        }[operation.kind]
        return Cost(
            Decimal(factor) * Decimal(digits) / 8
            + Decimal(len(operation.site.expression_path)) / 16
            + Decimal(axis) / 32
        )


def _constant_profile(identity: str, rewrite: str, primitive: str, template: CostProfile) -> CostProfile:
    return CostProfile(
        identity,
        tuple((rule_id, Cost(Decimal(rewrite))) for rule_id, _ in template.rewrite_costs),
        tuple((kind, Cost(Decimal(primitive))) for kind in PrimitiveKind),
    )


def _states_within(pairs: tuple[tuple[int, int], ...], depth: int) -> list[Expression]:
    catalogue = default_catalogue()
    start = expression_from_linear_form(LinearForm.from_pairs(pairs))
    seen = {start}
    frontier = [start]
    for _ in range(depth):
        frontier = [
            application.after_expression
            for state in frontier
            for application in applications_for(state, catalogue)
            if application.after_expression not in seen and not seen.add(application.after_expression)
        ]
    return list(seen)


def test_rewrite_cost_is_local_to_the_replaced_subtree_under_flat_and_operand_aware_models(
    cost_profile: CostProfile,
) -> None:
    catalogue = default_catalogue()
    checked = 0
    for model in (cost_profile, _OperandAwareModel()):
        for state in _states_within(((2, 5), (3, 2), (7, 4)), depth=2):
            whole = expression_cost(state, model).amount
            for application in applications_for(state, catalogue):
                path = application.path
                outside = whole - expression_cost(application.before_subexpression, model, path).amount
                after_whole = expression_cost(application.after_expression, model).amount
                after_part = expression_cost(application.after_subexpression, model, path).amount
                assert after_whole == outside + after_part
                checked += 1
    assert checked > 1_000


def test_leaf_floor_never_prunes_a_tie_or_a_near_tie_and_prunes_a_strictly_worse_leaf(
    cost_profile: CostProfile,
) -> None:
    catalogue = default_catalogue()
    start = expression_from_linear_form(LinearForm.from_pairs(((2, 5), (3, 2), (7, 4))))
    for model in (cost_profile, _OperandAwareModel()):
        for state in _states_within(((2, 5), (3, 2), (7, 4)), depth=1):
            floor = _LeafFloor(expression_cost(state, model), model)
            for application in applications_for(state, catalogue):
                rewrite = model.rewrite_cost(application)
                exact = rewrite + expression_cost(application.after_expression, model)
                assert not floor.cannot_win(application, rewrite, exact)
                assert not floor.cannot_win(application, rewrite, Cost(exact.amount + Decimal("0.01")))
                if exact.amount > Decimal("0.01"):
                    assert floor.cannot_win(application, rewrite, Cost(exact.amount - Decimal("0.01")))
    assert start is not None


@pytest.mark.parametrize(
    ("pairs", "max_rewrites", "model_count"),
    [
        (((3, 3), (5, 2), (6, 1)), 3, 5),  # the default plan uses the whole horizon: the optimum is a leaf
        (((2, 5), (3, 2), (7, 4)), 3, 5),
        (((1, 3), (2, 2), (5, 4), (9, 1)), 3, 5),
        (((2, 5), (3, 2), (7, 4)), 4, 2),  # the default horizon, for the two most distinct models
    ],
)
def test_leaf_pruning_changes_neither_the_plan_nor_the_applications_generated(
    cost_profile: CostProfile,
    monkeypatch: pytest.MonkeyPatch,
    pairs: tuple[tuple[int, int], ...],
    max_rewrites: int,
    model_count: int,
) -> None:
    models: list[CostModel] = [
        cost_profile,
        _OperandAwareModel(),
        _constant_profile("tie-one", "1", "1", cost_profile),
        _constant_profile("tie-quarter", "0.25", "0.25", cost_profile),
        _constant_profile("free-rewrites", "0", "1", cost_profile),
    ]
    expression = expression_from_linear_form(LinearForm.from_pairs(pairs))
    limits = SearchLimits(max_expansions=100_000, max_rewrites=max_rewrites, max_applications=500_000)
    for model in models[:model_count]:
        pruned = optimize(expression, default_catalogue(), model, limits)
        with monkeypatch.context() as unpruned_search:
            unpruned_search.setattr(_LeafFloor, "cannot_win", lambda *_args, **_kwargs: False)
            reference = optimize(expression, default_catalogue(), model, limits)
        if model is cost_profile and pairs == ((3, 3), (5, 2), (6, 1)):
            assert len(pruned.plan.steps) == max_rewrites, "this case must keep a leaf as the optimum"
        assert pruned.plan == reference.plan, model.identity
        assert pruned.stop_reason is reference.stop_reason is SearchStopReason.COMPLETE
        assert pruned.generated_applications == reference.generated_applications
        assert pruned.expanded_states <= reference.expanded_states
        if model is cost_profile:
            assert pruned.expanded_states < reference.expanded_states, "pruning must actually engage"


class _UndeclaredModel:
    """Another model's prices, with no locality declaration at all."""

    identity = "undeclared"

    def __init__(self, prices: CostModel) -> None:
        self._prices = prices

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        return self._prices.rewrite_cost(application)

    def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
        return self._prices.primitive_cost(operation)


def test_a_flat_cost_profile_declares_that_it_is_local(cost_profile: CostProfile) -> None:
    assert cost_profile.cost_locality is CostLocality.LOCAL


def test_a_model_without_a_locality_declaration_gets_the_same_plan_but_no_leaf_pruning(
    cost_profile: CostProfile,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expression = expression_from_linear_form(LinearForm.from_pairs(((2, 5), (3, 2), (7, 4))))
    limits = SearchLimits(max_rewrites=3)
    declared = optimize(expression, default_catalogue(), cost_profile, limits)
    undeclared = optimize(expression, default_catalogue(), _UndeclaredModel(cost_profile), limits)
    with monkeypatch.context() as unpruned_search:
        unpruned_search.setattr(_LeafFloor, "cannot_win", lambda *_args, **_kwargs: False)
        reference = optimize(expression, default_catalogue(), cost_profile, limits)
    assert undeclared.plan.steps == declared.plan.steps
    assert undeclared.plan.result == declared.plan.result
    assert undeclared.plan.total_cost == declared.plan.total_cost
    assert declared.expanded_states < undeclared.expanded_states
    assert undeclared.expanded_states == reference.expanded_states


def test_a_history_sensitive_model_is_refused_rather_than_searched_with_an_expression_only_key() -> None:
    class HistoryModel(_OperandAwareModel):
        cost_locality = CostLocality.HISTORY_SENSITIVE

    expression = expression_from_linear_form(LinearForm.from_pairs(((2, 5), (3, 2))))
    with pytest.raises(ValueError, match="extended search state"):
        optimize(expression, default_catalogue(), HistoryModel())


def test_a_malformed_locality_declaration_is_rejected() -> None:
    class MalformedModel(_OperandAwareModel):
        cost_locality = "local"  # type: ignore[assignment]

    expression = expression_from_linear_form(LinearForm.from_pairs(((2, 5), (3, 2))))
    with pytest.raises(TypeError, match="CostLocality"):
        optimize(expression, default_catalogue(), MalformedModel())
