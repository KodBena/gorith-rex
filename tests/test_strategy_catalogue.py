from __future__ import annotations

from dataclasses import replace

import pytest

from gorith_rex import (
    AllOfArithmeticGuards,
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
