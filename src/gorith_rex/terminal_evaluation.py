"""Procedure-aware terminal evaluation with auditable strategy and cost evidence.

This layer prices a complete terminal Expression as a pure function of the
expression and immutable profile snapshot. It deliberately does not declare
primitive-operation locality: the optimizer must recompute terminal cost for
each state and must not apply locality-dependent leaf pruning or replacement
shortcuts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TypeAlias

from .costs import (
    Cost,
    CostLocality,
    CostModel,
    OperationSite,
    PrimitiveKind,
    PrimitiveOperation,
    VectorOperandSide,
    ZERO_COST,
    declared_cost_locality,
    expression_operations,
)
from .domain import (
    AxisId,
    DecimalShift,
    Difference,
    DotProduct,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    Power,
    Product,
    ShiftedVector,
    Sum,
    TriangularNumber,
    VectorSum,
    expression_value,
)
from .dot_product_strategies import (
    DotProductAdditionNode,
    DotProductEvaluationNode,
    DotProductTerm,
    DotProductTermLeaf,
    DotProductTreeCandidate,
    DotProductTreeGenerationComplete,
    DotProductTreeGenerationTruncated,
    DotProductTreeLimits,
    generate_dot_product_trees,
)
from .evaluation import EvaluationPlan
from .fluency import (
    ArithmeticFactKey,
    ArithmeticFactKind,
    ArithmeticFluencyProfile,
    ArithmeticFluencyProfileId,
    ArithmeticFluencyProfileVersion,
    ArithmeticPersonId,
)
from .product_strategies import (
    ProductEvaluationNode,
    ProductFactor,
    ProductFactorIdentity,
    ProductFactorLeaf,
    ProductMultiplicationNode,
    ProductTreeCandidate,
    ProductTreeGenerationComplete,
    ProductTreeGenerationTruncated,
    ProductTreeLimits,
    generate_product_trees,
)
from .multiplication_procedures import (
    MultiplicationGenerationComplete,
    MultiplicationGenerationTruncated,
    MultiplicationStrategyLimits,
    generate_multiplication_procedures,
)
from .rules.api import RewriteApplication, RewriteCatalogue
from .strategy_catalogue import (
    ArithmeticOperationKind,
    ArithmeticStrategyCandidate,
    ArithmeticStrategyCatalogue,
    ArithmeticStrategyGenerationComplete,
    ArithmeticStrategyGenerationTruncated,
    ArithmeticStrategyLimits,
    ArithmeticStrategyRepertoire,
    generate_arithmetic_strategy_candidates,
)
from .strategy_costs import (
    ArithmeticStrategyCostBreakdown,
    ArithmeticStrategyCostModel,
    CostedDeclarativeArithmeticStrategy,
    CostedDotProductNodeProcedure,
    CostedDotProductTree,
    CostedMultiplicationProcedure,
    CostedProductTree,
    DotProductNodeProcedurePricing,
    DotProductNodeProcedureRefusal,
    DotProductNodeProcedureSelectionEvidence,
    DotProductTreeSelectionEvidence,
    ProductNodeProcedurePricing,
    ProductNodeProcedureRefusal,
    ProductNodeProcedureSelectionEvidence,
    ProductTreeSelectionEvidence,
    CostedSumStrategy,
    MultiplicationChoiceSelectionEvidence,
    TerminalStrategyChoiceEvidence,
    WorkingMemoryFootprint,
    price_declarative_arithmetic_strategy,
    price_dot_product_tree_candidate,
    price_multiplication_procedure_candidate,
    price_product_node_procedure_candidate,
    price_product_tree_candidate,
    price_sum_strategy_candidate,
)
from .sum_strategies import (
    SumAddend,
    SumAddendIdentity,
    SumStrategyGenerationComplete,
    SumStrategyGenerationResult,
    SumStrategyGenerationTruncated,
    SumStrategyLimits,
    generate_sum_strategies,
)


TerminalCandidateGeneration: TypeAlias = (
    SumStrategyGenerationComplete
    | SumStrategyGenerationTruncated
    | MultiplicationGenerationComplete
    | MultiplicationGenerationTruncated
    | ProductTreeGenerationComplete
    | ProductTreeGenerationTruncated
    | DotProductTreeGenerationComplete
    | DotProductTreeGenerationTruncated
    | ArithmeticStrategyGenerationComplete
    | ArithmeticStrategyGenerationTruncated
    | ProductNodeProcedureRefusal
    | DotProductNodeProcedureRefusal
)
TerminalProcedureAlternative: TypeAlias = (
    CostedSumStrategy
    | CostedMultiplicationProcedure
    | CostedDeclarativeArithmeticStrategy
    | CostedProductTree
    | CostedDotProductTree
)


@dataclass(frozen=True, slots=True)
class TerminalOperationPricing:
    """Selected typed procedure and every priced alternative for one source node."""

    site: OperationSite
    kind: PrimitiveKind
    operands: tuple[int, ...]
    result: int
    alternatives: tuple[TerminalProcedureAlternative, ...]
    selected: TerminalProcedureAlternative
    candidate_generation: tuple[TerminalCandidateGeneration, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.site, OperationSite):
            raise TypeError("terminal operation requires an OperationSite")
        if not isinstance(self.kind, PrimitiveKind) or self.kind not in (
            PrimitiveKind.ADDITION,
            PrimitiveKind.MULTIPLICATION,
        ):
            raise ValueError("terminal procedure pricing supports only addition and multiplication")
        if not isinstance(self.operands, tuple) or len(self.operands) < 2 or any(
            type(value) is not int for value in self.operands
        ):
            raise TypeError("terminal operation requires at least two exact integer operands")
        if type(self.result) is not int:
            raise TypeError("terminal operation result must be an exact integer")
        expected = (
            sum(self.operands)
            if self.kind is PrimitiveKind.ADDITION
            else _product(self.operands)
        )
        if self.result != expected:
            raise ValueError("terminal operation result does not match its exact operands")
        if not isinstance(self.alternatives, tuple) or not self.alternatives:
            raise ValueError("terminal operation pricing requires at least one alternative")
        if any(not isinstance(item, (
            CostedSumStrategy,
            CostedMultiplicationProcedure,
            CostedDeclarativeArithmeticStrategy,
            CostedProductTree,
            CostedDotProductTree,
        )) for item in self.alternatives):
            raise TypeError("terminal operation alternatives contain an unsupported procedure")
        if self.selected != self.alternatives[0]:
            raise ValueError("selected terminal procedure must be the least-cost ranked alternative")
        expected_order = tuple(sorted(
            self.alternatives,
            key=lambda item: (_alternative_cost(item).amount, _alternative_id(item)),
        ))
        if expected_order != self.alternatives:
            raise ValueError("terminal procedure alternatives must be cost-ranked deterministically")
        if not isinstance(self.candidate_generation, tuple) or not self.candidate_generation:
            raise ValueError("terminal operation must preserve candidate-generation evidence")
        if any(not isinstance(item, (
            SumStrategyGenerationComplete,
            SumStrategyGenerationTruncated,
            MultiplicationGenerationComplete,
            MultiplicationGenerationTruncated,
            ProductTreeGenerationComplete,
            ProductTreeGenerationTruncated,
            DotProductTreeGenerationComplete,
            DotProductTreeGenerationTruncated,
            ArithmeticStrategyGenerationComplete,
            ArithmeticStrategyGenerationTruncated,
            ProductNodeProcedureRefusal,
            DotProductNodeProcedureRefusal,
        )) for item in self.candidate_generation):
            raise TypeError("terminal candidate-generation evidence contains an unknown result")

        dot_product_alternatives = tuple(
            item for item in self.alternatives if isinstance(item, CostedDotProductTree)
        )
        if dot_product_alternatives:
            if len(dot_product_alternatives) != len(self.alternatives):
                raise TypeError("dot-product accumulation pricing cannot mix tree and non-tree alternatives")
            if self.kind is not PrimitiveKind.ADDITION:
                raise ValueError("dot-product accumulation trees price an addition operation")
            if not isinstance(
                self.candidate_generation[0],
                (DotProductTreeGenerationComplete, DotProductTreeGenerationTruncated),
            ):
                raise ValueError("dot-product terminal pricing must retain its source tree generation first")
            tree_generation = self.candidate_generation[0]
            if not tree_generation.candidates:
                raise ValueError("dot-product terminal pricing requires generated source trees")
            source_terms = tree_generation.candidates[0].source_terms
            expected_operands = tuple(term.value for term in source_terms)
            if self.operands != expected_operands:
                raise ValueError("dot-product accumulation operands differ from the exact AxisId source terms")
            if any(
                candidate.source_terms != source_terms
                for candidate in tree_generation.candidates
            ):
                raise ValueError("dot-product generation candidates disagree on source AxisId/factor identity")
            generated_candidates = set(tree_generation.candidates)
            if any(item.candidate not in generated_candidates for item in dot_product_alternatives):
                raise ValueError("priced dot-product tree is absent from its retained generation result")
            if len({item.strategy_id for item in dot_product_alternatives}) != len(dot_product_alternatives):
                raise ValueError("dot-product terminal alternatives contain duplicate tree identities")
            if any(
                item.selection_evidence.candidate_count != len(dot_product_alternatives)
                or item.selection_evidence.candidate_generation_complete
                is not self.candidate_generation_complete
                for item in dot_product_alternatives
            ):
                raise ValueError("dot-product tree selection evidence differs from terminal generation status")

    @property
    def expression_path(self) -> tuple[int, ...]:
        return self.site.expression_path

    @property
    def selected_strategy_id(self) -> str:
        return _alternative_id(self.selected)

    @property
    def candidate_generation_complete(self) -> bool:
        return all(_generation_is_complete(item) for item in self.candidate_generation)


class TerminalFallbackReason(StrEnum):
    PROFILE_DOMAIN_UNSUPPORTED = "profile_domain_unsupported"
    CANDIDATE_GENERATION_EXHAUSTED = "candidate_generation_exhausted"
    UNSUPPORTED_PRIMITIVE = "unsupported_primitive"
    COMPOSITE_VECTOR_SUM = "composite_vector_sum"


@dataclass(frozen=True, slots=True)
class TerminalPrimitiveFallback:
    """Exact primitive operations priced by the legacy CostModel, with an explicit cause."""

    expression_path: tuple[int, ...]
    reason: TerminalFallbackReason
    operations: tuple[PrimitiveOperation, ...]
    candidate_generation: tuple[TerminalCandidateGeneration, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.expression_path, tuple) or any(
            type(index) is not int or index < 0 for index in self.expression_path
        ):
            raise ValueError("fallback expression path must contain non-negative integer indices")
        if not isinstance(self.reason, TerminalFallbackReason):
            raise TypeError("terminal fallback requires a typed reason")
        if not isinstance(self.operations, tuple) or not self.operations:
            raise ValueError("terminal fallback requires at least one primitive operation")
        if any(not isinstance(item, PrimitiveOperation) for item in self.operations):
            raise TypeError("terminal fallback operations must be typed PrimitiveOperation values")
        if not isinstance(self.candidate_generation, tuple):
            raise TypeError("fallback candidate-generation evidence must be immutable")
        if any(not isinstance(item, (
            SumStrategyGenerationComplete,
            SumStrategyGenerationTruncated,
            MultiplicationGenerationComplete,
            MultiplicationGenerationTruncated,
            ProductTreeGenerationComplete,
            ProductTreeGenerationTruncated,
            DotProductTreeGenerationComplete,
            DotProductTreeGenerationTruncated,
            ArithmeticStrategyGenerationComplete,
            ArithmeticStrategyGenerationTruncated,
            ProductNodeProcedureRefusal,
            DotProductNodeProcedureRefusal,
        )) for item in self.candidate_generation):
            raise TypeError("fallback candidate-generation evidence contains an unknown result")


TerminalEvaluationDecision: TypeAlias = TerminalOperationPricing | TerminalPrimitiveFallback


@dataclass(frozen=True, slots=True)
class TerminalEvaluationCostBreakdown:
    """Separate strategy components from the legacy primitive-operation remainder."""

    retrieval: Cost
    procedure_execution: Cost
    recognition: Cost
    selection: Cost
    reorganization: Cost
    working_memory: Cost
    legacy_primitive_operations: Cost

    def __post_init__(self) -> None:
        if any(not isinstance(item, Cost) for item in (
            self.retrieval,
            self.procedure_execution,
            self.recognition,
            self.selection,
            self.reorganization,
            self.working_memory,
            self.legacy_primitive_operations,
        )):
            raise TypeError("terminal evaluation breakdown requires Cost for every component")

    @property
    def strategy_cost(self) -> Cost:
        return (
            self.retrieval
            + self.procedure_execution
            + self.recognition
            + self.selection
            + self.reorganization
            + self.working_memory
        )

    @property
    def total(self) -> Cost:
        return self.strategy_cost + self.legacy_primitive_operations


def _expression_at_path(expression: Expression, path: tuple[int, ...]) -> Expression:
    """Resolve the exact source expression addressed by a terminal operation path."""
    current = expression
    for index in path:
        if type(index) is not int or index < 0:
            raise ValueError("terminal expression path must contain non-negative child indices")
        if isinstance(current, Sum):
            if index >= len(current.terms):
                raise ValueError("terminal expression path exceeds a Sum's source terms")
            current = current.terms[index]
        elif isinstance(current, Product):
            if index not in (0, 1):
                raise ValueError("terminal expression path must select a Product child")
            current = current.left if index == 0 else current.right
        elif isinstance(current, Difference):
            if index not in (0, 1):
                raise ValueError("terminal expression path must select a Difference child")
            current = current.minuend if index == 0 else current.subtrahend
        elif isinstance(current, ExactQuotient):
            if index not in (0, 1):
                raise ValueError("terminal expression path must select an ExactQuotient child")
            current = current.numerator if index == 0 else current.denominator
        elif isinstance(current, Power):
            if index != 0:
                raise ValueError("terminal expression path must select the Power base")
            current = current.base
        else:
            raise ValueError("terminal expression path descends through a leaf expression")
    return current


@dataclass(frozen=True, slots=True)
class ProcedureAwareTerminalEvaluation:
    """Complete, reproducible terminal evaluation and its selected execution evidence."""

    expression: Expression
    evaluation_plan: EvaluationPlan
    profile_person_id: ArithmeticPersonId
    profile_id: ArithmeticFluencyProfileId
    profile_version: ArithmeticFluencyProfileVersion
    base_cost_model_identity: str
    strategy_cost_model_identity: str
    decisions: tuple[TerminalEvaluationDecision, ...]
    primitive_operations: tuple[PrimitiveOperation, ...]
    breakdown: TerminalEvaluationCostBreakdown
    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.evaluation_plan, EvaluationPlan):
            raise TypeError("procedure-aware terminal evaluation requires an EvaluationPlan")
        if self.evaluation_plan.source != self.expression:
            raise ValueError("terminal evaluation plan must describe the exact terminal expression")
        if not isinstance(self.profile_person_id, ArithmeticPersonId):
            raise TypeError("terminal evaluation must retain the exact profile person identity")
        if not isinstance(self.profile_id, ArithmeticFluencyProfileId):
            raise TypeError("terminal evaluation must retain the typed profile identity")
        if not isinstance(self.profile_version, ArithmeticFluencyProfileVersion):
            raise TypeError("terminal evaluation must retain the typed profile version")
        if not isinstance(self.base_cost_model_identity, str) or not self.base_cost_model_identity.strip():
            raise ValueError("terminal evaluation must retain the base cost-model identity")
        if not isinstance(self.strategy_cost_model_identity, str) or not self.strategy_cost_model_identity.strip():
            raise ValueError("terminal evaluation must retain the strategy cost-model identity")
        if not isinstance(self.decisions, tuple) or any(not isinstance(item, (
            TerminalOperationPricing, TerminalPrimitiveFallback,
        )) for item in self.decisions):
            raise TypeError("terminal evaluation decisions must be immutable and typed")
        if not isinstance(self.primitive_operations, tuple) or any(
            not isinstance(item, PrimitiveOperation) for item in self.primitive_operations
        ):
            raise TypeError("terminal evaluation primitive operations must be immutable and typed")
        if not isinstance(self.breakdown, TerminalEvaluationCostBreakdown):
            raise TypeError("terminal evaluation requires a TerminalEvaluationCostBreakdown")
        expected_value = expression_value(self.expression)
        if type(self.value) is not int or self.value != expected_value:
            raise ValueError("terminal evaluation value differs from exact expression interpretation")
        retained = tuple(
            operation
            for decision in self.decisions
            if isinstance(decision, TerminalPrimitiveFallback)
            for operation in decision.operations
        )
        if retained != self.primitive_operations:
            raise ValueError("terminal primitive trace differs from its fallback evidence")
        selected_breakdowns = tuple(
            decision.selected.breakdown
            for decision in self.decisions
            if isinstance(decision, TerminalOperationPricing)
        )
        expected_strategy_costs = (
            sum((item.retrieval for item in selected_breakdowns), ZERO_COST),
            sum((item.procedure_execution for item in selected_breakdowns), ZERO_COST),
            sum((item.recognition for item in selected_breakdowns), ZERO_COST),
            sum((item.selection for item in selected_breakdowns), ZERO_COST),
            sum((item.reorganization for item in selected_breakdowns), ZERO_COST),
            sum((item.working_memory for item in selected_breakdowns), ZERO_COST),
        )
        actual_strategy_costs = (
            self.breakdown.retrieval,
            self.breakdown.procedure_execution,
            self.breakdown.recognition,
            self.breakdown.selection,
            self.breakdown.reorganization,
            self.breakdown.working_memory,
        )
        if actual_strategy_costs != expected_strategy_costs:
            raise ValueError("terminal strategy breakdown differs from the selected procedures")

        for dot_pricing in (
            decision
            for decision in self.decisions
            if isinstance(decision, TerminalOperationPricing)
            and any(isinstance(item, CostedDotProductTree) for item in decision.alternatives)
        ):
            tree_generation = dot_pricing.candidate_generation[0]
            if not isinstance(
                tree_generation,
                (DotProductTreeGenerationComplete, DotProductTreeGenerationTruncated),
            ):
                raise TypeError("dot-product pricing lost its source tree generation")
            source_terms = tree_generation.candidates[0].source_terms
            source_expression = _expression_at_path(
                self.expression, dot_pricing.expression_path,
            )
            if not isinstance(source_expression, DotProduct):
                raise ValueError("dot-product tree pricing path does not identify a DotProduct source")
            expected_source_terms = tuple(
                DotProductTerm(axis, left, right)
                for axis, left, right in source_expression.axis_pairs
            )
            if source_terms != expected_source_terms:
                raise ValueError(
                    "dot-product tree source AxisId/factor terms differ from the terminal expression"
                )
            for term in source_terms:
                expected_site = OperationSite(dot_pricing.expression_path, term.axis)
                matching_operations = tuple(
                    (decision.site, decision.operands, decision.result)
                    for decision in self.decisions
                    if isinstance(decision, TerminalOperationPricing)
                    and decision.kind is PrimitiveKind.MULTIPLICATION
                    and decision.site == expected_site
                )
                matching_fallbacks = tuple(
                    (operation.site, operation.operands, operation.result)
                    for decision in self.decisions
                    if isinstance(decision, TerminalPrimitiveFallback)
                    for operation in decision.operations
                    if operation.kind is PrimitiveKind.MULTIPLICATION
                    and operation.site == expected_site
                )
                component_pricing = matching_operations + matching_fallbacks
                if len(component_pricing) != 1:
                    raise ValueError(
                        "each dot-product AxisId component multiplication must be priced exactly once"
                    )
                _, operands, result = component_pricing[0]
                if operands != (term.left_factor, term.right_factor) or result != term.value:
                    raise ValueError(
                        "dot-product component pricing differs from its AxisId-paired source factors"
                    )

    @property
    def cost(self) -> Cost:
        return self.breakdown.total

    @property
    def candidate_generation_complete(self) -> bool:
        return all(
            _generation_is_complete(generation)
            for decision in self.decisions
            for generation in decision.candidate_generation
        )


@dataclass(frozen=True, slots=True)
class ProcedureAwareCostModel:
    """Explicit composition of rewrite/legacy costs with procedure-aware terminal pricing.

    For addition and multiplication that receive a verified strategy, the chosen
    strategy cost replaces the base CostModel primitive price for that operation.
    This is a distinct optimizer model variant, not a legacy CostModel. It
    exposes no primitive_cost callback, so expression_cost cannot be applied
    accidentally and omit the procedure-aware terminal contribution.
    Unsupported operations and the explicit VectorSum fallback retain the
    exact legacy primitive-cost path. DotProduct components are priced once
    by stable AxisId, then bounded accumulation trees price only their internal
    additions; aggregate dot-product latency is not projected into primitive
    fluency.

    No cost_locality declaration is exposed. Terminal strategy selection and
    tree-wide cost depend on the complete current expression/profile snapshot, so
    the optimizer recomputes terminal cost for each state and disables all
    locality-dependent pruning and replacement-cost shortcuts. The profile and
    catalogues are immutable for the entire call.
    """

    base_cost_model: CostModel
    profile: ArithmeticFluencyProfile
    strategy_cost_model: ArithmeticStrategyCostModel
    strategy_catalogue: ArithmeticStrategyCatalogue
    repertoire: ArithmeticStrategyRepertoire
    strategy_limits: ArithmeticStrategyLimits = ArithmeticStrategyLimits()
    sum_limits: SumStrategyLimits = SumStrategyLimits()
    multiplication_limits: MultiplicationStrategyLimits = MultiplicationStrategyLimits()
    product_tree_limits: ProductTreeLimits = ProductTreeLimits()
    dot_product_tree_limits: DotProductTreeLimits = DotProductTreeLimits()

    def __post_init__(self) -> None:
        if not isinstance(self.profile, ArithmeticFluencyProfile):
            raise TypeError("procedure-aware costing requires an ArithmeticFluencyProfile snapshot")
        if not isinstance(self.strategy_catalogue, ArithmeticStrategyCatalogue):
            raise TypeError("procedure-aware costing requires an ArithmeticStrategyCatalogue")
        if not isinstance(self.repertoire, ArithmeticStrategyRepertoire):
            raise TypeError("procedure-aware costing requires an ArithmeticStrategyRepertoire")
        if not isinstance(self.strategy_limits, ArithmeticStrategyLimits):
            raise TypeError("procedure-aware costing requires ArithmeticStrategyLimits")
        if not isinstance(self.sum_limits, SumStrategyLimits):
            raise TypeError("procedure-aware costing requires SumStrategyLimits")
        if not isinstance(self.multiplication_limits, MultiplicationStrategyLimits):
            raise TypeError("procedure-aware costing requires MultiplicationStrategyLimits")
        if not isinstance(self.product_tree_limits, ProductTreeLimits):
            raise TypeError("procedure-aware costing requires ProductTreeLimits")
        if not isinstance(self.dot_product_tree_limits, DotProductTreeLimits):
            raise TypeError("procedure-aware costing requires DotProductTreeLimits")
        base_identity = self.base_cost_model.identity
        if not isinstance(base_identity, str) or not base_identity.strip():
            raise ValueError("base CostModel identity must not be empty")
        if declared_cost_locality(self.base_cost_model) is CostLocality.NON_LOCAL:
            raise ValueError(
                "procedure-aware terminal costing refuses a non-local base CostModel; "
                "history-dependent rewrite costs require the extended search contract"
            )
        _validate_arithmetic_strategy_cost_model(self.strategy_cost_model)
        for reference in self.repertoire.available_rules:
            self.strategy_catalogue.resolve(reference)

    @property
    def identity(self) -> str:
        catalogue_versions = tuple(sorted(
            (rule.rule_id.value, rule.version.value)
            for rule in self.strategy_catalogue.rules
        ))
        repertoire_versions = tuple(
            (reference.rule_id.value, reference.version.value)
            for reference in self.repertoire.available_rules
        )
        return "|".join((
            "procedure-aware-terminal-v4",
            self.base_cost_model.identity,
            self.profile.person_id.value,
            self.profile.profile_id.value,
            str(self.profile.version.value),
            self.strategy_cost_model.identity,
            repr(catalogue_versions),
            repr(repertoire_versions),
            repr(self.strategy_limits),
            repr(self.sum_limits),
            repr(self.multiplication_limits),
            repr(self.product_tree_limits),
            repr(self.dot_product_tree_limits),
        ))

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        """Delegate rewrite-edge prices unchanged to the original CostModel."""
        return self.base_cost_model.rewrite_cost(application)

    def validate_catalogue(self, catalogue: RewriteCatalogue) -> None:
        """Preserve any explicit rewrite-catalogue validation on the wrapped model."""
        validator = getattr(self.base_cost_model, "validate_catalogue", None)
        if callable(validator):
            validator(catalogue)

    def terminal_evaluation(
        self,
        expression: Expression,
        evaluation_plan: EvaluationPlan,
    ) -> ProcedureAwareTerminalEvaluation:
        """Price the full expression once and retain the selected replayable procedure data."""
        return _evaluate_terminal_expression(expression, evaluation_plan, self)


@dataclass(slots=True)
class _PricingAccumulator:
    retrieval: Cost = ZERO_COST
    procedure_execution: Cost = ZERO_COST
    recognition: Cost = ZERO_COST
    selection: Cost = ZERO_COST
    reorganization: Cost = ZERO_COST
    working_memory: Cost = ZERO_COST
    legacy_primitive_operations: Cost = ZERO_COST
    decisions: list[TerminalEvaluationDecision] = field(default_factory=list)
    primitive_operations: list[PrimitiveOperation] = field(default_factory=list)

    def add_strategy(self, breakdown: ArithmeticStrategyCostBreakdown) -> None:
        self.retrieval += breakdown.retrieval
        self.procedure_execution += breakdown.procedure_execution
        self.recognition += breakdown.recognition
        self.selection += breakdown.selection
        self.reorganization += breakdown.reorganization
        self.working_memory += breakdown.working_memory

    def add_primitive(self, operation: PrimitiveOperation, model: CostModel) -> None:
        self.primitive_operations.append(operation)
        self.legacy_primitive_operations += model.primitive_cost(operation)


def _evaluate_terminal_expression(
    expression: Expression,
    evaluation_plan: EvaluationPlan,
    model: ProcedureAwareCostModel,
) -> ProcedureAwareTerminalEvaluation:
    if evaluation_plan.source != expression:
        raise ValueError("terminal evaluation plan source must equal the priced expression")
    accumulator = _PricingAccumulator()
    _price_expression(expression, (), model, accumulator)
    return ProcedureAwareTerminalEvaluation(
        expression=expression,
        evaluation_plan=evaluation_plan,
        profile_person_id=model.profile.person_id,
        profile_id=model.profile.profile_id,
        profile_version=model.profile.version,
        base_cost_model_identity=model.base_cost_model.identity,
        strategy_cost_model_identity=model.strategy_cost_model.identity,
        decisions=tuple(accumulator.decisions),
        primitive_operations=tuple(accumulator.primitive_operations),
        breakdown=TerminalEvaluationCostBreakdown(
            retrieval=accumulator.retrieval,
            procedure_execution=accumulator.procedure_execution,
            recognition=accumulator.recognition,
            selection=accumulator.selection,
            reorganization=accumulator.reorganization,
            working_memory=accumulator.working_memory,
            legacy_primitive_operations=accumulator.legacy_primitive_operations,
        ),
        value=expression_value(expression),
    )


def _price_expression(
    expression: Expression,
    path: tuple[int, ...],
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
) -> None:
    if isinstance(expression, (IntegerLiteral, TriangularNumber)):
        return
    if isinstance(expression, Sum):
        for index, term in enumerate(expression.terms):
            _price_expression(term, path + (index,), model, total)
        operands = tuple(expression_value(term) for term in expression.terms)
        if any(value < 0 for value in operands):
            operations = expression_operations(
                Sum(tuple(IntegerLiteral(value) for value in operands)), path,
            )
            _record_fallback(
                path, TerminalFallbackReason.PROFILE_DOMAIN_UNSUPPORTED,
                operations, (), model, total,
            )
            return
        _price_sum_operation(path, operands, model, total)
        return
    if isinstance(expression, Product):
        factors = _flatten_product_expression(expression, path)
        factor_values = tuple(expression_value(factor) for _, factor in factors)
        if (
            3 <= len(factors) <= model.product_tree_limits.max_factors
            and all(value >= 0 for value in factor_values)
        ):
            for factor_path, factor_expression in factors:
                _price_expression(factor_expression, factor_path, model, total)
            product_factors = tuple(
                ProductFactor(ProductFactorIdentity(factor_path), value)
                for (factor_path, _), value in zip(factors, factor_values, strict=True)
            )
            _price_product_tree_operation(expression, path, product_factors, model, total)
            return

        _price_expression(expression.left, path + (0,), model, total)
        _price_expression(expression.right, path + (1,), model, total)
        left = expression_value(expression.left)
        right = expression_value(expression.right)
        if left < 0 or right < 0:
            operation = PrimitiveOperation(
                PrimitiveKind.MULTIPLICATION, (left, right), left * right, OperationSite(path),
            )
            _record_fallback(
                path,
                TerminalFallbackReason.PROFILE_DOMAIN_UNSUPPORTED,
                (operation,),
                (),
                model,
                total,
            )
            return
        _price_product_operation(path, left, right, model, total)
        return
    if isinstance(expression, Difference):
        _price_expression(expression.minuend, path + (0,), model, total)
        _price_expression(expression.subtrahend, path + (1,), model, total)
        left = expression_value(expression.minuend)
        right = expression_value(expression.subtrahend)
        operation = PrimitiveOperation(
            PrimitiveKind.SUBTRACTION, (left, right), left - right, OperationSite(path),
        )
        _record_fallback(
            path, TerminalFallbackReason.UNSUPPORTED_PRIMITIVE, (operation,), (), model, total,
        )
        return
    if isinstance(expression, ExactQuotient):
        _price_expression(expression.numerator, path + (0,), model, total)
        _price_expression(expression.denominator, path + (1,), model, total)
        numerator = expression_value(expression.numerator)
        denominator = expression_value(expression.denominator)
        operation = PrimitiveOperation(
            PrimitiveKind.EXACT_DIVISION, (numerator, denominator),
            numerator // denominator, OperationSite(path),
        )
        _record_fallback(
            path, TerminalFallbackReason.UNSUPPORTED_PRIMITIVE, (operation,), (), model, total,
        )
        return
    if isinstance(expression, DecimalShift):
        _price_expression(expression.operand, path + (0,), model, total)
        operand = expression_value(expression.operand)
        operation = PrimitiveOperation(
            PrimitiveKind.DECIMAL_SHIFT,
            (operand, expression.places.value),
            expression_value(expression),
            OperationSite(path),
        )
        _record_fallback(
            path,
            TerminalFallbackReason.UNSUPPORTED_PRIMITIVE,
            (operation,),
            (),
            model,
            total,
        )
        return
    if isinstance(expression, Power):
        _price_expression(expression.base, path + (0,), model, total)
        base = expression_value(expression.base)
        operation = PrimitiveOperation(
            PrimitiveKind.POWER, (base, expression.exponent),
            base ** expression.exponent, OperationSite(path),
        )
        _record_fallback(
            path, TerminalFallbackReason.UNSUPPORTED_PRIMITIVE, (operation,), (), model, total,
        )
        return
    if isinstance(expression, DotProduct):
        _price_dot_product(expression, path, model, total)
        return
    if isinstance(expression, VectorSum):
        operations = expression_operations(expression, path)
        if operations:
            _record_fallback(
                path, TerminalFallbackReason.COMPOSITE_VECTOR_SUM, operations, (), model, total,
            )
        return
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")


def _price_sum_operation(
    path: tuple[int, ...],
    operands: tuple[int, ...],
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
    site: OperationSite | None = None,
    additional_generation: tuple[TerminalCandidateGeneration, ...] = (),
) -> None:
    operation_site = site if site is not None else OperationSite(path)
    source_scope = _operation_source_scope(operation_site, PrimitiveKind.ADDITION)
    addends = tuple(
        SumAddend(
            SumAddendIdentity(f"{source_scope}:term:{index}"),
            value,
        )
        for index, value in enumerate(operands)
    )
    generation: SumStrategyGenerationResult = generate_sum_strategies(
        addends, model.profile, model.sum_limits,
    )
    generations: list[TerminalCandidateGeneration] = list(additional_generation)
    generations.append(generation)
    declared: tuple[ArithmeticStrategyCandidate, ...] = ()
    declared_generation: ArithmeticStrategyGenerationComplete | ArithmeticStrategyGenerationTruncated | None = None
    if len(operands) == 2:
        declared_generation = generate_arithmetic_strategy_candidates(
            model.strategy_catalogue,
            model.repertoire,
            ArithmeticOperationKind.ADDITION,
            operands[0],
            operands[1],
            model.strategy_limits,
        )
        generations.append(declared_generation)
        declared = declared_generation.candidates

    builtin_candidates = generation.candidates
    candidate_count = len(builtin_candidates) + len(declared)
    complete = all(_generation_is_complete(item) for item in generations)
    alternatives: list[TerminalProcedureAlternative] = []
    for strategy in builtin_candidates:
        selection = TerminalStrategyChoiceEvidence(
            candidate_count,
            strategy.strategy_id,
            complete,
            strategy.selection,
        )
        alternatives.append(price_sum_strategy_candidate(
            strategy, model.strategy_cost_model, selection,
        ))
    for candidate in declared:
        selection = TerminalStrategyChoiceEvidence(
            candidate_count,
            candidate.strategy_id,
            complete,
            candidate.witness.rule_reference,
        )
        alternatives.append(price_declarative_arithmetic_strategy(
            candidate, model.strategy_cost_model, selection,
        ))
    ranked = tuple(sorted(
        alternatives,
        key=lambda item: (_alternative_cost(item).amount, _alternative_id(item)),
    ))
    if not ranked:
        operations = (
            (PrimitiveOperation(
                PrimitiveKind.ADDITION,
                (operands[0], operands[1]),
                sum(operands),
                operation_site,
            ),)
            if len(operands) == 2
            else expression_operations(
                Sum(tuple(IntegerLiteral(value) for value in operands)), path,
            )
        )
        _record_fallback(
            path,
            TerminalFallbackReason.CANDIDATE_GENERATION_EXHAUSTED,
            operations,
            tuple(generations),
            model,
            total,
        )
        return
    total.add_strategy(ranked[0].breakdown)
    total.decisions.append(TerminalOperationPricing(
        operation_site,
        PrimitiveKind.ADDITION,
        operands,
        sum(operands),
        ranked,
        ranked[0],
        tuple(generations),
    ))


def _price_product_operation(
    path: tuple[int, ...],
    left: int,
    right: int,
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
    site: OperationSite | None = None,
) -> None:
    operation_site = site if site is not None else OperationSite(path)
    target = ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, left, right)
    generation = generate_multiplication_procedures(
        target, model.profile, model.multiplication_limits,
    )
    declared_generation = generate_arithmetic_strategy_candidates(
        model.strategy_catalogue,
        model.repertoire,
        ArithmeticOperationKind.MULTIPLICATION,
        left,
        right,
        model.strategy_limits,
    )
    generations: tuple[TerminalCandidateGeneration, ...] = (
        generation, declared_generation,
    )
    builtin_candidates = generation.candidates
    declared_candidates = declared_generation.candidates
    candidate_count = len(builtin_candidates) + len(declared_candidates)
    complete = (
        isinstance(generation, MultiplicationGenerationComplete)
        and isinstance(declared_generation, ArithmeticStrategyGenerationComplete)
    )
    alternatives: list[TerminalProcedureAlternative] = []
    for builtin_candidate in builtin_candidates:
        source_evidence = MultiplicationChoiceSelectionEvidence(
            candidate_count, builtin_candidate.strategy_id, complete,
        )
        selection = TerminalStrategyChoiceEvidence(
            candidate_count, builtin_candidate.strategy_id, complete, source_evidence,
        )
        alternatives.append(price_multiplication_procedure_candidate(
            builtin_candidate, model.strategy_cost_model, selection,
        ))
    for declarative_candidate in declared_candidates:
        selection = TerminalStrategyChoiceEvidence(
            candidate_count,
            declarative_candidate.strategy_id,
            complete,
            declarative_candidate.witness.rule_reference,
        )
        alternatives.append(price_declarative_arithmetic_strategy(
            declarative_candidate, model.strategy_cost_model, selection,
        ))
    ranked = tuple(sorted(
        alternatives,
        key=lambda item: (_alternative_cost(item).amount, _alternative_id(item)),
    ))
    if not ranked:
        operation = PrimitiveOperation(
            PrimitiveKind.MULTIPLICATION, (left, right), left * right, operation_site,
        )
        _record_fallback(
            path,
            TerminalFallbackReason.CANDIDATE_GENERATION_EXHAUSTED,
            (operation,),
            generations,
            model,
            total,
        )
        return
    total.add_strategy(ranked[0].breakdown)
    total.decisions.append(TerminalOperationPricing(
        operation_site,
        PrimitiveKind.MULTIPLICATION,
        (left, right),
        left * right,
        ranked,
        ranked[0],
        generations,
    ))


def _flatten_product_expression(
    expression: Expression,
    path: tuple[int, ...],
) -> tuple[tuple[tuple[int, ...], Expression], ...]:
    """Flatten only associative Product nodes, retaining each original leaf path."""
    factors: list[tuple[tuple[int, ...], Expression]] = []

    def visit(node: Expression, node_path: tuple[int, ...]) -> None:
        if isinstance(node, Product):
            visit(node.left, node_path + (0,))
            visit(node.right, node_path + (1,))
        else:
            factors.append((node_path, node))

    visit(expression, path)
    return tuple(factors)


def _walk_product_nodes(
    root: ProductEvaluationNode,
    tree_path: tuple[int, ...] = (),
) -> tuple[tuple[tuple[int, ...], ProductMultiplicationNode], ...]:
    if isinstance(root, ProductFactorLeaf):
        return ()
    if not isinstance(root, ProductMultiplicationNode):
        raise TypeError("product tree contains an unsupported evaluation node")
    return (
        _walk_product_nodes(root.left, tree_path + (0,))
        + _walk_product_nodes(root.right, tree_path + (1,))
        + ((tree_path, root),)
    )


def _price_product_tree_operation(
    expression: Product,
    path: tuple[int, ...],
    factors: tuple[ProductFactor, ...],
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
) -> None:
    generation = generate_product_trees(factors, model.product_tree_limits)
    candidate_generation: list[TerminalCandidateGeneration] = [generation]
    priced_candidates: list[
        tuple[ProductTreeCandidate, tuple[ProductNodeProcedurePricing, ...]]
    ] = []

    for product_candidate in generation.candidates:
        node_pricings: list[ProductNodeProcedurePricing] = []
        tree_is_priceable = True
        for tree_path, node in _walk_product_nodes(product_candidate.root):
            left, right = node.left_operand, node.right_operand
            multiplication_generation = generate_multiplication_procedures(
                ArithmeticFactKey.of(ArithmeticFactKind.MULTIPLICATION, left, right),
                model.profile,
                model.multiplication_limits,
            )
            declarative_generation = generate_arithmetic_strategy_candidates(
                model.strategy_catalogue,
                model.repertoire,
                ArithmeticOperationKind.MULTIPLICATION,
                left,
                right,
                model.strategy_limits,
            )
            node_generations = (multiplication_generation, declarative_generation)
            candidate_generation.extend(node_generations)
            candidate_count = (
                len(multiplication_generation.candidates)
                + len(declarative_generation.candidates)
            )
            if candidate_count == 0:
                candidate_generation.append(ProductNodeProcedureRefusal(
                    product_candidate.strategy_id,
                    tree_path,
                    node,
                    node_generations,
                ))
                tree_is_priceable = False
                break

            node_complete = (
                isinstance(multiplication_generation, MultiplicationGenerationComplete)
                and isinstance(declarative_generation, ArithmeticStrategyGenerationComplete)
            )
            alternatives = []
            for procedure_candidate in multiplication_generation.candidates:
                evidence = ProductNodeProcedureSelectionEvidence(
                    product_candidate.strategy_id,
                    tree_path,
                    candidate_count,
                    procedure_candidate.strategy_id,
                    node_complete,
                )
                alternatives.append(price_product_node_procedure_candidate(
                    procedure_candidate, model.strategy_cost_model, evidence,
                ))
            for declarative_candidate in declarative_generation.candidates:
                evidence = ProductNodeProcedureSelectionEvidence(
                    product_candidate.strategy_id,
                    tree_path,
                    candidate_count,
                    declarative_candidate.strategy_id,
                    node_complete,
                )
                alternatives.append(price_product_node_procedure_candidate(
                    declarative_candidate, model.strategy_cost_model, evidence,
                ))
            node_pricings.append(ProductNodeProcedurePricing(
                product_candidate.strategy_id,
                tree_path,
                node,
                tuple(sorted(
                    alternatives,
                    key=lambda item: (item.breakdown.total.amount, item.strategy_id),
                )),
                node_generations,
            ))

        if tree_is_priceable:
            priced_candidates.append((product_candidate, tuple(node_pricings)))

    all_node_generation_complete = all(
        _generation_is_complete(item) for item in candidate_generation[1:]
    )
    overall_complete = (
        isinstance(generation, ProductTreeGenerationComplete)
        and all_node_generation_complete
    )
    ranked_candidates: list[CostedProductTree] = []
    for product_candidate, priced_node_sequence in priced_candidates:
        tree_evidence = ProductTreeSelectionEvidence(
            len(priced_candidates),
            product_candidate.strategy_id,
            overall_complete,
        )
        ranked_candidates.append(price_product_tree_candidate(
            product_candidate,
            priced_node_sequence,
            model.strategy_cost_model,
            tree_evidence,
        ))

    ranked = tuple(sorted(
        ranked_candidates,
        key=lambda item: (item.breakdown.total.amount, item.strategy_id),
    ))
    if not ranked:
        _record_fallback(
            path,
            TerminalFallbackReason.CANDIDATE_GENERATION_EXHAUSTED,
            expression_operations(expression, path),
            tuple(candidate_generation),
            model,
            total,
        )
        return

    total.add_strategy(ranked[0].breakdown)
    total.decisions.append(TerminalOperationPricing(
        OperationSite(path),
        PrimitiveKind.MULTIPLICATION,
        tuple(factor.value for factor in factors),
        _product(tuple(factor.value for factor in factors)),
        ranked,
        ranked[0],
        tuple(candidate_generation),
    ))


def _walk_dot_product_nodes(
    root: DotProductEvaluationNode,
    tree_path: tuple[int, ...] = (),
) -> tuple[tuple[tuple[int, ...], DotProductAdditionNode], ...]:
    if isinstance(root, DotProductTermLeaf):
        return ()
    if not isinstance(root, DotProductAdditionNode):
        raise TypeError("dot-product tree contains an unsupported evaluation node")
    return (
        _walk_dot_product_nodes(root.left, tree_path + (0,))
        + _walk_dot_product_nodes(root.right, tree_path + (1,))
        + ((tree_path, root),)
    )


def _price_dot_product_tree_operation(
    terms: tuple[DotProductTerm, ...],
    path: tuple[int, ...],
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
) -> None:
    """Price bounded accumulation alternatives after component products are priced once."""
    generation = generate_dot_product_trees(terms, model.dot_product_tree_limits)
    candidate_generation: list[TerminalCandidateGeneration] = [generation]
    priced_candidates: list[
        tuple[DotProductTreeCandidate, tuple[DotProductNodeProcedurePricing, ...]]
    ] = []

    for candidate in generation.candidates:
        node_pricings: list[DotProductNodeProcedurePricing] = []
        tree_is_priceable = True
        for tree_path, node in _walk_dot_product_nodes(candidate.root):
            addends = (
                SumAddend(
                    DotProductNodeProcedureSelectionEvidence.addend_identity(
                        node.left.source_axes,
                    ),
                    node.left_operand,
                ),
                SumAddend(
                    DotProductNodeProcedureSelectionEvidence.addend_identity(
                        node.right.source_axes,
                    ),
                    node.right_operand,
                ),
            )
            sum_generation: SumStrategyGenerationResult = generate_sum_strategies(
                addends, model.profile, model.sum_limits,
            )
            declarative_generation = generate_arithmetic_strategy_candidates(
                model.strategy_catalogue,
                model.repertoire,
                ArithmeticOperationKind.ADDITION,
                node.left_operand,
                node.right_operand,
                model.strategy_limits,
            )
            node_generations = (sum_generation, declarative_generation)
            candidate_count = (
                len(sum_generation.candidates) + len(declarative_generation.candidates)
            )
            if candidate_count == 0:
                candidate_generation.append(DotProductNodeProcedureRefusal(
                    candidate.strategy_id,
                    tree_path,
                    node,
                    node_generations,
                ))
                tree_is_priceable = False
                break

            candidate_generation.extend(node_generations)
            node_complete = (
                isinstance(sum_generation, SumStrategyGenerationComplete)
                and isinstance(declarative_generation, ArithmeticStrategyGenerationComplete)
            )
            alternatives: list[CostedDotProductNodeProcedure] = []
            for strategy in sum_generation.candidates:
                evidence = DotProductNodeProcedureSelectionEvidence(
                    candidate.strategy_id,
                    tree_path,
                    node.left.source_axes,
                    node.right.source_axes,
                    candidate_count,
                    strategy.strategy_id,
                    node_complete,
                )
                priced_sum = price_sum_strategy_candidate(
                    strategy, model.strategy_cost_model, evidence,
                )
                alternatives.append(CostedDotProductNodeProcedure(priced_sum, evidence))
            for declared in declarative_generation.candidates:
                evidence = DotProductNodeProcedureSelectionEvidence(
                    candidate.strategy_id,
                    tree_path,
                    node.left.source_axes,
                    node.right.source_axes,
                    candidate_count,
                    declared.strategy_id,
                    node_complete,
                )
                priced_declarative = price_declarative_arithmetic_strategy(
                    declared, model.strategy_cost_model, evidence,
                )
                alternatives.append(CostedDotProductNodeProcedure(priced_declarative, evidence))

            node_pricings.append(DotProductNodeProcedurePricing(
                candidate.strategy_id,
                tree_path,
                node,
                tuple(sorted(
                    alternatives,
                    key=lambda item: (item.breakdown.total.amount, item.strategy_id),
                )),
                node_generations,
            ))

        if tree_is_priceable:
            priced_candidates.append((candidate, tuple(node_pricings)))

    overall_complete = (
        isinstance(generation, DotProductTreeGenerationComplete)
        and all(_generation_is_complete(item) for item in candidate_generation[1:])
    )
    ranked_candidates: list[CostedDotProductTree] = []
    for candidate, priced_node_sequence in priced_candidates:
        selection = DotProductTreeSelectionEvidence(
            len(priced_candidates),
            candidate.strategy_id,
            overall_complete,
        )
        ranked_candidates.append(price_dot_product_tree_candidate(
            candidate,
            priced_node_sequence,
            model.strategy_cost_model,
            selection,
        ))

    ranked = tuple(sorted(
        ranked_candidates,
        key=lambda item: (item.breakdown.total.amount, item.strategy_id),
    ))
    if not ranked:
        _price_dot_product_sequential_additions(
            terms, path, model, total, tuple(candidate_generation),
        )
        return

    total.add_strategy(ranked[0].breakdown)
    total.decisions.append(TerminalOperationPricing(
        OperationSite(path),
        PrimitiveKind.ADDITION,
        tuple(term.value for term in terms),
        sum(term.value for term in terms),
        ranked,
        ranked[0],
        tuple(candidate_generation),
    ))


def _price_dot_product_sequential_additions(
    terms: tuple[DotProductTerm, ...],
    path: tuple[int, ...],
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
    generation_evidence: tuple[TerminalCandidateGeneration, ...],
) -> None:
    """Explicit left-fold fallback; component products have already been priced."""
    accumulator = terms[0].value
    for index, term in enumerate(terms[1:], start=1):
        _price_dot_product_addition(
            path,
            term.axis,
            accumulator,
            term.value,
            model,
            total,
            generation_evidence if index == 1 else (),
        )
        accumulator += term.value


def _price_dot_product_component(
    expression: DotProduct,
    path: tuple[int, ...],
    axis: AxisId,
    left: int,
    right: int,
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
) -> None:
    """Retain the established side-specific shift and AxisId product operation sites."""
    if isinstance(expression.left, ShiftedVector) and expression.left.offset != 0:
        base_value = expression.left.base.value_at(axis)
        site = OperationSite(path, axis, VectorOperandSide.LEFT)
        if base_value >= 0 and expression.left.offset >= 0:
            _price_sum_operation(
                path, (base_value, expression.left.offset), model, total, site,
            )
        else:
            operation = PrimitiveOperation(
                PrimitiveKind.ADDITION,
                (base_value, expression.left.offset),
                left,
                site,
            )
            _record_fallback(
                path, TerminalFallbackReason.PROFILE_DOMAIN_UNSUPPORTED,
                (operation,), (), model, total,
            )
    if isinstance(expression.right, ShiftedVector) and expression.right.offset != 0:
        base_value = expression.right.base.value_at(axis)
        site = OperationSite(path, axis, VectorOperandSide.RIGHT)
        if base_value >= 0 and expression.right.offset >= 0:
            _price_sum_operation(
                path, (base_value, expression.right.offset), model, total, site,
            )
        else:
            operation = PrimitiveOperation(
                PrimitiveKind.ADDITION,
                (base_value, expression.right.offset),
                right,
                site,
            )
            _record_fallback(
                path, TerminalFallbackReason.PROFILE_DOMAIN_UNSUPPORTED,
                (operation,), (), model, total,
            )

    product_site = OperationSite(path, axis)
    if left >= 0 and right >= 0:
        _price_product_operation(path, left, right, model, total, product_site)
    else:
        operation = PrimitiveOperation(
            PrimitiveKind.MULTIPLICATION,
            (left, right),
            left * right,
            product_site,
        )
        _record_fallback(
            path, TerminalFallbackReason.PROFILE_DOMAIN_UNSUPPORTED,
            (operation,), (), model, total,
        )


def _price_dot_product_addition(
    path: tuple[int, ...],
    axis: AxisId,
    accumulator: int,
    product: int,
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
    generation_evidence: tuple[TerminalCandidateGeneration, ...] = (),
) -> None:
    addition_site = OperationSite(path, axis)
    if accumulator >= 0 and product >= 0:
        _price_sum_operation(
            path,
            (accumulator, product),
            model,
            total,
            addition_site,
            generation_evidence,
        )
    else:
        operation = PrimitiveOperation(
            PrimitiveKind.ADDITION,
            (accumulator, product),
            accumulator + product,
            addition_site,
        )
        _record_fallback(
            path,
            TerminalFallbackReason.PROFILE_DOMAIN_UNSUPPORTED,
            (operation,),
            generation_evidence,
            model,
            total,
        )


def _price_dot_product(
    expression: DotProduct,
    path: tuple[int, ...],
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
) -> None:
    """Price component work by authoritative AxisId pairs, then reduce their products."""
    axis_pairs = expression.axis_pairs
    use_trees = (
        len(axis_pairs) >= 2
        and len(axis_pairs) <= model.dot_product_tree_limits.max_axes
        and all(left >= 0 and right >= 0 for _, left, right in axis_pairs)
    )
    if use_trees:
        terms = tuple(DotProductTerm(axis, left, right) for axis, left, right in axis_pairs)
        for term in terms:
            _price_dot_product_component(
                expression, path, term.axis, term.left_factor, term.right_factor,
                model, total,
            )
        _price_dot_product_tree_operation(terms, path, model, total)
        return

    accumulator: int | None = None
    for axis, left, right in axis_pairs:
        _price_dot_product_component(expression, path, axis, left, right, model, total)
        product = left * right
        if accumulator is not None:
            _price_dot_product_addition(
                path, axis, accumulator, product, model, total,
            )
        accumulator = product if accumulator is None else accumulator + product


def _operation_source_scope(site: OperationSite, kind: PrimitiveKind) -> str:
    path = ".".join(str(index) for index in site.expression_path) or "root"
    axis = "" if site.axis_id is None else f":axis:{site.axis_id.value}"
    side = "" if site.vector_side is None else f":side:{site.vector_side.value}"
    return f"expression:{path}{axis}{side}:{kind.value}"


def _record_fallback(
    path: tuple[int, ...],
    reason: TerminalFallbackReason,
    operations: tuple[PrimitiveOperation, ...],
    generations: tuple[TerminalCandidateGeneration, ...],
    model: ProcedureAwareCostModel,
    total: _PricingAccumulator,
) -> None:
    for operation in operations:
        total.add_primitive(operation, model.base_cost_model)
    total.decisions.append(TerminalPrimitiveFallback(path, reason, operations, generations))


def _alternative_cost(alternative: TerminalProcedureAlternative) -> Cost:
    return alternative.breakdown.total


def _alternative_id(alternative: TerminalProcedureAlternative) -> str:
    if isinstance(alternative, CostedSumStrategy):
        return alternative.strategy.strategy_id
    if isinstance(alternative, CostedMultiplicationProcedure):
        return alternative.candidate.strategy_id
    if isinstance(alternative, CostedProductTree):
        return alternative.strategy_id
    if isinstance(alternative, CostedDotProductTree):
        return alternative.strategy_id
    return alternative.strategy_id


def _product(operands: tuple[int, ...]) -> int:
    result = 1
    for operand in operands:
        result *= operand
    return result


def _generation_is_complete(generation: TerminalCandidateGeneration) -> bool:
    if isinstance(generation, DotProductNodeProcedureRefusal):
        return all(_generation_is_complete(item) for item in generation.candidate_generation)
    return isinstance(generation, (
        SumStrategyGenerationComplete,
        MultiplicationGenerationComplete,
        ProductTreeGenerationComplete,
        DotProductTreeGenerationComplete,
        ArithmeticStrategyGenerationComplete,
    ))


def _validate_arithmetic_strategy_cost_model(model: ArithmeticStrategyCostModel) -> None:
    identity = model.identity
    if not isinstance(identity, str) or not identity.strip():
        raise ValueError("arithmetic strategy cost model identity must not be empty")
    required = (
        "retrieval_cost",
        "procedure_execution_cost",
        "formula_execution_cost",
        "declarative_rule_execution_cost",
        "recognition_cost",
        "selection_cost",
        "reorganization_cost",
        "working_memory_cost",
    )
    if any(not callable(getattr(model, method, None)) for method in required):
        raise TypeError("arithmetic strategy cost model does not implement its full typed contract")
