"""Optional native accelerator for ``optimize_best_first``.

The C++ kernel in ``native/rex_kernel.cpp`` mirrors the Python best-first strategy
for the default catalogue and a flat ``CostProfile``.  It is an accelerator and
never a second source of truth: it proposes a derivation, and this module replays
every step through the typed Python rules, rebuilds the ``RewritePlan``, recomputes
its cost, and refuses any disagreement with ``NativeKernelMismatch``.

``native_search`` returns ``None`` when the native path cannot serve a request (no
library, another catalogue, another kind of cost model, values the kernel does not
support).  ``optimize_native`` then falls back to ``optimize_best_first``, whose
results are the contract the kernel mirrors.
"""
from __future__ import annotations

import ctypes
import os
from decimal import Decimal
from itertools import islice
from pathlib import Path

from .best_first import optimize_best_first
from .costs import CostModel, CostProfile, PrimitiveKind, expression_cost
from .domain import (
    Difference,
    DotProduct,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    TriangularNumber,
    Power,
    Product,
    ShiftedVector,
    Sum,
    Vector,
    VectorExpression,
    VectorSum,
)
from .evaluation import EvaluationPlanner, default_evaluation_planner
from .optimizer import (
    CostedRewrite,
    OptimizationResult,
    RewritePlan,
    SearchLimits,
    SearchStopReason,
    check_search_inputs,
)
from .rules import default_catalogue
from .rules.api import RewriteCatalogue, applications_for

ABI_VERSION = 1
_MAX_STEPS = 64
_MAX_PATH = 32
_MAX_DECIMALS = 9
_INT_LIMIT = 1 << 62

# default_catalogue() order; the kernel indexes its rules and rewrite prices by it.
_RULE_IDS = (
    "gcd_extraction",
    "local_factor_transposition",
    "equal_coefficient_coalescing",
    "minimum_baseline_peeling",
    "abel_suffix_transformation",
    "radix_digit_transpose",
    "unit_coefficient_extraction",
    "ones_vector_reduction",
    "uniform_vector_offset_distribution",
    "constant_coefficient_block_split",
)
_PRIMITIVE_ORDER = (
    PrimitiveKind.ADDITION,
    PrimitiveKind.SUBTRACTION,
    PrimitiveKind.MULTIPLICATION,
    PrimitiveKind.EXACT_DIVISION,
    PrimitiveKind.POWER,
)
_STOP_REASONS = (
    SearchStopReason.COMPLETE,
    SearchStopReason.EXPANSION_LIMIT,
    SearchStopReason.APPLICATION_LIMIT,
)


class NativeKernelMismatch(RuntimeError):
    """The native kernel proposed a derivation that Python's typed rules do not confirm."""


class _Outcome(ctypes.Structure):
    _fields_ = (
        ("status", ctypes.c_int32),
        ("stop_reason", ctypes.c_int32),
        ("expanded", ctypes.c_int64),
        ("generated", ctypes.c_int64),
        ("baseline_total", ctypes.c_int64),
        ("best_total", ctypes.c_int64),
        ("step_count", ctypes.c_int32),
        ("step_rule", ctypes.c_int32 * _MAX_STEPS),
        ("step_app", ctypes.c_int32 * _MAX_STEPS),
        ("step_path_len", ctypes.c_int32 * _MAX_STEPS),
        ("step_path", (ctypes.c_int32 * _MAX_PATH) * _MAX_STEPS),
    )


def _candidate_library_paths() -> tuple[Path, ...]:
    configured = os.environ.get("REX_NATIVE_LIB")
    here = Path(__file__).resolve()
    return tuple(
        Path(path)
        for path in (
            configured,
            here.parent / "_native" / "librex_kernel.so",
            here.parents[2] / "native" / "build" / "librex_kernel.so",
        )
        if path
    )


def load_native_library(path: Path | None = None) -> ctypes.CDLL | None:
    """Load the kernel, or return ``None`` if it is missing or has another ABI version."""
    for candidate in ((path,) if path is not None else _candidate_library_paths()):
        if not candidate.is_file():
            continue
        try:
            library = ctypes.CDLL(str(candidate))
            library.rex_abi_version.restype = ctypes.c_int32
            if library.rex_abi_version() != ABI_VERSION:
                continue
            library.rex_best_first.restype = ctypes.c_int32
            library.rex_best_first.argtypes = (
                ctypes.POINTER(ctypes.c_int64), ctypes.c_int64,
                ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64),
                ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64,
                ctypes.POINTER(_Outcome),
            )
            return library
        except (OSError, AttributeError):
            continue
    return None


def _serialize_vector(vector: VectorExpression, out: list[int]) -> None:
    if isinstance(vector, ShiftedVector):
        out.extend((11, vector.offset))
        _serialize_vector(vector.base, out)
        return
    assert isinstance(vector, Vector)
    out.extend((10, len(vector.components)))
    for component in vector.components:
        out.extend((component.axis.value, component.value))


def serialize_expression(expression: Expression) -> list[int]:
    """Prefix-serialize an expression for the kernel's parser."""
    out: list[int] = []

    def visit(node: Expression) -> None:
        if isinstance(node, IntegerLiteral):
            out.extend((1, node.value))
        elif isinstance(node, TriangularNumber):
            raise TypeError("TriangularNumber is not represented in the native wire algebra")
        elif isinstance(node, DotProduct):
            out.append(2)
            _serialize_vector(node.left, out)
            _serialize_vector(node.right, out)
        elif isinstance(node, VectorSum):
            out.append(3)
            _serialize_vector(node.vector, out)
        elif isinstance(node, Sum):
            out.extend((4, len(node.terms)))
            for term in node.terms:
                visit(term)
        elif isinstance(node, Difference):
            out.append(5)
            visit(node.minuend)
            visit(node.subtrahend)
        elif isinstance(node, Product):
            out.append(6)
            visit(node.left)
            visit(node.right)
        elif isinstance(node, ExactQuotient):
            out.append(7)
            visit(node.numerator)
            visit(node.denominator)
        elif isinstance(node, Power):
            out.append(8)
            visit(node.base)
            out.append(node.exponent)
        else:
            raise TypeError(f"unsupported expression type: {type(node).__name__}")

    visit(expression)
    return out


def _scaled_prices(profile: CostProfile) -> tuple[int, list[int], list[int]] | None:
    """Integer prices scaled by 10**decimals, exact, or ``None`` if the table is too fine."""
    rewrite = dict(profile.rewrite_costs)
    primitive = dict(profile.primitive_costs)
    if any(rule_id not in rewrite for rule_id in _RULE_IDS):
        return None
    amounts = [rewrite[rule_id].amount for rule_id in _RULE_IDS]
    amounts += [primitive[kind].amount for kind in _PRIMITIVE_ORDER]
    decimals = 0
    for amount in amounts:
        exponent = amount.as_tuple().exponent
        if not isinstance(exponent, int):
            return None
        decimals = max(decimals, -exponent)
    if decimals > _MAX_DECIMALS:
        return None
    scaled = [int(amount.scaleb(decimals)) for amount in amounts]
    return decimals, scaled[: len(_RULE_IDS)], scaled[len(_RULE_IDS):]


def _clamp(value: int) -> int:
    return min(value, _INT_LIMIT)


def native_search(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
    limits: SearchLimits = SearchLimits(),
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
    library: ctypes.CDLL | None = None,
) -> OptimizationResult | None:
    """Run the native kernel and return a verified result, or ``None`` if it cannot serve this request."""
    check_search_inputs(expression, catalogue, cost_model, limits)
    kernel = library if library is not None else load_native_library()
    if kernel is None:
        return None
    if not isinstance(cost_model, CostProfile) or catalogue != default_catalogue():
        return None
    if limits.max_rewrites > _MAX_STEPS:
        return None
    prices = _scaled_prices(cost_model)
    if prices is None:
        return None
    decimals, rewrite_prices, primitive_prices = prices

    try:
        program = serialize_expression(expression)
    except TypeError:
        # The C++ ABI has no TriangularNumber node; Python remains authoritative.
        return None
    outcome = _Outcome()
    status = kernel.rex_best_first(
        (ctypes.c_int64 * len(program))(*program), len(program),
        (ctypes.c_int64 * len(rewrite_prices))(*rewrite_prices),
        (ctypes.c_int64 * len(primitive_prices))(*primitive_prices),
        _clamp(limits.max_expansions), _clamp(limits.max_rewrites),
        _clamp(limits.max_expression_nodes), _clamp(limits.max_applications),
        ctypes.byref(outcome),
    )
    if status != 0:
        return None  # overflow or a size the kernel does not support: Python decides

    steps: list[CostedRewrite] = []
    state = expression
    for index in range(outcome.step_count):
        wanted_rule = _RULE_IDS[outcome.step_rule[index]]
        wanted_path = tuple(outcome.step_path[index][: outcome.step_path_len[index]])
        application = next(islice(applications_for(state, catalogue), outcome.step_app[index], None), None)
        if application is None or application.rule_id != wanted_rule or application.path != wanted_path:
            raise NativeKernelMismatch(
                f"native step {index} ({wanted_rule} at {wanted_path}, application "
                f"{outcome.step_app[index]}) is not what Python enumerates at that state",
            )
        steps.append(CostedRewrite(application, cost_model.rewrite_cost(application)))
        state = application.after_expression

    plan = RewritePlan(
        initial=expression,
        steps=tuple(steps),
        result=state,
        evaluation_cost=expression_cost(state, cost_model),
        evaluation_plan=evaluation_planner(state),
        cost_model_identity=cost_model.identity,
    )
    if Decimal(outcome.best_total).scaleb(-decimals) != plan.total_cost.amount:
        raise NativeKernelMismatch(
            f"native total {Decimal(outcome.best_total).scaleb(-decimals)} differs from the "
            f"replayed plan's {plan.total_cost.amount}",
        )
    baseline = expression_cost(expression, cost_model)
    if Decimal(outcome.baseline_total).scaleb(-decimals) != baseline.amount:
        raise NativeKernelMismatch("native baseline cost differs from Python's")
    return OptimizationResult(
        plan=plan,
        baseline_cost=baseline,
        stop_reason=_STOP_REASONS[outcome.stop_reason],
        expanded_states=outcome.expanded,
        generated_applications=outcome.generated,
    )


def optimize_native(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
    limits: SearchLimits = SearchLimits(),
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
) -> OptimizationResult:
    """``optimize_best_first``, accelerated by the native kernel whenever it can serve the request."""
    result = native_search(expression, catalogue, cost_model, limits, evaluation_planner)
    if result is not None:
        return result
    return optimize_best_first(expression, catalogue, cost_model, limits, evaluation_planner)


__all__ = [
    "NativeKernelMismatch",
    "load_native_library",
    "native_search",
    "optimize_native",
    "serialize_expression",
]
