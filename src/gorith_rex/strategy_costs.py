"""Strategy-specific human-cost contracts and auditable cost breakdowns."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, TypeAlias, get_args

from .addition_procedures import (
    AdditionMethod, BasicAdditionMethod, ColumnAdditionExecution,
    DirectAdditionRetrieval, NearDoubleAdditionExecution, RetrievableFactFluency,
)
from .costs import Cost
from .domain import AxisId, Difference, ExactQuotient, Expression, IntegerLiteral, Product, Sum
from .dot_product_strategies import (
    DotProductAdditionNode,
    DotProductEvaluationNode,
    DotProductOriginalOrderEvaluation,
    DotProductPairRegroupingWitness,
    DotProductReorganizationWitness,
    DotProductTermLeaf,
    DotProductTreeCandidate,
)
from .strategy_catalogue import (
    ArithmeticProcedureExecutionWitness,
    ArithmeticStrategyCandidate,
    ArithmeticStrategyGeneration,
    ArithmeticStrategyGenerationComplete,
    ArithmeticStrategyGenerationTruncated,
    ArithmeticStrategyRuleRef,
)
from .product_strategies import (
    ProductEvaluationNode,
    ProductFactorLeaf,
    ProductMultiplicationNode,
    ProductReorganizationWitness,
    ProductTreeCandidate,
)
from .fluency import (
    ArithmeticFactKey, ArithmeticFactKind,
    ColumnAdditionTrace, EstimatedFallbackFact, FactFluencyLookup,
    MeasuredFactFluency, ProceduralOnlyFact,
)
from .multiplication_procedures import (
    DirectMultiplicationRetrieval, IdentityProductProcedure, MultiplicationProcedure,
    MultiplicationProcedureCandidate, MultiplicationGenerationComplete,
    MultiplicationGenerationTruncated, MultiplicationGenerationResult,
    MultiplicationTruncationReason, ProductDoublingDerivation, ProductDoublingRecognition,
    ProductPlusFactorDerivation, ProductPlusFactorRecognition,
    RepeatedAdditionMultiplication, RepeatedAdditionRecognition, ZeroProductProcedure,
    ZeroProductRecognition, IdentityProductRecognition, NoPatternRecognition,
)
from .sum_strategies import (
    ComplementToTenRecognition, DoubleRecognition, NearDoubleRecognition,
    PlaceValueGroupRecognition,
    ExpressionOrderSelectionEvidence, PairGroupingSelectionEvidence,
    MultiPairGroupingSelectionEvidence, PairRegroupingWitness,
    MultiPairRegroupingWitness, OriginalOrderEvaluation, SumAdditionNode,
    SumEvaluationNode, SumPairRecognition, SumStrategyGenerationComplete,
    SumStrategyGenerationTruncated, SumStrategyGenerationResult, SumStrategyCandidate,
    SumAddend, SumAddendIdentity, SumStrategyPlan,
    TriangularFormulaStrategyPlan, TriangularFormulaExecution,
    TriangularSequenceRecognition, TriangularPatternSelectionEvidence,
    SumStrategyTruncationReason, NoPairRecognition, SumAddendLeaf, _sum_addition_nodes,
)

@dataclass(frozen=True, slots=True)
class MultiplicationChoiceSelectionEvidence:
    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool

    def __post_init__(self) -> None:
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("multiplication choice requires at least one generated candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("multiplication choice requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("multiplication candidate completeness must be boolean")


@dataclass(frozen=True, slots=True)
class ProductNodeProcedureSelectionEvidence:
    """One local procedure selection for a multiplication node inside a product tree."""

    product_strategy_id: str
    tree_path: tuple[int, ...]
    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool

    def __post_init__(self) -> None:
        if not isinstance(self.product_strategy_id, str) or not self.product_strategy_id.strip():
            raise ValueError("product-node selection requires a product strategy identity")
        if not isinstance(self.tree_path, tuple) or any(
            type(index) is not int or index not in (0, 1) for index in self.tree_path
        ):
            raise ValueError("product-node tree path must contain only binary child indices")
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("product-node selection requires at least one candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("product-node selection requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("product-node candidate completeness must be boolean")


@dataclass(frozen=True, slots=True)
class ProductTreeSelectionEvidence:
    """One selection event over the generated source-identified product trees."""

    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool

    def __post_init__(self) -> None:
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("product-tree selection requires at least one candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("product-tree selection requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("product-tree candidate completeness must be boolean")


@dataclass(frozen=True, slots=True)
class DotProductNodeProcedureSelectionEvidence:
    """One local sum-strategy choice at an AxisId-preserving accumulation node."""

    dot_product_strategy_id: str
    tree_path: tuple[int, ...]
    left_axes: tuple[AxisId, ...]
    right_axes: tuple[AxisId, ...]
    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool

    def __post_init__(self) -> None:
        if not isinstance(self.dot_product_strategy_id, str) or not self.dot_product_strategy_id.strip():
            raise ValueError("dot-product node selection requires a tree strategy identity")
        if not isinstance(self.tree_path, tuple) or any(
            type(index) is not int or index not in (0, 1) for index in self.tree_path
        ):
            raise ValueError("dot-product node path must contain only binary child indices")
        if (
            not isinstance(self.left_axes, tuple)
            or not self.left_axes
            or any(not isinstance(axis, AxisId) for axis in self.left_axes)
            or len(set(self.left_axes)) != len(self.left_axes)
        ):
            raise ValueError("dot-product node left axes must be a non-empty unique AxisId tuple")
        if (
            not isinstance(self.right_axes, tuple)
            or not self.right_axes
            or any(not isinstance(axis, AxisId) for axis in self.right_axes)
            or len(set(self.right_axes)) != len(self.right_axes)
        ):
            raise ValueError("dot-product node right axes must be a non-empty unique AxisId tuple")
        if set(self.left_axes).intersection(self.right_axes):
            raise ValueError("dot-product node child axes must be disjoint")
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("dot-product node selection requires at least one candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("dot-product node selection requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("dot-product node candidate completeness must be boolean")

    @property
    def source_axes(self) -> tuple[AxisId, ...]:
        return self.left_axes + self.right_axes

    @staticmethod
    def addend_identity(axes: tuple[AxisId, ...]) -> SumAddendIdentity:
        if not isinstance(axes, tuple) or not axes or any(
            not isinstance(axis, AxisId) for axis in axes
        ):
            raise ValueError("dot-product sum addend identity requires non-empty AxisIds")
        return SumAddendIdentity("dot-axes:" + ",".join(str(axis.value) for axis in axes))


@dataclass(frozen=True, slots=True)
class DotProductTreeSelectionEvidence:
    """One tree-level selection over AxisId-preserving accumulation alternatives."""

    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool

    def __post_init__(self) -> None:
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("dot-product tree selection requires at least one candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("dot-product tree selection requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("dot-product tree candidate completeness must be boolean")


StrategySelectionDetail: TypeAlias = (
    ExpressionOrderSelectionEvidence
    | PairGroupingSelectionEvidence
    | MultiPairGroupingSelectionEvidence
    | MultiplicationChoiceSelectionEvidence
    | ProductNodeProcedureSelectionEvidence
    | ProductTreeSelectionEvidence
    | DotProductNodeProcedureSelectionEvidence
    | DotProductTreeSelectionEvidence
    | TriangularPatternSelectionEvidence
    | ArithmeticStrategyRuleRef
)


@dataclass(frozen=True, slots=True)
class TerminalStrategyChoiceEvidence:
    """One selection event over all terminal candidates for this source operation."""

    candidate_count: int
    selected_strategy_id: str
    candidate_generation_complete: bool
    source_evidence: StrategySelectionDetail

    def __post_init__(self) -> None:
        if type(self.candidate_count) is not int or self.candidate_count < 1:
            raise ValueError("terminal strategy choice requires at least one candidate")
        if not isinstance(self.selected_strategy_id, str) or not self.selected_strategy_id.strip():
            raise ValueError("terminal strategy choice requires a selected strategy identity")
        if type(self.candidate_generation_complete) is not bool:
            raise TypeError("terminal candidate completeness must be boolean")
        if not isinstance(self.source_evidence, get_args(StrategySelectionDetail)):
            raise TypeError("terminal strategy choice requires typed source selection evidence")


StrategySelectionEvidence: TypeAlias = StrategySelectionDetail | TerminalStrategyChoiceEvidence


@dataclass(frozen=True, slots=True)
class NoReorganization:
    """The arithmetic procedure does not reorder source addends."""


StrategyReorganizationEvidence: TypeAlias = (
    NoReorganization
    | OriginalOrderEvaluation
    | PairRegroupingWitness
    | MultiPairRegroupingWitness
    | ProductReorganizationWitness
    | DotProductReorganizationWitness
)


@dataclass(frozen=True, slots=True)
class WorkingMemoryFootprint:
    """One bounded candidate strategy tree's intermediates; not plan-wide EvaluationPlan liveness."""

    distinct_intermediate_count: int
    peak_live_intermediate_count: int

    def __post_init__(self) -> None:
        if (
            type(self.distinct_intermediate_count) is not int
            or self.distinct_intermediate_count < 0
        ):
            raise ValueError("distinct intermediate count must be non-negative")
        if (
            type(self.peak_live_intermediate_count) is not int
            or not 0 <= self.peak_live_intermediate_count <= self.distinct_intermediate_count
        ):
            raise ValueError("peak live intermediates must be within the distinct intermediate count")


@dataclass(frozen=True, slots=True)
class ArithmeticStrategyCostBreakdown:
    """Auditable decomposition; retrieval and working memory remain separate quantities."""

    retrieval: Cost
    procedure_execution: Cost
    recognition: Cost
    selection: Cost
    reorganization: Cost
    working_memory: Cost

    def __post_init__(self) -> None:
        if any(not isinstance(value, Cost) for value in (
            self.retrieval,
            self.procedure_execution,
            self.recognition,
            self.selection,
            self.reorganization,
            self.working_memory,
        )):
            raise TypeError("strategy cost breakdown requires Cost values for every component")

    @property
    def total(self) -> Cost:
        return (
            self.retrieval
            + self.procedure_execution
            + self.recognition
            + self.selection
            + self.reorganization
            + self.working_memory
        )


@dataclass(frozen=True, slots=True)
class ArithmeticRuleRecognition:
    """Recognition/candidate evidence for one admitted user-authored procedure."""

    witness: ArithmeticProcedureExecutionWitness

    def __post_init__(self) -> None:
        if not isinstance(self.witness, ArithmeticProcedureExecutionWitness):
            raise TypeError("arithmetic-rule recognition requires a verified execution witness")


class ArithmeticStrategyCostModel(Protocol):
    """Injected, immutable cost policy for one arithmetic-strategy comparison."""

    @property
    def identity(self) -> str: ...

    def retrieval_cost(self, facts: tuple[RetrievableFactFluency, ...]) -> Cost: ...

    def procedure_execution_cost(
        self,
        column_traces: tuple[ColumnAdditionTrace, ...],
        procedural_only_facts: tuple[ProceduralOnlyFact, ...],
    ) -> Cost: ...

    def formula_execution_cost(self, execution: TriangularFormulaExecution) -> Cost: ...

    def declarative_rule_execution_cost(
        self,
        witness: ArithmeticProcedureExecutionWitness,
    ) -> Cost: ...

    def recognition_cost(self, evidence: tuple[PatternRecognitionEvidence, ...]) -> Cost: ...

    def selection_cost(self, evidence: StrategySelectionEvidence) -> Cost: ...

    def reorganization_cost(self, evidence: StrategyReorganizationEvidence) -> Cost: ...

    def working_memory_cost(self, footprint: WorkingMemoryFootprint) -> Cost: ...


PatternRecognitionEvidence: TypeAlias = (
    ComplementToTenRecognition
    | DoubleRecognition
    | NearDoubleRecognition
    | PlaceValueGroupRecognition
    | ProductPlusFactorRecognition
    | ProductDoublingRecognition
    | RepeatedAdditionRecognition
    | ZeroProductRecognition
    | IdentityProductRecognition
    | TriangularSequenceRecognition
    | ArithmeticRuleRecognition
)


@dataclass(frozen=True, slots=True)
class CostedSumStrategy:
    strategy: SumStrategyCandidate
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.strategy, (SumStrategyPlan, TriangularFormulaStrategyPlan)):
            raise TypeError("costed sum strategy requires a supported sum strategy plan")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed sum strategy requires an ArithmeticStrategyCostBreakdown")


@dataclass(frozen=True, slots=True)
class SumStrategyRankingComplete:
    ranked: tuple[CostedSumStrategy, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple) or not self.ranked:
            raise ValueError("complete sum-strategy ranking requires at least one candidate")
        if any(not isinstance(item, CostedSumStrategy) for item in self.ranked):
            raise TypeError("sum-strategy ranking contains an invalid item")
        _require_sorted_costs(tuple(
            (item.strategy.strategy_id, item.breakdown.total) for item in self.ranked
        ))


@dataclass(frozen=True, slots=True)
class SumStrategyRankingIncomplete:
    ranked: tuple[CostedSumStrategy, ...]
    reasons: tuple[SumStrategyTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple):
            raise TypeError("incomplete sum-strategy ranking must contain an immutable tuple")
        if any(not isinstance(item, CostedSumStrategy) for item in self.ranked):
            raise TypeError("incomplete sum-strategy ranking contains an invalid item")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("incomplete sum-strategy ranking must preserve truncation reasons")
        if any(not isinstance(reason, SumStrategyTruncationReason) for reason in self.reasons):
            raise TypeError("incomplete sum-strategy ranking reasons must be typed")
        _require_sorted_costs(tuple(
            (item.strategy.strategy_id, item.breakdown.total) for item in self.ranked
        ))


SumStrategyRanking: TypeAlias = SumStrategyRankingComplete | SumStrategyRankingIncomplete


@dataclass(frozen=True, slots=True)
class CostedDeclarativeArithmeticStrategy:
    candidate: ArithmeticStrategyCandidate
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, ArithmeticStrategyCandidate):
            raise TypeError("costed declarative strategy requires a verified strategy candidate")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed declarative strategy requires a cost breakdown")

    @property
    def strategy_id(self) -> str:
        return self.candidate.strategy_id


@dataclass(frozen=True, slots=True)
class CostedMultiplicationProcedure:
    candidate: MultiplicationProcedureCandidate
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, MultiplicationProcedureCandidate):
            raise TypeError("costed multiplication procedure requires a typed candidate")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed multiplication procedure requires a cost breakdown")


@dataclass(frozen=True, slots=True)
class ProductNodeProcedureCostBreakdown:
    """Local costs for one binary product-node procedure, excluding tree context."""

    retrieval: Cost
    procedure_execution: Cost
    recognition: Cost
    selection: Cost

    def __post_init__(self) -> None:
        if any(not isinstance(item, Cost) for item in (
            self.retrieval, self.procedure_execution, self.recognition, self.selection,
        )):
            raise TypeError("product-node procedure breakdown requires Cost values")

    @property
    def total(self) -> Cost:
        return self.retrieval + self.procedure_execution + self.recognition + self.selection


ProductNodeProcedureCandidate: TypeAlias = (
    MultiplicationProcedureCandidate | ArithmeticStrategyCandidate
)


@dataclass(frozen=True, slots=True)
class CostedProductNodeProcedure:
    """One priced binary procedure candidate at an exact internal product-tree node."""

    candidate: ProductNodeProcedureCandidate
    selection_evidence: ProductNodeProcedureSelectionEvidence
    breakdown: ProductNodeProcedureCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, (
            MultiplicationProcedureCandidate, ArithmeticStrategyCandidate,
        )):
            raise TypeError("product-node procedure requires a typed multiplication candidate")
        if not isinstance(self.selection_evidence, ProductNodeProcedureSelectionEvidence):
            raise TypeError("product-node procedure requires local selection evidence")
        if not isinstance(self.breakdown, ProductNodeProcedureCostBreakdown):
            raise TypeError("product-node procedure requires a local cost breakdown")
        if self.strategy_id != self.selection_evidence.selected_strategy_id:
            raise ValueError("product-node candidate and selection strategy identities differ")

    @property
    def strategy_id(self) -> str:
        return self.candidate.strategy_id

    @property
    def operands(self) -> tuple[int, int]:
        if isinstance(self.candidate, MultiplicationProcedureCandidate):
            return self.candidate.target.left_operand, self.candidate.target.right_operand
        return (
            self.candidate.witness.bindings[0].value,
            self.candidate.witness.bindings[1].value,
        )

    @property
    def result(self) -> int:
        if isinstance(self.candidate, MultiplicationProcedureCandidate):
            return self.candidate.target.value
        return self.candidate.witness.result


@dataclass(frozen=True, slots=True)
class ProductNodeProcedureRefusal:
    """One exact product-tree node for which no binary route was generated."""

    product_strategy_id: str
    tree_path: tuple[int, ...]
    node: ProductMultiplicationNode
    candidate_generation: tuple[MultiplicationGenerationResult, ArithmeticStrategyGeneration]

    def __post_init__(self) -> None:
        if not isinstance(self.product_strategy_id, str) or not self.product_strategy_id.strip():
            raise ValueError("product-node refusal requires a product strategy identity")
        if not isinstance(self.tree_path, tuple) or any(
            type(index) is not int or index not in (0, 1) for index in self.tree_path
        ):
            raise ValueError("product-node refusal path must contain only binary child indices")
        if not isinstance(self.node, ProductMultiplicationNode):
            raise TypeError("product-node refusal requires the exact multiplication node")
        if not isinstance(self.candidate_generation, tuple) or len(self.candidate_generation) != 2:
            raise TypeError("product-node refusal requires both procedure-generation results")
        multiplication_generation, declarative_generation = self.candidate_generation
        if not isinstance(
            multiplication_generation,
            (MultiplicationGenerationComplete, MultiplicationGenerationTruncated),
        ):
            raise TypeError("product-node refusal contains invalid multiplication generation evidence")
        if not isinstance(
            declarative_generation,
            (ArithmeticStrategyGenerationComplete, ArithmeticStrategyGenerationTruncated),
        ):
            raise TypeError("product-node refusal contains invalid declarative generation evidence")
        if multiplication_generation.candidates or declarative_generation.candidates:
            raise ValueError("product-node refusal requires both procedure families to have no candidates")


@dataclass(frozen=True, slots=True)
class ProductNodeProcedurePricing:
    """All local procedure alternatives for one tree node, including generation status."""

    product_strategy_id: str
    tree_path: tuple[int, ...]
    node: ProductMultiplicationNode
    alternatives: tuple[CostedProductNodeProcedure, ...]
    candidate_generation: tuple[MultiplicationGenerationResult, ArithmeticStrategyGeneration]

    def __post_init__(self) -> None:
        if not isinstance(self.product_strategy_id, str) or not self.product_strategy_id.strip():
            raise ValueError("product-node pricing requires a product strategy identity")
        if not isinstance(self.tree_path, tuple) or any(
            type(index) is not int or index not in (0, 1) for index in self.tree_path
        ):
            raise ValueError("product-node pricing path must contain only binary child indices")
        if not isinstance(self.node, ProductMultiplicationNode):
            raise TypeError("product-node pricing requires a multiplication tree node")
        if not isinstance(self.alternatives, tuple) or not self.alternatives:
            raise ValueError("product-node pricing requires at least one viable procedure")
        if any(not isinstance(item, CostedProductNodeProcedure) for item in self.alternatives):
            raise TypeError("product-node pricing contains an invalid procedure alternative")
        if not isinstance(self.candidate_generation, tuple) or len(self.candidate_generation) != 2:
            raise TypeError("product-node pricing requires both multiplication and declarative generation")
        multiplication_generation, declarative_generation = self.candidate_generation
        if not isinstance(
            multiplication_generation,
            (MultiplicationGenerationComplete, MultiplicationGenerationTruncated),
        ):
            raise TypeError("product-node pricing contains invalid multiplication generation evidence")
        if not isinstance(
            declarative_generation,
            (ArithmeticStrategyGenerationComplete, ArithmeticStrategyGenerationTruncated),
        ):
            raise TypeError("product-node pricing contains invalid declarative generation evidence")
        expected_count = (
            len(multiplication_generation.candidates)
            + len(declarative_generation.candidates)
        )
        if expected_count == 0:
            raise ValueError("product-node pricing cannot have zero generated procedure candidates")
        complete = (
            isinstance(multiplication_generation, MultiplicationGenerationComplete)
            and isinstance(declarative_generation, ArithmeticStrategyGenerationComplete)
        )
        expected_ids = {
            candidate.strategy_id for candidate in multiplication_generation.candidates
        }
        expected_ids.update(
            candidate.strategy_id for candidate in declarative_generation.candidates
        )
        actual_ids = {item.strategy_id for item in self.alternatives}
        if (
            actual_ids != expected_ids
            or len(actual_ids) != len(self.alternatives)
            or len(self.alternatives) != expected_count
        ):
            raise ValueError("product-node pricing must retain every generated procedure candidate")
        expected_order = tuple(sorted(
            self.alternatives,
            key=lambda item: (item.breakdown.total.amount, item.strategy_id),
        ))
        if expected_order != self.alternatives:
            raise ValueError("product-node procedure alternatives must be cost-ranked deterministically")
        if any(
            item.selection_evidence.product_strategy_id != self.product_strategy_id
            or item.selection_evidence.tree_path != self.tree_path
            or item.selection_evidence.candidate_count != expected_count
            or item.selection_evidence.candidate_generation_complete is not complete
            for item in self.alternatives
        ):
            raise ValueError("product-node alternatives do not share their exact selection boundary")
        expected_fact = ArithmeticFactKey.of(
            ArithmeticFactKind.MULTIPLICATION,
            self.node.left_operand,
            self.node.right_operand,
        )
        if any(
            ArithmeticFactKey.of(
                ArithmeticFactKind.MULTIPLICATION,
                *item.operands,
            ) != expected_fact
            or item.result != self.node.value
            for item in self.alternatives
        ):
            raise ValueError(
                "product-node procedure candidate does not match the commutative tree multiplication"
            )

    @property
    def selected(self) -> CostedProductNodeProcedure:
        return self.alternatives[0]

    @property
    def candidate_generation_complete(self) -> bool:
        return all(isinstance(item, (
            MultiplicationGenerationComplete,
            ArithmeticStrategyGenerationComplete,
        )) for item in self.candidate_generation)


@dataclass(frozen=True, slots=True)
class CostedProductTree:
    """One complete product tree priced at every internal binary multiplication node."""

    candidate: ProductTreeCandidate
    node_pricings: tuple[ProductNodeProcedurePricing, ...]
    selection_evidence: ProductTreeSelectionEvidence
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, ProductTreeCandidate):
            raise TypeError("costed product tree requires a verified ProductTreeCandidate")
        if not isinstance(self.node_pricings, tuple) or any(
            not isinstance(item, ProductNodeProcedurePricing) for item in self.node_pricings
        ):
            raise TypeError("costed product tree requires immutable typed node pricing")
        expected_nodes = _product_tree_nodes(self.candidate.root)
        actual_nodes = tuple((item.tree_path, item.node) for item in self.node_pricings)
        if actual_nodes != expected_nodes:
            raise ValueError("costed product tree must price every internal node exactly once in evaluation order")
        if any(item.product_strategy_id != self.candidate.strategy_id for item in self.node_pricings):
            raise ValueError("product-node pricing belongs to a different product-tree strategy")
        if not isinstance(self.selection_evidence, ProductTreeSelectionEvidence):
            raise TypeError("costed product tree requires typed tree-selection evidence")
        if self.selection_evidence.selected_strategy_id != self.candidate.strategy_id:
            raise ValueError("product-tree candidate and selection evidence disagree")
        if self.selection_evidence.candidate_generation_complete and any(
            not item.candidate_generation_complete for item in self.node_pricings
        ):
            raise ValueError("complete product-tree choice contains incomplete node generation")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed product tree requires an ArithmeticStrategyCostBreakdown")

    @property
    def strategy_id(self) -> str:
        return self.candidate.strategy_id


DotProductNodeProcedureCandidate: TypeAlias = (
    CostedSumStrategy | CostedDeclarativeArithmeticStrategy
)


@dataclass(frozen=True, slots=True)
class CostedDotProductNodeProcedure:
    """One priced ordinary addition strategy attached to exact source-axis subtrees."""

    candidate: DotProductNodeProcedureCandidate
    selection_evidence: DotProductNodeProcedureSelectionEvidence

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, (
            CostedSumStrategy, CostedDeclarativeArithmeticStrategy,
        )):
            raise TypeError("dot-product node procedure requires a costed sum/declarative strategy")
        if not isinstance(self.selection_evidence, DotProductNodeProcedureSelectionEvidence):
            raise TypeError("dot-product node procedure requires typed AxisId selection evidence")
        if self.strategy_id != self.selection_evidence.selected_strategy_id:
            raise ValueError("dot-product node candidate and selection identity differ")

    @property
    def strategy_id(self) -> str:
        if isinstance(self.candidate, CostedSumStrategy):
            return self.candidate.strategy.strategy_id
        return self.candidate.strategy_id

    @property
    def breakdown(self) -> ArithmeticStrategyCostBreakdown:
        return self.candidate.breakdown


@dataclass(frozen=True, slots=True)
class DotProductNodeProcedureRefusal:
    """One accumulation node for which no binary addition candidate was generated."""

    dot_product_strategy_id: str
    tree_path: tuple[int, ...]
    node: DotProductAdditionNode
    candidate_generation: tuple[SumStrategyGenerationResult, ArithmeticStrategyGeneration]

    def __post_init__(self) -> None:
        if not isinstance(self.dot_product_strategy_id, str) or not self.dot_product_strategy_id.strip():
            raise ValueError("dot-product node refusal requires a tree strategy identity")
        if not isinstance(self.tree_path, tuple) or any(
            type(index) is not int or index not in (0, 1) for index in self.tree_path
        ):
            raise ValueError("dot-product node refusal path must contain binary child indices")
        if not isinstance(self.node, DotProductAdditionNode):
            raise TypeError("dot-product node refusal requires the exact addition node")
        if not isinstance(self.candidate_generation, tuple) or len(self.candidate_generation) != 2:
            raise TypeError("dot-product node refusal requires both generation results")
        sum_generation, declarative_generation = self.candidate_generation
        if not isinstance(
            sum_generation, (SumStrategyGenerationComplete, SumStrategyGenerationTruncated),
        ):
            raise TypeError("dot-product node refusal contains invalid sum generation evidence")
        if not isinstance(
            declarative_generation,
            (ArithmeticStrategyGenerationComplete, ArithmeticStrategyGenerationTruncated),
        ):
            raise TypeError("dot-product node refusal contains invalid declarative generation evidence")
        if sum_generation.candidates or declarative_generation.candidates:
            raise ValueError("dot-product node refusal requires both addition families to be empty")


@dataclass(frozen=True, slots=True)
class DotProductNodeProcedurePricing:
    """All local procedure alternatives for one addition node and its exact AxisIds."""

    dot_product_strategy_id: str
    tree_path: tuple[int, ...]
    node: DotProductAdditionNode
    alternatives: tuple[CostedDotProductNodeProcedure, ...]
    candidate_generation: tuple[SumStrategyGenerationResult, ArithmeticStrategyGeneration]

    def __post_init__(self) -> None:
        if not isinstance(self.dot_product_strategy_id, str) or not self.dot_product_strategy_id.strip():
            raise ValueError("dot-product node pricing requires a tree strategy identity")
        if not isinstance(self.tree_path, tuple) or any(
            type(index) is not int or index not in (0, 1) for index in self.tree_path
        ):
            raise ValueError("dot-product node pricing path must contain binary child indices")
        if not isinstance(self.node, DotProductAdditionNode):
            raise TypeError("dot-product node pricing requires a typed addition node")
        if not isinstance(self.alternatives, tuple) or not self.alternatives:
            raise ValueError("dot-product node pricing requires at least one viable addition method")
        if any(not isinstance(item, CostedDotProductNodeProcedure) for item in self.alternatives):
            raise TypeError("dot-product node pricing contains an invalid method")
        if not isinstance(self.candidate_generation, tuple) or len(self.candidate_generation) != 2:
            raise TypeError("dot-product node pricing requires sum and declarative generation")
        sum_generation, declarative_generation = self.candidate_generation
        if not isinstance(
            sum_generation, (SumStrategyGenerationComplete, SumStrategyGenerationTruncated),
        ):
            raise TypeError("dot-product node pricing contains invalid sum generation")
        if not isinstance(
            declarative_generation,
            (ArithmeticStrategyGenerationComplete, ArithmeticStrategyGenerationTruncated),
        ):
            raise TypeError("dot-product node pricing contains invalid declarative generation")
        expected_count = len(sum_generation.candidates) + len(declarative_generation.candidates)
        if expected_count == 0:
            raise ValueError("dot-product node pricing cannot have zero candidates")
        expected_ids = {candidate.strategy_id for candidate in sum_generation.candidates}
        expected_ids.update(candidate.strategy_id for candidate in declarative_generation.candidates)
        actual_ids = {item.strategy_id for item in self.alternatives}
        if (
            actual_ids != expected_ids
            or len(actual_ids) != len(self.alternatives)
            or len(self.alternatives) != expected_count
        ):
            raise ValueError("dot-product node pricing must retain every generated addition method")
        complete = (
            isinstance(sum_generation, SumStrategyGenerationComplete)
            and isinstance(declarative_generation, ArithmeticStrategyGenerationComplete)
        )
        expected_order = tuple(sorted(
            self.alternatives,
            key=lambda item: (item.breakdown.total.amount, item.strategy_id),
        ))
        if expected_order != self.alternatives:
            raise ValueError("dot-product node methods must be cost-ranked deterministically")
        left_axes = self.node.left.source_axes
        right_axes = self.node.right.source_axes
        if any(
            item.selection_evidence.dot_product_strategy_id != self.dot_product_strategy_id
            or item.selection_evidence.tree_path != self.tree_path
            or item.selection_evidence.left_axes != left_axes
            or item.selection_evidence.right_axes != right_axes
            or item.selection_evidence.candidate_count != expected_count
            or item.selection_evidence.candidate_generation_complete is not complete
            for item in self.alternatives
        ):
            raise ValueError("dot-product node methods do not share their exact AxisId selection boundary")
        for item in self.alternatives:
            operands, result, source_identities = _dot_product_node_candidate_evidence(item)
            if operands != (self.node.left_operand, self.node.right_operand):
                raise ValueError("dot-product node method does not match its exact child operands")
            if result != self.node.value:
                raise ValueError("dot-product node method does not reproduce its exact scalar sum")
            if source_identities != (
                _dot_product_addend_identity(left_axes),
                _dot_product_addend_identity(right_axes),
            ):
                raise ValueError("dot-product node method has different source AxisId provenance")

    @property
    def selected(self) -> CostedDotProductNodeProcedure:
        return self.alternatives[0]

    @property
    def candidate_generation_complete(self) -> bool:
        return all(isinstance(item, (
            SumStrategyGenerationComplete, ArithmeticStrategyGenerationComplete,
        )) for item in self.candidate_generation)


@dataclass(frozen=True, slots=True)
class CostedDotProductTree:
    """One accumulation tree priced at every internal addition node."""

    candidate: DotProductTreeCandidate
    node_pricings: tuple[DotProductNodeProcedurePricing, ...]
    selection_evidence: DotProductTreeSelectionEvidence
    breakdown: ArithmeticStrategyCostBreakdown

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, DotProductTreeCandidate):
            raise TypeError("costed dot-product tree requires a verified candidate")
        if not isinstance(self.node_pricings, tuple) or any(
            not isinstance(item, DotProductNodeProcedurePricing) for item in self.node_pricings
        ):
            raise TypeError("costed dot-product tree requires immutable node pricing")
        expected_nodes = _dot_product_tree_nodes(self.candidate.root)
        actual_nodes = tuple((item.tree_path, item.node) for item in self.node_pricings)
        if actual_nodes != expected_nodes:
            raise ValueError("costed dot-product tree must price every addition node exactly once")
        if any(item.dot_product_strategy_id != self.candidate.strategy_id for item in self.node_pricings):
            raise ValueError("dot-product node pricing belongs to a different tree candidate")
        if not isinstance(self.selection_evidence, DotProductTreeSelectionEvidence):
            raise TypeError("costed dot-product tree requires typed tree selection evidence")
        if self.selection_evidence.selected_strategy_id != self.candidate.strategy_id:
            raise ValueError("dot-product candidate and tree selection identity differ")
        if self.selection_evidence.candidate_generation_complete and any(
            not item.candidate_generation_complete for item in self.node_pricings
        ):
            raise ValueError("complete dot-product tree selection contains incomplete node generation")
        if not isinstance(self.breakdown, ArithmeticStrategyCostBreakdown):
            raise TypeError("costed dot-product tree requires an arithmetic strategy breakdown")

    @property
    def strategy_id(self) -> str:
        return self.candidate.strategy_id


def _dot_product_addend_identity(axes: tuple[AxisId, ...]) -> SumAddendIdentity:
    return DotProductNodeProcedureSelectionEvidence.addend_identity(axes)


def _dot_product_node_candidate_evidence(
    candidate: CostedDotProductNodeProcedure,
) -> tuple[
    tuple[int, int],
    int,
    tuple[SumAddendIdentity, SumAddendIdentity],
]:
    if isinstance(candidate.candidate, CostedSumStrategy):
        strategy = candidate.candidate.strategy
        if not isinstance(strategy, SumStrategyPlan) or len(strategy.source_addends) != 2:
            raise TypeError("dot-product node requires a binary SumStrategyPlan")
        return (
            (strategy.source_addends[0].value, strategy.source_addends[1].value),
            strategy.result,
            (strategy.source_addends[0].identity, strategy.source_addends[1].identity),
        )
    witness = candidate.candidate.candidate.witness
    if len(witness.bindings) != 2:
        raise ValueError("dot-product declarative addition witness must bind exactly two source axes")
    return (
        (witness.bindings[0].value, witness.bindings[1].value),
        witness.result,
        (
            _dot_product_addend_identity(candidate.selection_evidence.left_axes),
            _dot_product_addend_identity(candidate.selection_evidence.right_axes),
        ),
    )


@dataclass(frozen=True, slots=True)
class MultiplicationStrategyRankingComplete:
    ranked: tuple[CostedMultiplicationProcedure, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple) or not self.ranked:
            raise ValueError("complete multiplication ranking requires at least one candidate")
        if any(not isinstance(item, CostedMultiplicationProcedure) for item in self.ranked):
            raise TypeError("multiplication ranking contains an invalid item")
        _require_sorted_costs(tuple(
            (item.candidate.strategy_id, item.breakdown.total) for item in self.ranked
        ))


@dataclass(frozen=True, slots=True)
class MultiplicationStrategyRankingIncomplete:
    ranked: tuple[CostedMultiplicationProcedure, ...]
    reasons: tuple[MultiplicationTruncationReason, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.ranked, tuple):
            raise TypeError("incomplete multiplication ranking must contain an immutable tuple")
        if any(not isinstance(item, CostedMultiplicationProcedure) for item in self.ranked):
            raise TypeError("incomplete multiplication ranking contains an invalid item")
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("incomplete multiplication ranking must preserve truncation reasons")
        if any(not isinstance(reason, MultiplicationTruncationReason) for reason in self.reasons):
            raise TypeError("incomplete multiplication ranking reasons must be typed")
        _require_sorted_costs(tuple(
            (item.candidate.strategy_id, item.breakdown.total) for item in self.ranked
        ))


MultiplicationStrategyRanking: TypeAlias = (
    MultiplicationStrategyRankingComplete | MultiplicationStrategyRankingIncomplete
)


def price_sum_strategies(
    generation: SumStrategyGenerationResult,
    cost_model: ArithmeticStrategyCostModel,
) -> SumStrategyRanking:
    """Price every generated sum plan and preserve its complete/incomplete status."""
    if not isinstance(
        generation, (SumStrategyGenerationComplete, SumStrategyGenerationTruncated),
    ):
        raise TypeError("sum strategy pricing requires a generation result")
    _validate_strategy_cost_model(cost_model)
    ranked = tuple(sorted(
        (
            price_sum_strategy_candidate(plan, cost_model, plan.selection)
            for plan in generation.candidates
        ),
        key=lambda item: (item.breakdown.total.amount, item.strategy.strategy_id),
    ))
    if isinstance(generation, SumStrategyGenerationTruncated):
        return SumStrategyRankingIncomplete(ranked, generation.reasons)
    return SumStrategyRankingComplete(ranked)


def price_multiplication_procedures(
    generation: MultiplicationGenerationResult,
    cost_model: ArithmeticStrategyCostModel,
) -> MultiplicationStrategyRanking:
    """Price all multiplication routes and preserve candidate-search truncation."""
    if not isinstance(generation, (MultiplicationGenerationComplete, MultiplicationGenerationTruncated)):
        raise TypeError("multiplication strategy pricing requires a generation result")
    _validate_strategy_cost_model(cost_model)
    is_complete = isinstance(generation, MultiplicationGenerationComplete)
    candidates = generation.candidates
    if not candidates:
        if isinstance(generation, MultiplicationGenerationTruncated):
            return MultiplicationStrategyRankingIncomplete((), generation.reasons)
        raise ValueError("complete multiplication generation unexpectedly has no candidates")
    ranked = tuple(sorted(
        (
            price_multiplication_procedure_candidate(
                candidate,
                cost_model,
                MultiplicationChoiceSelectionEvidence(
                    len(candidates), candidate.strategy_id, is_complete,
                ),
            )
            for candidate in candidates
        ),
        key=lambda item: (item.breakdown.total.amount, item.candidate.strategy_id),
    ))
    if isinstance(generation, MultiplicationGenerationTruncated):
        return MultiplicationStrategyRankingIncomplete(ranked, generation.reasons)
    return MultiplicationStrategyRankingComplete(ranked)


def price_sum_strategy_candidate(
    strategy: SumStrategyCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> CostedSumStrategy:
    """Price one replayable sum plan with the terminal candidate-family choice."""
    if not isinstance(strategy, (SumStrategyPlan, TriangularFormulaStrategyPlan)):
        raise TypeError("sum strategy pricing requires a typed sum plan")
    _validate_strategy_cost_model(cost_model)
    return CostedSumStrategy(
        strategy,
        _price_sum_strategy(strategy, cost_model, selection_evidence),
    )


def price_multiplication_procedure_candidate(
    candidate: MultiplicationProcedureCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> CostedMultiplicationProcedure:
    """Price one exact multiplication route with the combined terminal selection."""
    if not isinstance(candidate, MultiplicationProcedureCandidate):
        raise TypeError("multiplication strategy pricing requires a typed candidate")
    _validate_strategy_cost_model(cost_model)
    return CostedMultiplicationProcedure(
        candidate,
        _price_multiplication_candidate(candidate, cost_model, selection_evidence),
    )


def price_product_node_procedure_candidate(
    candidate: ProductNodeProcedureCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: ProductNodeProcedureSelectionEvidence,
) -> CostedProductNodeProcedure:
    """Price only local binary procedure components; tree costs are priced once outside."""
    if not isinstance(candidate, (
        MultiplicationProcedureCandidate, ArithmeticStrategyCandidate,
    )):
        raise TypeError("product-node pricing requires a typed binary multiplication candidate")
    if not isinstance(selection_evidence, ProductNodeProcedureSelectionEvidence):
        raise TypeError("product-node pricing requires typed local selection evidence")
    _validate_strategy_cost_model(cost_model)

    if isinstance(candidate, MultiplicationProcedureCandidate):
        retrieval: list[RetrievableFactFluency] = []
        procedural_only: list[ProceduralOnlyFact] = []
        traces: list[ColumnAdditionTrace] = []
        _collect_multiplication_procedure(
            candidate.procedure, retrieval, procedural_only, traces,
        )
        recognition: tuple[PatternRecognitionEvidence, ...] = (
            ()
            if isinstance(candidate.recognition, NoPatternRecognition)
            else (candidate.recognition,)
        )
        breakdown = ProductNodeProcedureCostBreakdown(
            cost_model.retrieval_cost(tuple(retrieval)),
            cost_model.procedure_execution_cost(tuple(traces), tuple(procedural_only)),
            cost_model.recognition_cost(recognition),
            cost_model.selection_cost(selection_evidence),
        )
    else:
        witness = candidate.witness
        breakdown = ProductNodeProcedureCostBreakdown(
            cost_model.retrieval_cost(()),
            cost_model.declarative_rule_execution_cost(witness),
            cost_model.recognition_cost((ArithmeticRuleRecognition(witness),)),
            cost_model.selection_cost(selection_evidence),
        )
    return CostedProductNodeProcedure(candidate, selection_evidence, breakdown)


def price_product_tree_candidate(
    candidate: ProductTreeCandidate,
    node_pricings: tuple[ProductNodeProcedurePricing, ...],
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: ProductTreeSelectionEvidence,
) -> CostedProductTree:
    """Aggregate all selected internal-node procedures with one tree-level cost."""
    if not isinstance(candidate, ProductTreeCandidate):
        raise TypeError("product-tree pricing requires a ProductTreeCandidate")
    if not isinstance(node_pricings, tuple):
        raise TypeError("product-tree node pricing must be immutable")
    if not isinstance(selection_evidence, ProductTreeSelectionEvidence):
        raise TypeError("product-tree pricing requires typed selection evidence")
    _validate_strategy_cost_model(cost_model)
    if any(item.product_strategy_id != candidate.strategy_id for item in node_pricings):
        raise ValueError("product-tree node pricing belongs to a different candidate")
    expected_nodes = _product_tree_nodes(candidate.root)
    if tuple((item.tree_path, item.node) for item in node_pricings) != expected_nodes:
        raise ValueError("product-tree pricing must cover every internal multiplication node")

    selected = tuple(item.selected for item in node_pricings)
    retrieval = sum((item.breakdown.retrieval for item in selected), Cost.parse(0))
    procedure_execution = sum(
        (item.breakdown.procedure_execution for item in selected), Cost.parse(0),
    )
    recognition = sum((item.breakdown.recognition for item in selected), Cost.parse(0))
    local_selection = sum((item.breakdown.selection for item in selected), Cost.parse(0))
    footprint = _product_tree_working_memory_footprint(candidate.root, node_pricings)
    return CostedProductTree(
        candidate,
        node_pricings,
        selection_evidence,
        ArithmeticStrategyCostBreakdown(
            retrieval,
            procedure_execution,
            recognition,
            local_selection + cost_model.selection_cost(selection_evidence),
            cost_model.reorganization_cost(candidate.reorganization),
            cost_model.working_memory_cost(footprint),
        ),
    )


def _product_tree_nodes(
    root: ProductEvaluationNode,
    tree_path: tuple[int, ...] = (),
) -> tuple[tuple[tuple[int, ...], ProductMultiplicationNode], ...]:
    if isinstance(root, ProductFactorLeaf):
        return ()
    if not isinstance(root, ProductMultiplicationNode):
        raise TypeError("product tree contains an unsupported evaluation node")
    return (
        _product_tree_nodes(root.left, tree_path + (0,))
        + _product_tree_nodes(root.right, tree_path + (1,))
        + ((tree_path, root),)
    )


def _product_tree_working_memory_footprint(
    root: ProductEvaluationNode,
    node_pricings: tuple[ProductNodeProcedurePricing, ...],
) -> WorkingMemoryFootprint:
    procedure_footprints: dict[tuple[int, ...], WorkingMemoryFootprint] = {}
    for item in node_pricings:
        candidate = item.selected.candidate
        if isinstance(candidate, MultiplicationProcedureCandidate):
            procedure_footprints[item.tree_path] = _multiplication_working_memory_footprint(
                candidate.procedure,
            )
        else:
            procedure_footprints[item.tree_path] = _procedure_working_memory_footprint(
                candidate.witness,
            )

    tree_nodes = _product_tree_nodes(root)
    tree_intermediates = max(0, len(tree_nodes) - 1)
    procedure_intermediates = sum(
        footprint.distinct_intermediate_count for footprint in procedure_footprints.values()
    )

    def peak(
        node: ProductEvaluationNode,
        tree_path: tuple[int, ...],
        already_live: int,
    ) -> int:
        if isinstance(node, ProductFactorLeaf):
            return 0
        left_is_intermediate = int(isinstance(node.left, ProductMultiplicationNode))
        right_is_intermediate = int(isinstance(node.right, ProductMultiplicationNode))
        left_peak = peak(node.left, tree_path + (0,), already_live)
        right_peak = peak(
            node.right, tree_path + (1,), already_live + left_is_intermediate,
        )
        own_peak = (
            already_live
            + left_is_intermediate
            + right_is_intermediate
            + procedure_footprints[tree_path].peak_live_intermediate_count
        )
        return max(left_peak, right_peak, own_peak)

    return WorkingMemoryFootprint(
        tree_intermediates + procedure_intermediates,
        peak(root, (), 0),
    )


def price_dot_product_tree_candidate(
    candidate: DotProductTreeCandidate,
    node_pricings: tuple[DotProductNodeProcedurePricing, ...],
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: DotProductTreeSelectionEvidence,
) -> CostedDotProductTree:
    """Aggregate every selected binary addition method and one tree-level choice."""
    if not isinstance(candidate, DotProductTreeCandidate):
        raise TypeError("dot-product tree pricing requires a DotProductTreeCandidate")
    if not isinstance(node_pricings, tuple):
        raise TypeError("dot-product node pricing must be immutable")
    if not isinstance(selection_evidence, DotProductTreeSelectionEvidence):
        raise TypeError("dot-product tree pricing requires typed selection evidence")
    _validate_strategy_cost_model(cost_model)
    if any(item.dot_product_strategy_id != candidate.strategy_id for item in node_pricings):
        raise ValueError("dot-product node pricing belongs to a different tree candidate")
    if tuple((item.tree_path, item.node) for item in node_pricings) != _dot_product_tree_nodes(candidate.root):
        raise ValueError("dot-product pricing must cover every internal addition node")

    selected = tuple(item.selected.breakdown for item in node_pricings)
    retrieval = sum((item.retrieval for item in selected), Cost.parse(0))
    procedure_execution = sum((item.procedure_execution for item in selected), Cost.parse(0))
    recognition = sum((item.recognition for item in selected), Cost.parse(0))
    selection = sum((item.selection for item in selected), Cost.parse(0))
    reorganization = sum((item.reorganization for item in selected), Cost.parse(0))
    working_memory = sum((item.working_memory for item in selected), Cost.parse(0))
    working_memory += cost_model.working_memory_cost(
        _dot_product_tree_working_memory_footprint(candidate.root),
    )
    return CostedDotProductTree(
        candidate,
        node_pricings,
        selection_evidence,
        ArithmeticStrategyCostBreakdown(
            retrieval,
            procedure_execution,
            recognition,
            selection + cost_model.selection_cost(selection_evidence),
            reorganization + cost_model.reorganization_cost(candidate.reorganization),
            working_memory,
        ),
    )


def _dot_product_tree_nodes(
    root: DotProductEvaluationNode,
    tree_path: tuple[int, ...] = (),
) -> tuple[tuple[tuple[int, ...], DotProductAdditionNode], ...]:
    if isinstance(root, DotProductTermLeaf):
        return ()
    if not isinstance(root, DotProductAdditionNode):
        raise TypeError("dot-product tree contains an unsupported node")
    return (
        _dot_product_tree_nodes(root.left, tree_path + (0,))
        + _dot_product_tree_nodes(root.right, tree_path + (1,))
        + ((tree_path, root),)
    )


def _dot_product_tree_working_memory_footprint(
    root: DotProductEvaluationNode,
) -> WorkingMemoryFootprint:
    nodes = _dot_product_tree_nodes(root)

    def peak(node: DotProductEvaluationNode, *, is_root: bool) -> int:
        if isinstance(node, DotProductTermLeaf):
            return 0
        left_peak = peak(node.left, is_root=False)
        right_peak = peak(node.right, is_root=False)
        left_result_live = int(isinstance(node.left, DotProductAdditionNode))
        return max(left_peak, left_result_live + right_peak, int(not is_root))

    return WorkingMemoryFootprint(max(0, len(nodes) - 1), peak(root, is_root=True))


def price_declarative_arithmetic_strategy(
    candidate: ArithmeticStrategyCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> CostedDeclarativeArithmeticStrategy:
    """Price a Stage-0 candidate without treating its operations as fact retrieval."""
    if not isinstance(candidate, ArithmeticStrategyCandidate):
        raise TypeError("declarative strategy pricing requires a verified candidate")
    _validate_strategy_cost_model(cost_model)
    witness = candidate.witness
    return CostedDeclarativeArithmeticStrategy(
        candidate,
        ArithmeticStrategyCostBreakdown(
            cost_model.retrieval_cost(()),
            cost_model.declarative_rule_execution_cost(witness),
            cost_model.recognition_cost((ArithmeticRuleRecognition(witness),)),
            cost_model.selection_cost(selection_evidence),
            cost_model.reorganization_cost(NoReorganization()),
            cost_model.working_memory_cost(_procedure_working_memory_footprint(witness)),
        ),
    )


def _price_sum_strategy(
    strategy: SumStrategyCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection_evidence: StrategySelectionEvidence,
) -> ArithmeticStrategyCostBreakdown:
    if isinstance(strategy, TriangularFormulaStrategyPlan):
        return ArithmeticStrategyCostBreakdown(
            cost_model.retrieval_cost(()),
            cost_model.formula_execution_cost(strategy.execution),
            cost_model.recognition_cost((strategy.recognition,)),
            cost_model.selection_cost(selection_evidence),
            cost_model.reorganization_cost(NoReorganization()),
            cost_model.working_memory_cost(WorkingMemoryFootprint(2, 1)),
        )
    retrieval: list[RetrievableFactFluency] = []
    procedural_only: list[ProceduralOnlyFact] = []
    traces: list[ColumnAdditionTrace] = []
    recognition: list[PatternRecognitionEvidence] = []
    for node in _sum_addition_nodes(strategy.root):
        if not isinstance(node.recognition, NoPairRecognition):
            recognition.append(node.recognition)
        _collect_addition_method(node.method, retrieval, procedural_only, traces)
    footprint = _sum_working_memory_footprint(strategy.root)
    return ArithmeticStrategyCostBreakdown(
        cost_model.retrieval_cost(tuple(retrieval)),
        cost_model.procedure_execution_cost(tuple(traces), tuple(procedural_only)),
        cost_model.recognition_cost(tuple(recognition)),
        cost_model.selection_cost(selection_evidence),
        cost_model.reorganization_cost(strategy.reorganization),
        cost_model.working_memory_cost(footprint),
    )


def _price_multiplication_candidate(
    candidate: MultiplicationProcedureCandidate,
    cost_model: ArithmeticStrategyCostModel,
    selection: StrategySelectionEvidence,
) -> ArithmeticStrategyCostBreakdown:
    retrieval: list[RetrievableFactFluency] = []
    procedural_only: list[ProceduralOnlyFact] = []
    traces: list[ColumnAdditionTrace] = []
    recognitions: tuple[PatternRecognitionEvidence, ...] = (
        () if isinstance(candidate.recognition, NoPatternRecognition)
        else (candidate.recognition,)
    )
    _collect_multiplication_procedure(
        candidate.procedure, retrieval, procedural_only, traces,
    )
    footprint = _multiplication_working_memory_footprint(candidate.procedure)
    return ArithmeticStrategyCostBreakdown(
        cost_model.retrieval_cost(tuple(retrieval)),
        cost_model.procedure_execution_cost(tuple(traces), tuple(procedural_only)),
        cost_model.recognition_cost(recognitions),
        cost_model.selection_cost(selection),
        cost_model.reorganization_cost(NoReorganization()),
        cost_model.working_memory_cost(footprint),
    )


def _collect_addition_method(
    method: AdditionMethod,
    retrieval: list[RetrievableFactFluency],
    procedural_only: list[ProceduralOnlyFact],
    traces: list[ColumnAdditionTrace],
) -> None:
    if isinstance(method, DirectAdditionRetrieval):
        retrieval.append(method.fluency)
    elif isinstance(method, ColumnAdditionExecution):
        traces.append(method.trace)
        _split_digit_fluency(method.digit_fluency, retrieval, procedural_only)
    elif isinstance(method, NearDoubleAdditionExecution):
        _collect_addition_method(method.doubling, retrieval, procedural_only, traces)
        _collect_addition_method(method.increment, retrieval, procedural_only, traces)
    else:
        raise TypeError("unknown addition method")


def _collect_multiplication_procedure(
    procedure: MultiplicationProcedure,
    retrieval: list[RetrievableFactFluency],
    procedural_only: list[ProceduralOnlyFact],
    traces: list[ColumnAdditionTrace],
) -> None:
    if isinstance(procedure, DirectMultiplicationRetrieval):
        retrieval.append(procedure.fluency)
    elif isinstance(procedure, ProductPlusFactorDerivation):
        retrieval.append(procedure.base_fluency)
        _collect_addition_method(
            procedure.final_addition, retrieval, procedural_only, traces,
        )
    elif isinstance(procedure, ProductDoublingDerivation):
        retrieval.append(procedure.base_fluency)
        _collect_addition_method(procedure.doubling, retrieval, procedural_only, traces)
    elif isinstance(procedure, RepeatedAdditionMultiplication):
        for addition in procedure.additions:
            traces.append(addition.trace)
            _split_digit_fluency(addition.digit_fluency, retrieval, procedural_only)
    elif isinstance(procedure, (ZeroProductProcedure, IdentityProductProcedure)):
        return
    else:
        raise TypeError("unknown multiplication procedure")


def _split_digit_fluency(
    lookups: tuple[FactFluencyLookup, ...],
    retrieval: list[RetrievableFactFluency],
    procedural_only: list[ProceduralOnlyFact],
) -> None:
    for lookup in lookups:
        if isinstance(lookup, (MeasuredFactFluency, EstimatedFallbackFact)):
            retrieval.append(lookup)
        elif isinstance(lookup, ProceduralOnlyFact):
            procedural_only.append(lookup)
        else:
            raise TypeError("unknown fact-fluency lookup variant")



def _sum_working_memory_footprint(root: SumEvaluationNode) -> WorkingMemoryFootprint:
    addition_nodes = tuple(_sum_addition_nodes(root))
    # The root result is the requested answer, not a retained intermediate.
    return WorkingMemoryFootprint(
        distinct_intermediate_count=max(0, len(set(addition_nodes)) - 1),
        peak_live_intermediate_count=_peak_live_sum_intermediates(root, is_root=True),
    )


def _peak_live_sum_intermediates(
    node: SumEvaluationNode,
    *,
    is_root: bool,
) -> int:
    if isinstance(node, SumAddendLeaf):
        return 0
    left_peak = _peak_live_sum_intermediates(node.left, is_root=False)
    right_peak = _peak_live_sum_intermediates(node.right, is_root=False)
    left_result_live = int(isinstance(node.left, SumAdditionNode))
    peak_during_children = max(left_peak, left_result_live + right_peak)
    return max(peak_during_children, int(not is_root))



def _procedure_working_memory_footprint(
    witness: ArithmeticProcedureExecutionWitness,
) -> WorkingMemoryFootprint:
    """Derive intermediate count and peak liveness from the exact procedure tree."""
    return WorkingMemoryFootprint(
        distinct_intermediate_count=max(0, len(witness.operations) - 1),
        peak_live_intermediate_count=_peak_live_procedure_values(
            witness.expression, is_root=True,
        ),
    )


def _peak_live_procedure_values(
    expression: Expression,
    *,
    is_root: bool,
) -> int:
    """Evaluate the procedure tree left-to-right and count retained subresults."""
    if isinstance(expression, IntegerLiteral):
        return 0
    if isinstance(expression, Sum):
        accumulator_is_intermediate = not isinstance(expression.terms[0], IntegerLiteral)
        peak = _peak_live_procedure_values(expression.terms[0], is_root=False)
        for index, term in enumerate(expression.terms[1:], start=1):
            term_peak = _peak_live_procedure_values(term, is_root=False)
            peak = max(peak, int(accumulator_is_intermediate) + term_peak)
            is_last_operation = index == len(expression.terms) - 1
            accumulator_is_intermediate = not is_last_operation or not is_root
        return max(peak, int(not is_root))
    if isinstance(expression, Difference):
        left = expression.minuend
        right = expression.subtrahend
    elif isinstance(expression, Product):
        left = expression.left
        right = expression.right
    elif isinstance(expression, ExactQuotient):
        left = expression.numerator
        right = expression.denominator
    else:
        raise TypeError(
            f"unsupported expression in arithmetic procedure witness: {type(expression).__name__}"
        )
    left_peak = _peak_live_procedure_values(left, is_root=False)
    right_peak = _peak_live_procedure_values(right, is_root=False)
    left_result_live = int(not isinstance(left, IntegerLiteral))
    return max(left_peak, left_result_live + right_peak, int(not is_root))
    raise TypeError(
        f"unsupported expression in arithmetic procedure witness: {type(expression).__name__}"
    )


def _multiplication_working_memory_footprint(
    procedure: MultiplicationProcedure,
) -> WorkingMemoryFootprint:
    if isinstance(procedure, DirectMultiplicationRetrieval):
        return WorkingMemoryFootprint(0, 0)
    if isinstance(procedure, (ProductPlusFactorDerivation, ProductDoublingDerivation)):
        return WorkingMemoryFootprint(1, 1)
    if isinstance(procedure, RepeatedAdditionMultiplication):
        retained_partials = max(0, len(procedure.additions) - 1)
        return WorkingMemoryFootprint(retained_partials, int(retained_partials > 0))
    if isinstance(procedure, (ZeroProductProcedure, IdentityProductProcedure)):
        return WorkingMemoryFootprint(0, 0)
    raise TypeError("unknown multiplication procedure")



def _validate_strategy_cost_model(cost_model: ArithmeticStrategyCostModel) -> None:
    required = (
        "retrieval_cost", "procedure_execution_cost", "formula_execution_cost",
        "declarative_rule_execution_cost", "recognition_cost", "selection_cost",
        "reorganization_cost", "working_memory_cost",
    )
    if not isinstance(cost_model.identity, str) or not cost_model.identity.strip():
        raise ValueError("arithmetic strategy cost model identity must not be empty")
    if any(not callable(getattr(cost_model, name, None)) for name in required):
        raise TypeError("arithmetic strategy cost model does not implement its full typed contract")


def _require_sorted_costs(items: tuple[tuple[str, Cost], ...]) -> None:
    expected = tuple(sorted(items, key=lambda item: (item[1].amount, item[0])))
    if items != expected:
        raise ValueError("strategy ranking must be sorted by total cost and stable identity")
