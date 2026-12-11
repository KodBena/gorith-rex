"""Reduce exact repeated finite blocks while retaining a final partial block."""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import AxisId, Expression, IntegerLiteral, Product, VectorSum
from ..expression import make_sum
from .api import RuleCandidate
from .provenance import whole_envelope_footprint

from .vector_sum_support import (
    select_vector_axes,
    vector_sum_source_components,
    vector_sum_source_offset,
)
from .witnesses import VectorSumPeriodicBlockWitness


@dataclass(frozen=True, slots=True)
class VectorSumPeriodicBlockReductionRule:
    """Factor the shortest non-constant repeated period from a VectorSum."""

    @property
    def rule_id(self) -> str:
        return "vector_sum_periodic_block_reduction"

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        if not isinstance(expression, VectorSum):
            return ()
        components = vector_sum_source_components(expression.vector)
        count = len(components)
        period_length = _smallest_repeated_period(tuple(item.value for item in components))
        if period_length is None:
            return ()

        repetitions, tail_length = divmod(count, period_length)
        period_axes = tuple(item.axis for item in components[:period_length])
        period_vector = select_vector_axes(expression.vector, period_axes)
        terms: list[Expression] = [
            Product(IntegerLiteral(repetitions), VectorSum(period_vector)),
        ]
        if tail_length:
            tail_axes: tuple[AxisId, ...] = tuple(
                item.axis for item in components[count - tail_length:]
            )
            tail_vector = select_vector_axes(expression.vector, tail_axes)
            terms.append(VectorSum(tail_vector))

        replacement = make_sum(tuple(terms))
        witness = VectorSumPeriodicBlockWitness(
            components,
            period_length,
            repetitions,
            tail_length,
            vector_sum_source_offset(expression.vector),
        )
        return (RuleCandidate(
            replacement,
            f"Factor {repetitions} repetitions of the shortest period "
            f"({period_length} terms), retaining a {tail_length}-term tail.",
            witness,
            footprint=whole_envelope_footprint("Repeated source blocks are compressed into a multiplier and optional tail; the whole vector-sum expression is the honest coarse region."),
        ),)


def _smallest_repeated_period(values: tuple[int, ...]) -> int | None:
    """Return the shortest non-constant period repeated at least twice."""
    for period_length in range(2, len(values) // 2 + 1):
        if len(set(values[:period_length])) < 2:
            continue
        if all(value == values[index % period_length] for index, value in enumerate(values)):
            return period_length
    return None
