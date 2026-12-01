from __future__ import annotations

import pytest

from gorith_rex.domain import (
    ExactQuotient,
    IntegerLiteral,
    LinearForm,
    LinearTerm,
    PositiveInteger,
    Power,
    Product,
    Sum,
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
