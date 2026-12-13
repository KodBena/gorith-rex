from __future__ import annotations

from dataclasses import replace

import pytest

from gorith_rex.strategy_catalogue import _guard_holds

from gorith_rex import (
    AdditionCarryCountGuard,
    AllOfArithmeticGuards,
    SubtractionBorrowCountGuard,
    SignedSubtractionBranch,
    SignedSubtractionBranchGuard,
    ArithmeticDigitPosition,
    ArithmeticDigitWidth,
    AlwaysApplicable,
    ArithmeticBindingName,
    ArithmeticIntegerDomain,
    ArithmeticOperationKind,
    ArithmeticOperandBinding,
    ArithmeticProcedureTemplate,
    ArithmeticProcedureTemplateNode,
    ArithmeticStrategyCatalogue,
    ArithmeticStrategyGenerationComplete,
    ArithmeticStrategyGenerationTruncated,
    ArithmeticStrategyLimits,
    ArithmeticStrategyRejectionReason,
    ArithmeticStrategyRepertoire,
    ArithmeticStrategyRule,
    ArithmeticStrategyRuleId,
    ArithmeticStrategyRuleRef,
    ArithmeticStrategyRuleVersion,
    ArithmeticStrategyTruncationReason,
    ArithmeticStrategyGuard,
    ArithmeticTemplateApply,
    ArithmeticTemplateConstant,
    ArithmeticTemplateOperator,
    ArithmeticSourcePattern,
    BoundOperandReference,
    ExactDivisibilityGuard,
    OperandDigitAtPositionGuard,
    OperandDigitCountGuard,
    OperandDomainGuard,
    OperandParityGuard,
    ArithmeticParity,
    generate_arithmetic_strategy_candidates,
    expression_operations,
    PrimitiveKind,
)


def _rule(
    *,
    rule_id: str = "user.multiply.increment",
    version: int = 1,
    guard: ArithmeticStrategyGuard | None = None,
    result: ArithmeticProcedureTemplateNode | None = None,
) -> ArithmeticStrategyRule:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    if result is None:
        result = ArithmeticTemplateApply(
            ArithmeticTemplateOperator.ADDITION,
            ArithmeticTemplateApply(
                ArithmeticTemplateOperator.MULTIPLICATION,
                BoundOperandReference(left),
                ArithmeticTemplateApply(
                    ArithmeticTemplateOperator.SUBTRACTION,
                    BoundOperandReference(right),
                    ArithmeticTemplateConstant(1),
                ),
            ),
            BoundOperandReference(left),
        )
    return ArithmeticStrategyRule(
        ArithmeticStrategyRuleId(rule_id),
        ArithmeticStrategyRuleVersion(version),
        ArithmeticSourcePattern(ArithmeticOperationKind.MULTIPLICATION, left, right),
        guard if guard is not None else AllOfArithmeticGuards((
            OperandDomainGuard(left, ArithmeticIntegerDomain.NON_NEGATIVE),
            OperandDomainGuard(right, ArithmeticIntegerDomain.POSITIVE),
        )),
        ArithmeticProcedureTemplate(result),
    )


def _repertoire(rule: ArithmeticStrategyRule) -> ArithmeticStrategyRepertoire:
    return ArithmeticStrategyRepertoire((rule.reference,))


def test_user_authored_rule_is_versioned_available_and_exactly_replayable() -> None:
    rule = _rule()
    generation = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
    )

    assert isinstance(generation, ArithmeticStrategyGenerationComplete)
    assert generation.rules_examined == 1
    assert len(generation.candidates) == 1
    witness = generation.candidates[0].witness
    assert witness.rule_reference == ArithmeticStrategyRuleRef(
        ArithmeticStrategyRuleId("user.multiply.increment"),
        ArithmeticStrategyRuleVersion(1),
    )
    assert witness.rule == rule
    assert witness.bindings == (
        ArithmeticOperandBinding(ArithmeticBindingName("left"), 7),
        ArithmeticOperandBinding(ArithmeticBindingName("right"), 8),
    )
    assert witness.result == witness.replay() == 56
    assert witness.operations == expression_operations(witness.expression)
    assert tuple(
        operation.site.expression_path
        for operation in witness.operations
        if operation.kind is PrimitiveKind.ADDITION
    ) == ((1,),)
    assert tuple(operation.operands for operation in witness.operations) == (
        (8, 1),
        (7, 7),
        (49, 7),
    )


def test_repertoire_controls_availability_independently_of_catalogue_semantics() -> None:
    rule = _rule()
    generation = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        ArithmeticStrategyRepertoire(()),
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
    )

    assert isinstance(generation, ArithmeticStrategyGenerationComplete)
    assert generation.candidates == ()


def test_wrong_operation_and_false_typed_guard_do_not_emit_candidates() -> None:
    rule = _rule(guard=OperandDomainGuard(
        ArithmeticBindingName("right"), ArithmeticIntegerDomain.POSITIVE,
    ))
    catalogue = ArithmeticStrategyCatalogue((rule,))
    repertoire = _repertoire(rule)

    wrong_kind = generate_arithmetic_strategy_candidates(
        catalogue, repertoire, ArithmeticOperationKind.ADDITION, 7, 8,
    )
    false_guard = generate_arithmetic_strategy_candidates(
        catalogue, repertoire, ArithmeticOperationKind.MULTIPLICATION, 7, 0,
    )

    assert isinstance(wrong_kind, ArithmeticStrategyGenerationComplete)
    assert isinstance(false_guard, ArithmeticStrategyGenerationComplete)
    assert wrong_kind.candidates == false_guard.candidates == ()


def test_exact_divisibility_guard_is_total_for_zero_divisor() -> None:
    rule = _rule(guard=ExactDivisibilityGuard(
        ArithmeticBindingName("left"), ArithmeticBindingName("right"),
    ))
    generation = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        0,
    )

    assert isinstance(generation, ArithmeticStrategyGenerationComplete)
    assert generation.candidates == ()


def test_template_that_does_not_preserve_source_result_is_rejected_with_reason() -> None:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    wrong = ArithmeticTemplateApply(
        ArithmeticTemplateOperator.SUBTRACTION,
        BoundOperandReference(left),
        BoundOperandReference(right),
    )
    rule = _rule(result=wrong)
    generation = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
    )

    assert isinstance(generation, ArithmeticStrategyGenerationComplete)
    assert generation.candidates == ()
    assert generation.rejected[0].reason is ArithmeticStrategyRejectionReason.RESULT_MISMATCH


def test_template_domain_failure_is_retained_as_a_typed_rejection() -> None:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    divide = ArithmeticTemplateApply(
        ArithmeticTemplateOperator.EXACT_DIVISION,
        BoundOperandReference(left),
        BoundOperandReference(right),
    )
    # The source product is deliberately not equal to this quotient.
    rule = _rule(
        guard=AlwaysApplicable(),
        result=divide,
    )
    generation = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        0,
    )

    assert isinstance(generation, ArithmeticStrategyGenerationComplete)
    assert generation.candidates == ()
    assert generation.rejected
    assert generation.rejected[0].reason is ArithmeticStrategyRejectionReason.TEMPLATE_DOMAIN


def test_execution_witness_cannot_be_cross_wired_to_another_source_pattern() -> None:
    rule = _rule()
    generation = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
    )
    assert isinstance(generation, ArithmeticStrategyGenerationComplete)
    witness = generation.candidates[0].witness

    with pytest.raises(ValueError, match="bindings do not match the rule source pattern"):
        replace(
            witness,
            bindings=(
                ArithmeticOperandBinding(ArithmeticBindingName("other"), 7),
                witness.bindings[1],
            ),
        )

    incompatible_rule = _rule(
        guard=OperandDomainGuard(
            ArithmeticBindingName("right"), ArithmeticIntegerDomain.POSITIVE,
        ),
        result=ArithmeticTemplateConstant(56),
    )
    with pytest.raises(ValueError, match="expression differs from its exact rule template"):
        replace(witness, rule=incompatible_rule)


def test_rule_version_is_part_of_repertoire_identity() -> None:
    rule = _rule(version=2)
    stale_reference = ArithmeticStrategyRuleRef(
        rule.rule_id, ArithmeticStrategyRuleVersion(1),
    )
    with pytest.raises(ValueError, match="unavailable rule/version"):
        generate_arithmetic_strategy_candidates(
            ArithmeticStrategyCatalogue((rule,)),
            ArithmeticStrategyRepertoire((stale_reference,)),
            ArithmeticOperationKind.MULTIPLICATION,
            7,
            8,
        )


def test_rule_and_candidate_budgets_report_explicit_truncation() -> None:
    first = _rule(rule_id="user.multiply.first")
    second = _rule(rule_id="user.multiply.second", version=1)
    catalogue = ArithmeticStrategyCatalogue((first, second))
    repertoire = ArithmeticStrategyRepertoire((first.reference, second.reference))

    rule_limited = generate_arithmetic_strategy_candidates(
        catalogue,
        repertoire,
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
        ArithmeticStrategyLimits(max_rules_examined=1, max_candidates=8),
    )
    candidate_limited = generate_arithmetic_strategy_candidates(
        catalogue,
        repertoire,
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
        ArithmeticStrategyLimits(max_rules_examined=2, max_candidates=1),
    )

    assert isinstance(rule_limited, ArithmeticStrategyGenerationTruncated)
    assert rule_limited.reasons == (ArithmeticStrategyTruncationReason.RULE_LIMIT,)
    assert isinstance(candidate_limited, ArithmeticStrategyGenerationTruncated)
    assert candidate_limited.reasons == (ArithmeticStrategyTruncationReason.CANDIDATE_LIMIT,)



def test_repertoire_availability_order_is_canonical_before_budgeted_generation() -> None:
    first = _rule(rule_id="user.multiply.a")
    second = _rule(rule_id="user.multiply.b")
    catalogue = ArithmeticStrategyCatalogue((second, first))
    first_authored_last = ArithmeticStrategyRepertoire((
        second.reference, first.reference,
    ))
    first_authored_first = ArithmeticStrategyRepertoire((
        first.reference, second.reference,
    ))

    assert first_authored_last.available_rules == (
        first.reference, second.reference,
    )
    assert first_authored_last == first_authored_first

    limits = ArithmeticStrategyLimits(max_rules_examined=1, max_candidates=8)
    reversed_input = generate_arithmetic_strategy_candidates(
        catalogue,
        first_authored_last,
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
        limits,
    )
    ordered_input = generate_arithmetic_strategy_candidates(
        catalogue,
        first_authored_first,
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        8,
        limits,
    )

    assert isinstance(reversed_input, ArithmeticStrategyGenerationTruncated)
    assert isinstance(ordered_input, ArithmeticStrategyGenerationTruncated)
    assert reversed_input == ordered_input
    assert reversed_input.rules_examined == 1
    assert tuple(candidate.witness.rule for candidate in reversed_input.candidates) == (first,)


def test_guard_and_template_references_must_be_bound_by_source_pattern() -> None:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    absent = ArithmeticBindingName("absent")
    with pytest.raises(ValueError, match="unbound names"):
        _rule(guard=OperandParityGuard(absent, ArithmeticParity.EVEN))
    with pytest.raises(ValueError, match="unbound names"):
        _rule(result=BoundOperandReference(absent))


def test_catalogue_and_repertoire_reject_duplicate_rule_identities() -> None:
    rule = _rule()
    with pytest.raises(ValueError, match="duplicate rule identities"):
        ArithmeticStrategyCatalogue((rule, rule))
    with pytest.raises(ValueError, match="duplicate rule references"):
        ArithmeticStrategyRepertoire((rule.reference, rule.reference))



def _addition_rule(guard: ArithmeticStrategyGuard) -> ArithmeticStrategyRule:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    result = ArithmeticTemplateApply(
        ArithmeticTemplateOperator.ADDITION,
        BoundOperandReference(left),
        BoundOperandReference(right),
    )
    return ArithmeticStrategyRule(
        ArithmeticStrategyRuleId("user.addition.feature-guard"),
        ArithmeticStrategyRuleVersion(1),
        ArithmeticSourcePattern(ArithmeticOperationKind.ADDITION, left, right),
        guard,
        ArithmeticProcedureTemplate(result),
    )


def test_arithmetic_digit_width_is_a_bounded_positive_type() -> None:
    assert ArithmeticDigitWidth(1).value == 1
    assert ArithmeticDigitWidth(64).value == 64
    with pytest.raises(ValueError, match="between 1 and 64"):
        ArithmeticDigitWidth(0)
    with pytest.raises(ValueError, match="between 1 and 64"):
        ArithmeticDigitWidth(65)
    with pytest.raises(ValueError, match="between 1 and 64"):
        ArithmeticDigitWidth(True)


def test_digit_count_guard_matches_signed_magnitudes_exhaustively() -> None:
    binding = ArithmeticBindingName("x")
    width = ArithmeticDigitWidth(4)
    for value in range(-9999, 10000):
        expected_digits = len(str(abs(value)))
        matching = OperandDigitCountGuard(binding, expected_digits, width)
        non_matching = OperandDigitCountGuard(
            binding,
            1 if expected_digits != 1 else 2,
            width,
        )
        values = {binding: value}
        assert _guard_holds(matching, values)
        assert not _guard_holds(non_matching, values)

    with pytest.raises(ValueError, match="fit within its declared maximum width"):
        OperandDigitCountGuard(binding, 4, ArithmeticDigitWidth(3))
    over_width = OperandDigitCountGuard(binding, 3, ArithmeticDigitWidth(3))
    assert not _guard_holds(over_width, {binding: 1000})


def test_digit_position_guard_matches_zero_padded_decimal_digits_exhaustively() -> None:
    binding = ArithmeticBindingName("x")
    width = ArithmeticDigitWidth(3)
    for value in range(-999, 1000):
        magnitude = abs(value)
        for position in range(3):
            position_value = ArithmeticDigitPosition(position)
            expected_digit = magnitude // (10 ** position) % 10
            matching = OperandDigitAtPositionGuard(binding, position_value, expected_digit, width)
            non_matching = OperandDigitAtPositionGuard(
                binding, position_value, (expected_digit + 1) % 10, width,
            )
            assert _guard_holds(matching, {binding: value})
            assert not _guard_holds(non_matching, {binding: value})

    padded_zero = OperandDigitAtPositionGuard(
        binding, ArithmeticDigitPosition(2), 0, width,
    )
    assert _guard_holds(padded_zero, {binding: 7})
    with pytest.raises(ValueError, match="within its declared maximum width"):
        OperandDigitAtPositionGuard(
            binding, ArithmeticDigitPosition(2), 0, ArithmeticDigitWidth(2),
        )
    with pytest.raises(ValueError, match="between zero and 63"):
        ArithmeticDigitPosition(64)
    with pytest.raises(ValueError, match="between zero and 63"):
        ArithmeticDigitPosition(-1)
    with pytest.raises(TypeError, match="requires an ArithmeticDigitPosition"):
        OperandDigitAtPositionGuard(binding, 0, 0, width)  # type: ignore[arg-type]
    too_wide = OperandDigitAtPositionGuard(
        binding, ArithmeticDigitPosition(1), 0, ArithmeticDigitWidth(2),
    )
    assert not _guard_holds(too_wide, {binding: 100})


def _reference_decimal_carry_count(left: int, right: int) -> int:
    carry = 0
    count = 0
    while left or right:
        total = left % 10 + right % 10 + carry
        carry = total // 10
        count += carry
        left //= 10
        right //= 10
    return count


def test_addition_carry_count_guard_matches_exhaustive_two_digit_reference() -> None:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    width = ArithmeticDigitWidth(2)
    for left_value in range(100):
        for right_value in range(100):
            expected_count = _reference_decimal_carry_count(left_value, right_value)
            for candidate_count in range(3):
                guard = AdditionCarryCountGuard(left, right, candidate_count, width)
                assert _guard_holds(
                    guard, {left: left_value, right: right_value},
                ) is (candidate_count == expected_count)

    # 6+4 has units total 10 and therefore emits one carry.
    assert _guard_holds(
        AdditionCarryCountGuard(left, right, 1, width),
        {left: 6, right: 4},
    )


def test_carry_guard_is_bounded_non_negative_and_addition_only() -> None:
    left = ArithmeticBindingName("left")
    right = ArithmeticBindingName("right")
    guard = AdditionCarryCountGuard(left, right, 1, ArithmeticDigitWidth(2))
    assert not _guard_holds(guard, {left: -1, right: 11})
    assert not _guard_holds(guard, {left: 100, right: 1})

    multiplication_rule = _rule()
    with pytest.raises(ValueError, match="require an addition source pattern"):
        replace(multiplication_rule, guard=guard)

    with pytest.raises(ValueError, match="within its declared maximum width"):
        OperandDigitAtPositionGuard(
            left, ArithmeticDigitPosition(2), 0, ArithmeticDigitWidth(2),
        )
    with pytest.raises(ValueError, match="between zero and nine"):
        OperandDigitAtPositionGuard(
            left, ArithmeticDigitPosition(0), 10, ArithmeticDigitWidth(2),
        )
    with pytest.raises(ValueError, match="fit within the declared operand width"):
        AdditionCarryCountGuard(left, right, 3, ArithmeticDigitWidth(2))


def _subtraction_rule(
    guard: ArithmeticStrategyGuard,
) -> ArithmeticStrategyRule:
    left = ArithmeticBindingName("minuend")
    right = ArithmeticBindingName("subtrahend")
    result = ArithmeticTemplateApply(
        ArithmeticTemplateOperator.SUBTRACTION,
        BoundOperandReference(left),
        BoundOperandReference(right),
    )
    return ArithmeticStrategyRule(
        ArithmeticStrategyRuleId("user.subtraction.borrow-feature"),
        ArithmeticStrategyRuleVersion(1),
        ArithmeticSourcePattern(ArithmeticOperationKind.SUBTRACTION, left, right),
        guard,
        ArithmeticProcedureTemplate(result),
    )


def _reference_decimal_borrow_count(minuend: int, subtrahend: int) -> int:
    borrow = 0
    count = 0
    while minuend or subtrahend:
        difference = minuend % 10 - subtrahend % 10 - borrow
        borrow = int(difference < 0)
        count += borrow
        minuend //= 10
        subtrahend //= 10
    return count


def test_subtraction_borrow_guard_matches_exhaustive_two_digit_reference() -> None:
    minuend = ArithmeticBindingName("minuend")
    subtrahend = ArithmeticBindingName("subtrahend")
    width = ArithmeticDigitWidth(2)
    for left_value in range(100):
        for right_value in range(left_value + 1):
            expected_count = _reference_decimal_borrow_count(left_value, right_value)
            for candidate_count in range(2):
                guard = SubtractionBorrowCountGuard(
                    minuend, subtrahend, candidate_count, width,
                )
                assert _guard_holds(
                    guard, {minuend: left_value, subtrahend: right_value},
                ) is (candidate_count == expected_count)


def test_subtraction_borrow_guard_enforces_domain_width_and_source_shape() -> None:
    minuend = ArithmeticBindingName("minuend")
    subtrahend = ArithmeticBindingName("subtrahend")
    guard = SubtractionBorrowCountGuard(
        minuend, subtrahend, 1, ArithmeticDigitWidth(2),
    )
    assert not _guard_holds(guard, {minuend: -1, subtrahend: 0})
    assert not _guard_holds(guard, {minuend: 3, subtrahend: 4})
    assert not _guard_holds(guard, {minuend: 100, subtrahend: 1})

    matching_bindings_rule = _subtraction_rule(AlwaysApplicable())
    multiplication_source = ArithmeticSourcePattern(
        ArithmeticOperationKind.MULTIPLICATION, minuend, subtrahend,
    )
    with pytest.raises(ValueError, match="require a subtraction source pattern"):
        replace(matching_bindings_rule, source_pattern=multiplication_source, guard=guard)

    addition_source = ArithmeticSourcePattern(
        ArithmeticOperationKind.ADDITION, minuend, subtrahend,
    )
    with pytest.raises(ValueError, match="require a subtraction source pattern"):
        replace(matching_bindings_rule, source_pattern=addition_source, guard=guard)

    with pytest.raises(ValueError, match="less than the declared operand width"):
        SubtractionBorrowCountGuard(
            minuend, subtrahend, 2, ArithmeticDigitWidth(2),
        )
    with pytest.raises(ValueError, match="distinct source bindings"):
        SubtractionBorrowCountGuard(
            minuend, minuend, 0, ArithmeticDigitWidth(2),
        )

    rule = _subtraction_rule(guard)
    reversed_guard = SubtractionBorrowCountGuard(
        subtrahend, minuend, 0, ArithmeticDigitWidth(2),
    )
    with pytest.raises(ValueError, match="match ordered source operands"):
        replace(rule, guard=reversed_guard)

    nested_rule = _subtraction_rule(AllOfArithmeticGuards((
        guard, AlwaysApplicable(),
    )))
    assert nested_rule.source_pattern.operation is ArithmeticOperationKind.SUBTRACTION


def test_subtraction_source_pattern_generates_exact_replayable_candidate() -> None:
    minuend = ArithmeticBindingName("minuend")
    subtrahend = ArithmeticBindingName("subtrahend")
    guard = SubtractionBorrowCountGuard(
        minuend, subtrahend, 3, ArithmeticDigitWidth(4),
    )
    rule = _subtraction_rule(guard)
    generated = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.SUBTRACTION,
        1000,
        1,
    )
    assert isinstance(generated, ArithmeticStrategyGenerationComplete)
    assert len(generated.candidates) == 1
    witness = generated.candidates[0].witness
    assert witness.result == 999
    assert witness.replay() == 999
    assert len(witness.operations) == 1
    assert witness.operations[0].kind is PrimitiveKind.SUBTRACTION
    assert witness.operations[0].operands == (1000, 1)

    refused = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.SUBTRACTION,
        1,
        1000,
    )
    assert isinstance(refused, ArithmeticStrategyGenerationComplete)
    assert refused.candidates == ()


def test_feature_guards_are_integrated_through_candidate_generation() -> None:
    left = ArithmeticBindingName("left")
    rule = _addition_rule(OperandDigitAtPositionGuard(
        left, ArithmeticDigitPosition(0), 6, ArithmeticDigitWidth(2),
    ))
    generated = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.ADDITION,
        16,
        5,
    )
    assert isinstance(generated, ArithmeticStrategyGenerationComplete)
    assert len(generated.candidates) == 1
    assert generated.candidates[0].witness.replay() == 21



def test_signed_subtraction_branch_guard_matches_exhaustive_small_domain() -> None:
    minuend = ArithmeticBindingName("minuend")
    subtrahend = ArithmeticBindingName("subtrahend")
    addition_guard = SignedSubtractionBranchGuard(
        minuend,
        subtrahend,
        SignedSubtractionBranch.MAGNITUDE_ADDITION,
        ArithmeticDigitWidth(2),
    )
    difference_guard = SignedSubtractionBranchGuard(
        minuend,
        subtrahend,
        SignedSubtractionBranch.MAGNITUDE_DIFFERENCE,
        ArithmeticDigitWidth(2),
    )
    for left_value in range(-12, 13):
        for right_value in range(-12, 13):
            opposite_nonzero_signs = (
                (left_value < 0 < right_value)
                or (right_value < 0 < left_value)
            )
            values = {minuend: left_value, subtrahend: right_value}
            assert _guard_holds(addition_guard, values) is opposite_nonzero_signs
            assert _guard_holds(difference_guard, values) is not opposite_nonzero_signs


def test_signed_subtraction_branch_guard_enforces_width_and_source_identity() -> None:
    minuend = ArithmeticBindingName("minuend")
    subtrahend = ArithmeticBindingName("subtrahend")
    guard = SignedSubtractionBranchGuard(
        minuend,
        subtrahend,
        SignedSubtractionBranch.MAGNITUDE_ADDITION,
        ArithmeticDigitWidth(2),
    )
    assert not _guard_holds(guard, {minuend: -100, subtrahend: 1})
    assert not _guard_holds(guard, {minuend: 1, subtrahend: -100})

    subtraction_rule = _subtraction_rule(guard)
    nested_rule = _subtraction_rule(AllOfArithmeticGuards((
        AlwaysApplicable(), guard,
    )))
    assert nested_rule.source_pattern.operation is ArithmeticOperationKind.SUBTRACTION

    wrong_order = SignedSubtractionBranchGuard(
        subtrahend,
        minuend,
        SignedSubtractionBranch.MAGNITUDE_ADDITION,
        ArithmeticDigitWidth(2),
    )
    with pytest.raises(ValueError, match="match ordered source operands"):
        replace(subtraction_rule, guard=wrong_order)

    addition_source = ArithmeticSourcePattern(
        ArithmeticOperationKind.ADDITION, minuend, subtrahend,
    )
    with pytest.raises(ValueError, match="require a subtraction source pattern"):
        replace(subtraction_rule, source_pattern=addition_source)

    with pytest.raises(ValueError, match="distinct source bindings"):
        SignedSubtractionBranchGuard(
            minuend,
            minuend,
            SignedSubtractionBranch.MAGNITUDE_ADDITION,
            ArithmeticDigitWidth(2),
        )


def test_signed_subtraction_branch_guard_is_an_admission_feature_not_a_procedure() -> None:
    minuend = ArithmeticBindingName("minuend")
    subtrahend = ArithmeticBindingName("subtrahend")
    guard = SignedSubtractionBranchGuard(
        minuend,
        subtrahend,
        SignedSubtractionBranch.MAGNITUDE_ADDITION,
        ArithmeticDigitWidth(2),
    )
    rule = _subtraction_rule(guard)
    generated = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.SUBTRACTION,
        -37,
        58,
    )
    assert isinstance(generated, ArithmeticStrategyGenerationComplete)
    assert len(generated.candidates) == 1
    witness = generated.candidates[0].witness
    assert witness.replay() == -95
    assert tuple(operation.kind for operation in witness.operations) == (
        PrimitiveKind.SUBTRACTION,
    )
    refused = generate_arithmetic_strategy_candidates(
        ArithmeticStrategyCatalogue((rule,)),
        _repertoire(rule),
        ArithmeticOperationKind.SUBTRACTION,
        37,
        58,
    )
    assert isinstance(refused, ArithmeticStrategyGenerationComplete)
    assert refused.candidates == ()
