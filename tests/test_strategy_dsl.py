from __future__ import annotations

import pytest

from gorith_rex import (
    AdditionCarryCountGuard,
    AllOfArithmeticGuards,
    ArithmeticIntegerDomain,
    ArithmeticOperationKind,
    ArithmeticParity,
    ArithmeticStrategyDocument,
    ArithmeticStrategyDslError,
    ArithmeticStrategyGenerationComplete,
    ArithmeticTemplateApply,
    ArithmeticTemplateDecimalShift,
    ArithmeticTemplateOperator,
    PrimitiveKind,
    ExactDivisibilityGuard,
    OperandDigitAtPositionGuard,
    OperandDigitCountGuard,
    OperandDomainGuard,
    OperandParityGuard,
    SubtractionBorrowCountGuard,
    SignedSubtractionBranch,
    SignedSubtractionBranchGuard,
    generate_arithmetic_strategy_candidates,
    parse_arithmetic_strategy_toml,
)


_DOCUMENT = """
format_version = 1

[[rules]]
id = "user.addition.mixed-template"
version = 1
operation = "addition"
left_binding = "left"
right_binding = "right"
guard = { kind = "all_of", guards = [
  { kind = "always" },
  { kind = "domain", binding = "left", domain = "non_negative" },
  { kind = "parity", binding = "left", parity = "even" },
  { kind = "digit_count", binding = "left", expected_digits = 2, max_operand_digits = 2 },
  { kind = "digit_at_position", binding = "left", position = 1, expected_digit = 1, max_operand_digits = 2 },
  { kind = "addition_carry_count", left_binding = "left", right_binding = "right", expected_carries = 1, max_operand_digits = 2 },
  { kind = "exact_divisibility", dividend_binding = "left", divisor_binding = "right" }
] }
procedure = { kind = "apply", operator = "exact_division", left = { kind = "apply", operator = "addition", left = { kind = "apply", operator = "multiplication", left = { kind = "binding", name = "left" }, right = { kind = "binding", name = "right" } }, right = { kind = "constant", value = 4 } }, right = { kind = "constant", value = 2 } }

[[rules]]
id = "user.subtraction.borrow-chain"
version = 2
operation = "subtraction"
left_binding = "minuend"
right_binding = "subtrahend"
guard = { kind = "subtraction_borrow_count", minuend_binding = "minuend", subtrahend_binding = "subtrahend", expected_borrows = 3, max_operand_digits = 4 }
procedure = { kind = "apply", operator = "subtraction", left = { kind = "binding", name = "minuend" }, right = { kind = "binding", name = "subtrahend" } }

[repertoire]
available = [
  { id = "user.subtraction.borrow-chain", version = 2 },
  { id = "user.addition.mixed-template", version = 1 },
]
"""


def test_bounded_toml_parser_elaborates_closed_catalogue_and_repertoire() -> None:
    document = parse_arithmetic_strategy_toml(_DOCUMENT)
    assert isinstance(document, ArithmeticStrategyDocument)
    assert len(document.catalogue.rules) == 2
    assert tuple(
        reference.rule_id.value for reference in document.repertoire.available_rules
    ) == (
        "user.addition.mixed-template",
        "user.subtraction.borrow-chain",
    )
    addition = document.catalogue.resolve(document.repertoire.available_rules[0])
    assert isinstance(addition.guard, AllOfArithmeticGuards)
    assert isinstance(addition.guard.guards[1], OperandDomainGuard)
    assert addition.guard.guards[1].domain is ArithmeticIntegerDomain.NON_NEGATIVE
    assert isinstance(addition.guard.guards[2], OperandParityGuard)
    assert addition.guard.guards[2].parity is ArithmeticParity.EVEN
    assert isinstance(addition.guard.guards[3], OperandDigitCountGuard)
    assert isinstance(addition.guard.guards[4], OperandDigitAtPositionGuard)
    assert isinstance(addition.guard.guards[5], AdditionCarryCountGuard)
    assert isinstance(addition.guard.guards[6], ExactDivisibilityGuard)
    assert addition.procedure.result.operator is ArithmeticTemplateOperator.EXACT_DIVISION
    assert addition.procedure.result.left.operator is ArithmeticTemplateOperator.ADDITION
    assert addition.procedure.result.left.left.operator is ArithmeticTemplateOperator.MULTIPLICATION

    subtraction = document.catalogue.resolve(document.repertoire.available_rules[1])
    assert isinstance(subtraction.guard, SubtractionBorrowCountGuard)

    addition_generation = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.ADDITION,
        18,
        2,
    )
    assert isinstance(addition_generation, ArithmeticStrategyGenerationComplete)
    assert len(addition_generation.candidates) == 1
    assert addition_generation.candidates[0].witness.replay() == 20

    subtraction_generation = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.SUBTRACTION,
        1000,
        1,
    )
    assert isinstance(subtraction_generation, ArithmeticStrategyGenerationComplete)
    assert len(subtraction_generation.candidates) == 1
    assert subtraction_generation.candidates[0].witness.replay() == 999


def test_toml_parser_accepts_utf8_bytes_and_refuses_invalid_utf8() -> None:
    parsed = parse_arithmetic_strategy_toml(_DOCUMENT.encode("utf-8"))
    assert parsed.catalogue.rules
    with pytest.raises(ArithmeticStrategyDslError, match="valid UTF-8"):
        parse_arithmetic_strategy_toml(b"\xff")


def test_toml_parser_rejects_malformed_or_unsupported_documents() -> None:
    with pytest.raises(ArithmeticStrategyDslError, match="invalid or over-nested strategy TOML"):
        parse_arithmetic_strategy_toml("format_version = [")
    with pytest.raises(ArithmeticStrategyDslError, match="unsupported strategy document format version"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace("format_version = 1", "format_version = 4"))
    with pytest.raises(ArithmeticStrategyDslError, match="unsupported fields"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace(
            "format_version = 1", 'format_version = 1\nexecute = "not-allowed"',
        ))
    with pytest.raises(ArithmeticStrategyDslError, match="kind 'python' is unsupported"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace(
            'kind = "always"', 'kind = "python"',
        ))
    with pytest.raises(ArithmeticStrategyDslError, match="operator 'power' is unsupported"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace(
            'operator = "multiplication"', 'operator = "power"',
        ))


def test_toml_parser_rejects_unavailable_rule_versions_and_unknown_fields() -> None:
    with pytest.raises(ArithmeticStrategyDslError, match="unavailable rule/version"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace(
            'id = "user.subtraction.borrow-chain", version = 2',
            'id = "user.subtraction.missing", version = 2',
        ))
    with pytest.raises(ArithmeticStrategyDslError, match="unsupported fields"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace(
            'kind = "always"', 'kind = "always", callback = "no"',
        ))


def test_toml_parser_enforces_byte_and_nesting_budgets() -> None:
    oversized = _DOCUMENT + ("#" + ("x" * (64 * 1024)))
    with pytest.raises(ArithmeticStrategyDslError, match="65536-byte"):
        parse_arithmetic_strategy_toml(oversized)

    nested_guard = '{ kind = "always" }'
    for _ in range(17):
        nested_guard = f'{{ kind = "all_of", guards = [{nested_guard}] }}'
    nested_document = f"""
format_version = 1
[[rules]]
id = "user.bounded.depth"
version = 1
operation = "addition"
left_binding = "left"
right_binding = "right"
guard = {nested_guard}
procedure = {{ kind = "binding", name = "left" }}
[repertoire]
available = [{{ id = "user.bounded.depth", version = 1 }}]
"""
    with pytest.raises(ArithmeticStrategyDslError, match="maximum nesting depth of 16"):
        parse_arithmetic_strategy_toml(nested_document)


def test_toml_parser_refuses_boolean_and_out_of_range_numeric_fields() -> None:
    with pytest.raises(ArithmeticStrategyDslError, match="expected_borrows must be an integer"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace(
            "expected_borrows = 3", "expected_borrows = true",
        ))
    with pytest.raises(ArithmeticStrategyDslError, match="expected_digit must be an integer"):
        parse_arithmetic_strategy_toml(_DOCUMENT.replace(
            "expected_digit = 1", "expected_digit = 10",
        ))


_COMPENSATION_DOCUMENT = """
format_version = 1

[[rules]]
id = "user.addition.make-next-ten"
version = 1
operation = "addition"
left_binding = "left"
right_binding = "right"
guard = { kind = "all_of", guards = [
  { kind = "digit_count", binding = "left", expected_digits = 2, max_operand_digits = 2 },
  { kind = "digit_at_position", binding = "left", position = 0, expected_digit = 9, max_operand_digits = 2 },
  { kind = "digit_count", binding = "right", expected_digits = 2, max_operand_digits = 2 },
  { kind = "domain", binding = "right", domain = "positive" }
] }
procedure = { kind = "apply", operator = "addition", left = { kind = "apply", operator = "addition", left = { kind = "binding", name = "left" }, right = { kind = "constant", value = 1 } }, right = { kind = "apply", operator = "subtraction", left = { kind = "binding", name = "right" }, right = { kind = "constant", value = 1 } } }

[repertoire]
available = [{ id = "user.addition.make-next-ten", version = 1 }]
"""


def test_bounded_compensation_rule_replays_each_adjustment_operation() -> None:
    document = parse_arithmetic_strategy_toml(_COMPENSATION_DOCUMENT)
    generated = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.ADDITION,
        39,
        28,
    )
    assert isinstance(generated, ArithmeticStrategyGenerationComplete)
    assert len(generated.candidates) == 1
    witness = generated.candidates[0].witness
    assert witness.result == witness.replay() == 67
    assert tuple(operation.kind.value for operation in witness.operations) == (
        "addition", "subtraction", "addition",
    )
    assert tuple(operation.operands for operation in witness.operations) == (
        (39, 1),
        (28, 1),
        (40, 27),
    )

    refused_zero = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.ADDITION,
        39,
        0,
    )
    assert isinstance(refused_zero, ArithmeticStrategyGenerationComplete)
    assert refused_zero.candidates == ()

    refused_wrong_place = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.ADDITION,
        38,
        28,
    )
    assert isinstance(refused_wrong_place, ArithmeticStrategyGenerationComplete)
    assert refused_wrong_place.candidates == ()



_SIGNED_SUBTRACTION_V2_DOCUMENT = """
format_version = 2

[[rules]]
id = "user.subtraction.signed-add-magnitudes"
version = 1
operation = "subtraction"
left_binding = "minuend"
right_binding = "subtrahend"
guard = { kind = "signed_subtraction_branch", minuend_binding = "minuend", subtrahend_binding = "subtrahend", expected_branch = "magnitude_addition", max_operand_digits = 2 }
procedure = { kind = "apply", operator = "subtraction", left = { kind = "binding", name = "minuend" }, right = { kind = "binding", name = "subtrahend" } }

[[rules]]
id = "user.subtraction.signed-subtract-magnitudes"
version = 1
operation = "subtraction"
left_binding = "minuend"
right_binding = "subtrahend"
guard = { kind = "signed_subtraction_branch", minuend_binding = "minuend", subtrahend_binding = "subtrahend", expected_branch = "magnitude_difference", max_operand_digits = 2 }
procedure = { kind = "apply", operator = "subtraction", left = { kind = "binding", name = "minuend" }, right = { kind = "binding", name = "subtrahend" } }

[repertoire]
available = [
  { id = "user.subtraction.signed-add-magnitudes", version = 1 },
  { id = "user.subtraction.signed-subtract-magnitudes", version = 1 },
]
"""


def test_format_v2_parses_and_elaborates_signed_subtraction_branches() -> None:
    document = parse_arithmetic_strategy_toml(_SIGNED_SUBTRACTION_V2_DOCUMENT)
    addition_rule = document.catalogue.resolve(document.repertoire.available_rules[0])
    difference_rule = document.catalogue.resolve(document.repertoire.available_rules[1])
    assert isinstance(addition_rule.guard, SignedSubtractionBranchGuard)
    assert addition_rule.guard.expected_branch is SignedSubtractionBranch.MAGNITUDE_ADDITION
    assert isinstance(difference_rule.guard, SignedSubtractionBranchGuard)
    assert difference_rule.guard.expected_branch is SignedSubtractionBranch.MAGNITUDE_DIFFERENCE

    addition = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.SUBTRACTION,
        -37,
        58,
    )
    assert isinstance(addition, ArithmeticStrategyGenerationComplete)
    assert len(addition.candidates) == 1
    assert addition.candidates[0].witness.replay() == -95

    opposite_order = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.SUBTRACTION,
        37,
        -58,
    )
    assert isinstance(opposite_order, ArithmeticStrategyGenerationComplete)
    assert len(opposite_order.candidates) == 1
    assert opposite_order.candidates[0].witness.replay() == 95

    difference = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.SUBTRACTION,
        37,
        58,
    )
    assert isinstance(difference, ArithmeticStrategyGenerationComplete)
    assert len(difference.candidates) == 1
    assert difference.candidates[0].witness.replay() == -21


def test_format_v1_refuses_signed_subtraction_branch_guard() -> None:
    v1_document = _SIGNED_SUBTRACTION_V2_DOCUMENT.replace("format_version = 2", "format_version = 1")
    with pytest.raises(ArithmeticStrategyDslError, match="requires format_version 2"):
        parse_arithmetic_strategy_toml(v1_document)



_DECIMAL_SHIFT_V3_DOCUMENT = """
format_version = 3

[[rules]]
id = "user.multiplication.decimal-shift-twenty"
version = 1
operation = "multiplication"
left_binding = "factor"
right_binding = "multiplier"
guard = { kind = "all_of", guards = [
  { kind = "domain", binding = "multiplier", domain = "non_negative" },
  { kind = "digit_count", binding = "multiplier", expected_digits = 2, max_operand_digits = 2 },
  { kind = "digit_at_position", binding = "multiplier", position = 1, expected_digit = 2, max_operand_digits = 2 },
  { kind = "digit_at_position", binding = "multiplier", position = 0, expected_digit = 0, max_operand_digits = 2 }
] }
procedure = { kind = "decimal_shift", places = 1, operand = { kind = "apply", operator = "multiplication", left = { kind = "binding", name = "factor" }, right = { kind = "constant", value = 2 } } }

[repertoire]
available = [
  { id = "user.multiplication.decimal-shift-twenty", version = 1 },
]
"""


def test_format_v3_parses_and_replays_a_bounded_decimal_shift_procedure() -> None:
    document = parse_arithmetic_strategy_toml(_DECIMAL_SHIFT_V3_DOCUMENT)
    rule = document.catalogue.resolve(document.repertoire.available_rules[0])
    assert isinstance(rule.procedure.result, ArithmeticTemplateDecimalShift)
    assert rule.procedure.result.places.value == 1
    assert isinstance(rule.procedure.result.operand, ArithmeticTemplateApply)
    assert rule.procedure.result.operand.operator is ArithmeticTemplateOperator.MULTIPLICATION

    generated = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.MULTIPLICATION,
        -7,
        20,
    )
    assert isinstance(generated, ArithmeticStrategyGenerationComplete)
    assert len(generated.candidates) == 1
    witness = generated.candidates[0].witness
    assert witness.result == witness.replay() == -140
    assert tuple(operation.kind for operation in witness.operations) == (
        PrimitiveKind.MULTIPLICATION,
        PrimitiveKind.DECIMAL_SHIFT,
    )
    assert tuple(operation.operands for operation in witness.operations) == (
        (-7, 2),
        (-14, 1),
    )

    refused = generate_arithmetic_strategy_candidates(
        document.catalogue,
        document.repertoire,
        ArithmeticOperationKind.MULTIPLICATION,
        7,
        21,
    )
    assert isinstance(refused, ArithmeticStrategyGenerationComplete)
    assert refused.candidates == ()


@pytest.mark.parametrize("legacy_version", (1, 2))
def test_legacy_dsl_versions_refuse_decimal_shift_template_nodes(legacy_version: int) -> None:
    legacy_document = _DECIMAL_SHIFT_V3_DOCUMENT.replace(
        "format_version = 3",
        f"format_version = {legacy_version}",
    )
    with pytest.raises(ArithmeticStrategyDslError, match="requires format_version 3"):
        parse_arithmetic_strategy_toml(legacy_document)
