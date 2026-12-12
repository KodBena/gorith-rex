from __future__ import annotations

from dataclasses import dataclass

import pytest

from gorith_rex.domain import AxisId, DotProduct, Expression, IntegerLiteral, Product, ShiftedVector, Sum, Vector, VectorSum, expression_value
from gorith_rex.rules import ConstantCoefficientBlockSplitRule, EqualCoefficientCoalescingRule, GcdExtractionRule, LocalFactorTranspositionRule, RewriteCatalogue, default_catalogue, vector_sum_catalogue
from gorith_rex.rules.api import RuleCandidate, applications_for
from gorith_rex.rules.witnesses import EqualCoefficientCoalescingWitness
from gorith_rex.rules.provenance import (
    BroadFootprint, ExpressionAddress, LocalizedCorrespondence, LocalizedFootprint,
    LocalizedInsertion, LocalizedRemoval, UnlocalizableFootprint, VectorAxisAddress, VectorRole,
    validate_footprint,
)


def test_single_localized_region_uses_stable_axis_identity() -> None:
    source = DotProduct(Vector.from_values((3, 11)), Vector.from_values((8, 3)))
    app = next(applications_for(source, RewriteCatalogue((LocalFactorTranspositionRule(),))))
    assert isinstance(app.footprint, LocalizedFootprint)
    assert app.footprint.regions == (LocalizedCorrespondence(
        (VectorAxisAddress((), VectorRole.LEFT, AxisId(0)), VectorAxisAddress((), VectorRole.RIGHT, AxisId(0))),
        (VectorAxisAddress((), VectorRole.RIGHT, AxisId(0)), VectorAxisAddress((), VectorRole.LEFT, AxisId(0))),
    ),)


def test_multiple_disjoint_regions_from_block_split() -> None:
    source = DotProduct(Vector.from_values((1, 2, 3, 6, 7, 8)), Vector.from_values((4, 4, 4, 7, 7, 7)))
    app = next(applications_for(source, RewriteCatalogue((ConstantCoefficientBlockSplitRule(),))))
    assert isinstance(app.footprint, LocalizedFootprint)
    assert len(app.footprint.regions) == 6
    first, last = app.footprint.regions[0], app.footprint.regions[-1]
    assert isinstance(first, LocalizedCorrespondence) and isinstance(last, LocalizedCorrespondence)
    assert first.sources[0] == VectorAxisAddress((), VectorRole.LEFT, AxisId(0))
    assert first.results[0] == VectorAxisAddress((0,), VectorRole.LEFT, AxisId(0))
    assert last.sources[0] == VectorAxisAddress((), VectorRole.LEFT, AxisId(5))
    assert last.results[0] == VectorAxisAddress((1,), VectorRole.LEFT, AxisId(5))


def test_insertions_and_removals_have_separate_variants() -> None:
    @dataclass(frozen=True)
    class ProductToZeroSum:
        @property
        def rule_id(self) -> str:
            return "product_to_zero_sum"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, Product):
                return ()
            replacement = Sum((IntegerLiteral(expression_value(expression)), IntegerLiteral(0)))
            return (RuleCandidate(
                replacement, "Replace the product with an equal-valued sum plus zero.",
                footprint=LocalizedFootprint((
                    LocalizedRemoval(ExpressionAddress((0,))),
                    LocalizedRemoval(ExpressionAddress((1,))),
                    LocalizedInsertion(ExpressionAddress((0,))),
                    LocalizedInsertion(ExpressionAddress((1,))),
                )),
            ),)

    app = next(applications_for(Product(IntegerLiteral(2), IntegerLiteral(3)), RewriteCatalogue((ProductToZeroSum(),))))
    assert isinstance(app.footprint, LocalizedFootprint)
    assert sum(isinstance(region, LocalizedInsertion) for region in app.footprint.regions) == 2
    assert sum(isinstance(region, LocalizedRemoval) for region in app.footprint.regions) == 2


def test_broad_and_unlocalizable_dispositions_are_explicit() -> None:
    source = Sum((Product(IntegerLiteral(2), IntegerLiteral(4)), Product(IntegerLiteral(6), IntegerLiteral(8))))
    app = next(applications_for(source, RewriteCatalogue((GcdExtractionRule(),))))
    assert isinstance(app.footprint, BroadFootprint)
    assert app.footprint.source == ExpressionAddress(()) and app.footprint.result == ExpressionAddress(())
    assert app.footprint.rationale

    @dataclass(frozen=True)
    class UnknownRule:
        @property
        def rule_id(self) -> str:
            return "unlocalizable_test_rule"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, Product):
                return ()
            return (RuleCandidate(
                Product(expression.right, expression.left), "No internal mapping is asserted.",
                footprint=UnlocalizableFootprint("The rule has no stable localized source/result correspondence."),
            ),)

    unknown = next(applications_for(Product(IntegerLiteral(2), IntegerLiteral(3)), RewriteCatalogue((UnknownRule(),))))
    assert isinstance(unknown.footprint, UnlocalizableFootprint)


def test_stale_expression_address_is_rejected_at_application_boundary() -> None:
    @dataclass(frozen=True)
    class StaleRule:
        @property
        def rule_id(self) -> str:
            return "stale_address_test_rule"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, Product):
                return ()
            return (RuleCandidate(
                Product(expression.right, expression.left), "Stale source path.",
                footprint=LocalizedFootprint((LocalizedCorrespondence((ExpressionAddress((9,)),), (ExpressionAddress((0,)),)),)),
            ),)

    with pytest.raises(ValueError, match="does not exist"):
        tuple(applications_for(Product(IntegerLiteral(2), IntegerLiteral(3)), RewriteCatalogue((StaleRule(),))))


def test_absent_vector_axis_is_rejected_at_application_boundary() -> None:
    @dataclass(frozen=True)
    class StaleAxisRule:
        @property
        def rule_id(self) -> str:
            return "stale_axis_test_rule"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, DotProduct):
                return ()
            axis = AxisId(0)
            replacement = DotProduct(
                expression.left.with_value(axis, expression.right.value_at(axis)),
                expression.right.with_value(axis, expression.left.value_at(axis)),
            )
            return (RuleCandidate(
                replacement, "Stale source axis.",
                footprint=LocalizedFootprint((LocalizedCorrespondence(
                    (VectorAxisAddress((), VectorRole.LEFT, AxisId(99)),),
                    (VectorAxisAddress((), VectorRole.LEFT, axis),),
                ),)),
            ),)

    source = DotProduct(Vector.from_values((2, 3)), Vector.from_values((3, 2)))
    with pytest.raises(ValueError, match="absent AxisId"):
        tuple(applications_for(source, RewriteCatalogue((StaleAxisRule(),))))


def test_every_builtin_rule_supplies_an_explicit_footprint() -> None:
    fixtures: tuple[Expression, ...] = (
        DotProduct(Vector.from_values((2, 4, 6)), Vector.from_values((3, 6, 9))),
        DotProduct(Vector.from_values((1, 2, 3, 6, 7, 8)), Vector.from_values((4, 4, 4, 7, 7, 7))),
        DotProduct(Vector.from_values((5, 7, 11)), Vector.from_values((1, 1, 1))),
        DotProduct(ShiftedVector(Vector.from_values((1, 2, 3)), 5), Vector.from_values((2, 3, 4))),
        VectorSum(Vector.from_values((1, 2, 3))),
        VectorSum(Vector.from_values((1, 3, 5))),
        VectorSum(Vector.from_values((1, 2, 1, 2))),
        VectorSum(Vector.from_values((1, 1, 2))),
    )
    rules = default_catalogue().rules + vector_sum_catalogue().rules
    seen: set[str] = set()
    for rule in rules:
        for fixture in fixtures:
            for application in applications_for(fixture, RewriteCatalogue((rule,))):
                assert isinstance(application.footprint, (LocalizedFootprint, BroadFootprint, UnlocalizableFootprint))
                seen.add(application.rule_id)
    assert seen == {rule.rule_id for rule in rules}


def test_candidate_construction_requires_explicit_footprint() -> None:
    with pytest.raises(TypeError, match="footprint"):
        RuleCandidate(IntegerLiteral(1), "missing footprint")  # type: ignore[call-arg]


def test_result_addresses_are_validated_against_the_after_envelope() -> None:
    @dataclass(frozen=True)
    class StaleResultRule:
        @property
        def rule_id(self) -> str:
            return "stale_result_test_rule"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, Product):
                return ()
            return (RuleCandidate(
                Product(expression.right, expression.left), "Stale result path.",
                footprint=LocalizedFootprint((
                    LocalizedCorrespondence((ExpressionAddress((0,)),), (ExpressionAddress((9,)),)),
                )),
            ),)

    with pytest.raises(ValueError, match="does not exist"):
        tuple(applications_for(Product(IntegerLiteral(2), IntegerLiteral(3)), RewriteCatalogue((StaleResultRule(),))))


def test_wrong_vector_role_is_rejected_at_application_boundary() -> None:
    @dataclass(frozen=True)
    class WrongRoleRule:
        @property
        def rule_id(self) -> str:
            return "wrong_vector_role_test_rule"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, DotProduct):
                return ()
            return (RuleCandidate(
                DotProduct(expression.right, expression.left), "Invalid vector role.",
                footprint=LocalizedFootprint((
                    LocalizedCorrespondence(
                        (VectorAxisAddress((), VectorRole.VECTOR, AxisId(0)),),
                        (VectorAxisAddress((), VectorRole.LEFT, AxisId(0)),),
                    ),
                )),
            ),)

    source = DotProduct(Vector.from_values((2, 3)), Vector.from_values((3, 2)))
    with pytest.raises(ValueError, match="does not resolve to a VectorSum"):
        tuple(applications_for(source, RewriteCatalogue((WrongRoleRule(),))))


def test_overlapping_localized_regions_are_rejected() -> None:
    @dataclass(frozen=True)
    class OverlappingRule:
        @property
        def rule_id(self) -> str:
            return "overlapping_footprint_test_rule"

        def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
            if not isinstance(expression, Product):
                return ()
            return (RuleCandidate(
                Product(expression.right, expression.left), "Overlapping regions.",
                footprint=LocalizedFootprint((
                    LocalizedCorrespondence((ExpressionAddress(()),), (ExpressionAddress(()),)),
                    LocalizedCorrespondence((ExpressionAddress((0,)),), (ExpressionAddress((1,)),)),
                )),
            ),)

    with pytest.raises(ValueError, match="regions overlap"):
        tuple(applications_for(Product(IntegerLiteral(2), IntegerLiteral(3)), RewriteCatalogue((OverlappingRule(),))))


def test_equal_coefficient_dot_product_footprints_only_mark_grouped_axes() -> None:
    source = DotProduct(
        Vector.from_values((2, 3, 5, 7, 11, 13)),
        Vector.from_values((3, 5, 3, 7, 5, 11)),
    )
    applications = tuple(applications_for(
        source, RewriteCatalogue((EqualCoefficientCoalescingRule(),)),
    ))
    assert len(applications) == 2

    grouped_partitions: set[tuple[AxisId, ...]] = set()
    for application in applications:
        witness = application.witness
        assert isinstance(witness, EqualCoefficientCoalescingWitness)
        grouped_partitions.add(witness.grouped_axes)
        assert witness.remaining_axes == tuple(
            axis for axis in source.left.axes if axis not in witness.grouped_axes
        )

        assert isinstance(application.after_subexpression, Sum)
        grouped_product = application.after_subexpression.terms[0]
        assert isinstance(grouped_product, Product)
        assert grouped_product.left == IntegerLiteral(witness.coefficient)
        assert isinstance(grouped_product.right, VectorSum)
        assert grouped_product.right.vector.axes == witness.grouped_axes

        expected_sources = tuple(
            VectorAxisAddress((), role, axis)
            for axis in witness.grouped_axes
            for role in (VectorRole.LEFT, VectorRole.RIGHT)
        )
        expected_results = tuple(
            VectorAxisAddress((0, 1), VectorRole.VECTOR, axis)
            for axis in witness.grouped_axes
        ) + (ExpressionAddress((0, 0)),)
        expected_footprint = LocalizedFootprint((
            LocalizedCorrespondence(expected_sources, expected_results),
        ))
        assert application.footprint == expected_footprint
        validate_footprint(
            application.footprint,
            application.before_subexpression,
            application.after_subexpression,
        )

        region = application.footprint.regions[0]
        assert isinstance(region, LocalizedCorrespondence)
        source_axes = {
            address.axis for address in region.sources
            if isinstance(address, VectorAxisAddress)
        }
        result_axes = {
            address.axis for address in region.results
            if isinstance(address, VectorAxisAddress)
        }
        assert source_axes == set(witness.grouped_axes)
        assert result_axes == set(witness.grouped_axes)
        assert ExpressionAddress((0, 0)) in region.results

        residual = application.after_subexpression.terms[1]
        assert isinstance(residual, DotProduct)
        assert residual.left.axes == witness.remaining_axes
        assert residual.right.axes == witness.remaining_axes
        assert expression_value(application.after_subexpression) == expression_value(source)

    assert grouped_partitions == {
        (AxisId(0), AxisId(2)),
        (AxisId(1), AxisId(4)),
    }


def test_equal_coefficient_dot_product_footprint_handles_product_replacement() -> None:
    source = DotProduct(
        Vector.from_values((2, 5)),
        Vector.from_values((7, 7)),
    )
    application = next(applications_for(
        source, RewriteCatalogue((EqualCoefficientCoalescingRule(),)),
    ))
    witness = application.witness
    assert isinstance(witness, EqualCoefficientCoalescingWitness)
    assert witness.grouped_axes == (AxisId(0), AxisId(1))
    assert witness.remaining_axes == ()
    assert isinstance(application.after_subexpression, Product)
    assert application.after_subexpression.left == IntegerLiteral(7)
    assert isinstance(application.after_subexpression.right, VectorSum)
    assert application.after_subexpression.right.vector.axes == witness.grouped_axes

    expected_sources = tuple(
        VectorAxisAddress((), role, axis)
        for axis in witness.grouped_axes
        for role in (VectorRole.LEFT, VectorRole.RIGHT)
    )
    expected_results = tuple(
        VectorAxisAddress((1,), VectorRole.VECTOR, axis)
        for axis in witness.grouped_axes
    ) + (ExpressionAddress((0,)),)
    assert application.footprint == LocalizedFootprint((
        LocalizedCorrespondence(expected_sources, expected_results),
    ))
    validate_footprint(
        application.footprint,
        application.before_subexpression,
        application.after_subexpression,
    )
    assert expression_value(application.after_subexpression) == expression_value(source)


def test_equal_coefficient_dot_product_footprint_preserves_shifted_right_offset() -> None:
    shifted_right = ShiftedVector(Vector.from_values((1, 3, 1, 5, 3, 9)), 2)
    source = DotProduct(
        Vector.from_values((2, 3, 5, 7, 11, 13)),
        shifted_right,
    )
    application = next(
        candidate
        for candidate in applications_for(
            source, RewriteCatalogue((EqualCoefficientCoalescingRule(),)),
        )
        if isinstance(candidate.witness, EqualCoefficientCoalescingWitness)
        and candidate.witness.coefficient == 3
    )
    witness = application.witness
    assert isinstance(witness, EqualCoefficientCoalescingWitness)
    assert witness.grouped_axes == (AxisId(0), AxisId(2))
    assert witness.remaining_axes == (
        AxisId(1), AxisId(3), AxisId(4), AxisId(5),
    )
    assert witness.source_right_offset == 2

    assert isinstance(application.after_subexpression, Sum)
    residual = application.after_subexpression.terms[1]
    assert isinstance(residual, DotProduct)
    assert isinstance(residual.right, ShiftedVector)
    assert residual.right.offset == shifted_right.offset
    assert residual.right.axes == witness.remaining_axes

    expected_sources = tuple(
        VectorAxisAddress((), role, axis)
        for axis in witness.grouped_axes
        for role in (VectorRole.LEFT, VectorRole.RIGHT)
    )
    expected_results = tuple(
        VectorAxisAddress((0, 1), VectorRole.VECTOR, axis)
        for axis in witness.grouped_axes
    ) + (ExpressionAddress((0, 0)),)
    assert application.footprint == LocalizedFootprint((
        LocalizedCorrespondence(expected_sources, expected_results),
    ))
    validate_footprint(
        application.footprint,
        application.before_subexpression,
        application.after_subexpression,
    )
    assert expression_value(application.after_subexpression) == expression_value(source)

