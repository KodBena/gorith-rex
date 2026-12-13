from __future__ import annotations

import pytest

from gorith_rex.decimal_shift import DecimalShiftPlaces
from gorith_rex.domain import (
    DecimalShift,
    DotProduct,
    ExactQuotient,
    IntegerLiteral,
    LinearForm,
    LinearTerm,
    PositiveInteger,
    Power,
    Product,
    Sum,
    TriangularNumber,
    Vector,
    VectorExpression,
    fold_expression,
    expression_value,
)


def test_linear_form_has_positive_unique_increasing_weights() -> None:
    form = LinearForm.from_pairs(((1, 3), (2, 4), (5, 1)))
    assert form.value == 16


@pytest.mark.parametrize("value", (0, -1, True, 1.0))
def test_positive_integer_refuses_non_positive_or_non_integer_values(value: object) -> None:
    with pytest.raises(ValueError):
        PositiveInteger(value)  # type: ignore[arg-type]


def test_linear_form_refuses_repeated_or_unsorted_weights() -> None:
    first = LinearTerm(PositiveInteger(2), PositiveInteger(1))
    repeated = LinearTerm(PositiveInteger(2), PositiveInteger(3))
    with pytest.raises(ValueError, match="strictly increasing"):
        LinearForm((first, repeated))


def test_expression_values_are_exact_and_support_signed_intermediates() -> None:
    expression = Sum((
        Product(IntegerLiteral(7), IntegerLiteral(16)),
        Product(IntegerLiteral(15), IntegerLiteral(3)),
    ))
    assert expression_value(expression) == 157


def test_exact_quotient_is_only_constructible_when_division_is_exact() -> None:
    assert expression_value(ExactQuotient(IntegerLiteral(84), IntegerLiteral(7))) == 12
    with pytest.raises(ValueError, match="divisible"):
        ExactQuotient(IntegerLiteral(85), IntegerLiteral(7))
    with pytest.raises(ValueError, match="must not be zero"):
        ExactQuotient(IntegerLiteral(1), IntegerLiteral(0))
    with pytest.raises(ValueError, match="zero power"):
        Power(IntegerLiteral(0), 0)


def test_sum_refuses_empty_or_singleton_sequences() -> None:
    with pytest.raises(ValueError):
        Sum(())
    with pytest.raises(ValueError):
        Sum((IntegerLiteral(1),))


def test_package_exports_the_rule_and_cost_extension_contracts() -> None:
    from gorith_rex import (
        CostModel,
        PrimitiveOperation,
        RewriteApplication,
        RewriteRule,
        RuleCandidate,
    )

    assert CostModel is not None
    assert PrimitiveOperation is not None
    assert RewriteApplication is not None
    assert RewriteRule is not None
    assert RuleCandidate is not None


def test_linear_form_translates_to_paired_vectors_without_flattening() -> None:
    from gorith_rex.expression import expression_from_linear_form, render_problem

    form = LinearForm.from_pairs(((3, 8), (5, 3), (11, 3)))
    expression = expression_from_linear_form(form)
    assert isinstance(expression, DotProduct)
    assert expression.left.values == (3, 5, 11)
    assert expression.right.values == (8, 3, 3)
    assert render_problem(expression) == "[ 3  5  11 ]\n[ 8  3   3 ]"
    assert expression_value(expression) == form.value


def test_dot_product_rejects_mismatched_axis_universes() -> None:
    left = Vector.from_values((3, 11))
    right = Vector.from_values((8,))
    with pytest.raises(ValueError, match="same axis identities"):
        DotProduct(left, right)


def test_axis_identity_survives_component_transposition_and_vector_selection() -> None:
    from gorith_rex.domain import AxisId

    vector = Vector.from_values((3, 11, 5))
    changed = vector.with_value(AxisId(1), 8)
    selected = changed.select((AxisId(0), AxisId(1)))
    assert changed.axes == vector.axes
    assert selected.axes == (AxisId(0), AxisId(1))
    assert selected.values == (3, 8)


def test_initial_expression_algebra_has_independent_interpreters() -> None:
    expression = Sum((IntegerLiteral(2), Product(IntegerLiteral(3), IntegerLiteral(4))))
    assert fold_expression(expression, _NodeCountAlgebra()) == 5
    assert expression_value(expression) == 14
    shifted = DecimalShift(IntegerLiteral(25), DecimalShiftPlaces(2))
    assert fold_expression(shifted, _NodeCountAlgebra()) == 2
    assert expression_value(shifted) == 2500


class _NodeCountAlgebra:
    def integer(self, value: int) -> int:
        return 1

    def triangular_number(self, index: int) -> int:
        return 1

    def dot_product(self, left: VectorExpression, right: VectorExpression) -> int:
        return 1 + len(left.components) + len(right.components)

    def vector_sum(self, vector: VectorExpression) -> int:
        return 1 + len(vector.components)

    def sum(self, terms: tuple[int, ...]) -> int:
        return 1 + sum(terms)

    def difference(self, minuend: int, subtrahend: int) -> int:
        return 1 + minuend + subtrahend

    def product(self, left: int, right: int) -> int:
        return 1 + left + right

    def exact_quotient(self, numerator: int, denominator: int) -> int:
        return 1 + numerator + denominator

    def decimal_shift(self, operand: int, places: DecimalShiftPlaces) -> int:
        return 1 + operand

    def power(self, base: int, exponent: int) -> int:
        return 1 + base


def test_dot_product_rendering_aligns_by_axis_identity_not_storage_order() -> None:
    from gorith_rex.domain import AxisId, VectorComponent
    from gorith_rex.expression import render, render_problem

    left = Vector.from_values((5, 3))
    right = Vector((
        VectorComponent(AxisId(1), 4),
        VectorComponent(AxisId(0), 2),
    ))
    expression = DotProduct(left, right)
    assert expression_value(expression) == 22
    assert render_problem(expression) == "[ 5  3 ]\n[ 2  4 ]"
    assert render(expression) == "[5 3] · [2 4]"


def test_vector_expression_algebra_preserves_axis_and_offset_constructors() -> None:
    from dataclasses import dataclass

    from gorith_rex.domain import (
        ShiftedVector,
        Vector,
        VectorComponent,
        VectorExpressionAlgebra,
        fold_vector_expression,
    )

    @dataclass(frozen=True)
    class VectorSyntax:
        value: object

    class InspectVectorAlgebra(VectorExpressionAlgebra[VectorSyntax]):
        def vector(self, components: tuple[VectorComponent, ...]) -> VectorSyntax:
            return VectorSyntax(tuple((component.axis.value, component.value) for component in components))

        def shift(self, base: VectorSyntax, offset: int) -> VectorSyntax:
            return VectorSyntax(("shift", base.value, offset))

    source = ShiftedVector(Vector.from_values((1, 2, 3)), 5)
    interpreted = fold_vector_expression(source, InspectVectorAlgebra())
    assert interpreted == VectorSyntax(("shift", ((0, 1), (1, 2), (2, 3)), 5))


class _ReferenceIntegerAlgebra:
    """An independent integer interpreter: no axis_pairs, no memoization."""

    def integer(self, value: int) -> int:
        return value

    def triangular_number(self, index: int) -> int:
        return index * (index + 1) // 2

    def dot_product(self, left: VectorExpression, right: VectorExpression) -> int:
        return sum(c.value * right.value_at(c.axis) for c in left.components)

    def vector_sum(self, vector: VectorExpression) -> int:
        return sum(c.value for c in vector.components)

    def sum(self, terms: tuple[int, ...]) -> int:
        return sum(terms)

    def difference(self, minuend: int, subtrahend: int) -> int:
        return minuend - subtrahend

    def product(self, left: int, right: int) -> int:
        return left * right

    def exact_quotient(self, numerator: int, denominator: int) -> int:
        return numerator // denominator

    def decimal_shift(self, operand: int, places: DecimalShiftPlaces) -> int:
        factor = 10 ** abs(places.value)
        if places.value > 0:
            return operand * factor
        if places.value < 0:
            if operand % factor != 0:
                raise ValueError("right shift is not exact")
            return operand // factor
        return operand

    def power(self, base: int, exponent: int) -> int:
        return base**exponent


def _reachable_states(pairs: tuple[tuple[int, int], ...], depth: int) -> list[object]:
    from gorith_rex import default_catalogue
    from gorith_rex.expression import expression_from_linear_form
    from gorith_rex.rules.api import applications_for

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


def test_memoized_expression_value_matches_an_independent_uncached_fold_on_reachable_states() -> None:
    states = _reachable_states(((2, 5), (3, 2), (7, 4), (9, 1)), depth=3)
    assert len(states) > 200
    for state in states:
        assert expression_value(state) == fold_expression(state, _ReferenceIntegerAlgebra())  # type: ignore[arg-type]
        assert expression_value(state) == expression_value(state)


def test_fold_memo_is_consulted_for_compound_nodes_and_never_for_literals() -> None:
    class CountingMemo:
        def __init__(self) -> None:
            self.recorded: dict[int, int] = {}
            self.recalls = 0

        def recall(self, expression: object) -> int | None:
            self.recalls += 1
            return self.recorded.get(id(expression))

        def remember(self, expression: object, result: int) -> None:
            self.recorded[id(expression)] = result

    inner = Product(IntegerLiteral(3), IntegerLiteral(4))
    expression = Sum((inner, IntegerLiteral(5)))
    memo = CountingMemo()
    assert fold_expression(expression, _ReferenceIntegerAlgebra(), memo) == 17  # type: ignore[arg-type]
    assert set(memo.recorded) == {id(expression), id(inner)}
    assert memo.recalls == 2

    class FailingAlgebra(_ReferenceIntegerAlgebra):
        def sum(self, terms: tuple[int, ...]) -> int:
            raise AssertionError("a recalled node must not be recomputed")

    assert fold_expression(expression, FailingAlgebra(), memo) == 17  # type: ignore[arg-type]


def test_rewriting_one_subtree_keeps_siblings_and_the_new_value_is_exact() -> None:
    from gorith_rex.expression import replace_at_path

    shared = Product(IntegerLiteral(6), IntegerLiteral(7))
    original = Sum((shared, Product(IntegerLiteral(2), IntegerLiteral(5))))
    assert expression_value(original) == 52
    rewritten = replace_at_path(original, (1,), Product(IntegerLiteral(5), IntegerLiteral(2)))
    assert rewritten.terms[0] is shared  # type: ignore[union-attr]
    assert expression_value(rewritten) == 52
    assert expression_value(original) == 52
    changed = replace_at_path(original, (1,), IntegerLiteral(11))
    assert expression_value(changed) == 53
    assert expression_value(original) == 52


def test_cached_value_is_not_part_of_equality_or_representation() -> None:
    computed = Sum((IntegerLiteral(1), IntegerLiteral(2)))
    fresh = Sum((IntegerLiteral(1), IntegerLiteral(2)))
    assert expression_value(computed) == 3
    assert computed == fresh
    assert repr(computed) == repr(fresh)
    assert hash(computed) == hash(fresh)


def test_unsupported_operands_still_raise_type_error_from_the_fold() -> None:
    with pytest.raises(TypeError, match="unsupported expression type"):
        expression_value(object())  # type: ignore[arg-type]


def test_dot_product_axis_pairs_follow_axis_identity_for_shifted_and_reordered_operands() -> None:
    from gorith_rex.domain import AxisId, ShiftedVector, VectorComponent

    left = Vector.from_values((5, 3, 9))
    right = ShiftedVector(
        Vector((VectorComponent(AxisId(2), 1), VectorComponent(AxisId(0), 4), VectorComponent(AxisId(1), 6))),
        offset=10,
    )
    assert DotProduct(left, right).axis_pairs == (
        (AxisId(0), 5, 14),
        (AxisId(1), 3, 16),
        (AxisId(2), 9, 11),
    )



def test_triangular_number_is_a_named_exact_integer_expression() -> None:
    from gorith_rex.expression import node_count, render

    value = TriangularNumber(3)
    assert value.value == 6
    assert expression_value(value) == 6
    assert render(value) == "T_3"
    assert node_count(value) == 1
    assert expression_value(Product(IntegerLiteral(-2), value)) == -12
    assert expression_value(TriangularNumber(0)) == 0

    with pytest.raises(ValueError, match="non-negative integer"):
        TriangularNumber(-1)
    with pytest.raises(ValueError, match="non-negative integer"):
        TriangularNumber(True)  # type: ignore[arg-type]



def test_triangular_number_has_its_own_expression_algebra_case() -> None:
    value = TriangularNumber(3)
    assert fold_expression(value, _NodeCountAlgebra()) == 1
    assert fold_expression(value, _ReferenceIntegerAlgebra()) == 6
    assert expression_value(value) == 6



def test_decimal_shift_expression_retains_operation_and_rewrites_its_operand() -> None:
    from gorith_rex.expression import children, render, replace_at_path

    original = DecimalShift(
        Product(IntegerLiteral(5), IntegerLiteral(2)),
        DecimalShiftPlaces(1),
    )
    assert expression_value(original) == 100
    assert children(original) == (original.operand,)
    assert render(original) == "shift10(5 × 2, +1)"

    rewritten = replace_at_path(
        original,
        (0,),
        Product(IntegerLiteral(5), IntegerLiteral(3)),
    )
    assert isinstance(rewritten, DecimalShift)
    assert expression_value(rewritten) == 150
    assert render(rewritten) == "shift10(5 × 3, +1)"


def test_decimal_shift_expression_refuses_non_integral_right_shift_and_invalid_contract() -> None:
    with pytest.raises(ValueError, match="exact divisibility"):
        DecimalShift(IntegerLiteral(-123), DecimalShiftPlaces(-1))
    with pytest.raises(TypeError, match="DecimalShiftPlaces"):
        DecimalShift(IntegerLiteral(120), -1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="64 magnitude digits"):
        DecimalShift(IntegerLiteral(10 ** 64), DecimalShiftPlaces(0))



def test_decimal_shift_remains_a_pending_operation_around_a_dot_product_task() -> None:
    from gorith_rex.evaluation import (
        EvaluationApply,
        EvaluationDecimalShift,
        EvaluationOperator,
        default_evaluation_planner,
        render_evaluation_plan,
    )

    expression = Product(
        DecimalShift(
            DotProduct(
                Vector.from_values((2, 3)),
                Vector.from_values((4, 5)),
            ),
            DecimalShiftPlaces(1),
        ),
        IntegerLiteral(2),
    )
    plan = default_evaluation_planner(expression)
    assert len(plan.tasks) == 1
    assert plan.result == 460
    assert isinstance(plan.assembly, EvaluationApply)
    assert plan.assembly.operator is EvaluationOperator.MULTIPLICATION
    shift = plan.assembly.operands[0]
    assert isinstance(shift, EvaluationDecimalShift)
    assert shift.places == DecimalShiftPlaces(1)

    trace = plan.trace()
    assert len(trace) == 1
    assert isinstance(trace[0].pending_after, EvaluationApply)
    assert isinstance(trace[0].pending_after.operands[0], EvaluationDecimalShift)
    assert trace[0].pending_after.operands[0].places == DecimalShiftPlaces(1)
    rendered = render_evaluation_plan(plan)
    assert "shift10(□t1, +1) × 2" in rendered
    assert "Final value: 460" in rendered
