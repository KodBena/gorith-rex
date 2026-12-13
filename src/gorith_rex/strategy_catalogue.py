"""Typed, bounded boundary for user-authored arithmetic strategy rules.

This catalogue is intentionally separate from the vector/dot-product rewrite
catalogue.  A rule describes a guarded procedure for an exact binary arithmetic
operation; it never rewrites the global expression search graph.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias, Union

from .costs import PrimitiveOperation, expression_operations
from .decimal_shift import DecimalShiftPlaces
from .fluency import (
    ColumnAdditionTrace,
    ColumnSubtractionTrace,
    SignedColumnSubtractionTrace,
    SignedSubtractionBranch,
)
from .domain import (
    DecimalShift,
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
    SUBTRACTION = "subtraction"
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


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticDigitWidth:
    """Maximum admitted decimal magnitude width for a digit-feature guard.

    Width is measured on the absolute value; zero has one decimal digit.
    The hard ceiling bounds each guard's work and is part of the rule identity.
    """

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or not 1 <= self.value <= 64:
            raise ValueError("arithmetic digit width must be between 1 and 64")


@dataclass(frozen=True, slots=True, order=True)
class ArithmeticDigitPosition:
    """A units-first decimal digit index within the global 64-digit ceiling."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or not 0 <= self.value < 64:
            raise ValueError("arithmetic digit position must be between zero and 63")


@dataclass(frozen=True, slots=True)
class OperandDigitCountGuard:
    """Match one operand's exact decimal digit count within an explicit width."""

    binding: ArithmeticBindingName
    expected_digits: int
    max_operand_digits: ArithmeticDigitWidth

    def __post_init__(self) -> None:
        if not isinstance(self.binding, ArithmeticBindingName):
            raise TypeError("digit-count guard requires a typed operand binding")
        if not isinstance(self.max_operand_digits, ArithmeticDigitWidth):
            raise TypeError("digit-count guard requires an ArithmeticDigitWidth")
        if type(self.expected_digits) is not int or not (
            1 <= self.expected_digits <= self.max_operand_digits.value
        ):
            raise ValueError("expected digit count must fit within its declared maximum width")


@dataclass(frozen=True, slots=True)
class OperandDigitAtPositionGuard:
    """Match a decimal digit; position zero is units and absent places are zero-padded."""

    binding: ArithmeticBindingName
    position: ArithmeticDigitPosition
    expected_digit: int
    max_operand_digits: ArithmeticDigitWidth

    def __post_init__(self) -> None:
        if not isinstance(self.binding, ArithmeticBindingName):
            raise TypeError("digit-position guard requires a typed operand binding")
        if not isinstance(self.position, ArithmeticDigitPosition):
            raise TypeError("digit-position guard requires an ArithmeticDigitPosition")
        if not isinstance(self.max_operand_digits, ArithmeticDigitWidth):
            raise TypeError("digit-position guard requires an ArithmeticDigitWidth")
        if self.position.value >= self.max_operand_digits.value:
            raise ValueError("digit position must be within its declared maximum width")
        if type(self.expected_digit) is not int or not 0 <= self.expected_digit <= 9:
            raise ValueError("expected decimal digit must be between zero and nine")


@dataclass(frozen=True, slots=True)
class AdditionCarryCountGuard:
    """Match the exact number of outgoing carries in a conventional addition trace.

    The guard is defined only for non-negative operands of bounded decimal width.
    An emitted carry is counted once at the column that produces it; the final
    carry-output column itself emits no additional carry.
    """

    left_binding: ArithmeticBindingName
    right_binding: ArithmeticBindingName
    expected_carries: int
    max_operand_digits: ArithmeticDigitWidth

    def __post_init__(self) -> None:
        if not isinstance(self.left_binding, ArithmeticBindingName) or not isinstance(
            self.right_binding, ArithmeticBindingName,
        ):
            raise TypeError("addition carry guard requires typed source bindings")
        if self.left_binding == self.right_binding:
            raise ValueError("addition carry guard requires distinct source bindings")
        if not isinstance(self.max_operand_digits, ArithmeticDigitWidth):
            raise TypeError("addition carry guard requires an ArithmeticDigitWidth")
        if type(self.expected_carries) is not int or not (
            0 <= self.expected_carries <= self.max_operand_digits.value
        ):
            raise ValueError("expected carry count must fit within the declared operand width")


@dataclass(frozen=True, slots=True)
class SubtractionBorrowCountGuard:
    """Match exact outgoing borrows in bounded natural-number subtraction."""

    minuend_binding: ArithmeticBindingName
    subtrahend_binding: ArithmeticBindingName
    expected_borrows: int
    max_operand_digits: ArithmeticDigitWidth

    def __post_init__(self) -> None:
        if not isinstance(self.minuend_binding, ArithmeticBindingName) or not isinstance(
            self.subtrahend_binding, ArithmeticBindingName,
        ):
            raise TypeError("subtraction borrow guard requires typed source bindings")
        if self.minuend_binding == self.subtrahend_binding:
            raise ValueError("subtraction borrow guard requires distinct source bindings")
        if not isinstance(self.max_operand_digits, ArithmeticDigitWidth):
            raise TypeError("subtraction borrow guard requires an ArithmeticDigitWidth")
        if type(self.expected_borrows) is not int or not (
            0 <= self.expected_borrows < self.max_operand_digits.value
        ):
            raise ValueError(
                "expected borrow count must be less than the declared operand width"
            )


@dataclass(frozen=True, slots=True)
class SignedSubtractionBranchGuard:
    """Match the exact signed-subtraction magnitude branch for ordered operands."""

    minuend_binding: ArithmeticBindingName
    subtrahend_binding: ArithmeticBindingName
    expected_branch: SignedSubtractionBranch
    max_operand_digits: ArithmeticDigitWidth

    def __post_init__(self) -> None:
        if not isinstance(self.minuend_binding, ArithmeticBindingName) or not isinstance(
            self.subtrahend_binding, ArithmeticBindingName,
        ):
            raise TypeError("signed subtraction branch guard requires typed source bindings")
        if self.minuend_binding == self.subtrahend_binding:
            raise ValueError("signed subtraction branch guard requires distinct source bindings")
        if not isinstance(self.expected_branch, SignedSubtractionBranch):
            raise TypeError("signed subtraction branch guard requires a SignedSubtractionBranch")
        if not isinstance(self.max_operand_digits, ArithmeticDigitWidth):
            raise TypeError("signed subtraction branch guard requires an ArithmeticDigitWidth")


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
    OperandDigitCountGuard,
    OperandDigitAtPositionGuard,
    AdditionCarryCountGuard,
    SubtractionBorrowCountGuard,
    SignedSubtractionBranchGuard,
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
            OperandDigitCountGuard, OperandDigitAtPositionGuard,
            AdditionCarryCountGuard, SubtractionBorrowCountGuard,
            SignedSubtractionBranchGuard,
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
            BoundOperandReference, ArithmeticTemplateConstant,
            ArithmeticTemplateApply, ArithmeticTemplateDecimalShift,
        )):
            raise TypeError("template left operand is not a closed template node")
        if not isinstance(self.right, (
            BoundOperandReference, ArithmeticTemplateConstant,
            ArithmeticTemplateApply, ArithmeticTemplateDecimalShift,
        )):
            raise TypeError("template right operand is not a closed template node")


@dataclass(frozen=True, slots=True)
class ArithmeticTemplateDecimalShift:
    """Apply one exact signed decimal-place shift to a closed template operand."""

    operand: ArithmeticProcedureTemplateNode
    places: DecimalShiftPlaces

    def __post_init__(self) -> None:
        if not isinstance(self.operand, (
            BoundOperandReference, ArithmeticTemplateConstant,
            ArithmeticTemplateApply, ArithmeticTemplateDecimalShift,
        )):
            raise TypeError("decimal-shift template operand is not a closed template node")
        if not isinstance(self.places, DecimalShiftPlaces):
            raise TypeError("decimal-shift template requires DecimalShiftPlaces")


ArithmeticProcedureTemplateNode: TypeAlias = (
    BoundOperandReference
    | ArithmeticTemplateConstant
    | ArithmeticTemplateApply
    | ArithmeticTemplateDecimalShift
)


@dataclass(frozen=True, slots=True)
class ArithmeticProcedureTemplate:
    """Closed expression tree materialized through Rex's exact Expression algebra."""

    result: ArithmeticProcedureTemplateNode

    def __post_init__(self) -> None:
        if not isinstance(self.result, (
            BoundOperandReference, ArithmeticTemplateConstant,
            ArithmeticTemplateApply, ArithmeticTemplateDecimalShift,
        )):
            raise TypeError("procedure template requires a closed expression node")
        node_count, depth = _template_shape(self.result)
        if node_count > 128 or depth > 32:
            raise ValueError("procedure template exceeds the structural size/depth contract")


def _guard_contains_feature(
    guard: ArithmeticStrategyGuard,
    feature_type: type[AdditionCarryCountGuard] | type[SubtractionBorrowCountGuard],
) -> bool:
    """Return whether a guard tree contains one selected digit-state feature."""
    if isinstance(guard, feature_type):
        return True
    if isinstance(guard, AllOfArithmeticGuards):
        return any(_guard_contains_feature(item, feature_type) for item in guard.guards)
    return False


def _subtraction_borrow_bindings(
    guard: ArithmeticStrategyGuard,
) -> tuple[tuple[ArithmeticBindingName, ArithmeticBindingName], ...]:
    """Collect ordered minuend/subtrahend pairs from a possibly nested guard."""
    if isinstance(guard, SubtractionBorrowCountGuard):
        return ((guard.minuend_binding, guard.subtrahend_binding),)
    if isinstance(guard, AllOfArithmeticGuards):
        return tuple(
            pair
            for item in guard.guards
            for pair in _subtraction_borrow_bindings(item)
        )
    return ()


def _signed_subtraction_branch_bindings(
    guard: ArithmeticStrategyGuard,
) -> tuple[tuple[ArithmeticBindingName, ArithmeticBindingName], ...]:
    """Collect ordered signed-source binding pairs from a nested guard."""
    if isinstance(guard, SignedSubtractionBranchGuard):
        return ((guard.minuend_binding, guard.subtrahend_binding),)
    if isinstance(guard, AllOfArithmeticGuards):
        return tuple(
            pair
            for item in guard.guards
            for pair in _signed_subtraction_branch_bindings(item)
        )
    return ()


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
            OperandDigitCountGuard, OperandDigitAtPositionGuard,
            AdditionCarryCountGuard, SubtractionBorrowCountGuard,
            SignedSubtractionBranchGuard,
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
        if (
            _guard_contains_feature(self.guard, AdditionCarryCountGuard)
            and self.source_pattern.operation is not ArithmeticOperationKind.ADDITION
        ):
            raise ValueError("addition carry guards require an addition source pattern")
        borrow_bindings = _subtraction_borrow_bindings(self.guard)
        if borrow_bindings and (
            self.source_pattern.operation is not ArithmeticOperationKind.SUBTRACTION
        ):
            raise ValueError("subtraction borrow guards require a subtraction source pattern")
        source_bindings = (
            self.source_pattern.left_binding,
            self.source_pattern.right_binding,
        )
        if any(pair != source_bindings for pair in borrow_bindings):
            raise ValueError(
                "subtraction borrow guard bindings must match ordered source operands"
            )
        signed_branch_bindings = _signed_subtraction_branch_bindings(self.guard)
        if signed_branch_bindings and (
            self.source_pattern.operation is not ArithmeticOperationKind.SUBTRACTION
        ):
            raise ValueError(
                "signed subtraction branch guards require a subtraction source pattern"
            )
        if any(pair != source_bindings for pair in signed_branch_bindings):
            raise ValueError(
                "signed subtraction branch guard bindings must match ordered source operands"
            )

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
    """User-declared availability set in canonical identity order; tuple order is not priority."""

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
        canonical_references = tuple(sorted(
            self.available_rules,
            key=lambda reference: (reference.rule_id.value, reference.version.value),
        ))
        object.__setattr__(self, "available_rules", canonical_references)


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
            IntegerLiteral, Sum, Difference, Product, ExactQuotient, DecimalShift,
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
        expected = _source_operation_result(self.operation, left, right)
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
        expected = _source_operation_result(self.operation, left, right)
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
            expected = _source_operation_result(operation, left_operand, right_operand)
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
    if isinstance(guard, OperandDigitCountGuard):
        value = abs(values[guard.binding])
        if value >= 10 ** guard.max_operand_digits.value:
            return False
        return len(str(value)) == guard.expected_digits
    if isinstance(guard, OperandDigitAtPositionGuard):
        value = abs(values[guard.binding])
        if value >= 10 ** guard.max_operand_digits.value:
            return False
        remaining = value
        for _ in range(guard.position.value):
            remaining //= 10
        return remaining % 10 == guard.expected_digit
    if isinstance(guard, AdditionCarryCountGuard):
        left = values[guard.left_binding]
        right = values[guard.right_binding]
        if left < 0 or right < 0:
            return False
        width_limit = 10 ** guard.max_operand_digits.value
        if left >= width_limit or right >= width_limit:
            return False
        addition_trace = ColumnAdditionTrace.from_operands(left, right)
        carry_count: int = 0
        for addition_column in addition_trace.columns:
            carry_count += addition_column.outgoing_carry
        return carry_count == guard.expected_carries
    if isinstance(guard, SubtractionBorrowCountGuard):
        minuend = values[guard.minuend_binding]
        subtrahend = values[guard.subtrahend_binding]
        if minuend < 0 or subtrahend < 0 or minuend < subtrahend:
            return False
        width_limit = 10 ** guard.max_operand_digits.value
        if minuend >= width_limit or subtrahend >= width_limit:
            return False
        subtraction_trace = ColumnSubtractionTrace.from_operands(minuend, subtrahend)
        borrow_count: int = 0
        for subtraction_column in subtraction_trace.columns:
            borrow_count += subtraction_column.outgoing_borrow
        return borrow_count == guard.expected_borrows
    if isinstance(guard, SignedSubtractionBranchGuard):
        minuend = values[guard.minuend_binding]
        subtrahend = values[guard.subtrahend_binding]
        width_limit = 10 ** guard.max_operand_digits.value
        if abs(minuend) >= width_limit or abs(subtrahend) >= width_limit:
            return False
        signed_trace = SignedColumnSubtractionTrace.from_operands(minuend, subtrahend)
        return signed_trace.branch is guard.expected_branch
    if isinstance(guard, ExactDivisibilityGuard):
        divisor = values[guard.divisor_binding]
        return divisor != 0 and values[guard.dividend_binding] % divisor == 0
    raise TypeError(f"unsupported arithmetic guard: {type(guard).__name__}")


def _source_operation_result(
    operation: ArithmeticOperationKind,
    left: int,
    right: int,
) -> int:
    """Interpret one closed binary source-operation identity exactly."""
    if operation is ArithmeticOperationKind.ADDITION:
        return left + right
    if operation is ArithmeticOperationKind.SUBTRACTION:
        return left - right
    return left * right


def _materialize(
    node: ArithmeticProcedureTemplateNode,
    values: dict[ArithmeticBindingName, int],
) -> Expression:
    if isinstance(node, BoundOperandReference):
        return IntegerLiteral(values[node.binding])
    if isinstance(node, ArithmeticTemplateConstant):
        return IntegerLiteral(node.value)
    if isinstance(node, ArithmeticTemplateDecimalShift):
        return DecimalShift(_materialize(node.operand, values), node.places)
    if not isinstance(node, ArithmeticTemplateApply):
        raise TypeError(f"unsupported arithmetic template node: {type(node).__name__}")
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
    """Retain the exact shared operation trace for a declarative procedure witness."""
    return expression_operations(expression, path)


def _template_shape(node: ArithmeticProcedureTemplateNode) -> tuple[int, int]:
    if isinstance(node, (BoundOperandReference, ArithmeticTemplateConstant)):
        return 1, 1
    if isinstance(node, ArithmeticTemplateDecimalShift):
        operand_count, operand_depth = _template_shape(node.operand)
        return 1 + operand_count, 1 + operand_depth
    if not isinstance(node, ArithmeticTemplateApply):
        raise TypeError(f"unsupported arithmetic template node: {type(node).__name__}")
    left_count, left_depth = _template_shape(node.left)
    right_count, right_depth = _template_shape(node.right)
    return 1 + left_count + right_count, 1 + max(left_depth, right_depth)


def _template_bindings(node: ArithmeticProcedureTemplateNode) -> set[ArithmeticBindingName]:
    if isinstance(node, BoundOperandReference):
        return {node.binding}
    if isinstance(node, ArithmeticTemplateConstant):
        return set()
    if isinstance(node, ArithmeticTemplateDecimalShift):
        return _template_bindings(node.operand)
    if not isinstance(node, ArithmeticTemplateApply):
        raise TypeError(f"unsupported arithmetic template node: {type(node).__name__}")
    return _template_bindings(node.left) | _template_bindings(node.right)


def _guard_bindings(guard: ArithmeticStrategyGuard) -> set[ArithmeticBindingName]:
    if isinstance(guard, (AlwaysApplicable,)):
        return set()
    if isinstance(guard, AllOfArithmeticGuards):
        result: set[ArithmeticBindingName] = set()
        for item in guard.guards:
            result.update(_guard_bindings(item))
        return result
    if isinstance(guard, (
        OperandDomainGuard, OperandParityGuard, OperandDigitCountGuard,
        OperandDigitAtPositionGuard,
    )):
        return {guard.binding}
    if isinstance(guard, AdditionCarryCountGuard):
        return {guard.left_binding, guard.right_binding}
    if isinstance(guard, (SubtractionBorrowCountGuard, SignedSubtractionBranchGuard)):
        return {guard.minuend_binding, guard.subtrahend_binding}
    if isinstance(guard, ExactDivisibilityGuard):
        return {guard.dividend_binding, guard.divisor_binding}
    raise TypeError(f"unsupported arithmetic guard: {type(guard).__name__}")
