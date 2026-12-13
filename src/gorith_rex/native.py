"""Native execution boundary for the exact best-first optimizer.

The C++ kernel is a candidate generator, never an independent source of truth:
each returned step is replayed through the selected Python catalogue and its
cost is recomputed before a result is accepted. ABI v2 sends stable rule IDs
explicitly, and the public execution receipt identifies the engine that served
the request.
"""
from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from itertools import islice
from pathlib import Path

from .best_first import optimize_best_first
from .costs import CostModel, CostProfile, PrimitiveKind, expression_cost
from .domain import (
    DecimalShift,
    Difference,
    DotProduct,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    Power,
    Product,
    ShiftedVector,
    Sum,
    TriangularNumber,
    Vector,
    VectorExpression,
    VectorSum,
    expression_value,
)
from .evaluation import EvaluationPlanner, default_evaluation_planner
from .expression import children, node_count
from .optimizer import (
    CostedRewrite,
    OptimizationResult,
    RewritePlan,
    SearchLimits,
    SearchStopReason,
    check_search_inputs,
    optimize,
)
from .rules.api import RewriteCatalogue, applications_for
from .rules.registry import RULE_DEFINITIONS

ABI_VERSION = 2
WIRE_FORMAT_VERSION = 2
_MAX_STEPS = 64
_MAX_PATH = 32
_MAX_AXES = 64
_MAX_PRICE_DECIMALS = 9
_MAX_EXPRESSION_NODES = 1_000_000
_MAX_APPLICATIONS = (1 << 31) - 1
_INT64_MIN = -(1 << 63)
_INT64_MAX = (1 << 63) - 1
# The public capability manifest is JSON consumed by JavaScript clients.
_MAX_EXPANSIONS = (1 << 53) - 1
# ABI v2 has a fixed five-kind primitive price vector. DecimalShift is refused
# by the expression admission boundary and is deliberately absent from this wire contract.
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
    """The native kernel proposed a derivation Python's typed rules do not confirm."""


class NativeDeclineReason(StrEnum):
    """Machine-readable reasons a native request was not served."""

    LIBRARY_UNAVAILABLE = "library_unavailable"
    ABI_MISMATCH = "abi_mismatch"
    RULE_UNAVAILABLE = "rule_unavailable"
    UNREGISTERED_RULE_IMPLEMENTATION = "unregistered_rule_implementation"
    COST_MODEL_UNSUPPORTED = "cost_model_unsupported"
    COST_PROFILE_INCOMPLETE = "cost_profile_incomplete"
    COST_PRECISION = "cost_precision"
    COST_RANGE = "cost_range"
    INTEGER_RANGE = "integer_range"
    EXPRESSION_LIMIT = "expression_limit"
    SEARCH_LIMIT = "search_limit"
    UNSUPPORTED_EXPRESSION = "unsupported_expression"
    NATIVE_OVERFLOW = "native_overflow"
    NATIVE_SIZE_LIMIT = "native_size_limit"
    UNSUPPORTED_STRATEGY = "unsupported_strategy"
    PYTHON_ONLY = "python_only"


@dataclass(frozen=True, slots=True)
class NativeRefusal:
    """A deliberate refusal with a stable machine-readable reason."""

    reason: NativeDeclineReason
    detail: str

    def __post_init__(self) -> None:
        if not isinstance(self.reason, NativeDeclineReason):
            raise TypeError("native refusal requires a NativeDeclineReason")
        if not isinstance(self.detail, str) or not self.detail.strip():
            raise ValueError("native refusal must explain why the request was declined")


@dataclass(frozen=True, slots=True)
class NativeServed:
    """A native derivation that has been replayed and verified by Python."""

    result: OptimizationResult


NativeAttempt = NativeServed | NativeRefusal


@dataclass(frozen=True, slots=True)
class NativeKernelInfo:
    """Runtime facts queried from the loaded kernel, not copied from Python constants."""

    abi_version: int
    wire_format_version: int
    rule_ids: tuple[str, ...]
    max_axes: int
    max_rewrites: int
    max_path: int
    max_expression_nodes: int
    max_applications: int
    max_expansions: int
    max_price_decimals: int
    integer_width_bits: int

    def __post_init__(self) -> None:
        if len(set(self.rule_ids)) != len(self.rule_ids):
            raise ValueError("native rule registry contains duplicate IDs")
        if any(not rule_id or rule_id.strip() != rule_id for rule_id in self.rule_ids):
            raise ValueError("native rule registry contains an invalid rule ID")
        if any(value < 1 for value in (
            self.max_axes, self.max_rewrites, self.max_path, self.max_expression_nodes,
            self.max_applications, self.max_expansions, self.integer_width_bits,
        )):
            raise ValueError("native kernel limits must be positive")
        if self.max_expansions > _MAX_EXPANSIONS:
            raise NativeKernelMismatch(
                "native max_expansions exceeds the JavaScript-safe capability contract"
            )
        if self.max_price_decimals < 0:
            raise ValueError("native kernel price precision must be non-negative")


class ExecutionBackend(StrEnum):
    NATIVE = "native"
    PYTHON = "python"


class OptimizationStrategy(StrEnum):
    OPTIMAL = "optimal"
    BEST_FIRST = "best_first"


class ExecutionPreference(StrEnum):
    NATIVE_REQUIRED = "native_required"
    PREFER_NATIVE = "prefer_native"
    PYTHON_ONLY = "python_only"


@dataclass(frozen=True, slots=True)
class ExecutionReceipt:
    """Optimization result plus the actual backend and any native decline."""

    result: OptimizationResult
    backend: ExecutionBackend
    preference: ExecutionPreference
    native_refusal: NativeRefusal | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.result, OptimizationResult):
            raise TypeError("execution receipt requires an OptimizationResult")
        if not isinstance(self.backend, ExecutionBackend):
            raise TypeError("execution receipt requires an ExecutionBackend")
        if not isinstance(self.preference, ExecutionPreference):
            raise TypeError("execution receipt requires an ExecutionPreference")
        if self.native_refusal is not None and not isinstance(self.native_refusal, NativeRefusal):
            raise TypeError("execution receipt native_refusal must be a NativeRefusal")
        if self.backend is ExecutionBackend.NATIVE and self.native_refusal is not None:
            raise ValueError("native execution cannot also report a native refusal")
        if self.preference is ExecutionPreference.PYTHON_ONLY and self.native_refusal is not None:
            raise ValueError("Python-only execution must not claim that a native attempt was made")


class NativeExecutionRefused(RuntimeError):
    """Raised when an NATIVE_REQUIRED request cannot be served by the native kernel."""

    def __init__(self, refusal: NativeRefusal) -> None:
        self.refusal = refusal
        super().__init__(f"native execution refused ({refusal.reason.value}): {refusal.detail}")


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


def _configure_library(library: ctypes.CDLL) -> None:
    library.rex_abi_version.restype = ctypes.c_int32
    library.rex_wire_format_version.restype = ctypes.c_int32
    library.rex_native_rule_count.restype = ctypes.c_int32
    library.rex_native_rule_id.argtypes = (ctypes.c_int32,)
    library.rex_native_rule_id.restype = ctypes.c_char_p
    for name in (
        "rex_max_axes", "rex_max_rewrites", "rex_max_path",
        "rex_max_expression_nodes", "rex_max_price_decimals",
        "rex_integer_width_bits",
    ):
        getattr(library, name).restype = ctypes.c_int32
    library.rex_max_applications.restype = ctypes.c_int64
    library.rex_max_expansions.restype = ctypes.c_int64
    library.rex_best_first.restype = ctypes.c_int32
    library.rex_best_first.argtypes = (
        ctypes.POINTER(ctypes.c_int64), ctypes.c_int64,
        ctypes.POINTER(ctypes.c_char_p), ctypes.c_int32,
        ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64),
        ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64,
        ctypes.POINTER(_Outcome),
    )


def _read_kernel_info(library: ctypes.CDLL) -> NativeKernelInfo:
    _configure_library(library)
    count = int(library.rex_native_rule_count())
    if count < 0 or count > 256:
        raise NativeKernelMismatch(f"native kernel reported invalid rule count {count}")
    ids: list[str] = []
    for index in range(count):
        raw = library.rex_native_rule_id(index)
        if raw is None:
            raise NativeKernelMismatch(f"native rule registry returned a null ID at index {index}")
        try:
            ids.append(raw.decode("ascii"))
        except UnicodeDecodeError as exc:
            raise NativeKernelMismatch("native rule IDs must be ASCII") from exc
    return NativeKernelInfo(
        abi_version=int(library.rex_abi_version()),
        wire_format_version=int(library.rex_wire_format_version()),
        rule_ids=tuple(ids),
        max_axes=int(library.rex_max_axes()),
        max_rewrites=int(library.rex_max_rewrites()),
        max_path=int(library.rex_max_path()),
        max_expression_nodes=int(library.rex_max_expression_nodes()),
        max_applications=int(library.rex_max_applications()),
        max_expansions=int(library.rex_max_expansions()),
        max_price_decimals=int(library.rex_max_price_decimals()),
        integer_width_bits=int(library.rex_integer_width_bits()),
    )


def _compatible_info(info: NativeKernelInfo) -> bool:
    return (
        info.abi_version == ABI_VERSION
        and info.wire_format_version == WIRE_FORMAT_VERSION
        and info.max_axes <= _MAX_AXES
        and info.max_rewrites <= _MAX_STEPS
        and info.max_path <= _MAX_PATH
        and info.max_price_decimals <= _MAX_PRICE_DECIMALS
        and info.max_expression_nodes <= _MAX_EXPRESSION_NODES
        and info.max_applications <= _MAX_APPLICATIONS
        and info.max_expansions <= _MAX_EXPANSIONS
        and info.integer_width_bits == 64
    )


def inspect_native_kernel(library: ctypes.CDLL | None = None) -> NativeKernelInfo | None:
    """Return actual loaded-kernel metadata, or None when no compatible library exists."""
    kernel = library if library is not None else load_native_library()
    if kernel is None:
        return None
    try:
        info = _read_kernel_info(kernel)
    except (OSError, AttributeError, NativeKernelMismatch):
        return None
    return info if _compatible_info(info) else None


def load_native_library(path: Path | None = None) -> ctypes.CDLL | None:
    """Load a compatible ABI-v2 kernel, or return None when unavailable."""
    candidates = (path,) if path is not None else _candidate_library_paths()
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            library = ctypes.CDLL(str(candidate))
            if _compatible_info(_read_kernel_info(library)):
                return library
        except (OSError, AttributeError, NativeKernelMismatch):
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
    """Prefix-serialize the version-2 wire algebra, including TriangularNumber."""
    out: list[int] = []

    def visit(node: Expression) -> None:
        if isinstance(node, IntegerLiteral):
            out.extend((1, node.value))
        elif isinstance(node, TriangularNumber):
            out.extend((9, node.index))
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


def _fits_int64(value: int) -> bool:
    return _INT64_MIN <= value <= _INT64_MAX


def _vector_refusal(vector: VectorExpression, info: NativeKernelInfo, label: str) -> NativeRefusal | None:
    components = vector.components
    if len(components) > info.max_axes:
        return NativeRefusal(
            NativeDeclineReason.EXPRESSION_LIMIT,
            f"{label} has {len(components)} axes; native limit is {info.max_axes}",
        )
    for component in components:
        if not _fits_int64(component.axis.value) or not _fits_int64(component.value):
            return NativeRefusal(
                NativeDeclineReason.INTEGER_RANGE,
                f"{label} axis/value does not fit signed {info.integer_width_bits}-bit integers",
            )
    if isinstance(vector, ShiftedVector) and not _fits_int64(vector.offset):
        return NativeRefusal(NativeDeclineReason.INTEGER_RANGE, f"{label} offset exceeds native integer width")
    return None


def _expression_refusal(expression: Expression, info: NativeKernelInfo) -> NativeRefusal | None:
    expression_nodes = node_count(expression)
    if expression_nodes > info.max_expression_nodes:
        return NativeRefusal(
            NativeDeclineReason.EXPRESSION_LIMIT,
            f"expression has {expression_nodes} nodes; native limit is {info.max_expression_nodes}",
        )

    def visit(node: Expression, depth: int) -> NativeRefusal | None:
        if depth > info.max_path:
            return NativeRefusal(
                NativeDeclineReason.EXPRESSION_LIMIT,
                f"expression path depth exceeds native limit {info.max_path}",
            )
        if isinstance(node, IntegerLiteral):
            if not _fits_int64(node.value):
                return NativeRefusal(NativeDeclineReason.INTEGER_RANGE, "integer literal exceeds signed 64-bit range")
        elif isinstance(node, TriangularNumber):
            if not _fits_int64(node.index) or not _fits_int64(node.value):
                return NativeRefusal(NativeDeclineReason.INTEGER_RANGE, "triangular number exceeds signed 64-bit range")
        elif isinstance(node, DotProduct):
            refusal = _vector_refusal(node.left, info, "left dot-product vector")
            if refusal is not None:
                return refusal
            refusal = _vector_refusal(node.right, info, "right dot-product vector")
            if refusal is not None:
                return refusal
        elif isinstance(node, VectorSum):
            refusal = _vector_refusal(node.vector, info, "VectorSum vector")
            if refusal is not None:
                return refusal
        elif isinstance(node, Sum) and len(node.terms) > info.max_axes:
            return NativeRefusal(
                NativeDeclineReason.EXPRESSION_LIMIT,
                f"sum has {len(node.terms)} terms; native limit is {info.max_axes}",
            )
        elif isinstance(node, Power) and not _fits_int64(node.exponent):
            return NativeRefusal(NativeDeclineReason.INTEGER_RANGE, "power exponent exceeds signed 64-bit range")
        elif isinstance(node, DecimalShift):
            return NativeRefusal(
                NativeDeclineReason.UNSUPPORTED_EXPRESSION,
                "decimal-shift expressions are not part of native wire format version 2",
            )

        try:
            value = expression_value(node)
        except (OverflowError, ValueError, ZeroDivisionError):
            return NativeRefusal(
                NativeDeclineReason.UNSUPPORTED_EXPRESSION,
                "expression does not have a supported exact integer value",
            )
        if not _fits_int64(value):
            return NativeRefusal(
                NativeDeclineReason.INTEGER_RANGE,
                "an expression value exceeds the native signed 64-bit range",
            )
        for child in children(node):
            refusal = visit(child, depth + 1)
            if refusal is not None:
                return refusal
        return None

    return visit(expression, 0)


def _scaled_prices(
    profile: CostProfile,
    rule_ids: tuple[str, ...],
    max_decimals: int,
) -> tuple[int, list[int], list[int]] | NativeRefusal:
    """Scale selected prices exactly to signed 64-bit integers, or return a typed refusal."""
    rewrite = dict(profile.rewrite_costs)
    primitive = dict(profile.primitive_costs)
    missing = tuple(rule_id for rule_id in rule_ids if rule_id not in rewrite)
    if missing:
        return NativeRefusal(
            NativeDeclineReason.COST_PROFILE_INCOMPLETE,
            f"cost profile is missing selected rewrite prices: {', '.join(missing)}",
        )
    amounts = [rewrite[rule_id].amount for rule_id in rule_ids]
    amounts.extend(primitive[kind].amount for kind in _PRIMITIVE_ORDER)
    decimals = 0
    for amount in amounts:
        exponent = amount.as_tuple().exponent
        if not isinstance(exponent, int):
            return NativeRefusal(NativeDeclineReason.COST_PRECISION, "cost profile has a non-finite decimal exponent")
        decimals = max(decimals, -exponent)
    if decimals > max_decimals:
        return NativeRefusal(
            NativeDeclineReason.COST_PRECISION,
            f"price precision requires {decimals} decimal places; native limit is {max_decimals}",
        )
    try:
        scaled: list[int] = []
        for amount in amounts:
            scaled_decimal = amount.scaleb(decimals)
            if not scaled_decimal.is_finite() or scaled_decimal != scaled_decimal.to_integral_value():
                return NativeRefusal(NativeDeclineReason.COST_PRECISION, "cost cannot be represented exactly at selected scale")
            scaled_value = int(scaled_decimal)
            if not 0 <= scaled_value <= _INT64_MAX:
                return NativeRefusal(
                    NativeDeclineReason.COST_RANGE,
                    "scaled cost exceeds the native signed 64-bit price range",
                )
            scaled.append(scaled_value)
    except (InvalidOperation, OverflowError, ValueError):
        return NativeRefusal(NativeDeclineReason.COST_RANGE, "scaled cost exceeds native decimal/integer range")
    return decimals, scaled[:len(rule_ids)], scaled[len(rule_ids):]


def _limit_refusal(limits: SearchLimits, info: NativeKernelInfo) -> NativeRefusal | None:
    if limits.max_rewrites > info.max_rewrites:
        return NativeRefusal(
            NativeDeclineReason.SEARCH_LIMIT,
            f"max_rewrites={limits.max_rewrites} exceeds native limit {info.max_rewrites}",
        )
    if limits.max_expression_nodes > info.max_expression_nodes:
        return NativeRefusal(
            NativeDeclineReason.SEARCH_LIMIT,
            f"max_expression_nodes={limits.max_expression_nodes} exceeds native limit {info.max_expression_nodes}",
        )
    if limits.max_applications > info.max_applications:
        return NativeRefusal(
            NativeDeclineReason.SEARCH_LIMIT,
            f"max_applications={limits.max_applications} exceeds native limit {info.max_applications}",
        )
    if limits.max_expansions > info.max_expansions:
        return NativeRefusal(
            NativeDeclineReason.SEARCH_LIMIT,
            f"max_expansions={limits.max_expansions} exceeds native limit {info.max_expansions}",
        )
    return None


def _unregistered_rule_implementations(catalogue: RewriteCatalogue) -> tuple[str, ...]:
    """Reject custom implementations even when they impersonate a built-in ID."""
    definitions = {
        definition.rule_id.value: definition
        for definition in RULE_DEFINITIONS
    }
    rejected: list[str] = []
    for rule in catalogue.rules:
        definition = definitions.get(rule.rule_id)
        if definition is None:
            rejected.append(rule.rule_id)
            continue
        registered = definition.factory()
        if type(rule) is not type(registered) or rule != registered:
            rejected.append(rule.rule_id)
    return tuple(rejected)


def _native_attempt(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
    limits: SearchLimits,
    evaluation_planner: EvaluationPlanner,
    library: ctypes.CDLL | None,
) -> NativeAttempt:
    check_search_inputs(expression, catalogue, cost_model, limits)
    kernel = library if library is not None else load_native_library()
    if kernel is None:
        return NativeRefusal(NativeDeclineReason.LIBRARY_UNAVAILABLE, "no compatible ABI-v2 native library was found")
    try:
        info = _read_kernel_info(kernel)
    except (OSError, AttributeError):
        return NativeRefusal(NativeDeclineReason.ABI_MISMATCH, "loaded library does not expose the ABI-v2 capability contract")
    if not _compatible_info(info):
        return NativeRefusal(
            NativeDeclineReason.ABI_MISMATCH,
            f"native ABI/wire versions or limits are incompatible: {info.abi_version}/{info.wire_format_version}",
        )
    if not isinstance(cost_model, CostProfile):
        return NativeRefusal(
            NativeDeclineReason.COST_MODEL_UNSUPPORTED,
            "native execution requires a flat immutable CostProfile",
        )

    rule_ids = tuple(rule.rule_id for rule in catalogue.rules)
    unavailable = tuple(rule_id for rule_id in rule_ids if rule_id not in info.rule_ids)
    if unavailable:
        return NativeRefusal(
            NativeDeclineReason.RULE_UNAVAILABLE,
            f"native kernel has no implementation for: {', '.join(unavailable)}",
        )
    if len(set(rule_ids)) != len(rule_ids):
        return NativeRefusal(NativeDeclineReason.RULE_UNAVAILABLE, "selected catalogue contains duplicate rule IDs")
    unregistered = _unregistered_rule_implementations(catalogue)
    if unregistered:
        return NativeRefusal(
            NativeDeclineReason.UNREGISTERED_RULE_IMPLEMENTATION,
            f"native execution only accepts registered built-in implementations: {', '.join(unregistered)}",
        )

    limit_refusal = _limit_refusal(limits, info)
    if limit_refusal is not None:
        return limit_refusal
    expression_refusal = _expression_refusal(expression, info)
    if expression_refusal is not None:
        return expression_refusal
    prices = _scaled_prices(cost_model, rule_ids, info.max_price_decimals)
    if isinstance(prices, NativeRefusal):
        return prices
    decimals, rewrite_prices, primitive_prices = prices

    try:
        program = serialize_expression(expression)
        encoded_ids = tuple(rule_id.encode("ascii") for rule_id in rule_ids)
    except (TypeError, UnicodeEncodeError) as exc:
        return NativeRefusal(NativeDeclineReason.UNSUPPORTED_EXPRESSION, str(exc))

    rule_buffer = (ctypes.c_char_p * max(1, len(encoded_ids)))()
    for index, rule_id in enumerate(encoded_ids):
        rule_buffer[index] = rule_id
    rewrite_buffer = (ctypes.c_int64 * max(1, len(rewrite_prices)))()
    for index, price in enumerate(rewrite_prices):
        rewrite_buffer[index] = price
    primitive_buffer = (ctypes.c_int64 * len(primitive_prices))(*primitive_prices)
    program_buffer = (ctypes.c_int64 * len(program))(*program)

    outcome = _Outcome()
    try:
        status = kernel.rex_best_first(
            program_buffer, len(program),
            rule_buffer, len(rule_ids),
            rewrite_buffer, primitive_buffer,
            limits.max_expansions, limits.max_rewrites,
            limits.max_expression_nodes, limits.max_applications,
            ctypes.byref(outcome),
        )
    except (OverflowError, ctypes.ArgumentError) as exc:
        return NativeRefusal(NativeDeclineReason.INTEGER_RANGE, f"request cannot be marshalled to the native ABI: {exc}")
    if status != 0:
        if status == 1:
            return NativeRefusal(
                NativeDeclineReason.NATIVE_OVERFLOW,
                "native arithmetic or cost accumulation exceeded signed 64-bit range",
            )
        if status == 3:
            return NativeRefusal(
                NativeDeclineReason.NATIVE_SIZE_LIMIT,
                "native parser or search store reached a documented size limit",
            )
        if status == 2:
            raise NativeKernelMismatch("native kernel rejected a Python-validated expression as invalid")
        raise NativeKernelMismatch(f"native kernel returned unknown status {status}")
    if outcome.step_count < 0 or outcome.step_count > _MAX_STEPS:
        raise NativeKernelMismatch(f"native kernel returned invalid step count {outcome.step_count}")
    if outcome.stop_reason < 0 or outcome.stop_reason >= len(_STOP_REASONS):
        raise NativeKernelMismatch(f"native kernel returned invalid stop reason {outcome.stop_reason}")
    if min(outcome.expanded, outcome.generated) < 0:
        raise NativeKernelMismatch("native kernel returned negative search counters")

    steps: list[CostedRewrite] = []
    state = expression
    for index in range(outcome.step_count):
        rule_index = outcome.step_rule[index]
        app_index = outcome.step_app[index]
        path_len = outcome.step_path_len[index]
        if rule_index < 0 or rule_index >= len(rule_ids):
            raise NativeKernelMismatch(f"native step {index} refers to invalid selected-rule index {rule_index}")
        if app_index < 0 or path_len < 0 or path_len > info.max_path or path_len > _MAX_PATH:
            raise NativeKernelMismatch(f"native step {index} has an invalid application index or path length")
        wanted_rule = rule_ids[rule_index]
        wanted_path = tuple(outcome.step_path[index][:path_len])
        if any(component < 0 for component in wanted_path):
            raise NativeKernelMismatch(f"native step {index} contains a negative path component")
        application = next(islice(applications_for(state, catalogue), app_index, None), None)
        if application is None or application.rule_id != wanted_rule or application.path != wanted_path:
            raise NativeKernelMismatch(
                f"native step {index} ({wanted_rule} at {wanted_path}, application "
                f"{app_index}) is not what Python enumerates at that state",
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
    native_total = Decimal(outcome.best_total).scaleb(-decimals)
    if native_total != plan.total_cost.amount:
        raise NativeKernelMismatch(
            f"native total {native_total} differs from the replayed plan's {plan.total_cost.amount}",
        )
    baseline = expression_cost(expression, cost_model)
    native_baseline = Decimal(outcome.baseline_total).scaleb(-decimals)
    if native_baseline != baseline.amount:
        raise NativeKernelMismatch("native baseline cost differs from Python's")
    return NativeServed(OptimizationResult(
        plan=plan,
        baseline_cost=baseline,
        stop_reason=_STOP_REASONS[outcome.stop_reason],
        expanded_states=outcome.expanded,
        generated_applications=outcome.generated,
    ))


def attempt_native_search(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
    limits: SearchLimits = SearchLimits(),
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
    library: ctypes.CDLL | None = None,
) -> NativeAttempt:
    """Attempt native execution and return either a verified result or a typed refusal."""
    return _native_attempt(expression, catalogue, cost_model, limits, evaluation_planner, library)


def native_search(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
    limits: SearchLimits = SearchLimits(),
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
    library: ctypes.CDLL | None = None,
) -> OptimizationResult | None:
    """Compatibility adapter: return the native result, or None when explicitly declined."""
    attempt = attempt_native_search(expression, catalogue, cost_model, limits, evaluation_planner, library)
    return attempt.result if isinstance(attempt, NativeServed) else None


def optimize_native(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
    limits: SearchLimits = SearchLimits(),
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
) -> OptimizationResult:
    """Run natively or raise a typed refusal; use execute for explicit fallback policy."""
    attempt = attempt_native_search(expression, catalogue, cost_model, limits, evaluation_planner)
    if isinstance(attempt, NativeServed):
        return attempt.result
    raise NativeExecutionRefused(attempt)


def execute(
    expression: Expression,
    catalogue: RewriteCatalogue,
    cost_model: CostModel,
    *,
    strategy: OptimizationStrategy = OptimizationStrategy.BEST_FIRST,
    limits: SearchLimits = SearchLimits(),
    preference: ExecutionPreference = ExecutionPreference.PREFER_NATIVE,
    evaluation_planner: EvaluationPlanner = default_evaluation_planner,
) -> ExecutionReceipt:
    """Execute with an explicit strategy and a receipt naming the engine that actually served it."""
    check_search_inputs(expression, catalogue, cost_model, limits)
    if not isinstance(strategy, OptimizationStrategy):
        raise TypeError("strategy must be an OptimizationStrategy")
    if not isinstance(preference, ExecutionPreference):
        raise TypeError("preference must be an ExecutionPreference")

    refusal: NativeRefusal | None = None
    if preference is ExecutionPreference.PYTHON_ONLY:
        result = (
            optimize(expression, catalogue, cost_model, limits, evaluation_planner)
            if strategy is OptimizationStrategy.OPTIMAL
            else optimize_best_first(expression, catalogue, cost_model, limits, evaluation_planner)
        )
        return ExecutionReceipt(result, ExecutionBackend.PYTHON, preference)

    if strategy is not OptimizationStrategy.BEST_FIRST:
        refusal = NativeRefusal(
            NativeDeclineReason.UNSUPPORTED_STRATEGY,
            "the native kernel currently implements BEST_FIRST only",
        )
    else:
        attempt = attempt_native_search(expression, catalogue, cost_model, limits, evaluation_planner)
        if isinstance(attempt, NativeServed):
            return ExecutionReceipt(attempt.result, ExecutionBackend.NATIVE, preference)
        refusal = attempt

    if preference is ExecutionPreference.NATIVE_REQUIRED:
        raise NativeExecutionRefused(refusal)
    result = (
        optimize(expression, catalogue, cost_model, limits, evaluation_planner)
        if strategy is OptimizationStrategy.OPTIMAL
        else optimize_best_first(expression, catalogue, cost_model, limits, evaluation_planner)
    )
    return ExecutionReceipt(result, ExecutionBackend.PYTHON, preference, refusal)


__all__ = [
    "ABI_VERSION",
    "WIRE_FORMAT_VERSION",
    "ExecutionBackend",
    "ExecutionPreference",
    "ExecutionReceipt",
    "NativeAttempt",
    "NativeDeclineReason",
    "NativeExecutionRefused",
    "NativeKernelInfo",
    "NativeKernelMismatch",
    "NativeRefusal",
    "NativeServed",
    "OptimizationStrategy",
    "attempt_native_search",
    "execute",
    "inspect_native_kernel",
    "load_native_library",
    "native_search",
    "optimize_native",
    "serialize_expression",
]
