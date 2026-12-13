"""Inspectable, compositional plans for resolving arithmetic subproblems.

An EvaluationPlan is an expression with named task references. Tasks hold the
residual problems; the assembly expression records every operation that must
still be performed after those tasks are resolved. This is data, not a Python
closure, so it remains inspectable and can be interpreted by presentation and
cost models independently.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, TypeAlias, cast

from .decimal_shift import DecimalShiftPlaces, DecimalShiftTrace
from .domain import (
    DecimalShift,
    Difference,
    DotProduct,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    TriangularNumber,
    Power,
    Product,
    Sum,
    VectorSum,
    expression_value,
)
from .expression import render, render_problem


class EvaluationOperator(StrEnum):
    SUM = "sum"
    SUBTRACTION = "subtraction"
    MULTIPLICATION = "multiplication"
    EXACT_DIVISION = "exact_division"
    POWER = "power"


@dataclass(frozen=True, slots=True)
class EvaluationLiteral:
    """A known integer retained directly in the pending computation."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("evaluation literals require an integer")


@dataclass(frozen=True, slots=True)
class EvaluationTaskRef:
    """A named hole whose value is supplied by one independent evaluation task."""

    task_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("evaluation task reference requires a non-empty task id")


@dataclass(frozen=True, slots=True)
class EvaluationApply:
    """A visible pending operation over literals, task references, or other operations."""

    operator: EvaluationOperator
    operands: tuple[EvaluationNode, ...]
    exponent: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.operator, EvaluationOperator):
            raise TypeError("evaluation operation requires an EvaluationOperator")
        if not isinstance(self.operands, tuple) or any(
            not isinstance(operand, (EvaluationLiteral, EvaluationTaskRef, EvaluationApply, EvaluationDecimalShift))
            for operand in self.operands
        ):
            raise TypeError("evaluation operands must form an immutable EvaluationNode tuple")
        if self.operator is EvaluationOperator.SUM:
            if len(self.operands) < 2 or self.exponent is not None:
                raise ValueError("sum application requires at least two operands and no exponent")
        elif self.operator is EvaluationOperator.POWER:
            if len(self.operands) != 1 or type(self.exponent) is not int or self.exponent < 0:
                raise ValueError("power application requires one operand and a non-negative exponent")
        elif len(self.operands) != 2 or self.exponent is not None:
            raise ValueError("binary evaluation operation requires exactly two operands")


@dataclass(frozen=True, slots=True)
class EvaluationDecimalShift:
    """One exact decimal shift retained as a unary pending operation."""

    operand: EvaluationNode
    places: DecimalShiftPlaces

    def __post_init__(self) -> None:
        if not isinstance(
            self.operand,
            (EvaluationLiteral, EvaluationTaskRef, EvaluationApply, EvaluationDecimalShift),
        ):
            raise TypeError("decimal-shift evaluation operand must be an EvaluationNode")
        if not isinstance(self.places, DecimalShiftPlaces):
            raise TypeError("decimal-shift evaluation requires DecimalShiftPlaces")


EvaluationNode: TypeAlias = (
    EvaluationLiteral | EvaluationTaskRef | EvaluationApply | EvaluationDecimalShift
)


@dataclass(frozen=True, slots=True)
class EvaluationTask:
    """One independently resolvable residual arithmetic problem."""

    task_id: str
    label: str
    problem: Expression

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("evaluation task requires a non-empty id")
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("evaluation task requires a human-readable label")
        if not isinstance(self.problem, (
            IntegerLiteral, TriangularNumber, DotProduct, VectorSum, Sum, Difference, Product, ExactQuotient, DecimalShift, Power,
        )):
            raise TypeError("evaluation task problem must be an Expression")


@dataclass(frozen=True, slots=True)
class EvaluationTraceStep:
    """One task resolution, with the pending expression before and after substitution."""

    task: EvaluationTask
    value: int
    pending_before: EvaluationNode
    pending_after: EvaluationNode


@dataclass(frozen=True, slots=True)
class EvaluationPlan:
    """A set of residual tasks plus an arbitrary multi-hole pending expression."""

    source: Expression
    tasks: tuple[EvaluationTask, ...]
    assembly: EvaluationNode
    order: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.tasks, tuple) or any(
            not isinstance(task, EvaluationTask) for task in self.tasks
        ):
            raise TypeError("evaluation plan tasks must be an immutable tuple")
        if not isinstance(
            self.assembly,
            (EvaluationLiteral, EvaluationTaskRef, EvaluationApply, EvaluationDecimalShift),
        ):
            raise TypeError("evaluation assembly must be an EvaluationNode")
        identifiers = tuple(task.task_id for task in self.tasks)
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("evaluation task ids must be unique")
        references = _task_references(self.assembly)
        if references != set(identifiers):
            raise ValueError(
                "evaluation assembly references must match the declared task ids "
                f"(references={sorted(references)}, tasks={sorted(identifiers)})"
            )
        if not isinstance(self.order, tuple) or len(self.order) != len(identifiers):
            raise ValueError("evaluation order must name every task exactly once")
        if set(self.order) != set(identifiers):
            raise ValueError("evaluation order must be a permutation of the task ids")
        if _evaluate_node(self.assembly, {
            task.task_id: expression_value(task.problem) for task in self.tasks
        }) != expression_value(self.source):
            raise ValueError("evaluation plan does not preserve the source expression's value")

    @classmethod
    def from_expression(cls, expression: Expression) -> EvaluationPlan:
        """Build a conservative task decomposition while preserving pending operations.

        Dot products become independent residual tasks. A sum nested directly
        under multiplication is also a task, making an outer scalar multiplier
        explicit as a pending operation. Other constructors remain visible in
        the assembly tree. More sophisticated planners can replace this policy
        without changing EvaluationPlan's representation.
        """
        tasks: list[EvaluationTask] = []

        def add_task(problem: Expression, label: str) -> EvaluationTaskRef:
            task = EvaluationTask(f"t{len(tasks) + 1}", label, problem)
            tasks.append(task)
            return EvaluationTaskRef(task.task_id)

        def lower(node: Expression, *, multiplication_operand: bool = False) -> EvaluationNode:
            if isinstance(node, DotProduct):
                return add_task(node, "Resolve this paired-vector component")
            if isinstance(node, VectorSum):
                return add_task(node, "Resolve this retained vector sum")
            if isinstance(node, (IntegerLiteral, TriangularNumber)):
                return EvaluationLiteral(node.value)
            if isinstance(node, Sum):
                if multiplication_operand:
                    return add_task(node, "Resolve this subexpression before applying its retained factor")
                return EvaluationApply(
                    EvaluationOperator.SUM,
                    tuple(lower(term) for term in node.terms),
                )
            if isinstance(node, Difference):
                return EvaluationApply(
                    EvaluationOperator.SUBTRACTION,
                    (lower(node.minuend), lower(node.subtrahend)),
                )
            if isinstance(node, Product):
                return EvaluationApply(
                    EvaluationOperator.MULTIPLICATION,
                    (
                        lower(node.left, multiplication_operand=isinstance(node.left, Sum)),
                        lower(node.right, multiplication_operand=isinstance(node.right, Sum)),
                    ),
                )
            if isinstance(node, ExactQuotient):
                return EvaluationApply(
                    EvaluationOperator.EXACT_DIVISION,
                    (lower(node.numerator), lower(node.denominator)),
                )
            if isinstance(node, DecimalShift):
                return EvaluationDecimalShift(lower(node.operand), node.places)
            if isinstance(node, Power):
                return EvaluationApply(
                    EvaluationOperator.POWER,
                    (lower(node.base),),
                    node.exponent,
                )
            raise TypeError(f"unsupported expression type: {type(node).__name__}")

        assembly = lower(expression)
        if not tasks:
            task = add_task(expression, "Resolve the remaining arithmetic expression")
            assembly = task
        return cls(
            source=expression,
            tasks=tuple(tasks),
            assembly=assembly,
            order=tuple(task.task_id for task in tasks),
        )

    @property
    def result(self) -> int:
        """Evaluate the task values and the pending assembly expression exactly."""
        return _evaluate_node(
            self.assembly,
            {task.task_id: expression_value(task.problem) for task in self.tasks},
        )

    def trace(self) -> tuple[EvaluationTraceStep, ...]:
        """Resolve tasks in the declared order, retaining the evolving pending expression."""
        task_by_id = {task.task_id: task for task in self.tasks}
        pending = self.assembly
        trace: list[EvaluationTraceStep] = []
        for task_id in self.order:
            task = task_by_id[task_id]
            value = expression_value(task.problem)
            updated = _substitute_task(pending, task_id, EvaluationLiteral(value))
            trace.append(EvaluationTraceStep(task, value, pending, updated))
            pending = updated
        return tuple(trace)


class EvaluationPlanner(Protocol):
    """Replaceable collaborator that plans the residual tasks and pending assembly."""

    def __call__(self, expression: Expression) -> EvaluationPlan:
        ...


def default_evaluation_planner(expression: Expression) -> EvaluationPlan:
    """Use the conservative expression-directed task decomposition."""
    return EvaluationPlan.from_expression(expression)


def render_evaluation_plan(plan: EvaluationPlan) -> str:
    """Render residual tasks and the human-readable operations still pending."""
    lines = [f"Pending operations: {_render_node(plan.assembly)}"]
    for step in plan.trace():
        lines.append(f"Focus {step.task.task_id}: {render_problem(step.task.problem)}")
        lines.append(f"Resolve: {step.task.task_id} = {step.value}")
        lines.append(f"Pending operations: {_render_node(step.pending_after)}")
    lines.append(f"Final value: {plan.result}")
    return "\n".join(lines)


def _evaluate_node(node: EvaluationNode, values: dict[str, int]) -> int:
    if isinstance(node, EvaluationLiteral):
        return node.value
    if isinstance(node, EvaluationTaskRef):
        try:
            return values[node.task_id]
        except KeyError as exc:
            raise ValueError(f"unresolved evaluation task {node.task_id!r}") from exc
    if isinstance(node, EvaluationDecimalShift):
        operand = _evaluate_node(node.operand, values)
        return DecimalShiftTrace.from_operands(operand, node.places).result
    operands: tuple[int, ...] = tuple(_evaluate_node(operand, values) for operand in node.operands)
    if node.operator is EvaluationOperator.SUM:
        return sum(operands)
    if node.operator is EvaluationOperator.SUBTRACTION:
        return operands[0] - operands[1]
    if node.operator is EvaluationOperator.MULTIPLICATION:
        return operands[0] * operands[1]
    if node.operator is EvaluationOperator.EXACT_DIVISION:
        numerator, denominator = operands
        if denominator == 0 or numerator % denominator != 0:
            raise ValueError("pending exact division is not exact")
        return numerator // denominator
    if node.operator is EvaluationOperator.POWER:
        base = operands[0]
        if node.exponent is None:
            raise TypeError("power evaluation is missing its exponent")
        if node.exponent == 0 and base == 0:
            raise ValueError("zero to the zero power is not defined")
        return cast(int, base ** node.exponent)
    raise TypeError(f"unsupported evaluation operator: {node.operator}")


def _task_references(node: EvaluationNode) -> set[str]:
    if isinstance(node, EvaluationLiteral):
        return set()
    if isinstance(node, EvaluationTaskRef):
        return {node.task_id}
    if isinstance(node, EvaluationDecimalShift):
        return _task_references(node.operand)
    references: set[str] = set()
    for operand in node.operands:
        references.update(_task_references(operand))
    return references


def _substitute_task(
    node: EvaluationNode,
    task_id: str,
    replacement: EvaluationNode,
) -> EvaluationNode:
    if isinstance(node, EvaluationLiteral):
        return node
    if isinstance(node, EvaluationTaskRef):
        return replacement if node.task_id == task_id else node
    if isinstance(node, EvaluationDecimalShift):
        return EvaluationDecimalShift(
            _substitute_task(node.operand, task_id, replacement),
            node.places,
        )
    return EvaluationApply(
        node.operator,
        tuple(_substitute_task(operand, task_id, replacement) for operand in node.operands),
        node.exponent,
    )


def _render_node(node: EvaluationNode, parent_precedence: int = 0) -> str:
    if isinstance(node, EvaluationLiteral):
        return str(node.value)
    if isinstance(node, EvaluationTaskRef):
        return f"□{node.task_id}"
    if isinstance(node, EvaluationDecimalShift):
        operand = _render_node(node.operand, 3)
        return f"shift10({operand}, {node.places.value:+d})"

    if node.operator is EvaluationOperator.SUM:
        precedence = 1
        rendered = " + ".join(_render_node(operand, precedence) for operand in node.operands)
    elif node.operator is EvaluationOperator.SUBTRACTION:
        precedence = 1
        left = _render_node(node.operands[0], precedence)
        right = _render_node(node.operands[1], precedence + 1)
        rendered = f"{left} − {right}"
    elif node.operator is EvaluationOperator.MULTIPLICATION:
        precedence = 2
        rendered = " × ".join(_render_node(operand, precedence) for operand in node.operands)
    elif node.operator is EvaluationOperator.EXACT_DIVISION:
        precedence = 2
        numerator = _render_node(node.operands[0], precedence + 1)
        denominator = _render_node(node.operands[1], precedence + 1)
        rendered = f"{numerator} / {denominator}"
    elif node.operator is EvaluationOperator.POWER:
        precedence = 3
        base = _render_node(node.operands[0], precedence)
        rendered = f"{base}^{node.exponent}"
    else:
        raise TypeError(f"unsupported evaluation operator: {node.operator}")

    return f"({rendered})" if precedence < parent_precedence else rendered
