from __future__ import annotations

import pytest

from gorith_rex.domain import (
    DotProduct,
    ExactQuotient,
    IntegerLiteral,
    LinearForm,
    LinearTerm,
    PositiveInteger,
    Power,
    Product,
    Sum,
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


class _NodeCountAlgebra:
    def integer(self, value: int) -> int:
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
