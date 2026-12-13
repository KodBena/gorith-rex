from __future__ import annotations

import ctypes
import random
from decimal import Decimal
from dataclasses import dataclass
from unittest.mock import patch
from pathlib import Path

import pytest
from cost_models import OperandAwareModel, constant_profile

from gorith_rex.best_first import optimize_best_first
from gorith_rex.costs import Cost, CostProfile, PrimitiveKind
from gorith_rex.domain import (
    DecimalShift,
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
    expression_value,
)
from gorith_rex.decimal_shift import DecimalShiftPlaces
from gorith_rex.expression import expression_from_linear_form
from gorith_rex.native import (
    ExecutionBackend,
    ExecutionPreference,
    NativeDeclineReason,
    NativeExecutionRefused,
    NativeKernelMismatch,
    OptimizationStrategy,
    execute,
    inspect_native_kernel,
    load_native_library,
    native_search,
    optimize_native,
)
from gorith_rex.optimizer import SearchLimits, SearchStopReason, optimize_linear_form
from gorith_rex.rules import default_catalogue
from gorith_rex.rules.api import RewriteCatalogue, RuleId, applications_for
from gorith_rex.rules.provenance import BroadFootprint, LocalizedFootprint, UnlocalizableFootprint
from gorith_rex.rules.catalogue import catalogue_for
from gorith_rex.configuration import make_cost_profile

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
    assert all(isinstance(step.application.footprint, (LocalizedFootprint, BroadFootprint, UnlocalizableFootprint)) for step in native.plan.steps)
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


def test_native_refusals_are_explicit_and_partial_catalogues_are_supported(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    expression = _expression(REAL_FORMS[0])
    fine = CostProfile(
        "ten-decimals",
        tuple((rule_id, Cost(Decimal("0.1234567891"))) for rule_id, _ in cost_profile.rewrite_costs),
        cost_profile.primitive_costs,
    )
    subset = RewriteCatalogue(default_catalogue().rules[:2])

    assert native_search(expression, default_catalogue(), OperandAwareModel(), library=native_library) is None
    assert native_search(expression, default_catalogue(), fine, library=native_library) is None
    native_subset = native_search(expression, subset, cost_profile, library=native_library)
    python_subset = optimize_best_first(expression, subset, cost_profile)
    _assert_same_search(native_subset, python_subset)

    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression,
            default_catalogue(),
            OperandAwareModel(),
            preference=ExecutionPreference.PREFER_NATIVE,
        )
        with pytest.raises(NativeExecutionRefused) as refused:
            execute(
                expression,
                default_catalogue(),
                OperandAwareModel(),
                preference=ExecutionPreference.NATIVE_REQUIRED,
            )
    assert receipt.backend is ExecutionBackend.PYTHON
    assert receipt.native_refusal is not None
    assert receipt.native_refusal.reason is NativeDeclineReason.COST_MODEL_UNSUPPORTED
    assert refused.value.refusal.reason is NativeDeclineReason.COST_MODEL_UNSUPPORTED
    with pytest.raises(NativeExecutionRefused):
        optimize_native(expression, default_catalogue(), OperandAwareModel())


def test_values_beyond_the_kernels_integers_fall_back_to_python(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    huge = _expression(((10**18, 10**18), (2 * 10**18, 3)))
    limits = SearchLimits(max_rewrites=1, max_expansions=50)
    assert native_search(huge, default_catalogue(), cost_profile, limits, library=native_library) is None
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            huge,
            default_catalogue(),
            cost_profile,
            limits=limits,
            preference=ExecutionPreference.PREFER_NATIVE,
        )
        with pytest.raises(NativeExecutionRefused) as refused:
            execute(
                huge,
                default_catalogue(),
                cost_profile,
                limits=limits,
                preference=ExecutionPreference.NATIVE_REQUIRED,
            )
    assert receipt.backend is ExecutionBackend.PYTHON
    assert receipt.native_refusal is not None
    assert receipt.native_refusal.reason is NativeDeclineReason.INTEGER_RANGE
    assert refused.value.refusal.reason is NativeDeclineReason.INTEGER_RANGE


def test_without_a_library_optimize_native_is_python_best_first(
    cost_profile: CostProfile, monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert load_native_library(Path("/nonexistent/librex_kernel.so")) is None
    import gorith_rex.native as native_module

    monkeypatch.setattr(native_module, "load_native_library", lambda *_args, **_kwargs: None)
    expression = _expression(REAL_FORMS[0])
    assert native_search(expression, default_catalogue(), cost_profile) is None
    with pytest.raises(NativeExecutionRefused) as refused:
        optimize_native(expression, default_catalogue(), cost_profile)
    assert refused.value.refusal.reason is NativeDeclineReason.LIBRARY_UNAVAILABLE
    receipt = execute(
        expression,
        default_catalogue(),
        cost_profile,
        preference=ExecutionPreference.PREFER_NATIVE,
    )
    assert receipt.backend is ExecutionBackend.PYTHON
    assert receipt.native_refusal is not None
    assert receipt.native_refusal.reason is NativeDeclineReason.LIBRARY_UNAVAILABLE
    assert receipt.result.plan == optimize_best_first(expression, default_catalogue(), cost_profile).plan


class _ScriptedFunction:
    """Callable C-ABI stand-in exposing the ctypes attributes assigned by the loader."""

    def __init__(self, function) -> None:  # type: ignore[no-untyped-def]
        self.function = function
        self.restype = None
        self.argtypes = None

    def __call__(self, *arguments):  # type: ignore[no-untyped-def]
        return self.function(*arguments)


class _ScriptedKernel:
    """A versioned stand-in kernel that reports a deliberately scripted derivation."""

    def __init__(self, fill) -> None:  # type: ignore[no-untyped-def]
        self._fill = fill
        rule_ids = (
            "gcd_extraction", "local_factor_transposition", "equal_coefficient_coalescing",
            "minimum_baseline_peeling", "abel_suffix_transformation", "radix_digit_transpose",
            "unit_coefficient_extraction", "ones_vector_reduction",
            "uniform_vector_offset_distribution", "constant_coefficient_block_split",
            "vector_sum_triangular_recognition", "vector_sum_odd_square_recognition",
            "vector_sum_periodic_block_reduction", "vector_sum_multiplicity_coalescing",
        )
        self.rex_abi_version = _ScriptedFunction(lambda: 2)
        self.rex_wire_format_version = _ScriptedFunction(lambda: 2)
        self.rex_native_rule_count = _ScriptedFunction(lambda: len(rule_ids))
        self.rex_native_rule_id = _ScriptedFunction(lambda index: rule_ids[index].encode("ascii"))
        self.rex_max_axes = _ScriptedFunction(lambda: 64)
        self.rex_max_rewrites = _ScriptedFunction(lambda: 64)
        self.rex_max_path = _ScriptedFunction(lambda: 32)
        self.rex_max_expression_nodes = _ScriptedFunction(lambda: 1_000_000)
        self.rex_max_applications = _ScriptedFunction(lambda: (1 << 31) - 1)
        self.rex_max_expansions = _ScriptedFunction(lambda: (1 << 53) - 1)
        self.rex_max_price_decimals = _ScriptedFunction(lambda: 9)
        self.rex_integer_width_bits = _ScriptedFunction(lambda: 64)
        self.rex_best_first = _ScriptedFunction(self._run)

    def _run(self, *arguments):  # type: ignore[no-untyped-def]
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
    selected_rule_ids = tuple(rule.rule_id for rule in default_catalogue().rules)
    rule_index = selected_rule_ids.index(first.rule_id)

    wrong_rule = _ScriptedKernel(_scripted_outcome((rule_index + 1) % len(selected_rule_ids), 0, first.path, baseline, baseline))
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



def _vector_rule_profile(rule_id: str, catalogue: RewriteCatalogue) -> CostProfile:
    return make_cost_profile(
        catalogue,
        identity=f"native-vector-rule-test:{rule_id}:v1",
        rewrite_prices={RuleId(rule_id): Decimal("0.1")},
        primitive_prices={
            PrimitiveKind.ADDITION: Decimal("1"),
            PrimitiveKind.SUBTRACTION: Decimal("1"),
            PrimitiveKind.MULTIPLICATION: Decimal("0.1"),
            PrimitiveKind.EXACT_DIVISION: Decimal("1"),
            PrimitiveKind.POWER: Decimal("0.1"),
            PrimitiveKind.DECIMAL_SHIFT: Decimal("0.1"),
        },
    )


def _assert_native_rule(
    expression,
    rule_id: str,
    native_library: ctypes.CDLL,
):
    catalogue = catalogue_for((RuleId(rule_id),))
    profile = _vector_rule_profile(rule_id, catalogue)
    limits = SearchLimits(max_expansions=200, max_rewrites=2, max_applications=2_000)
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression,
            catalogue,
            profile,
            strategy=OptimizationStrategy.BEST_FIRST,
            limits=limits,
            preference=ExecutionPreference.NATIVE_REQUIRED,
        )
    assert receipt.backend is ExecutionBackend.NATIVE
    assert receipt.native_refusal is None
    assert receipt.result.plan.steps
    assert receipt.result.plan.steps[0].application.rule_id == rule_id
    python = optimize_best_first(expression, catalogue, profile, limits)
    _assert_same_search(receipt.result, python)
    return receipt.result.plan.steps[0].application


def test_native_registry_advertises_all_four_opt_in_rules(native_library: ctypes.CDLL) -> None:
    info = inspect_native_kernel(native_library)
    assert info is not None
    assert {
        "vector_sum_triangular_recognition",
        "vector_sum_odd_square_recognition",
        "vector_sum_periodic_block_reduction",
        "vector_sum_multiplicity_coalescing",
    } <= set(info.rule_ids)


def test_native_executes_signed_scaled_shifted_permuted_triangular_recognition(
    native_library: ctypes.CDLL,
) -> None:
    expression = VectorSum(ShiftedVector(Vector.from_values((-7, -3, -5)), 1))
    application = _assert_native_rule(
        expression, "vector_sum_triangular_recognition", native_library,
    )
    assert application.witness.scale == -2
    assert application.witness.ordered_axes == (
        expression.vector.components[1].axis,
        expression.vector.components[2].axis,
        expression.vector.components[0].axis,
    )
    assert application.witness.source_offset == 1
    assert isinstance(application.after_subexpression, Product)
    assert application.after_subexpression == Product(IntegerLiteral(-2), TriangularNumber(3))


def test_native_executes_scaled_shifted_permuted_odd_square_recognition(
    native_library: ctypes.CDLL,
) -> None:
    expression = VectorSum(ShiftedVector(Vector.from_values((9, 1, 5)), 1))
    application = _assert_native_rule(
        expression, "vector_sum_odd_square_recognition", native_library,
    )
    assert application.witness.scale == 2
    assert application.witness.ordered_axes == (
        expression.vector.components[1].axis,
        expression.vector.components[2].axis,
        expression.vector.components[0].axis,
    )
    assert application.witness.source_offset == 1
    assert application.after_subexpression == Product(IntegerLiteral(2), Power(IntegerLiteral(3), 2))


def test_native_executes_periodic_reduction_with_shifted_incomplete_tail(
    native_library: ctypes.CDLL,
) -> None:
    expression = VectorSum(ShiftedVector(Vector.from_values((3, 6, 3, 6, 3)), 1))
    application = _assert_native_rule(
        expression, "vector_sum_periodic_block_reduction", native_library,
    )
    assert application.witness.period_length == 2
    assert application.witness.repetitions == 2
    assert application.witness.tail_length == 1
    assert application.witness.source_offset == 1
    assert expression_value(application.before_subexpression) == expression_value(application.after_subexpression)


def test_native_executes_multiplicity_as_actual_dot_product_with_exact_axis_partition(
    native_library: ctypes.CDLL,
) -> None:
    expression = VectorSum(Vector.from_values((1, 2, 1, 2, 1)))
    application = _assert_native_rule(
        expression, "vector_sum_multiplicity_coalescing", native_library,
    )
    assert isinstance(application.after_subexpression, DotProduct)
    assert application.after_subexpression.left.values == (3, 2)
    assert application.after_subexpression.right.values == (1, 2)
    groups = application.witness.groups
    assert tuple(group.value for group in groups) == (1, 2)
    assert tuple(group.axes for group in groups) == (
        (expression.vector.components[0].axis, expression.vector.components[2].axis, expression.vector.components[4].axis),
        (expression.vector.components[1].axis, expression.vector.components[3].axis),
    )
    assert tuple(group.coalesced_axis.value for group in groups) == (0, 1)


def test_native_recurses_into_nested_vector_sum(native_library: ctypes.CDLL) -> None:
    expression = Product(
        IntegerLiteral(7),
        VectorSum(Vector.from_values((3, 1, 2))),
    )
    catalogue = catalogue_for((RuleId("vector_sum_triangular_recognition"),))
    profile = _vector_rule_profile("vector_sum_triangular_recognition", catalogue)
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression, catalogue, profile,
            preference=ExecutionPreference.NATIVE_REQUIRED,
            limits=SearchLimits(max_expansions=200, max_rewrites=1, max_applications=200),
        )
    assert receipt.backend is ExecutionBackend.NATIVE
    assert receipt.result.plan.steps[0].application.path == (1,)
    assert isinstance(receipt.result.plan.result, Product)
    assert receipt.result.plan.result.right == TriangularNumber(3)


def test_native_composes_a_rewrite_that_introduces_vector_sum_with_later_recognition(
    native_library: ctypes.CDLL,
) -> None:
    expression = DotProduct(
        Vector.from_values((1, 1, 1)),
        Vector.from_values((3, 1, 2)),
    )
    catalogue = catalogue_for((
        RuleId("ones_vector_reduction"),
        RuleId("vector_sum_triangular_recognition"),
    ))
    profile = make_cost_profile(
        catalogue,
        identity="native-vector-composition:v1",
        rewrite_prices={
            RuleId("ones_vector_reduction"): Decimal("0.1"),
            RuleId("vector_sum_triangular_recognition"): Decimal("0.1"),
        },
        primitive_prices={
            PrimitiveKind.ADDITION: Decimal("1"),
            PrimitiveKind.SUBTRACTION: Decimal("1"),
            PrimitiveKind.MULTIPLICATION: Decimal("0.1"),
            PrimitiveKind.EXACT_DIVISION: Decimal("1"),
            PrimitiveKind.POWER: Decimal("0.1"),
            PrimitiveKind.DECIMAL_SHIFT: Decimal("0.1"),
        },
    )
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression, catalogue, profile,
            preference=ExecutionPreference.NATIVE_REQUIRED,
            limits=SearchLimits(max_expansions=200, max_rewrites=2, max_applications=2_000),
        )
    assert receipt.backend is ExecutionBackend.NATIVE
    assert tuple(step.application.rule_id for step in receipt.result.plan.steps) == (
        "ones_vector_reduction",
        "vector_sum_triangular_recognition",
    )
    assert receipt.result.plan.result == TriangularNumber(3)


@pytest.mark.parametrize(
    ("expression", "rule_id"),
    [
        (VectorSum(Vector.from_values((1, 2, 4))), "vector_sum_triangular_recognition"),
        (VectorSum(Vector.from_values((1, 3, 7))), "vector_sum_odd_square_recognition"),
        (VectorSum(Vector.from_values((1, 2, 2, 1))), "vector_sum_periodic_block_reduction"),
        (VectorSum(Vector.from_values((1, 2, 3))), "vector_sum_multiplicity_coalescing"),
    ],
)
def test_native_non_applicability_matches_python_without_fallback(
    expression,
    rule_id: str,
    native_library: ctypes.CDLL,
) -> None:
    catalogue = catalogue_for((RuleId(rule_id),))
    profile = _vector_rule_profile(rule_id, catalogue)
    limits = SearchLimits(max_expansions=100, max_rewrites=2, max_applications=1_000)
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression,
            catalogue,
            profile,
            limits=limits,
            preference=ExecutionPreference.NATIVE_REQUIRED,
        )
    python = optimize_best_first(expression, catalogue, profile, limits)
    assert receipt.backend is ExecutionBackend.NATIVE
    assert receipt.native_refusal is None
    assert receipt.result.plan.steps == ()
    _assert_same_search(receipt.result, python)


@pytest.mark.parametrize(
    ("expression", "rule_id"),
    [
        (VectorSum(Vector.from_values((1, 2, 3))), "vector_sum_triangular_recognition"),
        (VectorSum(Vector.from_values((1, 3, 5))), "vector_sum_odd_square_recognition"),
        (VectorSum(Vector.from_values((1, 2, 1, 2))), "vector_sum_periodic_block_reduction"),
        (VectorSum(Vector.from_values((1, 2, 1, 3))), "vector_sum_multiplicity_coalescing"),
    ],
)
@pytest.mark.parametrize(
    "limits",
    [
        SearchLimits(max_expansions=0, max_rewrites=2, max_applications=100),
        SearchLimits(max_expansions=1, max_rewrites=2, max_applications=100),
        SearchLimits(max_expansions=100, max_rewrites=0, max_applications=100),
        SearchLimits(max_expansions=100, max_rewrites=2, max_applications=0),
    ],
)
def test_native_vector_sum_rules_match_python_at_search_budget_boundaries(
    expression,
    rule_id: str,
    limits: SearchLimits,
    native_library: ctypes.CDLL,
) -> None:
    catalogue = catalogue_for((RuleId(rule_id),))
    profile = _vector_rule_profile(rule_id, catalogue)
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression,
            catalogue,
            profile,
            limits=limits,
            preference=ExecutionPreference.NATIVE_REQUIRED,
        )
    python = optimize_best_first(expression, catalogue, profile, limits)
    assert receipt.backend is ExecutionBackend.NATIVE
    assert receipt.native_refusal is None
    _assert_same_search(receipt.result, python)


@dataclass(frozen=True, slots=True)
class _ImpostorOnesRule:
    """A Python implementation that reuses a registered ID but is not that rule."""

    @property
    def rule_id(self) -> str:
        return "ones_vector_reduction"

    def candidates(self, expression):  # type: ignore[no-untyped-def]
        return ()


def test_native_refuses_custom_implementation_that_reuses_a_builtin_rule_id(
    native_library: ctypes.CDLL,
) -> None:
    catalogue = RewriteCatalogue((_ImpostorOnesRule(),))
    profile = make_cost_profile(
        catalogue,
        identity="impostor-rule:v1",
        rewrite_prices={RuleId("ones_vector_reduction"): Decimal("0.25")},
        primitive_prices={
            PrimitiveKind.ADDITION: Decimal("1"),
            PrimitiveKind.SUBTRACTION: Decimal("1"),
            PrimitiveKind.MULTIPLICATION: Decimal("1"),
            PrimitiveKind.EXACT_DIVISION: Decimal("1"),
            PrimitiveKind.POWER: Decimal("1"),
            PrimitiveKind.DECIMAL_SHIFT: Decimal("0.1"),
        },
    )
    expression = VectorSum(Vector.from_values((1, 1, 1)))
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression,
            catalogue,
            profile,
            preference=ExecutionPreference.PREFER_NATIVE,
        )
        with pytest.raises(NativeExecutionRefused) as refused:
            execute(
                expression,
                catalogue,
                profile,
                preference=ExecutionPreference.NATIVE_REQUIRED,
            )
    assert receipt.backend is ExecutionBackend.PYTHON
    assert receipt.native_refusal is not None
    assert receipt.native_refusal.reason is NativeDeclineReason.UNREGISTERED_RULE_IMPLEMENTATION
    assert refused.value.refusal.reason is NativeDeclineReason.UNREGISTERED_RULE_IMPLEMENTATION


def test_native_accepts_triangular_number_wire_node(
    native_library: ctypes.CDLL, cost_profile: CostProfile,
) -> None:
    native = native_search(TriangularNumber(3), default_catalogue(), cost_profile, library=native_library)
    python = optimize_best_first(TriangularNumber(3), default_catalogue(), cost_profile)
    _assert_same_search(native, python)


def test_native_expansion_limit_is_javascript_safe_and_enforced(
    native_library: ctypes.CDLL,
    cost_profile: CostProfile,
) -> None:
    from gorith_rex.capabilities import discover_capabilities

    maximum = (1 << 53) - 1
    info = inspect_native_kernel(native_library)
    assert info is not None
    assert info.max_expansions == maximum

    with patch("gorith_rex.capabilities.load_native_library", return_value=native_library):
        manifest = discover_capabilities().to_dict()
    native = manifest["native"]
    assert isinstance(native, dict)
    limits = native["limits"]
    assert isinstance(limits, dict)
    assert limits["max_expansions"] == maximum
    search_limits = manifest["search_limits"]
    assert isinstance(search_limits, dict)
    assert search_limits["native_max_expansions"] == maximum

    expression = _expression(REAL_FORMS[0])
    too_large = SearchLimits(max_expansions=maximum + 1)
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        with pytest.raises(NativeExecutionRefused) as refused:
            execute(
                expression,
                default_catalogue(),
                cost_profile,
                limits=too_large,
                preference=ExecutionPreference.NATIVE_REQUIRED,
            )
    assert refused.value.refusal.reason is NativeDeclineReason.SEARCH_LIMIT


def test_native_kernel_with_expansion_limit_outside_public_json_domain_is_rejected() -> None:
    scripted = _ScriptedKernel(_scripted_outcome(0, 0, (), 1, 2))
    scripted.rex_max_expansions = _ScriptedFunction(lambda: (1 << 63) - 1)
    assert inspect_native_kernel(scripted) is None  # type: ignore[arg-type]



def test_native_boundary_refuses_decimal_shift_before_wire_serialization(
    native_library: ctypes.CDLL,
    cost_profile: CostProfile,
) -> None:
    expression = DecimalShift(IntegerLiteral(25), DecimalShiftPlaces(1))
    with patch("gorith_rex.native.load_native_library", return_value=native_library):
        receipt = execute(
            expression,
            default_catalogue(),
            cost_profile,
            preference=ExecutionPreference.PREFER_NATIVE,
        )
        with pytest.raises(NativeExecutionRefused) as refused:
            execute(
                expression,
                default_catalogue(),
                cost_profile,
                preference=ExecutionPreference.NATIVE_REQUIRED,
            )
    assert receipt.backend is ExecutionBackend.PYTHON
    assert receipt.native_refusal is not None
    assert receipt.native_refusal.reason is NativeDeclineReason.UNSUPPORTED_EXPRESSION
    assert "not part of native wire format version 2" in receipt.native_refusal.detail
    assert refused.value.refusal.reason is NativeDeclineReason.UNSUPPORTED_EXPRESSION
