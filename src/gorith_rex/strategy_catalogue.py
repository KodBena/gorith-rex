"""Typed, bounded boundary for user-authored arithmetic strategy rules.

This catalogue is intentionally separate from the vector/dot-product rewrite
catalogue.  A rule describes a guarded procedure for an exact binary arithmetic
operation; it never rewrites the global expression search graph.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias, Union

from .costs import OperationSite, PrimitiveKind, PrimitiveOperation
from .domain import (
    Difference,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    Product,
    Sum,
    expression_value,
)


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticStrategyRuleId:
    """Stable, namespaced identity of one user-authored strategy rule."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("arithmetic strategy rule identity must not be empty")
        if self.value != self.value.strip():
            raise ValueError("arithmetic strategy rule identity must not have surrounding whitespace")


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticStrategyRuleVersion:
    """Positive immutable version of one strategy rule identity."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or self.value < 1:
            raise ValueError("arithmetic strategy rule version must be a positive integer")


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticStrategyRuleRef:
    """Stable rule identity plus the exact version admitted to a repertoire."""

    rule_id: ArithmeticStrategyRuleId
    version: ArithmeticStrategyRuleVersion

    def __post_init__(self) -> None:
        if not isinstance(self.rule_id, ArithmeticStrategyRuleId):
            raise TypeError("strategy rule reference requires an ArithmeticStrategyRuleId")
        if not isinstance(self.version, ArithmeticStrategyRuleVersion):
            raise TypeError("strategy rule reference requires an ArithmeticStrategyRuleVersion")


class ArithmeticOperationKind(StrEnum):
    ADDITION = "addition"
    MULTIPLICATION = "multiplication"


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticBindingName:
    """Identifier for one operand binding in a source pattern."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not self.value.isidentifier():
            raise ValueError("arithmetic binding names must be non-empty identifiers")


@dataclass(frozen=True, slots=True)
class ArithmeticOperandBinding:
    """One named, exact integer supplied by a matched source operation."""

    name: ArithmeticBindingName
    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.name, ArithmeticBindingName):
            raise TypeError("operand binding requires an ArithmeticBindingName")
        if type(self.value) is not int:
            raise TypeError("arithmetic operand bindings require exact integers")


@dataclass(frozen=True, slots=True)
class ArithmeticSourcePattern:
    """Closed binary source pattern with two distinct, ordered operand bindings."""

    operation: ArithmeticOperationKind
    left_binding: ArithmeticBindingName
    right_binding: ArithmeticBindingName

    def __post_init__(self) -> None:
        if not isinstance(self.operation, ArithmeticOperationKind):
            raise TypeError("source pattern requires an ArithmeticOperationKind")
        if not isinstance(self.left_binding, ArithmeticBindingName):
            raise TypeError("source pattern left binding must be typed")
        if not isinstance(self.right_binding, ArithmeticBindingName):
            raise TypeError("source pattern right binding must be typed")
        if self.left_binding == self.right_binding:
            raise ValueError("source pattern operand bindings must be distinct")


class ArithmeticIntegerDomain(StrEnum):
    ANY_INTEGER = "any_integer"
    NON_NEGATIVE = "non_negative"
    POSITIVE = "positive"


class ArithmeticParity(StrEnum):
    EVEN = "even"
    ODD = "odd"


@dataclass(frozen=True, slots=True)
class AlwaysApplicable:
    """Total guard that accepts every input in the source pattern's domain."""


@dataclass(frozen=True, slots=True)
class OperandDomainGuard:
    binding: ArithmeticBindingName
    domain: ArithmeticIntegerDomain

    def __post_init__(self) -> None:
        if not isinstance(self.binding, ArithmeticBindingName):
            raise TypeError("operand-domain guard requires a typed binding")
        if not isinstance(self.domain, ArithmeticIntegerDomain):
            raise TypeError("operand-domain guard requires an ArithmeticIntegerDomain")


@dataclass(frozen=True, slots=True)
class OperandParityGuard:
    binding: ArithmeticBindingName
    parity: ArithmeticParity

    def __post_init__(self) -> None:
        if not isinstance(self.binding, ArithmeticBindingName):
            raise TypeError("operand-parity guard requires a typed binding")
        if not isinstance(self.parity, ArithmeticParity):
            raise TypeError("operand-parity guard requires an ArithmeticParity")


@dataclass(frozen=True, slots=True)
class ExactDivisibilityGuard:
    dividend_binding: ArithmeticBindingName
    divisor_binding: ArithmeticBindingName

    def __post_init__(self) -> None:
        if not isinstance(self.dividend_binding, ArithmeticBindingName):
            raise TypeError("divisibility guard dividend must be a typed binding")
        if not isinstance(self.divisor_binding, ArithmeticBindingName):
            raise TypeError("divisibility guard divisor must be a typed binding")
        if self.dividend_binding == self.divisor_binding:
            raise ValueError("divisibility guard requires distinct bindings")


ArithmeticStrategyGuard: TypeAlias = Union[
    AlwaysApplicable,
    OperandDomainGuard,
    OperandParityGuard,
    ExactDivisibilityGuard,
    "AllOfArithmeticGuards",
]


@dataclass(frozen=True, slots=True)
class AllOfArithmeticGuards:
    """Conjunction in the closed, total guard language."""

    guards: tuple[ArithmeticStrategyGuard, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.guards, tuple) or not self.guards:
            raise ValueError("guard conjunction requires a non-empty immutable tuple")
        if any(not isinstance(guard, (
            AlwaysApplicable, OperandDomainGuard, OperandParityGuard,
            ExactDivisibilityGuard, AllOfArithmeticGuards,
        )) for guard in self.guards):
            raise TypeError("guard conjunction contains an unsupported guard")


class ArithmeticTemplateOperator(StrEnum):
    ADDITION = "addition"
    SUBTRACTION = "subtraction"
    MULTIPLICATION = "multiplication"
    EXACT_DIVISION = "exact_division"


@dataclass(frozen=True, slots=True)
class BoundOperandReference:
    """Read one integer from the rule's explicit source-pattern bindings."""

    binding: ArithmeticBindingName

    def __post_init__(self) -> None:
        if not isinstance(self.binding, ArithmeticBindingName):
            raise TypeError("template operand reference requires a typed binding")


@dataclass(frozen=True, slots=True)
class ArithmeticTemplateConstant:
    """Exact integer constant in a closed procedure template."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("procedure template constants must be exact integers")


@dataclass(frozen=True, slots=True)
class ArithmeticTemplateApply:
    """One exact binary operation over two closed template expressions."""

    operator: ArithmeticTemplateOperator
    left: ArithmeticProcedureTemplateNode
    right: ArithmeticProcedureTemplateNode

    def __post_init__(self) -> None:
        if not isinstance(self.operator, ArithmeticTemplateOperator):
            raise TypeError("template application requires an ArithmeticTemplateOperator")
        if not isinstance(self.left, (
            BoundOperandReference, ArithmeticTemplateConstant, ArithmeticTemplateApply,
        )):
            raise TypeError("template left operand is not a closed template node")
        if not isinstance(self.right, (
            BoundOperandReference, ArithmeticTemplateConstant, ArithmeticTemplateApply,
        )):
            raise TypeError("template right operand is not a closed template node")


ArithmeticProcedureTemplateNode: TypeAlias = (
    BoundOperandReference | ArithmeticTemplateConstant | ArithmeticTemplateApply
)


@dataclass(frozen=True, slots=True)
class ArithmeticProcedureTemplate:
    """Closed expression tree materialized through Rex's exact Expression algebra."""

    result: ArithmeticProcedureTemplateNode

    def __post_init__(self) -> None:
        if not isinstance(self.result, (
            BoundOperandReference, ArithmeticTemplateConstant, ArithmeticTemplateApply,
        )):
            raise TypeError("procedure template requires a closed expression node")
        node_count, depth = _template_shape(self.result)
        if node_count > 128 or depth > 32:
            raise ValueError("procedure template exceeds the structural size/depth contract")


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyRule:
    """A versioned, typed declaration; it contains no executable host-language code."""

    rule_id: ArithmeticStrategyRuleId
    version: ArithmeticStrategyRuleVersion
    source_pattern: ArithmeticSourcePattern
    guard: ArithmeticStrategyGuard
    procedure: ArithmeticProcedureTemplate

    def __post_init__(self) -> None:
        if not isinstance(self.rule_id, ArithmeticStrategyRuleId):
            raise TypeError("strategy rule requires an ArithmeticStrategyRuleId")
        if not isinstance(self.version, ArithmeticStrategyRuleVersion):
            raise TypeError("strategy rule requires an ArithmeticStrategyRuleVersion")
        if not isinstance(self.source_pattern, ArithmeticSourcePattern):
            raise TypeError("strategy rule requires an ArithmeticSourcePattern")
        if not isinstance(self.guard, (
            AlwaysApplicable, OperandDomainGuard, OperandParityGuard,
            ExactDivisibilityGuard, AllOfArithmeticGuards,
        )):
            raise TypeError("strategy rule requires a closed typed guard")
        if not isinstance(self.procedure, ArithmeticProcedureTemplate):
            raise TypeError("strategy rule requires an ArithmeticProcedureTemplate")
        available = {self.source_pattern.left_binding, self.source_pattern.right_binding}
        unknown_guard_bindings = _guard_bindings(self.guard) - available
        unknown_template_bindings = _template_bindings(self.procedure.result) - available
        if unknown_guard_bindings:
            raise ValueError(f"strategy guard references unbound names: {sorted(
                name.value for name in unknown_guard_bindings
            )}")
        if unknown_template_bindings:
            raise ValueError(f"procedure template references unbound names: {sorted(
                name.value for name in unknown_template_bindings
            )}")

    @property
    def reference(self) -> ArithmeticStrategyRuleRef:
        return ArithmeticStrategyRuleRef(self.rule_id, self.version)


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyCatalogue:
    """Separate, immutable catalogue over Rex's shared exact expression semantics."""

    rules: tuple[ArithmeticStrategyRule, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.rules, tuple):
            raise TypeError("arithmetic strategy catalogue rules must be immutable")
        if len(self.rules) > 256:
            raise ValueError("arithmetic strategy catalogue exceeds its 256-rule bound")
        if any(not isinstance(rule, ArithmeticStrategyRule) for rule in self.rules):
            raise TypeError("arithmetic strategy catalogue contains an invalid rule")
        identities = tuple(rule.rule_id for rule in self.rules)
        if len(set(identities)) != len(identities):
            raise ValueError("arithmetic strategy catalogue contains duplicate rule identities")

    def resolve(self, reference: ArithmeticStrategyRuleRef) -> ArithmeticStrategyRule:
        """Resolve only the exact identity/version admitted by the repertoire."""
        if not isinstance(reference, ArithmeticStrategyRuleRef):
            raise TypeError("catalogue lookup requires an ArithmeticStrategyRuleRef")
        for rule in self.rules:
            if rule.reference == reference:
                return rule
        raise ValueError(
            f"strategy repertoire references unavailable rule/version "
            f"{reference.rule_id.value}@{reference.version.value}"
        )


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyRepertoire:
    """User-declared availability, deliberately separate from semantic rules and fluency."""

    available_rules: tuple[ArithmeticStrategyRuleRef, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.available_rules, tuple):
            raise TypeError("arithmetic strategy repertoire must be immutable")
        if any(not isinstance(reference, ArithmeticStrategyRuleRef) for reference in self.available_rules):
            raise TypeError("arithmetic strategy repertoire contains an invalid rule reference")
        if len(self.available_rules) > 256:
            raise ValueError("arithmetic strategy repertoire exceeds its 256-rule bound")
        if len(set(self.available_rules)) != len(self.available_rules):
            raise ValueError("arithmetic strategy repertoire contains duplicate rule references")
        identities = tuple(reference.rule_id for reference in self.available_rules)
        if len(set(identities)) != len(identities):
            raise ValueError("arithmetic strategy repertoire contains multiple versions of one rule")


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyLimits:
    """Hard bounds on rule inspection and generated candidates for one source operation."""

    max_rules_examined: int = 256
    max_candidates: int = 64

    def __post_init__(self) -> None:
        if type(self.max_rules_examined) is not int or not 1 <= self.max_rules_examined <= 256:
            raise ValueError("strategy rule-inspection limit must be between 1 and 256")
        if type(self.max_candidates) is not int or not 1 <= self.max_candidates <= 256:
            raise ValueError("strategy candidate limit must be between 1 and 256")


@dataclass(frozen=True, slots=True)
class ArithmeticProcedureExecutionWitness:
    """Exact replay witness retaining rule version, bindings, expression and operation trace."""

    rule: ArithmeticStrategyRule
    operation: ArithmeticOperationKind
    bindings: tuple[ArithmeticOperandBinding, ArithmeticOperandBinding]
    expression: Expression
    operations: tuple[PrimitiveOperation, ...]
    result: int

    def __post_init__(self) -> None:
        if not isinstance(self.rule, ArithmeticStrategyRule):
            raise TypeError("procedure witness requires the exact typed strategy rule")
        if not isinstance(self.operation, ArithmeticOperationKind):
            raise TypeError("procedure witness requires an ArithmeticOperationKind")
        if self.operation is not self.rule.source_pattern.operation:
            raise ValueError("procedure witness operation differs from its source pattern")
        if not isinstance(self.bindings, tuple) or len(self.bindings) != 2 or any(
            not isinstance(binding, ArithmeticOperandBinding) for binding in self.bindings
        ):
            raise TypeError("procedure witness requires exactly two typed source bindings")
        expected_names = (
            self.rule.source_pattern.left_binding,
            self.rule.source_pattern.right_binding,
        )
        actual_names = tuple(binding.name for binding in self.bindings)
        if actual_names != expected_names:
            raise ValueError("procedure witness bindings do not match the rule source pattern")
        if not isinstance(self.expression, (
            IntegerLiteral, Sum, Difference, Product, ExactQuotient,
        )):
            raise TypeError("procedure witness expression is outside the arithmetic template algebra")
        if not isinstance(self.operations, tuple) or any(
            not isinstance(operation, PrimitiveOperation) for operation in self.operations
        ):
            raise TypeError("procedure witness operations must be an immutable typed trace")
        if type(self.result) is not int:
            raise TypeError("procedure witness result must be an exact integer")
        values = {binding.name: binding.value for binding in self.bindings}
        if not _guard_holds(self.rule.guard, values):
            raise ValueError("procedure witness source bindings do not satisfy the rule guard")
        expected_expression = _materialize(self.rule.procedure.result, values)
        if self.expression != expected_expression:
            raise ValueError("procedure witness expression differs from its exact rule template")
        left, right = (binding.value for binding in self.bindings)
        expected = left + right if self.operation is ArithmeticOperationKind.ADDITION else left * right
        if self.result != expected or expression_value(self.expression) != expected:
            raise ValueError("procedure witness does not preserve its exact source operation")
        if self.operations != _expression_operation_trace(self.expression):
            raise ValueError("procedure witness operation trace does not match its expression")
        if self.replay() != expected:
            raise ValueError("procedure witness failed exact replay")

    @property
    def rule_reference(self) -> ArithmeticStrategyRuleRef:
        """Stable identity/version of the exact rule definition retained by this witness."""
        return self.rule.reference

    def replay(self) -> int:
        """Replay and revalidate the retained source pattern, guard and procedure template."""
        if self.operation is not self.rule.source_pattern.operation:
            raise ValueError("strategy procedure rule operation changed")
        expected_names = (
            self.rule.source_pattern.left_binding,
            self.rule.source_pattern.right_binding,
        )
        if tuple(binding.name for binding in self.bindings) != expected_names:
            raise ValueError("strategy procedure bindings differ from the source pattern")
        values = {binding.name: binding.value for binding in self.bindings}
        if not _guard_holds(self.rule.guard, values):
            raise ValueError("strategy procedure bindings no longer satisfy the source guard")
        if self.expression != _materialize(self.rule.procedure.result, values):
            raise ValueError("strategy procedure expression differs from the retained rule template")
        value = expression_value(self.expression)
        left, right = (binding.value for binding in self.bindings)
        expected = left + right if self.operation is ArithmeticOperationKind.ADDITION else left * right
        if value != expected or self.result != expected:
            raise ValueError("strategy procedure replay differs from the exact source result")
        if self.operations != _expression_operation_trace(self.expression):
            raise ValueError("strategy procedure trace differs from its replayed expression")
        return value


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyCandidate:
    """One available rule instantiated and verified for one exact source operation."""

    witness: ArithmeticProcedureExecutionWitness

    def __post_init__(self) -> None:
        if not isinstance(self.witness, ArithmeticProcedureExecutionWitness):
            raise TypeError("arithmetic strategy candidate requires a verified procedure witness")

    @property
    def strategy_id(self) -> str:
        return f"{self.witness.rule.rule_id.value}@{self.witness.rule.version.value}"


class ArithmeticStrategyRejectionReason(StrEnum):
    TEMPLATE_DOMAIN = "template_domain"
    RESULT_MISMATCH = "result_mismatch"


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyRuleRejection:
    """A matched rule instance refused at the boundary, with a typed cause."""

    rule: ArithmeticStrategyRuleRef
    reason: ArithmeticStrategyRejectionReason

    def __post_init__(self) -> None:
        if not isinstance(self.rule, ArithmeticStrategyRuleRef):
            raise TypeError("rule rejection requires an ArithmeticStrategyRuleRef")
        if not isinstance(self.reason, ArithmeticStrategyRejectionReason):
            raise TypeError("rule rejection requires a typed rejection reason")


class ArithmeticStrategyTruncationReason(StrEnum):
    RULE_LIMIT = "rule_limit"
    CANDIDATE_LIMIT = "candidate_limit"


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyGenerationComplete:
    candidates: tuple[ArithmeticStrategyCandidate, ...]
    rules_examined: int
    rejected: tuple[ArithmeticStrategyRuleRejection, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple) or any(
            not isinstance(item, ArithmeticStrategyCandidate) for item in self.candidates
        ):
            raise TypeError("complete strategy generation candidates must be immutable and typed")
        if type(self.rules_examined) is not int or self.rules_examined < 0:
            raise ValueError("strategy rules-examined count must be non-negative")
        if not isinstance(self.rejected, tuple) or any(
            not isinstance(item, ArithmeticStrategyRuleRejection) for item in self.rejected
        ):
            raise TypeError("strategy rejections must be an immutable typed tuple")


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyGenerationTruncated:
    candidates: tuple[ArithmeticStrategyCandidate, ...]
    rules_examined: int
    rejected: tuple[ArithmeticStrategyRuleRejection, ...]
    reasons: tuple[ArithmeticStrategyTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.candidates, tuple) or any(
            not isinstance(item, ArithmeticStrategyCandidate) for item in self.candidates
        ):
            raise TypeError("truncated strategy generation candidates must be immutable and typed")
        if type(self.rules_examined) is not int or self.rules_examined < 0:
            raise ValueError("strategy rules-examined count must be non-negative")
        if not isinstance(self.rejected, tuple) or any(
            not isinstance(item, ArithmeticStrategyRuleRejection) for item in self.rejected
        ):
            raise TypeError("strategy rejections must be an immutable typed tuple")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("truncated strategy generation requires explicit reasons")
        if any(not isinstance(reason, ArithmeticStrategyTruncationReason) for reason in self.reasons):
            raise TypeError("strategy truncation reasons must be typed")


ArithmeticStrategyGeneration: TypeAlias = (
    ArithmeticStrategyGenerationComplete | ArithmeticStrategyGenerationTruncated
)


def generate_arithmetic_strategy_candidates(
    catalogue: ArithmeticStrategyCatalogue,
    repertoire: ArithmeticStrategyRepertoire,
    operation: ArithmeticOperationKind,
    left_operand: int,
    right_operand: int,
    limits: ArithmeticStrategyLimits = ArithmeticStrategyLimits(),
) -> ArithmeticStrategyGeneration:
    """Instantiate only repertoire-enabled rules and exactly replay every candidate."""
    if not isinstance(catalogue, ArithmeticStrategyCatalogue):
        raise TypeError("strategy generation requires an ArithmeticStrategyCatalogue")
    if not isinstance(repertoire, ArithmeticStrategyRepertoire):
        raise TypeError("strategy generation requires an ArithmeticStrategyRepertoire")
    if not isinstance(operation, ArithmeticOperationKind):
        raise TypeError("strategy generation requires an ArithmeticOperationKind")
    if type(left_operand) is not int or type(right_operand) is not int:
        raise TypeError("source operands must be exact integers")
    if not isinstance(limits, ArithmeticStrategyLimits):
        raise TypeError("strategy generation requires ArithmeticStrategyLimits")

    rules = tuple(catalogue.resolve(reference) for reference in repertoire.available_rules)
    candidates: list[ArithmeticStrategyCandidate] = []
    rejected: list[ArithmeticStrategyRuleRejection] = []
    rules_examined = 0
    truncated: list[ArithmeticStrategyTruncationReason] = []
    for rule in rules:
        if rules_examined >= limits.max_rules_examined:
            truncated.append(ArithmeticStrategyTruncationReason.RULE_LIMIT)
            break
        rules_examined += 1
        pattern = rule.source_pattern
        if pattern.operation is not operation:
            continue
        bindings = (
            ArithmeticOperandBinding(pattern.left_binding, left_operand),
            ArithmeticOperandBinding(pattern.right_binding, right_operand),
        )
        values = {binding.name: binding.value for binding in bindings}
        if not _guard_holds(rule.guard, values):
            continue
        if len(candidates) >= limits.max_candidates:
            truncated.append(ArithmeticStrategyTruncationReason.CANDIDATE_LIMIT)
            break
        try:
            expression = _materialize(rule.procedure.result, values)
            result = expression_value(expression)
            expected = (
                left_operand + right_operand
                if operation is ArithmeticOperationKind.ADDITION
                else left_operand * right_operand
            )
            if result != expected:
                rejected.append(ArithmeticStrategyRuleRejection(
                    rule.reference, ArithmeticStrategyRejectionReason.RESULT_MISMATCH,
                ))
                continue
            witness = ArithmeticProcedureExecutionWitness(
                rule,
                operation,
                bindings,
                expression,
                _expression_operation_trace(expression),
                result,
            )
        except (ValueError, ZeroDivisionError, OverflowError):
            rejected.append(ArithmeticStrategyRuleRejection(
                rule.reference, ArithmeticStrategyRejectionReason.TEMPLATE_DOMAIN,
            ))
            continue
        candidates.append(ArithmeticStrategyCandidate(witness))

    if truncated:
        return ArithmeticStrategyGenerationTruncated(
            tuple(candidates), rules_examined, tuple(rejected), tuple(truncated),
        )
    return ArithmeticStrategyGenerationComplete(
        tuple(candidates), rules_examined, tuple(rejected),
    )


def _guard_holds(
    guard: ArithmeticStrategyGuard,
    values: dict[ArithmeticBindingName, int],
) -> bool:
    if isinstance(guard, AlwaysApplicable):
        return True
    if isinstance(guard, AllOfArithmeticGuards):
        return all(_guard_holds(item, values) for item in guard.guards)
    if isinstance(guard, OperandDomainGuard):
        value = values[guard.binding]
        if guard.domain is ArithmeticIntegerDomain.ANY_INTEGER:
            return True
        if guard.domain is ArithmeticIntegerDomain.NON_NEGATIVE:
            return value >= 0
        return value > 0
    if isinstance(guard, OperandParityGuard):
        value = values[guard.binding]
        return value % 2 == (0 if guard.parity is ArithmeticParity.EVEN else 1)
    if isinstance(guard, ExactDivisibilityGuard):
        divisor = values[guard.divisor_binding]
        return divisor != 0 and values[guard.dividend_binding] % divisor == 0
    raise TypeError(f"unsupported arithmetic guard: {type(guard).__name__}")


def _materialize(
    node: ArithmeticProcedureTemplateNode,
    values: dict[ArithmeticBindingName, int],
) -> Expression:
    if isinstance(node, BoundOperandReference):
        return IntegerLiteral(values[node.binding])
    if isinstance(node, ArithmeticTemplateConstant):
        return IntegerLiteral(node.value)
    left = _materialize(node.left, values)
    right = _materialize(node.right, values)
    if node.operator is ArithmeticTemplateOperator.ADDITION:
        return Sum((left, right))
    if node.operator is ArithmeticTemplateOperator.SUBTRACTION:
        return Difference(left, right)
    if node.operator is ArithmeticTemplateOperator.MULTIPLICATION:
        return Product(left, right)
    return ExactQuotient(left, right)


def _expression_operation_trace(
    expression: Expression,
    path: tuple[int, ...] = (),
) -> tuple[PrimitiveOperation, ...]:
    if isinstance(expression, IntegerLiteral):
        return ()
    if isinstance(expression, Sum):
        traces: list[PrimitiveOperation] = []
        values: list[int] = []
        for index, term in enumerate(expression.terms):
            traces.extend(_expression_operation_trace(term, path + (index,)))
            values.append(expression_value(term))
        accumulator = values[0]
        for index, value in enumerate(values[1:], start=1):
            result = accumulator + value
            traces.append(PrimitiveOperation(
                PrimitiveKind.ADDITION, (accumulator, value), result, OperationSite(path + (index - 1,)),
            ))
            accumulator = result
        return tuple(traces)
    if isinstance(expression, Difference):
        left = expression_value(expression.minuend)
        right = expression_value(expression.subtrahend)
        return (
            *_expression_operation_trace(expression.minuend, path + (0,)),
            *_expression_operation_trace(expression.subtrahend, path + (1,)),
            PrimitiveOperation(
                PrimitiveKind.SUBTRACTION, (left, right), left - right, OperationSite(path),
            ),
        )
    if isinstance(expression, Product):
        left = expression_value(expression.left)
        right = expression_value(expression.right)
        return (
            *_expression_operation_trace(expression.left, path + (0,)),
            *_expression_operation_trace(expression.right, path + (1,)),
            PrimitiveOperation(
                PrimitiveKind.MULTIPLICATION, (left, right), left * right, OperationSite(path),
            ),
        )
    if isinstance(expression, ExactQuotient):
        numerator = expression_value(expression.numerator)
        denominator = expression_value(expression.denominator)
        return (
            *_expression_operation_trace(expression.numerator, path + (0,)),
            *_expression_operation_trace(expression.denominator, path + (1,)),
            PrimitiveOperation(
                PrimitiveKind.EXACT_DIVISION,
                (numerator, denominator),
                numerator // denominator,
                OperationSite(path),
            ),
        )
    raise TypeError(f"unsupported procedure template expression: {type(expression).__name__}")


def _template_shape(node: ArithmeticProcedureTemplateNode) -> tuple[int, int]:
    if isinstance(node, (BoundOperandReference, ArithmeticTemplateConstant)):
        return 1, 1
    left_count, left_depth = _template_shape(node.left)
    right_count, right_depth = _template_shape(node.right)
    return 1 + left_count + right_count, 1 + max(left_depth, right_depth)


def _template_bindings(node: ArithmeticProcedureTemplateNode) -> set[ArithmeticBindingName]:
    if isinstance(node, BoundOperandReference):
        return {node.binding}
    if isinstance(node, ArithmeticTemplateConstant):
        return set()
    return _template_bindings(node.left) | _template_bindings(node.right)


def _guard_bindings(guard: ArithmeticStrategyGuard) -> set[ArithmeticBindingName]:
    if isinstance(guard, (AlwaysApplicable,)):
        return set()
    if isinstance(guard, AllOfArithmeticGuards):
        result: set[ArithmeticBindingName] = set()
        for item in guard.guards:
            result.update(_guard_bindings(item))
        return result
    if isinstance(guard, (OperandDomainGuard, OperandParityGuard)):
        return {guard.binding}
    if isinstance(guard, ExactDivisibilityGuard):
        return {guard.dividend_binding, guard.divisor_binding}
    raise TypeError(f"unsupported arithmetic guard: {type(guard).__name__}")
