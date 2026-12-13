"""Bounded TOML syntax and elaboration for user-authored arithmetic strategies.

The parser accepts only the versioned closed algebra from strategy_catalogue.
It never evaluates source fragments or constructs host-language callbacks.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass

from .decimal_shift import DecimalShiftPlaces
from .fluency import SignedSubtractionBranch
from .strategy_catalogue import (
    AdditionCarryCountGuard,
    AllOfArithmeticGuards,
    AlwaysApplicable,
    ArithmeticBindingName,
    ArithmeticDigitPosition,
    ArithmeticDigitWidth,
    ArithmeticIntegerDomain,
    ArithmeticOperationKind,
    ArithmeticProcedureTemplate,
    ArithmeticProcedureTemplateNode,
    ArithmeticSourcePattern,
    ArithmeticStrategyCatalogue,
    ArithmeticStrategyGuard,
    ArithmeticStrategyRepertoire,
    ArithmeticStrategyRule,
    ArithmeticStrategyRuleId,
    ArithmeticStrategyRuleRef,
    ArithmeticStrategyRuleVersion,
    ArithmeticTemplateApply,
    ArithmeticTemplateConstant,
    ArithmeticTemplateDecimalShift,
    ArithmeticTemplateOperator,
    BoundOperandReference,
    ExactDivisibilityGuard,
    OperandDigitAtPositionGuard,
    OperandDigitCountGuard,
    OperandDomainGuard,
    OperandParityGuard,
    ArithmeticParity,
    SubtractionBorrowCountGuard,
    SignedSubtractionBranchGuard,
)


_MAX_DOCUMENT_BYTES = 64 * 1024
_MAX_RULES = 256
_MAX_DOCUMENT_NODES = 4096
_MAX_GUARD_DEPTH = 16
_MAX_TEMPLATE_DEPTH = 32
_MAX_RULE_ID_LENGTH = 128
_MAX_BINDING_NAME_LENGTH = 32
_MAX_VERSION = 2_147_483_647


class ArithmeticStrategyDslError(ValueError):
    """The bounded strategy document is malformed, unsupported, or over budget."""


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyDocument:
    """One validated strategy catalogue and its independently declared repertoire."""

    catalogue: ArithmeticStrategyCatalogue
    repertoire: ArithmeticStrategyRepertoire

    def __post_init__(self) -> None:
        if not isinstance(self.catalogue, ArithmeticStrategyCatalogue):
            raise TypeError("strategy document requires an ArithmeticStrategyCatalogue")
        if not isinstance(self.repertoire, ArithmeticStrategyRepertoire):
            raise TypeError("strategy document requires an ArithmeticStrategyRepertoire")
        for reference in self.repertoire.available_rules:
            self.catalogue.resolve(reference)


@dataclass(slots=True)
class _ParseBudget:
    remaining_nodes: int = _MAX_DOCUMENT_NODES

    def consume(self, depth: int, maximum_depth: int, context: str) -> None:
        if depth > maximum_depth:
            raise ArithmeticStrategyDslError(
                f"{context} exceeds its maximum nesting depth of {maximum_depth}"
            )
        self.remaining_nodes -= 1
        if self.remaining_nodes < 0:
            raise ArithmeticStrategyDslError(
                f"strategy document exceeds its {_MAX_DOCUMENT_NODES}-node budget"
            )


def parse_arithmetic_strategy_toml(
    source: str | bytes,
) -> ArithmeticStrategyDocument:
    """Parse UTF-8 TOML versions 1 and 2 into closed, validated strategy types.

    Bounds: 64 KiB source, 256 rules/repertoire entries, 4096 combined guard
    and template nodes, 16 guard levels, and 32 procedure-template levels.
    The emitted catalogue and repertoire retain their own stricter contracts.
    """
    if isinstance(source, str):
        try:
            encoded = source.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ArithmeticStrategyDslError("strategy document must be valid UTF-8") from exc
    elif isinstance(source, bytes):
        encoded = source
    else:
        raise TypeError("strategy document source must be str or bytes")

    if len(encoded) > _MAX_DOCUMENT_BYTES:
        raise ArithmeticStrategyDslError(
            f"strategy document exceeds the {_MAX_DOCUMENT_BYTES}-byte limit"
        )
    try:
        text = encoded.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ArithmeticStrategyDslError("strategy document must be valid UTF-8") from exc
    try:
        parsed = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as exc:
        raise ArithmeticStrategyDslError(f"invalid or over-nested strategy TOML: {exc}") from exc

    try:
        return _elaborate_document(parsed)
    except ArithmeticStrategyDslError:
        raise
    except (TypeError, ValueError) as exc:
        raise ArithmeticStrategyDslError(str(exc)) from exc


def _elaborate_document(value: object) -> ArithmeticStrategyDocument:
    root = _as_table(value, "document")
    _require_exact_keys(
        root,
        ("format_version", "rules", "repertoire"),
        "document",
    )
    version = _read_integer(root, "format_version", "document", 1, _MAX_VERSION)
    if version not in (1, 2, 3):
        raise ArithmeticStrategyDslError("unsupported strategy document format version")

    rule_values = _as_array(root["rules"], "document.rules")
    if len(rule_values) > _MAX_RULES:
        raise ArithmeticStrategyDslError(
            f"strategy document exceeds its {_MAX_RULES}-rule limit"
        )
    budget = _ParseBudget()
    rules = tuple(
        _parse_rule(rule_value, index, budget, version)
        for index, rule_value in enumerate(rule_values)
    )
    catalogue = ArithmeticStrategyCatalogue(rules)

    repertoire_table = _as_table(root["repertoire"], "document.repertoire")
    _require_exact_keys(repertoire_table, ("available",), "document.repertoire")
    available_values = _as_array(
        repertoire_table["available"],
        "document.repertoire.available",
    )
    if len(available_values) > _MAX_RULES:
        raise ArithmeticStrategyDslError(
            f"strategy repertoire exceeds its {_MAX_RULES}-rule limit"
        )
    available = tuple(
        _parse_rule_reference(item, index)
        for index, item in enumerate(available_values)
    )
    repertoire = ArithmeticStrategyRepertoire(available)
    return ArithmeticStrategyDocument(catalogue, repertoire)


def _parse_rule(
    value: object,
    index: int,
    budget: _ParseBudget,
    format_version: int,
) -> ArithmeticStrategyRule:
    context = f"document.rules[{index}]"
    table = _as_table(value, context)
    _require_exact_keys(
        table,
        (
            "id", "version", "operation", "left_binding", "right_binding",
            "guard", "procedure",
        ),
        context,
    )
    rule_id = ArithmeticStrategyRuleId(
        _read_string(table, "id", context, _MAX_RULE_ID_LENGTH),
    )
    rule_version = ArithmeticStrategyRuleVersion(
        _read_integer(table, "version", context, 1, _MAX_VERSION),
    )
    operation_value = _read_string(table, "operation", context, 32)
    try:
        operation = ArithmeticOperationKind(operation_value)
    except ValueError as exc:
        raise ArithmeticStrategyDslError(
            f"{context}.operation is not a supported arithmetic source operation"
        ) from exc
    left_binding = _parse_binding(table["left_binding"], f"{context}.left_binding")
    right_binding = _parse_binding(table["right_binding"], f"{context}.right_binding")
    source_pattern = ArithmeticSourcePattern(
        operation, left_binding, right_binding,
    )
    guard = _parse_guard(
        table["guard"], budget, 1, f"{context}.guard", format_version,
    )
    procedure_node = _parse_procedure_node(
        table["procedure"], budget, 1, f"{context}.procedure", format_version,
    )
    return ArithmeticStrategyRule(
        rule_id,
        rule_version,
        source_pattern,
        guard,
        ArithmeticProcedureTemplate(procedure_node),
    )


def _parse_rule_reference(value: object, index: int) -> ArithmeticStrategyRuleRef:
    context = f"document.repertoire.available[{index}]"
    table = _as_table(value, context)
    _require_exact_keys(table, ("id", "version"), context)
    return ArithmeticStrategyRuleRef(
        ArithmeticStrategyRuleId(_read_string(table, "id", context, _MAX_RULE_ID_LENGTH)),
        ArithmeticStrategyRuleVersion(
            _read_integer(table, "version", context, 1, _MAX_VERSION),
        ),
    )


def _parse_binding(value: object, context: str) -> ArithmeticBindingName:
    if not isinstance(value, str) or not value or len(value) > _MAX_BINDING_NAME_LENGTH:
        raise ArithmeticStrategyDslError(
            f"{context} must be a non-empty binding name of at most "
            f"{_MAX_BINDING_NAME_LENGTH} characters"
        )
    return ArithmeticBindingName(value)


def _parse_guard(
    value: object,
    budget: _ParseBudget,
    depth: int,
    context: str,
    format_version: int,
) -> ArithmeticStrategyGuard:
    budget.consume(depth, _MAX_GUARD_DEPTH, context)
    table = _as_table(value, context)
    kind = _read_string(table, "kind", context, 32)

    if kind == "always":
        _require_exact_keys(table, ("kind",), context)
        return AlwaysApplicable()
    if kind == "domain":
        _require_exact_keys(table, ("kind", "binding", "domain"), context)
        domain_value = _read_string(table, "domain", context, 32)
        try:
            domain = ArithmeticIntegerDomain(domain_value)
        except ValueError as exc:
            raise ArithmeticStrategyDslError(f"{context}.domain is unsupported") from exc
        return OperandDomainGuard(
            _parse_binding(table["binding"], f"{context}.binding"),
            domain,
        )
    if kind == "parity":
        _require_exact_keys(table, ("kind", "binding", "parity"), context)
        parity_value = _read_string(table, "parity", context, 16)
        try:
            parity = ArithmeticParity(parity_value)
        except ValueError as exc:
            raise ArithmeticStrategyDslError(f"{context}.parity is unsupported") from exc
        return OperandParityGuard(
            _parse_binding(table["binding"], f"{context}.binding"),
            parity,
        )
    if kind == "digit_count":
        _require_exact_keys(
            table,
            ("kind", "binding", "expected_digits", "max_operand_digits"),
            context,
        )
        return OperandDigitCountGuard(
            _parse_binding(table["binding"], f"{context}.binding"),
            _read_integer(table, "expected_digits", context, 1, 64),
            ArithmeticDigitWidth(
                _read_integer(table, "max_operand_digits", context, 1, 64),
            ),
        )
    if kind == "digit_at_position":
        _require_exact_keys(
            table,
            ("kind", "binding", "position", "expected_digit", "max_operand_digits"),
            context,
        )
        return OperandDigitAtPositionGuard(
            _parse_binding(table["binding"], f"{context}.binding"),
            ArithmeticDigitPosition(_read_integer(table, "position", context, 0, 63)),
            _read_integer(table, "expected_digit", context, 0, 9),
            ArithmeticDigitWidth(
                _read_integer(table, "max_operand_digits", context, 1, 64),
            ),
        )
    if kind == "addition_carry_count":
        _require_exact_keys(
            table,
            (
                "kind", "left_binding", "right_binding", "expected_carries",
                "max_operand_digits",
            ),
            context,
        )
        return AdditionCarryCountGuard(
            _parse_binding(table["left_binding"], f"{context}.left_binding"),
            _parse_binding(table["right_binding"], f"{context}.right_binding"),
            _read_integer(table, "expected_carries", context, 0, 64),
            ArithmeticDigitWidth(
                _read_integer(table, "max_operand_digits", context, 1, 64),
            ),
        )
    if kind == "subtraction_borrow_count":
        _require_exact_keys(
            table,
            (
                "kind", "minuend_binding", "subtrahend_binding", "expected_borrows",
                "max_operand_digits",
            ),
            context,
        )
        return SubtractionBorrowCountGuard(
            _parse_binding(table["minuend_binding"], f"{context}.minuend_binding"),
            _parse_binding(table["subtrahend_binding"], f"{context}.subtrahend_binding"),
            _read_integer(table, "expected_borrows", context, 0, 63),
            ArithmeticDigitWidth(
                _read_integer(table, "max_operand_digits", context, 1, 64),
            ),
        )
    if kind == "signed_subtraction_branch":
        if format_version < 2:
            raise ArithmeticStrategyDslError(
                f"{context}.kind 'signed_subtraction_branch' requires format_version 2"
            )
        _require_exact_keys(
            table,
            (
                "kind", "minuend_binding", "subtrahend_binding",
                "expected_branch", "max_operand_digits",
            ),
            context,
        )
        branch_value = _read_string(table, "expected_branch", context, 32)
        try:
            expected_branch = SignedSubtractionBranch(branch_value)
        except ValueError as exc:
            raise ArithmeticStrategyDslError(
                f"{context}.expected_branch is unsupported"
            ) from exc
        return SignedSubtractionBranchGuard(
            _parse_binding(table["minuend_binding"], f"{context}.minuend_binding"),
            _parse_binding(table["subtrahend_binding"], f"{context}.subtrahend_binding"),
            expected_branch,
            ArithmeticDigitWidth(
                _read_integer(table, "max_operand_digits", context, 1, 64),
            ),
        )
    if kind == "exact_divisibility":
        _require_exact_keys(
            table,
            ("kind", "dividend_binding", "divisor_binding"),
            context,
        )
        return ExactDivisibilityGuard(
            _parse_binding(table["dividend_binding"], f"{context}.dividend_binding"),
            _parse_binding(table["divisor_binding"], f"{context}.divisor_binding"),
        )
    if kind == "all_of":
        _require_exact_keys(table, ("kind", "guards"), context)
        guards = _as_array(table["guards"], f"{context}.guards")
        return AllOfArithmeticGuards(tuple(
            _parse_guard(
                item, budget, depth + 1, f"{context}.guards[{index}]", format_version,
            )
            for index, item in enumerate(guards)
        ))
    raise ArithmeticStrategyDslError(f"{context}.kind '{kind}' is unsupported")


def _parse_procedure_node(
    value: object,
    budget: _ParseBudget,
    depth: int,
    context: str,
    format_version: int,
) -> ArithmeticProcedureTemplateNode:
    budget.consume(depth, _MAX_TEMPLATE_DEPTH, context)
    table = _as_table(value, context)
    kind = _read_string(table, "kind", context, 32)

    if kind == "binding":
        _require_exact_keys(table, ("kind", "name"), context)
        return BoundOperandReference(
            _parse_binding(table["name"], f"{context}.name"),
        )
    if kind == "constant":
        _require_exact_keys(table, ("kind", "value"), context)
        return ArithmeticTemplateConstant(
            _read_integer(table, "value", context, -(2**63), 2**63 - 1),
        )
    if kind == "decimal_shift":
        if format_version < 3:
            raise ArithmeticStrategyDslError(
                f"{context}.kind 'decimal_shift' requires format_version 3"
            )
        _require_exact_keys(table, ("kind", "operand", "places"), context)
        places = DecimalShiftPlaces(
            _read_integer(table, "places", context, -64, 64),
        )
        operand = _parse_procedure_node(
            table["operand"], budget, depth + 1, f"{context}.operand", format_version,
        )
        return ArithmeticTemplateDecimalShift(operand, places)
    if kind == "apply":
        _require_exact_keys(table, ("kind", "operator", "left", "right"), context)
        operator_value = _read_string(table, "operator", context, 32)
        try:
            operator = ArithmeticTemplateOperator(operator_value)
        except ValueError as exc:
            raise ArithmeticStrategyDslError(
                f"{context}.operator '{operator_value}' is unsupported"
            ) from exc
        return ArithmeticTemplateApply(
            operator,
            _parse_procedure_node(
                table["left"], budget, depth + 1, f"{context}.left", format_version,
            ),
            _parse_procedure_node(
                table["right"], budget, depth + 1, f"{context}.right", format_version,
            ),
        )
    raise ArithmeticStrategyDslError(f"{context}.kind '{kind}' is unsupported")


def _as_table(value: object, context: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ArithmeticStrategyDslError(f"{context} must be a TOML table")
    table: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise ArithmeticStrategyDslError(f"{context} contains a non-string key")
        table[key] = item
    return table


def _as_array(value: object, context: str) -> tuple[object, ...]:
    if not isinstance(value, list):
        raise ArithmeticStrategyDslError(f"{context} must be a TOML array")
    result: list[object] = []
    for item in value:
        result.append(item)
    return tuple(result)


def _require_exact_keys(
    table: dict[str, object],
    required: tuple[str, ...],
    context: str,
) -> None:
    expected = set(required)
    actual = set(table)
    missing = expected - actual
    unknown = actual - expected
    if missing:
        raise ArithmeticStrategyDslError(
            f"{context} is missing required fields: {sorted(missing)}"
        )
    if unknown:
        raise ArithmeticStrategyDslError(
            f"{context} contains unsupported fields: {sorted(unknown)}"
        )


def _read_string(
    table: dict[str, object],
    key: str,
    context: str,
    maximum_length: int,
) -> str:
    value = table[key]
    if not isinstance(value, str) or not value or len(value) > maximum_length:
        raise ArithmeticStrategyDslError(
            f"{context}.{key} must be a non-empty string of at most {maximum_length} characters"
        )
    return value


def _read_integer(
    table: dict[str, object],
    key: str,
    context: str,
    minimum: int,
    maximum: int,
) -> int:
    value = table[key]
    if type(value) is not int or not minimum <= value <= maximum:
        raise ArithmeticStrategyDslError(
            f"{context}.{key} must be an integer between {minimum} and {maximum}"
        )
    return value
