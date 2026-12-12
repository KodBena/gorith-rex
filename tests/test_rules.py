from __future__ import annotations

from dataclasses import dataclass

import pytest

from gorith_rex.domain import (
    DotProduct, Expression, IntegerLiteral, LinearForm, Product, Sum, Vector,
    expression_value,
)
from gorith_rex.expression import expression_from_linear_form, render
from gorith_rex.rules import (
    AbelSuffixRule,
    ConstantCoefficientBlockSplitRule,
    EqualCoefficientCoalescingRule,
    LocalFactorTranspositionRule,
    GcdExtractionRule,
    OnesVectorReductionRule,
    MinimumBaselinePeelingRule,
    RadixDigitTransposeRule,
    UnitCoefficientExtractionRule,
    UniformVectorOffsetDistributionRule,
    RewriteCatalogue,
)
from gorith_rex.rules.api import RuleCandidate, applications_for
from gorith_rex.rules.provenance import (
    BroadFootprint, ExpressionAddress, LocalizedCorrespondence, LocalizedFootprint,
    UnlocalizableFootprint,
)
from gorith_rex.rules.witnesses import (
    FactorTranspositionWitness,
    UniformVectorOffsetDistributionWitness,
    VectorGcdExtractionWitness,
)


def source(pairs: tuple[tuple[int, int], ...]) -> Expression:
    return expression_from_linear_form(LinearForm.from_pairs(pairs))


def scalar_source(pairs: tuple[tuple[int, int], ...]) -> Expression:
    return Sum(tuple(
        Product(IntegerLiteral(left), IntegerLiteral(right))
        for left, right in pairs
    ))


def rewrites(expression: Expression, rule: object) -> tuple[Expression, ...]:
    applications = applications_for(expression, RewriteCatalogue((rule,)))  # type: ignore[arg-type]
    return tuple(application.after_expression for application in applications)


def test_r1_global_gcd_extraction_preserves_value() -> None:
    original = source(((14, 6), (21, 9), (35, 15)))
    results = rewrites(original, GcdExtractionRule())
    assert len(results) == 1
    assert render(results[0]) == "21 × ([2 3 5] · [2 3 5])"
    assert expression_value(results[0]) == 798
    application = tuple(applications_for(original, RewriteCatalogue((GcdExtractionRule(),))))[0]
    assert isinstance(application.witness, VectorGcdExtractionWitness)
    assert application.witness.left_gcd == 7
    assert application.witness.right_gcd == 3


def test_r2_equal_coefficient_coalescing_groups_the_right_factor() -> None:
    original = scalar_source(((3, 8), (5, 11), (7, 8), (12, 11)))
    rendered = {render(result) for result in rewrites(original, EqualCoefficientCoalescingRule())}
    assert "(3 + 7) × 8 + 5 × 11 + 12 × 11" in rendered
    assert "3 × 8 + (5 + 12) × 11 + 7 × 8" in rendered
    assert all(
        expression_value(result) == 267
        for result in rewrites(original, EqualCoefficientCoalescingRule())
    )


def test_r2_does_not_conflate_equal_weights_with_equal_coefficients() -> None:
    original = source(((3, 8), (11, 3)))
    assert rewrites(original, EqualCoefficientCoalescingRule()) == ()


def test_local_transposition_composes_with_gcd_and_ones_reduction() -> None:
    original = source(((3, 8), (11, 3)))
    transpositions = tuple(applications_for(
        original, RewriteCatalogue((LocalFactorTranspositionRule(),)),
    ))
    assert len(transpositions) == 2
    first_axis = transpositions[0]
    assert isinstance(first_axis.witness, FactorTranspositionWitness)
    assert first_axis.witness.axes[0].value == 0
    transposed = first_axis.after_expression
    assert render(transposed) == "[8 11] · [3 3]"
    extracted = rewrites(transposed, GcdExtractionRule())
    assert len(extracted) == 1
    assert render(extracted[0]) == "3 × ([8 11] · [1 1])"
    reduced = rewrites(extracted[0].right, OnesVectorReductionRule())
    assert len(reduced) == 1
    final = Product(extracted[0].left, reduced[0])
    assert render(final) == "3 × (8 + 11)"
    assert expression_value(final) == 57


def test_r6_minimum_baseline_peeling_uses_nonnegative_residuals() -> None:
    original = source(((3, 5), (7, 6), (10, 5)))
    results = rewrites(original, MinimumBaselinePeelingRule())
    assert len(results) == 1
    assert render(results[0]) == "5 × (3 + 7 + 10) + [3 7 10] · [0 1 0]"
    assert expression_value(results[0]) == 107


def test_r9_abel_suffix_transformation_preserves_dot_product() -> None:
    original = source(((2, 5), (3, 4), (4, 7)))
    results = rewrites(original, AbelSuffixRule())
    assert len(results) == 1
    assert expression_value(results[0]) == 50
    assert render(results[0]) == "2 × (5 + 4 + 7) + 1 × (4 + 7) + 1 × 7"


def test_r13_radix_transposition_preserves_value_for_binary_and_decimal() -> None:
    original = source(((4, 12), (9, 23)))
    results = rewrites(original, RadixDigitTransposeRule((2, 10)))
    assert len(results) == 2
    assert all(expression_value(result) == 255 for result in results)
    assert "10 × ([4 9] · [1 2]) + 1 × ([4 9] · [2 3])" in {
        render(result) for result in results
    }


def test_r13_refuses_a_radix_expansion_that_has_no_higher_digit() -> None:
    original = expression_from_linear_form(LinearForm.from_pairs(((2, 1), (3, 1))))
    assert rewrites(original, RadixDigitTransposeRule((2, 10))) == ()


def test_rule_can_rewrite_a_nested_sum_not_just_the_root() -> None:
    nested = scalar_source(((3, 8), (7, 8)))
    wrapped = Sum((nested, Product(IntegerLiteral(2), IntegerLiteral(9))))
    applications = tuple(applications_for(
        wrapped, RewriteCatalogue((EqualCoefficientCoalescingRule(),)),
    ))
    assert applications
    assert all(application.path == (0,) for application in applications)
    assert all(expression_value(application.after_expression) == expression_value(wrapped)
               for application in applications)


def test_catalogue_rejects_duplicate_rule_ids() -> None:
    with pytest.raises(ValueError, match="unique"):
        RewriteCatalogue((GcdExtractionRule(), GcdExtractionRule()))


def test_catalogue_extension_is_copy_on_write() -> None:
    original = RewriteCatalogue((GcdExtractionRule(),))
    extended = original.extend(LocalFactorTranspositionRule())
    assert len(original.rules) == 1
    assert len(extended.rules) == 2
    assert original.rules[0].rule_id == "gcd_extraction"


def test_rewrite_boundary_rejects_a_value_changing_rule() -> None:
    from gorith_rex.rules.api import RuleCandidate

    @dataclass(frozen=True)
    class BrokenRule:
        @property
        def rule_id(self) -> str:
            return "broken_value_change"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if isinstance(expression, IntegerLiteral):
                return (RuleCandidate(IntegerLiteral(expression.value + 1), "broken", footprint=UnlocalizableFootprint("Synthetic broken rule has no valid correspondence.")),)
            return ()

    with pytest.raises(ValueError, match="value-changing rewrite"):
        tuple(applications_for(IntegerLiteral(4), RewriteCatalogue((BrokenRule(),))))


def test_unit_coefficient_extraction_retains_the_residual_dot_product() -> None:
    original = DotProduct(Vector.from_values((3, 11, 5)), Vector.from_values((8, 3, 4)))
    candidates = rewrites(original, UnitCoefficientExtractionRule())
    assert len(candidates) == 3
    assert any(render(candidate) == "5 + [3 11 5] · [8 3 3]" for candidate in candidates)
    assert all(expression_value(candidate) == expression_value(original) for candidate in candidates)


def test_ones_reduction_marks_the_complete_pairing_and_sum_as_one_change_class() -> None:
    ones = Vector.from_values((1, 1, 1))
    values = Vector.from_values((8, 11, 5))
    expressions = (
        DotProduct(values, ones),
        DotProduct(ones, values),
        Product(IntegerLiteral(2), DotProduct(values, ones)),
    )

    for expression in expressions:
        applications = tuple(applications_for(
            expression,
            RewriteCatalogue((OnesVectorReductionRule(),)),
        ))
        assert len(applications) == 1
        application = applications[0]
        assert isinstance(application.footprint, BroadFootprint)
        assert application.footprint.source == ExpressionAddress(())
        assert application.footprint.result == ExpressionAddress(())
        assert application.footprint.rationale.strip()
        assert expression_value(application.before_expression) == expression_value(application.after_expression)
        if isinstance(expression, Product):
            assert application.path == (1,)
        else:
            assert application.path == ()


def test_ones_reduction_is_an_explicit_rule() -> None:
    original = DotProduct(Vector.from_values((8, 11, 5)), Vector.from_values((1, 1, 1)))
    candidates = rewrites(original, OnesVectorReductionRule())
    assert len(candidates) == 1
    assert render(candidates[0]) == "8 + 11 + 5"
    assert expression_value(candidates[0]) == 24


def test_constant_coefficient_block_split_exposes_independent_subproblems() -> None:
    original = DotProduct(
        Vector.from_values((1, 2, 3, 6, 7, 8)),
        Vector.from_values((4, 4, 4, 7, 7, 7)),
    )
    candidates = rewrites(original, ConstantCoefficientBlockSplitRule())
    assert len(candidates) == 1
    assert render(candidates[0]) == "[1 2 3] · [4 4 4] + ([1 2 3] + 5 × [1 1 1]) · [7 7 7]"
    from gorith_rex.rules.witnesses import ConstantCoefficientBlockSplitWitness
    application = tuple(applications_for(
        original, RewriteCatalogue((ConstantCoefficientBlockSplitRule(),)),
    ))[0]
    assert isinstance(application.witness, ConstantCoefficientBlockSplitWitness)
    assert application.witness.weight_offsets == (0, 5)
    assert expression_value(candidates[0]) == 171
    from gorith_rex.evaluation import EvaluationPlan
    evaluation = EvaluationPlan.from_expression(candidates[0])
    assert len(evaluation.tasks) == 2
    assert evaluation.result == 171


def test_unit_extraction_transposition_gcd_and_ones_reduce_compositionally() -> None:
    from gorith_rex.evaluation import EvaluationPlan, render_evaluation_plan
    from gorith_rex.rules.witnesses import UnitCoefficientExtractionWitness

    original = DotProduct(
        Vector.from_values((3, 11, 5)),
        Vector.from_values((8, 3, 4)),
    )
    extraction = next(
        application
        for application in applications_for(original, RewriteCatalogue((UnitCoefficientExtractionRule(),)))
        if isinstance(application.witness, UnitCoefficientExtractionWitness)
        and application.witness.axis.value == 2
    )
    transposed = next(
        application
        for application in applications_for(extraction.after_expression, RewriteCatalogue((LocalFactorTranspositionRule(),)))
        if application.path == (1,)
        and isinstance(application.witness, FactorTranspositionWitness)
        and application.witness.axes[0].value == 0
    )
    extracted = next(
        application
        for application in applications_for(transposed.after_expression, RewriteCatalogue((GcdExtractionRule(),)))
        if application.path == (1,)
    )
    reduced = next(
        application
        for application in applications_for(extracted.after_expression, RewriteCatalogue((OnesVectorReductionRule(),)))
        if application.path == (1, 1)
    )

    assert expression_value(reduced.after_expression) == 77
    assert render(reduced.after_expression) == "5 + 3 × (8 + 11 + 5)"
    evaluation = EvaluationPlan.from_expression(reduced.after_expression)
    assert evaluation.result == 77
    rendered = render_evaluation_plan(evaluation)
    assert "Pending operations: 5 + 3 × □t1" in rendered
    assert "Focus t1: 8 + 11 + 5" in rendered
    assert "Pending operations: 5 + 3 × 24" in rendered


def test_ones_reduction_preserves_shifted_vector_syntax() -> None:
    from gorith_rex.domain import ShiftedVector, VectorSum

    shifted = ShiftedVector(Vector.from_values((1, 2, 3)), 5)
    original = DotProduct(Vector.from_values((1, 1, 1)), shifted)
    reduced = rewrites(original, OnesVectorReductionRule())
    assert len(reduced) == 1
    assert isinstance(reduced[0], VectorSum)
    assert reduced[0].vector == shifted
    assert expression_value(reduced[0]) == 21
    application = tuple(applications_for(
        original, RewriteCatalogue((OnesVectorReductionRule(),)),
    ))[0]
    assert isinstance(application.footprint, BroadFootprint)
    assert application.footprint.source == ExpressionAddress(())
    assert application.footprint.result == ExpressionAddress(())


def test_block_split_composes_with_an_existing_vector_offset() -> None:
    from gorith_rex.domain import ShiftedVector

    original = DotProduct(
        ShiftedVector(Vector.from_values((1, 2, 3, 6, 7, 8)), 2),
        Vector.from_values((4, 4, 4, 7, 7, 7)),
    )
    split = rewrites(original, ConstantCoefficientBlockSplitRule())
    assert len(split) == 1
    assert expression_value(split[0]) == expression_value(original)
    assert "7 × [1 1 1]" in render(split[0])


def test_gcd_rule_does_not_flatten_an_affine_vector() -> None:
    from gorith_rex.domain import ShiftedVector

    original = DotProduct(
        ShiftedVector(Vector.from_values((2, 4, 6)), 2),
        Vector.from_values((2, 4, 6)),
    )
    assert rewrites(original, GcdExtractionRule()) == ()


def test_equal_coefficient_coalescing_groups_vector_axes_without_flattening() -> None:
    from gorith_rex.rules.witnesses import EqualCoefficientCoalescingWitness

    original = DotProduct(
        Vector.from_values((3, 5, 7, 9)),
        Vector.from_values((8, 11, 8, 4)),
    )
    applications = tuple(applications_for(
        original, RewriteCatalogue((EqualCoefficientCoalescingRule(),)),
    ))
    assert len(applications) == 1
    application = applications[0]
    assert isinstance(application.witness, EqualCoefficientCoalescingWitness)
    assert tuple(axis.value for axis in application.witness.grouped_axes) == (0, 2)
    assert tuple(axis.value for axis in application.witness.remaining_axes) == (1, 3)
    assert render(application.after_expression) == "8 × (3 + 7) + [5 9] · [11 4]"
    assert expression_value(application.after_expression) == 171


def test_uniform_vector_offset_distribution_exposes_a_separate_subproblem() -> None:
    from gorith_rex.domain import ShiftedVector
    from gorith_rex.evaluation import EvaluationPlan, render_evaluation_plan

    original = DotProduct(
        ShiftedVector(Vector.from_values((1, 2, 3)), 5),
        Vector.from_values((7, 7, 7)),
    )
    applications = tuple(applications_for(
        original, RewriteCatalogue((UniformVectorOffsetDistributionRule(),)),
    ))
    assert len(applications) == 1
    application = applications[0]
    assert isinstance(application.witness, UniformVectorOffsetDistributionWitness)
    assert application.witness.offset == 5
    assert application.witness.axes == original.left.axes
    assert render(application.after_expression) == (
        "[1 2 3] · [7 7 7] + 5 × (7 + 7 + 7)"
    )
    assert expression_value(application.after_expression) == 147

    plan = EvaluationPlan.from_expression(application.after_expression)
    assert len(plan.tasks) == 2
    assert plan.result == 147
    rendered = render_evaluation_plan(plan)
    assert "Pending operations: □t1 + 5 × □t2" in rendered
    assert "Focus t1: [ 1  2  3 ]" in rendered
    assert "Focus t2: 7 + 7 + 7" in rendered


def test_uniform_vector_offset_distribution_is_symmetric_in_vector_side() -> None:
    from gorith_rex.domain import ShiftedVector
    from gorith_rex.rules.witnesses import VectorSide

    original = DotProduct(
        Vector.from_values((2, 3, 5)),
        ShiftedVector(Vector.from_values((1, 2, 3)), -4),
    )
    applications = tuple(applications_for(
        original, RewriteCatalogue((UniformVectorOffsetDistributionRule(),)),
    ))
    assert len(applications) == 1
    assert isinstance(applications[0].witness, UniformVectorOffsetDistributionWitness)
    assert applications[0].witness.side is VectorSide.RIGHT
    assert applications[0].witness.offset == -4
    assert expression_value(applications[0].after_expression) == expression_value(original)


def test_triangular_equal_coefficient_blocks_decompose_into_three_tasks() -> None:
    """The two constant-coefficient runs expose the shared triangular subproblems."""
    from gorith_rex.domain import ShiftedVector
    from gorith_rex.evaluation import EvaluationPlan, render_evaluation_plan

    original = DotProduct(
        Vector.from_values((1, 2, 3, 6, 7, 8)),
        Vector.from_values((4, 4, 4, 7, 7, 7)),
    )

    def apply_at(expression: Expression, rule: object, path: tuple[int, ...]) -> Expression:
        application = next(
            candidate
            for candidate in applications_for(expression, RewriteCatalogue((rule,)))  # type: ignore[arg-type]
            if candidate.path == path
        )
        return application.after_expression

    split = apply_at(original, ConstantCoefficientBlockSplitRule(), ())
    assert isinstance(split, Sum)
    assert isinstance(split.terms[1], DotProduct)
    assert isinstance(split.terms[1].left, ShiftedVector)
    assert split.terms[1].left.offset == 5

    distributed = apply_at(split, UniformVectorOffsetDistributionRule(), (1,))
    first_coalesced = apply_at(distributed, EqualCoefficientCoalescingRule(), (0,))
    fully_coalesced = apply_at(first_coalesced, EqualCoefficientCoalescingRule(), (1, 0))
    assert expression_value(fully_coalesced) == 171
    assert render(fully_coalesced) == (
        "4 × (1 + 2 + 3) + (7 × (1 + 2 + 3) + 5 × (7 + 7 + 7))"
    )

    plan = EvaluationPlan.from_expression(fully_coalesced)
    assert len(plan.tasks) == 3
    assert plan.result == 171
    rendered = render_evaluation_plan(plan)
    assert "Pending operations: 4 × □t1 + 7 × □t2 + 5 × □t3" in rendered
    assert "Focus t1: 1 + 2 + 3" in rendered
    assert "Focus t2: 1 + 2 + 3" in rendered
    assert "Focus t3: 7 + 7 + 7" in rendered
    assert "Final value: 171" in rendered


def test_applications_preserve_distinct_witnesses_for_the_same_result() -> None:
    @dataclass(frozen=True)
    class AlternativeWitness:
        rule_id: str
        alternative: int

    @dataclass(frozen=True)
    class TwoDerivations:
        @property
        def rule_id(self) -> str:
            return "two_derivations"

        def candidates(self, expression: Expression):
            from gorith_rex.rules.api import RuleCandidate
            if isinstance(expression, Product):
                result = Product(expression.right, expression.left)
                return (
                    RuleCandidate(result, "first derivation", AlternativeWitness(self.rule_id, 1), footprint=LocalizedFootprint((LocalizedCorrespondence((ExpressionAddress((0,)),), (ExpressionAddress((1,)),)), LocalizedCorrespondence((ExpressionAddress((1,)),), (ExpressionAddress((0,)),))))),
                    RuleCandidate(result, "second derivation", AlternativeWitness(self.rule_id, 2), footprint=LocalizedFootprint((LocalizedCorrespondence((ExpressionAddress((0,)),), (ExpressionAddress((1,)),)), LocalizedCorrespondence((ExpressionAddress((1,)),), (ExpressionAddress((0,)),))))),
                )
            return ()

    applications = tuple(applications_for(
        Product(IntegerLiteral(2), IntegerLiteral(3)), RewriteCatalogue((TwoDerivations(),)),
    ))
    assert len(applications) == 2
    assert {application.witness.alternative for application in applications} == {1, 2}  # type: ignore[union-attr]
