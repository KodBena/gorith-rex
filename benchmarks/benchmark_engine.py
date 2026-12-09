"""Python/native optimizer benchmark with exact-result parity checks.

Run after building the ABI-v2 kernel with:
    make -C native
    python benchmarks/benchmark_engine.py --repeat 3

The public-API timing is end-to-end. A separate direct C ABI timing reuses
pre-marshalled input buffers and excludes Python validation, serialization,
and derivation replay; it includes the C++ parser/search and fixed ABI call.
"""
from __future__ import annotations

import argparse
import ctypes
import json
from dataclasses import dataclass
from decimal import Decimal
from statistics import median
from time import perf_counter
from typing import Callable, TypeVar

from gorith_rex import (
    ExecutionBackend,
    ExecutionPreference,
    NativeExecutionRefused,
    LinearForm,
    SearchLimits,
    Vector,
    VectorSum,
    ShiftedVector,
    catalogue_for,
    discover_capabilities,
    expression_from_linear_form,
    execute,
    expression_value,
    load_default_cost_profile,
)
from gorith_rex.best_first import optimize_best_first
from gorith_rex.costs import CostProfile
from gorith_rex.domain import Expression
from gorith_rex.native import (
    NativeRefusal,
    _Outcome,
    _scaled_prices,
    inspect_native_kernel,
    load_native_library,
    serialize_expression,
)
from gorith_rex.optimizer import OptimizationResult, SearchLimits
from gorith_rex.rules import RULE_DEFINITIONS
from gorith_rex.rules.api import RewriteCatalogue


@dataclass(frozen=True, slots=True)
class Workload:
    name: str
    expression: Expression
    axes: int


@dataclass(frozen=True, slots=True)
class _KernelInvocation:
    """Pre-marshalled native request; timing excludes Python validation/serialization/replay."""

    invoke: Callable[[], int]
    outcome: _Outcome
    decimals: int
    rule_ids: tuple[str, ...]


def _prepare_kernel_invocation(
    expression: Expression,
    catalogue: RewriteCatalogue,
    costs: CostProfile,
    limits: SearchLimits,
) -> _KernelInvocation:
    """Prepare a direct C ABI call using the same stable IDs and exact prices as execute()."""
    library = load_native_library()
    if library is None:
        raise RuntimeError("no compatible ABI-v2 native kernel was loaded")
    info = inspect_native_kernel(library)
    if info is None:
        raise RuntimeError("loaded native kernel did not report compatible runtime metadata")

    rule_ids = tuple(rule.rule_id for rule in catalogue.rules)
    scaled = _scaled_prices(costs, rule_ids, info.max_price_decimals)
    if isinstance(scaled, NativeRefusal):
        raise RuntimeError(f"benchmark cost profile was refused: {scaled}")
    decimals, rewrite_prices, primitive_prices = scaled

    program = serialize_expression(expression)
    encoded_ids = tuple(rule_id.encode("ascii") for rule_id in rule_ids)
    rule_buffer = (ctypes.c_char_p * max(1, len(encoded_ids)))()
    for index, rule_id in enumerate(encoded_ids):
        rule_buffer[index] = rule_id
    rewrite_buffer = (ctypes.c_int64 * max(1, len(rewrite_prices)))()
    for index, price in enumerate(rewrite_prices):
        rewrite_buffer[index] = price
    primitive_buffer = (ctypes.c_int64 * len(primitive_prices))(*primitive_prices)
    program_buffer = (ctypes.c_int64 * len(program))(*program)
    outcome = _Outcome()

    def invoke() -> int:
        return int(library.rex_best_first(
            program_buffer, len(program),
            rule_buffer, len(rule_ids),
            rewrite_buffer, primitive_buffer,
            limits.max_expansions, limits.max_rewrites,
            limits.max_expression_nodes, limits.max_applications,
            ctypes.byref(outcome),
        ))

    return _KernelInvocation(invoke, outcome, decimals, rule_ids)


def _assert_kernel_invocation_matches(
    invocation: _KernelInvocation,
    result: OptimizationResult,
) -> None:
    """Check that the isolated call served the same derivation as the public API call."""
    outcome = invocation.outcome
    if outcome.status != 0:
        raise AssertionError(f"isolated native kernel returned status {outcome.status}")
    if outcome.stop_reason not in (0, 1, 2):
        raise AssertionError(f"isolated native kernel returned stop reason {outcome.stop_reason}")
    stop_reasons = ("complete", "expansion_limit", "application_limit")
    if stop_reasons[outcome.stop_reason] != result.stop_reason.value:
        raise AssertionError("isolated native stop reason differs from the public API result")
    if outcome.expanded != result.expanded_states:
        raise AssertionError("isolated native expanded-state counter differs")
    if outcome.generated != result.generated_applications:
        raise AssertionError("isolated native generated-application counter differs")
    if outcome.step_count != len(result.plan.steps):
        raise AssertionError("isolated native rewrite count differs")
    if Decimal(outcome.baseline_total).scaleb(-invocation.decimals) != result.baseline_cost.amount:
        raise AssertionError("isolated native baseline cost differs")
    if Decimal(outcome.best_total).scaleb(-invocation.decimals) != result.plan.total_cost.amount:
        raise AssertionError("isolated native total cost differs")
    for index, step in enumerate(result.plan.steps):
        rule_index = outcome.step_rule[index]
        path_len = outcome.step_path_len[index]
        if rule_index < 0 or rule_index >= len(invocation.rule_ids) or not 0 <= path_len <= 32:
            raise AssertionError(f"isolated native step {index} has invalid rule/path metadata")
        if invocation.rule_ids[rule_index] != step.application.rule_id:
            raise AssertionError(f"isolated native step {index} has a different rule ID")
        path = tuple(outcome.step_path[index][offset] for offset in range(path_len))
        if path != step.application.path:
            raise AssertionError(f"isolated native step {index} has a different expression path")


def _workloads() -> tuple[Workload, ...]:
    sparse: list[Workload] = []
    for count in (24, 48, 64, 96):
        pairs = tuple(
            (index + 1, (index * 7) % 13 + 1)
            for index in range(count)
        )
        sparse.append(Workload(
            name=f"sparse-allocation-{count}",
            expression=expression_from_linear_form(LinearForm.from_pairs(pairs)),
            axes=count,
        ))

    return tuple(sparse) + (
        Workload(
            "vector-sum-triangular-scaled-permuted-shifted",
            VectorSum(ShiftedVector(Vector.from_values((9, 3, 7, 1, 5)), 1)),
            5,
        ),
        Workload(
            "vector-sum-odd-square-scaled-permuted-shifted",
            VectorSum(ShiftedVector(Vector.from_values((26, 8, 2, 20, 14)), 1)),
            5,
        ),
        Workload(
            "vector-sum-periodic-truncated-shifted",
            VectorSum(ShiftedVector(Vector.from_values((0, 1, 0, 1, 0, 1, 0)), 2)),
            7,
        ),
        Workload(
            "vector-sum-multiplicity-shifted",
            VectorSum(ShiftedVector(Vector.from_values((-1, 0, -1, 0, -1, 1, 0)), 2)),
            7,
        ),
    )


def _assert_same(native, python) -> None:  # type: ignore[no-untyped-def]
    if native.plan != python.plan:
        raise AssertionError("Python/native rewrite plans differ")
    if native.baseline_cost != python.baseline_cost:
        raise AssertionError("Python/native baseline costs differ")
    if native.stop_reason is not python.stop_reason:
        raise AssertionError("Python/native stop reasons differ")
    if native.expanded_states != python.expanded_states:
        raise AssertionError("Python/native expanded-state counters differ")
    if native.generated_applications != python.generated_applications:
        raise AssertionError("Python/native generated-application counters differ")


ResultT = TypeVar("ResultT")


def _measure(
    operation: Callable[[], ResultT],
    repeat: int,
) -> tuple[float, ResultT]:
    durations: list[float] = []
    last_result: ResultT | None = None
    for _ in range(repeat):
        start = perf_counter()
        last_result = operation()
        durations.append((perf_counter() - start) * 1000)
    if last_result is None:
        raise ValueError("benchmark repeat count must be positive")
    return median(durations), last_result


def run(repeat: int) -> list[dict[str, object]]:
    manifest = discover_capabilities()
    if not manifest.native.available:
        raise RuntimeError("no compatible ABI-v2 native kernel was loaded")
    all_rule_ids = tuple(definition.rule_id for definition in RULE_DEFINITIONS)
    catalogue = catalogue_for(all_rule_ids)
    costs = load_default_cost_profile()
    limits = SearchLimits(
        max_expansions=48,
        max_rewrites=2,
        max_expression_nodes=20_000,
        max_applications=20_000,
    )

    rows: list[dict[str, object]] = []
    for workload in _workloads():
        def run_python():
            return optimize_best_first(workload.expression, catalogue, costs, limits)

        def run_native():
            receipt = execute(
                workload.expression,
                catalogue,
                costs,
                limits=limits,
                preference=ExecutionPreference.NATIVE_REQUIRED,
            )
            if receipt.backend is not ExecutionBackend.NATIVE:
                raise AssertionError("NATIVE_REQUIRED request was not served natively")
            return receipt

        python_ms, python_result = _measure(run_python, repeat)
        native_max_axes = manifest.native.limits.max_axes if manifest.native.limits is not None else 0
        if workload.axes > native_max_axes:
            def attempt_out_of_envelope():
                try:
                    return execute(
                        workload.expression,
                        catalogue,
                        costs,
                        limits=limits,
                        preference=ExecutionPreference.NATIVE_REQUIRED,
                    )
                except NativeExecutionRefused as refusal:
                    return refusal

            refusal_ms, refusal_result = _measure(attempt_out_of_envelope, repeat)
            if not isinstance(refusal_result, NativeExecutionRefused):
                raise AssertionError("an over-limit native workload was not explicitly refused")
            if refusal_result.refusal.reason.value != "expression_limit":
                raise AssertionError(f"unexpected native refusal: {refusal_result.refusal}")
            rows.append({
                "workload": workload.name,
                "axes": workload.axes,
                "repeat": repeat,
                "native_supported": False,
                "native_max_axes": native_max_axes,
                "python_end_to_end_median_ms": round(python_ms, 3),
                "native_request_refusal_median_ms": round(refusal_ms, 3),
                "native_refusal_reason": refusal_result.refusal.reason.value,
                "native_refusal_detail": refusal_result.refusal.detail,
                "python_stop_reason": python_result.stop_reason.value,
                "python_expanded_states": python_result.expanded_states,
                "python_generated_applications": python_result.generated_applications,
            })
            continue

        native_ms, native_receipt = _measure(run_native, repeat)
        _assert_same(native_receipt.result, python_result)

        kernel_invocation = _prepare_kernel_invocation(
            workload.expression, catalogue, costs, limits,
        )
        kernel_ms, kernel_status = _measure(kernel_invocation.invoke, repeat)
        if kernel_status != 0:
            raise AssertionError(f"isolated native kernel returned status {kernel_status}")
        _assert_kernel_invocation_matches(kernel_invocation, native_receipt.result)

        rows.append({
            "workload": workload.name,
            "axes": workload.axes,
            "repeat": repeat,
            "native_supported": True,
            "native_max_axes": native_max_axes,
            "python_end_to_end_median_ms": round(python_ms, 3),
            "native_end_to_end_median_ms": round(native_ms, 3),
            "native_kernel_plus_fixed_abi_median_ms": round(kernel_ms, 3),
            "python_over_native_speedup": round(python_ms / native_ms, 3) if native_ms else None,
            "backend": native_receipt.backend.value,
            "stop_reason": native_receipt.result.stop_reason.value,
            "expanded_states": native_receipt.result.expanded_states,
            "generated_applications": native_receipt.result.generated_applications,
            "rewrite_count": len(native_receipt.result.plan.steps),
            "value_preserved": (
                expression_value(workload.expression)
                == expression_value(native_receipt.result.plan.result)
            ),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    result = {
        "benchmark": "gorith-rex end-to-end optimizer parity and timing",
        "measurements": run(args.repeat),
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
