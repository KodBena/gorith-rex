"""Exact, provenance-preserving tests for VectorSum recognition rules."""
from __future__ import annotations

import pytest

from gorith_rex import (
    ShiftedVector,
    TriangularNumber,
    Vector,
    VectorSum,
    default_catalogue,
    expression_value,
    load_default_cost_profile,
    optimize_best_first,
)
from gorith_rex.domain import DotProduct, IntegerLiteral, Product, Sum
from gorith_rex.expression import render
from gorith_rex.rules import (
    RewriteApplication,
    RewriteRule,
    VectorSumMultiplicityCoalescingRule,
    VectorSumOddSquareRecognitionRule,
    VectorSumPeriodicBlockReductionRule,
    VectorSumTriangularRecognitionRule,
    vector_sum_catalogue,
)
from gorith_rex.rules.api import RewriteCatalogue, applications_for
from gorith_rex.rules.witnesses import (
    VectorSumMultiplicityWitness,
    VectorSumOddSquareWitness,
    VectorSumPeriodicBlockWitness,
    VectorSumTriangularWitness,
)


def applications(
    expression: VectorSum,
    rule: RewriteRule,
) -> tuple[RewriteApplication, ...]:
    return tuple(applications_for(expression, RewriteCatalogue((rule,))))


def test_triangular_recognition_matches_a_permutation_and_preserves_axis_witness() -> None:
    source = VectorSum(Vector.from_values((2, 1, 3)))
    candidates = applications(source, VectorSumTriangularRecognitionRule())

    assert len(candidates) == 1
    application = candidates[0]
    assert isinstance(application.witness, VectorSumTriangularWitness)
    assert application.witness.scale == 1
    assert application.witness.count == 3
    assert tuple(axis.value for axis in application.witness.ordered_axes) == (1, 0, 2)
    assert isinstance(application.after_subexpression, TriangularNumber)
    assert render(application.after_expression) == "T_3"
    assert expression_value(application.after_expression) == 6


def test_scaled_triangular_recognition_supports_negative_scale_and_shifted_sources() -> None:
    scaled = VectorSum(Vector.from_values((9, 3, 6)))
    scaled_application = applications(scaled, VectorSumTriangularRecognitionRule())[0]
    assert render(scaled_application.after_expression) == "3 × T_3"
    assert expression_value(scaled_application.after_expression) == 18

    negative = VectorSum(Vector.from_values((-6, -2, -4)))
    negative_application = applications(negative, VectorSumTriangularRecognitionRule())[0]
    assert render(negative_application.after_expression) == "-2 × T_3"
    assert expression_value(negative_application.after_expression) == -12

    shifted = VectorSum(ShiftedVector(Vector.from_values((-2, -1, 0)), 3))
    shifted_application = applications(shifted, VectorSumTriangularRecognitionRule())[0]
    assert render(shifted_application.after_expression) == "T_3"
    assert isinstance(shifted_application.witness, VectorSumTriangularWitness)
    assert shifted_application.witness.source_offset == 3


@pytest.mark.parametrize("values", [
    (1, 2), (1, 2, 4), (0, 1, 2), (1, 1, 2), (1, 2, -3), (2, 4, 8, 10),
])
def test_triangular_recognition_refuses_non_complete_or_too_short_sets(
    values: tuple[int, ...],
) -> None:
    source = VectorSum(Vector.from_values(values))
    assert applications(source, VectorSumTriangularRecognitionRule()) == ()


def test_odd_square_recognition_matches_permuted_first_odd_numbers() -> None:
    source = VectorSum(Vector.from_values((5, 1, 3)))
    candidates = applications(source, VectorSumOddSquareRecognitionRule())
    assert len(candidates) == 1
    application = candidates[0]
    assert isinstance(application.witness, VectorSumOddSquareWitness)
    assert tuple(axis.value for axis in application.witness.ordered_axes) == (1, 2, 0)
    assert render(application.after_expression) == "3^2"
    assert expression_value(application.after_expression) == 9

    scaled = VectorSum(Vector.from_values((15, 3, 9)))
    scaled_application = applications(scaled, VectorSumOddSquareRecognitionRule())[0]
    assert render(scaled_application.after_expression) == "3 × 3^2"
    assert expression_value(scaled_application.after_expression) == 27


def test_single_component_vector_sum_has_atomic_render_precedence() -> None:
    singleton = VectorSum(Vector.from_values((1,)))
    assert render(singleton) == "1"
    assert render(Sum((Product(IntegerLiteral(2), IntegerLiteral(3)), singleton))) == "2 × 3 + 1"
    assert render(Product(IntegerLiteral(2), singleton)) == "2 × 1"

    multi_component = VectorSum(Vector.from_values((1, 2)))
    assert render(Sum((IntegerLiteral(3), multi_component))) == "3 + (1 + 2)"


def test_periodic_reduction_retains_partial_final_block_and_axis_partition() -> None:
    source = VectorSum(Vector.from_values((1, 2, 1, 2, 1)))
    candidates = applications(source, VectorSumPeriodicBlockReductionRule())
    assert len(candidates) == 1
    application = candidates[0]
    assert isinstance(application.witness, VectorSumPeriodicBlockWitness)
    assert application.witness.period_length == 2
    assert application.witness.repetitions == 2
    assert application.witness.tail_length == 1
    assert render(application.after_expression) == "2 × (1 + 2) + 1"
    assert expression_value(application.after_expression) == 7


def test_periodic_reduction_preserves_shifted_block_syntax_and_source_offset() -> None:
    source = VectorSum(ShiftedVector(Vector.from_values((-3, -2, -3, -2, -3)), 4))
    application = applications(source, VectorSumPeriodicBlockReductionRule())[0]
    assert isinstance(application.after_expression, Sum)
    assert isinstance(application.after_expression.terms[0], Product)
    period = application.after_expression.terms[0].right
    assert isinstance(period, VectorSum)
    assert isinstance(period.vector, ShiftedVector)
    assert expression_value(application.after_expression) == 7
    assert isinstance(application.witness, VectorSumPeriodicBlockWitness)
    assert application.witness.source_offset == 4


def test_periodic_reduction_refuses_nonperiodic_and_constant_sequences() -> None:
    for values in ((1, 2, 3, 2, 1), (2, 2, 2, 2), (1, 2, 3), (1, 2, 1)):
        source = VectorSum(Vector.from_values(values))
        assert applications(source, VectorSumPeriodicBlockReductionRule()) == ()


def test_multiplicity_coalescing_emits_a_dot_product_with_exact_axis_provenance() -> None:
    source = VectorSum(Vector.from_values((1, 2, 1, 2, 1)))
    candidates = applications(source, VectorSumMultiplicityCoalescingRule())
    assert len(candidates) == 1
    application = candidates[0]
    assert isinstance(application.witness, VectorSumMultiplicityWitness)
    assert tuple(group.value for group in application.witness.groups) == (1, 2)
    assert tuple(tuple(axis.value for axis in group.axes) for group in application.witness.groups) == (
        (0, 2, 4), (1, 3),
    )
    assert tuple(group.coalesced_axis.value for group in application.witness.groups) == (0, 1)
    assert isinstance(application.after_subexpression, DotProduct)
    assert tuple(
        (axis.value, left, right)
        for axis, left, right in application.after_subexpression.axis_pairs
    ) == ((0, 3, 1), (1, 2, 2))
    assert render(application.after_expression) == "[3 2] · [1 2]"
    assert expression_value(application.after_expression) == 7


def test_multiplicity_coalescing_handles_zero_and_negative_values() -> None:
    source = VectorSum(Vector.from_values((-1, 0, -1, 2)))
    application = applications(source, VectorSumMultiplicityCoalescingRule())[0]
    assert isinstance(application.after_subexpression, DotProduct)
    assert render(application.after_expression) == "[2 1 1] · [-1 0 2]"
    assert expression_value(application.after_expression) == 0


def test_multiplicity_coalescing_preserves_shifted_source_evidence() -> None:
    source = VectorSum(ShiftedVector(Vector.from_values((-1, 0, -1)), 2))
    application = applications(source, VectorSumMultiplicityCoalescingRule())[0]
    assert isinstance(application.witness, VectorSumMultiplicityWitness)
    assert application.witness.source_offset == 2
    assert tuple(group.value for group in application.witness.groups) == (1, 2)
    assert isinstance(application.after_subexpression, DotProduct)
    assert tuple(
        (left, right)
        for _, left, right in application.after_subexpression.axis_pairs
    ) == ((2, 1), (1, 2))
    assert expression_value(application.after_expression) == 4


def test_multiplicity_coalescing_applies_recursively_inside_expression_trees() -> None:
    source = Product(
        IntegerLiteral(2),
        VectorSum(Vector.from_values((1, 2, 1, 2, 1))),
    )
    candidates = tuple(applications_for(
        source,
        RewriteCatalogue((VectorSumMultiplicityCoalescingRule(),)),
    ))
    assert len(candidates) == 1
    application = candidates[0]
    assert application.path == (1,)
    assert isinstance(application.after_subexpression, DotProduct)
    assert isinstance(application.after_expression, Product)
    assert expression_value(application.before_expression) == 14
    assert expression_value(application.after_expression) == 14


def test_vector_sum_catalogue_is_opt_in_and_costed() -> None:
    defaults = default_catalogue()
    extension = vector_sum_catalogue()
    combined = defaults.extend(*extension.rules)
    assert len(defaults.rules) == 10
    assert {rule.rule_id for rule in extension.rules} == {
        "vector_sum_triangular_recognition",
        "vector_sum_odd_square_recognition",
        "vector_sum_periodic_block_reduction",
        "vector_sum_multiplicity_coalescing",
    }
    load_default_cost_profile().validate_catalogue(combined)


def test_vector_sum_rules_compose_with_existing_rules_and_optimizer() -> None:
    combined = default_catalogue().extend(*vector_sum_catalogue().rules)
    costs = load_default_cost_profile()
    source = VectorSum(Vector.from_values((3, 6, 9)))
    result = optimize_best_first(source, combined, costs)
    assert expression_value(result.plan.result) == 18
    assert isinstance(result.plan.result, Product)
    assert isinstance(result.plan.result.right, TriangularNumber)
