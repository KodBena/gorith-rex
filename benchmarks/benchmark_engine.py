"""End-to-end Python/native optimizer benchmark with exact-result parity checks.

Run after building the ABI-v2 kernel with:
    make -C native
    python benchmarks/benchmark_engine.py --repeat 3

Timings include Python validation, wire serialization, native invocation, and
Python replay of the native derivation. They are intentionally not matcher-only
microbenchmarks.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from statistics import median
from time import perf_counter
from typing import Callable, TypeVar

from gorith_rex import (
    ExecutionBackend,
    ExecutionPreference,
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
from gorith_rex.domain import Expression
from gorith_rex.rules import RULE_DEFINITIONS


@dataclass(frozen=True, slots=True)
class Workload:
    name: str
    expression: Expression
    axes: int


def _workloads() -> tuple[Workload, ...]:
    sparse: list[Workload] = []
    for count in (24, 48, 96):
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
        native_ms, native_receipt = _measure(run_native, repeat)
        _assert_same(native_receipt.result, python_result)

        rows.append({
            "workload": workload.name,
            "axes": workload.axes,
            "repeat": repeat,
            "python_end_to_end_median_ms": round(python_ms, 3),
            "native_end_to_end_median_ms": round(native_ms, 3),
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
