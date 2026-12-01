from __future__ import annotations

from gorith_rex.domain import Expression, LinearForm, expression_value
from gorith_rex.expression import expression_from_linear_form, render
from gorith_rex.rules import (
    AbelSuffixRule,
    EqualCoefficientCoalescingRule,
    LocalFactorTranspositionRule,
    GcdExtractionRule,
    MinimumBaselinePeelingRule,
    RadixDigitTransposeRule,
    RewriteCatalogue,
)
from gorith_rex.rules.api import applications_for


def source(pairs: tuple[tuple[int, int], ...]) -> Expression:
    return expression_from_linear_form(LinearForm.from_pairs(pairs))


def rewrites(expression: Expression, rule: object) -> tuple[Expression, ...]:
    applications = applications_for(expression, RewriteCatalogue((rule,)))  # type: ignore[arg-type]
    return tuple(application.after_expression for application in applications)


def test_r1_global_gcd_extraction_preserves_value() -> None:
    original = source(((14, 6), (21, 9), (35, 15)))
    results = rewrites(original, GcdExtractionRule())
    assert len(results) == 1
    assert render(results[0]) == "21 × (2 × 2 + 3 × 3 + 5 × 5)"
    assert expression_value(results[0]) == 798


def test_r2_equal_coefficient_coalescing_groups_the_right_factor() -> None:
    original = source(((3, 8), (5, 11), (7, 8), (12, 11)))
    results = rewrites(original, EqualCoefficientCoalescingRule())
    rendered = {render(result) for result in results}
    assert "(3 + 7) × 8 + 5 × 11 + 12 × 11" in rendered
    assert "3 × 8 + (5 + 12) × 11 + 7 × 8" in rendered
    assert all(expression_value(result) == 267 for result in results)


def test_r2_does_not_conflate_equal_weights_with_equal_coefficients() -> None:
    original = source(((3, 8), (11, 3)))
    assert rewrites(original, EqualCoefficientCoalescingRule()) == ()


def test_local_transposition_composes_with_equal_coefficient_coalescing() -> None:
    original = source(((3, 8), (11, 3)))
    transpositions = tuple(applications_for(
        original, RewriteCatalogue((LocalFactorTranspositionRule(),)),
    ))
    assert len(transpositions) == 2
    common_coefficient = transpositions[0].after_expression
    assert render(common_coefficient) == "8 × 3 + 11 × 3"

    coalesced = rewrites(common_coefficient, EqualCoefficientCoalescingRule())
    assert len(coalesced) == 1
    assert render(coalesced[0]) == "(8 + 11) × 3"
    assert expression_value(coalesced[0]) == 57


def test_r6_minimum_baseline_peeling_uses_nonnegative_residuals() -> None:
    original = source(((3, 5), (7, 6), (10, 5)))
    results = rewrites(original, MinimumBaselinePeelingRule())
    assert len(results) == 1
    assert render(results[0]) == "5 × (3 + 7 + 10) + 7"
    assert expression_value(results[0]) == 107


def test_r9_abel_suffix_transformation_preserves_dot_product() -> None:
    original = source(((2, 5), (3, 4), (4, 7)))
    results = rewrites(original, AbelSuffixRule())
    assert len(results) == 1
    assert expression_value(results[0]) == 50
    assert render(results[0]) == "2 × (5 + 4 + 7) + (4 + 7) + 7"


def test_r13_radix_transposition_preserves_value_for_binary_and_decimal() -> None:
    original = source(((4, 12), (9, 23)))
    results = rewrites(original, RadixDigitTransposeRule((2, 10)))
    assert len(results) == 2
    assert all(expression_value(result) == 255 for result in results)
    assert "10 × (4 + 9 × 2) + (4 × 2 + 9 × 3)" in {render(result) for result in results}


def test_rule_can_rewrite_a_nested_sum_not_just_the_root() -> None:
    nested = source(((3, 8), (7, 8)))
    original = source(((1, 2),))
    from gorith_rex.domain import Product, Sum, IntegerLiteral

    wrapped = Sum((nested, Product(IntegerLiteral(2), IntegerLiteral(9))))
    applications = tuple(applications_for(wrapped, RewriteCatalogue((EqualCoefficientCoalescingRule(),))))
    assert applications
    assert all(application.path == (0,) for application in applications)
    assert all(expression_value(application.after_expression) == expression_value(wrapped) for application in applications)


def test_catalogue_rejects_duplicate_rule_ids() -> None:
    import pytest

    with pytest.raises(ValueError, match="unique"):
        RewriteCatalogue((GcdExtractionRule(), GcdExtractionRule()))


def test_catalogue_extension_is_copy_on_write() -> None:
    original = RewriteCatalogue((GcdExtractionRule(),))
    extended = original.extend(LocalFactorTranspositionRule())
    assert len(original.rules) == 1
    assert len(extended.rules) == 2
    assert original.rules[0].rule_id == "gcd_extraction"


def test_rewrite_boundary_rejects_a_value_changing_rule() -> None:
    import pytest
    from dataclasses import dataclass
    from gorith_rex.domain import IntegerLiteral
    from gorith_rex.rules.api import RuleCandidate

    @dataclass(frozen=True)
    class BrokenRule:
        @property
        def rule_id(self) -> str:
            return "broken_value_change"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if isinstance(expression, IntegerLiteral):
                return (RuleCandidate(IntegerLiteral(expression.value + 1), "broken"),)
            return ()

    with pytest.raises(ValueError, match="value-changing rewrite"):
        tuple(applications_for(IntegerLiteral(4), RewriteCatalogue((BrokenRule(),))))
