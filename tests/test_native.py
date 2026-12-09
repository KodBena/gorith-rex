from __future__ import annotations

import ctypes
import random
from decimal import Decimal
from pathlib import Path

import pytest
from cost_models import OperandAwareModel, constant_profile

from gorith_rex.best_first import optimize_best_first
from gorith_rex.costs import Cost, CostProfile
from gorith_rex.domain import (
    Difference,
    DotProduct,
    ExactQuotient,
    IntegerLiteral,
    LinearForm,
    TriangularNumber,
    Power,
    Product,
    ShiftedVector,
    Sum,
    Vector,
    VectorSum,
)
from gorith_rex.expression import expression_from_linear_form
from gorith_rex.native import (
    NativeKernelMismatch,
    load_native_library,
    native_search,
    optimize_native,
)
from gorith_rex.optimizer import SearchLimits, SearchStopReason, optimize_linear_form
from gorith_rex.rules import default_catalogue
from gorith_rex.rules.api import RewriteCatalogue, applications_for

# Forms from the first real benchmark (rex-report.json), small enough for the Python strategy.
REAL_FORMS = (
    ((1, 4), (3, 1), (4, 1)),
    ((1, 4), (2, 2), (4, 3), (6, 1)),
    ((1, 1), (2, 2), (3, 3), (6, 1)),
    ((1, 3), (3, 2), (4, 2), (6, 1), (8, 1)),
    ((1, 4), (2, 4), (3, 3), (4, 3)),
    ((1, 3), (2, 1), (3, 2), (9, 1)),
    ((1, 4), (2, 2)),
)
# Constant-coefficient runs with differing weights: reaches all ten rules within three rewrites,
# including block split and uniform offset distribution, which need shifted vectors.
ALL_RULES = ((1, 2), (2, 2), (4, 3), (5, 3))
ALL_RULE_IDS = {
    "gcd_extraction", "local_factor_transposition", "equal_coefficient_coalescing",
    "minimum_baseline_peeling", "abel_suffix_transformation", "radix_digit_transpose",
    "unit_coefficient_extraction", "ones_vector_reduction",
    "uniform_vector_offset_distribution", "constant_coefficient_block_split",
}
BIG = SearchLimits(max_expansions=10**7, max_applications=3_000_000, max_expression_nodes=200)


def _expression(pairs: tuple[tuple[int, int], ...]):  # type: ignore[no-untyped-def]
    return expression_from_linear_form(LinearForm.from_pairs(pairs))


def _assert_same_search(native, python) -> None:  # type: ignore[no-untyped-def]
    assert native is not None, "the native kernel declined a request it should serve"
    assert native.plan == python.plan
    assert native.baseline_cost == python.baseline_cost
    assert native.stop_reason is python.stop_reason
    assert native.expanded_states == python.expanded_states
    assert native.generated_applications == python.generated_applications


@pytest.mark.parametrize("pairs", REAL_FORMS)
def test_native_search_mirrors_python_best_first_exactly_on_real_forms(
    native_library: ctypes.CDLL, cost_profile: CostProfile, pairs: tuple[tuple[int, int], ...],
) -> None:
    expression = _expression(pairs)
    _assert_same_search(
        native_search(expression, default_catalogue(), cost_profile, BIG, library=native_library),
        optimize_best_first(expression, default_catalogue(), cost_profile, BIG),
    )


def test_the_all_rules_form_really_reaches_every_rule() -> None:
    reached: set[str] = set()
    frontier = [_expression(ALL_RULES)]
    seen = set(frontier)
    for _ in range(3):
        following = []
        for state in frontier:
            for application in applications_for(state, default_catalogue()):
                reached.add(application.rule_id)
                if application.after_expression not in seen:
                    seen.add(application.after_expression)
                    following.append(application.after_expression)
        frontier = following
    assert reached == ALL_RULE_IDS


@pytest.mark.parametrize("max_rewrites", [3, 4])
def test_native_search_mirrors_every_rule_on_the_all_rules_form(
    native_library: ctypes.CDLL, cost_profile: CostProfile, max_rewrites: int,
) -> None:
    expression = _expression(ALL_RULES)
    limits = SearchLimits(max_expansions=10**7, max_rewrites=max_rewrites, max_applications=3_000_000)
    _assert_same_search(
        native_search(expression, default_catalogue(), cost_profile, limits, library=native_library),
        optimize_best_first(expression, default_catalogue(), cost_profile, limits),
    )


def test_native_search_mirrors_python_across_random_forms_and_cost_tables(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    rng = random.Random(20261203)
    profiles = [
        cost_profile,
        constant_profile("tie-one", "1", "1", cost_profile),
        constant_profile("free-rewrites", "0", "1", cost_profile),
        constant_profile("fine", "0.125", "0.0625", cost_profile),
    ]
    limits = SearchLimits(max_expansions=10**7, max_rewrites=3, max_applications=3_000_000)
    for _ in range(36):
        n = rng.randint(1, 5)
        weights = sorted(rng.sample(range(1, 14), n))
        pairs = tuple((w, rng.randint(1, 9)) for w in weights)
        profile = rng.choice(profiles)
        expression = _expression(pairs)
        _assert_same_search(
            native_search(expression, default_catalogue(), profile, limits, library=native_library),
            optimize_best_first(expression, default_catalogue(), profile, limits),
        )


def test_native_search_reproduces_every_limit_including_the_exact_budget_edge(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    expression = _expression(REAL_FORMS[1])
    total = optimize_best_first(expression, default_catalogue(), cost_profile, BIG).generated_applications
    cases = [SearchLimits(max_applications=budget) for budget in (1, 7, 50, 333, total - 1, total, total + 1)]
    cases += [SearchLimits(max_expansions=budget) for budget in (1, 2, 5, 40)]
    cases += [SearchLimits(max_rewrites=rewrites) for rewrites in (0, 1, 2, 5)]
    cases += [SearchLimits(max_expression_nodes=nodes) for nodes in (12, 20, 30)]
    reasons = set()
    for limits in cases:
        python = optimize_best_first(expression, default_catalogue(), cost_profile, limits)
        _assert_same_search(
            native_search(expression, default_catalogue(), cost_profile, limits, library=native_library),
            python,
        )
        reasons.add(python.stop_reason)
    assert reasons == set(SearchStopReason)  # the cases really exercised every stop reason


def test_native_declines_what_it_does_not_mirror_and_optimize_native_falls_back(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    expression = _expression(REAL_FORMS[0])
    fine = CostProfile(
        "ten-decimals",
        tuple((rule_id, Cost(Decimal("0.1234567891"))) for rule_id, _ in cost_profile.rewrite_costs),
        cost_profile.primitive_costs,
    )
    subset = RewriteCatalogue(default_catalogue().rules[:2])
    declined = [
        (default_catalogue(), OperandAwareModel()),  # a model that is not a flat table
        (subset, cost_profile),  # a catalogue other than the default
        (default_catalogue(), fine),  # prices finer than the kernel's exact integer scale
    ]
    for catalogue, model in declined:
        assert native_search(expression, catalogue, model, library=native_library) is None
        fallback = optimize_native(expression, catalogue, model)
        assert fallback.plan == optimize_best_first(expression, catalogue, model).plan


def test_values_beyond_the_kernels_integers_fall_back_to_python(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    huge = _expression(((10**18, 10**18), (2 * 10**18, 3)))
    limits = SearchLimits(max_rewrites=1, max_expansions=50)
    assert native_search(huge, default_catalogue(), cost_profile, limits, library=native_library) is None
    result = optimize_native(huge, default_catalogue(), cost_profile, limits)
    assert result.plan == optimize_best_first(huge, default_catalogue(), cost_profile, limits).plan


def test_without_a_library_optimize_native_is_python_best_first(
    cost_profile: CostProfile, monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert load_native_library(Path("/nonexistent/librex_kernel.so")) is None
    import gorith_rex.native as native_module

    monkeypatch.setattr(native_module, "load_native_library", lambda *_args, **_kwargs: None)
    expression = _expression(REAL_FORMS[0])
    assert native_search(expression, default_catalogue(), cost_profile) is None
    result = optimize_native(expression, default_catalogue(), cost_profile)
    assert result.plan == optimize_best_first(expression, default_catalogue(), cost_profile).plan


class _ScriptedKernel:
    """A stand-in kernel that reports a scripted outcome, to prove the replay refuses bad claims."""

    def __init__(self, fill) -> None:  # type: ignore[no-untyped-def]
        self._fill = fill

    def rex_best_first(self, *arguments):  # type: ignore[no-untyped-def]
        self._fill(arguments[-1]._obj)
        return 0


def _scripted_outcome(rule: int, application: int, path: tuple[int, ...], best_total: int, baseline: int):  # type: ignore[no-untyped-def]
    def fill(outcome) -> None:  # type: ignore[no-untyped-def]
        outcome.status = 0
        outcome.stop_reason = 0
        outcome.expanded = 1
        outcome.generated = 1
        outcome.baseline_total = baseline
        outcome.best_total = best_total
        outcome.step_count = 1
        outcome.step_rule[0] = rule
        outcome.step_app[0] = application
        outcome.step_path_len[0] = len(path)
        for index, step in enumerate(path):
            outcome.step_path[0][index] = step

    return fill


def test_the_replay_refuses_a_derivation_python_does_not_confirm(cost_profile: CostProfile) -> None:
    expression = _expression(REAL_FORMS[0])
    baseline = int(optimize_best_first(expression, default_catalogue(), cost_profile).baseline_cost.amount * 100)
    first = next(applications_for(expression, default_catalogue()))
    rule_index = [
        "gcd_extraction", "local_factor_transposition", "equal_coefficient_coalescing",
        "minimum_baseline_peeling", "abel_suffix_transformation", "radix_digit_transpose",
        "unit_coefficient_extraction", "ones_vector_reduction",
        "uniform_vector_offset_distribution", "constant_coefficient_block_split",
    ].index(first.rule_id)

    wrong_rule = _ScriptedKernel(_scripted_outcome((rule_index + 1) % 10, 0, first.path, baseline, baseline))
    with pytest.raises(NativeKernelMismatch, match="not what Python enumerates"):
        native_search(expression, default_catalogue(), cost_profile, library=wrong_rule)  # type: ignore[arg-type]

    wrong_total = _ScriptedKernel(_scripted_outcome(rule_index, 0, first.path, 1, baseline))
    with pytest.raises(NativeKernelMismatch, match="differs from the replayed plan"):
        native_search(expression, default_catalogue(), cost_profile, library=wrong_total)  # type: ignore[arg-type]


def test_optimize_native_can_be_injected_as_the_linear_form_strategy(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    form = LinearForm.from_pairs(REAL_FORMS[1])
    native = optimize_linear_form(form, default_catalogue(), cost_profile, optimizer=optimize_native)
    python = optimize_linear_form(form, default_catalogue(), cost_profile, optimizer=optimize_best_first)
    assert native.plan.total_cost == python.plan.total_cost


def _hand_built_expressions():  # type: ignore[no-untyped-def]
    literal = IntegerLiteral
    return {
        "block split of a shifted left vector": DotProduct(
            ShiftedVector(Vector.from_values((1, 2, 4, 5)), 3), Vector.from_values((2, 2, 3, 3)),
        ),
        "shifted right vector": DotProduct(
            Vector.from_values((1, 2, 3)), ShiftedVector(Vector.from_values((1, 2, 3)), 4),
        ),
        "zero-offset shifts on both sides": DotProduct(
            ShiftedVector(Vector.from_values((2, 4, 6)), 0), ShiftedVector(Vector.from_values((1, 1, 1)), 0),
        ),
        "scalar sum of literal products": Sum((
            Product(literal(2), literal(3)), Product(literal(4), literal(3)), Product(literal(5), literal(7)),
        )),
        "sum with a common factor and a power of two": Sum((
            Product(literal(2), literal(8)), Product(literal(6), literal(8)), Product(literal(7), literal(4)),
        )),
        "difference, quotient and power around a dot product": Difference(
            ExactQuotient(
                Product(DotProduct(Vector.from_values((3, 6)), Vector.from_values((2, 2))), literal(1)),
                literal(2),
            ),
            Power(literal(3), 2),
        ),
        "vector sum of a shifted vector": VectorSum(ShiftedVector(Vector.from_values((1, 2, 3)), 2)),
    }


@pytest.mark.parametrize("name", list(_hand_built_expressions()))
def test_native_search_mirrors_python_on_hand_built_expressions(
    native_library: ctypes.CDLL, cost_profile: CostProfile, name: str,
) -> None:
    expression = _hand_built_expressions()[name]
    limits = SearchLimits(max_expansions=10**7, max_rewrites=3, max_applications=3_000_000)
    _assert_same_search(
        native_search(expression, default_catalogue(), cost_profile, limits, library=native_library),
        optimize_best_first(expression, default_catalogue(), cost_profile, limits),
    )



def test_native_search_declines_the_opt_in_vector_sum_catalogue(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    from gorith_rex.rules import vector_sum_catalogue

    expression = VectorSum(Vector.from_values((2, 1, 3)))
    catalogue = default_catalogue().extend(*vector_sum_catalogue().rules)
    assert native_search(expression, catalogue, cost_profile, library=native_library) is None



def test_native_search_declines_triangular_number_expression(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    assert native_search(
        TriangularNumber(3), default_catalogue(), cost_profile, library=native_library,
    ) is None
