"""Bounded AxisId-preserving dot-product accumulation trees.

Leaves retain the exact axis and both factors that produced each scalar term.
Candidate generation changes only addition association/order; it never
re-pairs vector coordinates or infers axes from tuple positions.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias, assert_never

from .domain import AxisId


@dataclass(frozen=True, slots=True)
class DotProductTerm:
    """One exact paired vector component keyed by stable coordinate identity."""

    axis: AxisId
    left_factor: int
    right_factor: int

    def __post_init__(self) -> None:
        if not isinstance(self.axis, AxisId):
            raise TypeError("dot-product term requires an AxisId")
        if type(self.left_factor) is not int or type(self.right_factor) is not int:
            raise TypeError("dot-product factors must be exact integers")

    @property
    def value(self) -> int:
        return self.left_factor * self.right_factor


@dataclass(frozen=True, slots=True)
class DotProductTermLeaf:
    term: DotProductTerm

    def __post_init__(self) -> None:
        if not isinstance(self.term, DotProductTerm):
            raise TypeError("dot-product leaf requires a DotProductTerm")

    @property
    def value(self) -> int:
        return self.term.value

    @property
    def source_axes(self) -> tuple[AxisId, ...]:
        return (self.term.axis,)


@dataclass(frozen=True, slots=True)
class DotProductAdditionNode:
    left: DotProductEvaluationNode
    right: DotProductEvaluationNode

    def __post_init__(self) -> None:
        if not isinstance(self.left, (DotProductTermLeaf, DotProductAdditionNode)):
            raise TypeError("dot-product addition left child is not a reduction-tree node")
        if not isinstance(self.right, (DotProductTermLeaf, DotProductAdditionNode)):
            raise TypeError("dot-product addition right child is not a reduction-tree node")
        if set(self.left.source_axes).intersection(self.right.source_axes):
            raise ValueError("dot-product reduction tree cannot consume one AxisId more than once")

    @property
    def left_operand(self) -> int:
        return self.left.value

    @property
    def right_operand(self) -> int:
        return self.right.value

    @property
    def value(self) -> int:
        return self.left_operand + self.right_operand

    @property
    def source_axes(self) -> tuple[AxisId, ...]:
        return self.left.source_axes + self.right.source_axes


DotProductEvaluationNode: TypeAlias = DotProductTermLeaf | DotProductAdditionNode


@dataclass(frozen=True, slots=True)
class DotProductOriginalOrderEvaluation:
    original_axes: tuple[AxisId, ...]
    evaluation_axes: tuple[AxisId, ...]

    def __post_init__(self) -> None:
        _validate_axis_order(self.original_axes, self.evaluation_axes)
        if self.original_axes != self.evaluation_axes:
            raise ValueError("original dot-product evaluation must preserve source AxisId order")


@dataclass(frozen=True, slots=True)
class DotProductPairRegroupingWitness:
    original_axes: tuple[AxisId, ...]
    evaluation_axes: tuple[AxisId, ...]
    selected_pair: tuple[AxisId, AxisId]

    def __post_init__(self) -> None:
        _validate_axis_order(self.original_axes, self.evaluation_axes)
        if (
            not isinstance(self.selected_pair, tuple)
            or len(self.selected_pair) != 2
            or any(not isinstance(axis, AxisId) for axis in self.selected_pair)
        ):
            raise TypeError("dot-product pair witness requires exactly two AxisIds")
        left_axis, right_axis = self.selected_pair
        if left_axis == right_axis or left_axis not in self.original_axes or right_axis not in self.original_axes:
            raise ValueError("dot-product pair witness must identify two distinct source axes")
        left_index = self.original_axes.index(left_axis)
        right_index = self.original_axes.index(right_axis)
        if left_index >= right_index:
            raise ValueError("dot-product pair witness must preserve source order within its pair")
        if self.evaluation_axes != _pair_grouped_order(self.original_axes, left_index, right_index):
            raise ValueError("dot-product pair witness evaluation order does not match its selected axes")


DotProductReorganizationWitness: TypeAlias = (
    DotProductOriginalOrderEvaluation | DotProductPairRegroupingWitness
)


@dataclass(frozen=True, slots=True)
class DotProductTreeCandidate:
    source_terms: tuple[DotProductTerm, ...]
    root: DotProductEvaluationNode
    reorganization: DotProductReorganizationWitness

    def __post_init__(self) -> None:
        _validate_source_terms(self.source_terms)
        if not isinstance(self.root, (DotProductTermLeaf, DotProductAdditionNode)):
            raise TypeError("dot-product candidate requires a typed accumulation root")
        if not isinstance(
            self.reorganization,
            (DotProductOriginalOrderEvaluation, DotProductPairRegroupingWitness),
        ):
            raise TypeError("dot-product candidate requires a typed reorganization witness")
        original_axes = tuple(term.axis for term in self.source_terms)
        if self.reorganization.original_axes != original_axes:
            raise ValueError("dot-product witness does not match the source AxisId order")
        if self.root.source_axes != self.reorganization.evaluation_axes:
            raise ValueError("dot-product tree axes differ from the reorganization witness")
        if set(self.root.source_axes) != set(original_axes) or len(self.root.source_axes) != len(original_axes):
            raise ValueError("dot-product tree must consume every source AxisId exactly once")
        expected_value = sum(term.value for term in self.source_terms)
        if self.root.value != expected_value:
            raise ValueError("dot-product tree does not reproduce the exact paired scalar sum")
        if isinstance(self.reorganization, DotProductOriginalOrderEvaluation):
            if self.root != _left_fold_dot_product_tree(self.source_terms):
                raise ValueError("original dot-product candidate must retain the source-order left fold")
        else:
            left_index = original_axes.index(self.reorganization.selected_pair[0])
            right_index = original_axes.index(self.reorganization.selected_pair[1])
            expected_root = _pair_grouped_dot_product_tree(self.source_terms, left_index, right_index)
            if self.root != expected_root:
                raise ValueError("dot-product tree root does not match its axis-pair witness")

    @property
    def strategy_id(self) -> str:
        identity = _tree_identity(self.root)
        if isinstance(self.reorganization, DotProductOriginalOrderEvaluation):
            return f"axis-order:{identity}"
        return (
            f"axis-pair:{self.reorganization.selected_pair[0].value}:"
            f"{self.reorganization.selected_pair[1].value}:{identity}"
        )


class DotProductTreeTruncationReason(StrEnum):
    PAIR_PROBE_LIMIT = "pair_probe_limit"
    CANDIDATE_LIMIT = "candidate_limit"
    NODE_PRICING_LIMIT = "node_pricing_limit"


@dataclass(frozen=True, slots=True)
class DotProductTreeLimits:
    max_pair_probes: int = 256
    max_candidates: int = 256
    max_axes: int = 64
    max_node_pricing_probes: int = 4096

    def __post_init__(self) -> None:
        if type(self.max_pair_probes) is not int or not 1 <= self.max_pair_probes <= 256:
            raise ValueError("dot-product pair-probe limit must be between 1 and 256")
        if type(self.max_candidates) is not int or not 1 <= self.max_candidates <= 256:
            raise ValueError("dot-product tree candidate limit must be between 1 and 256")
        if type(self.max_axes) is not int or not 2 <= self.max_axes <= 64:
            raise ValueError("dot-product axis limit must be between 2 and 64")
        if (
            type(self.max_node_pricing_probes) is not int
            or not 1 <= self.max_node_pricing_probes <= 16_128
        ):
            raise ValueError("dot-product node-pricing probe limit must be between 1 and 16128")


@dataclass(frozen=True, slots=True)
class DotProductTreeGenerationComplete:
    candidates: tuple[DotProductTreeCandidate, ...]
    pairs_examined: int

    def __post_init__(self) -> None:
        _validate_generation(self.candidates, self.pairs_examined)
        if not self.candidates:
            raise ValueError("complete dot-product generation requires at least one candidate")
        count = len(self.candidates[0].source_terms)
        if self.pairs_examined != count * (count - 1) // 2:
            raise ValueError("complete dot-product generation must examine every source-axis pair")


@dataclass(frozen=True, slots=True)
class DotProductTreeGenerationTruncated:
    candidates: tuple[DotProductTreeCandidate, ...]
    pairs_examined: int
    reasons: tuple[DotProductTreeTruncationReason, ...]

    def __post_init__(self) -> None:
        _validate_generation(self.candidates, self.pairs_examined)
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("truncated dot-product generation requires typed reasons")
        if any(not isinstance(reason, DotProductTreeTruncationReason) for reason in self.reasons):
            raise TypeError("dot-product truncation reasons must be typed")


DotProductTreeGeneration: TypeAlias = (
    DotProductTreeGenerationComplete | DotProductTreeGenerationTruncated
)


def generate_dot_product_trees(
    terms: tuple[DotProductTerm, ...],
    limits: DotProductTreeLimits = DotProductTreeLimits(),
) -> DotProductTreeGeneration:
    """Generate an axis-order fold and bounded single-pair accumulation alternatives.

    Pair probes follow the authoritative input axis order. The generator
    changes accumulation association only; it never re-pairs vector factors.
    It admits only non-negative component factors, matching the current
    procedure-aware multiplication/addition profile domain.
    """
    if not isinstance(limits, DotProductTreeLimits):
        raise TypeError("dot-product generation requires DotProductTreeLimits")
    _validate_source_terms(terms)
    if len(terms) > limits.max_axes:
        raise ValueError("dot-product source exceeds the configured AxisId limit")
    if any(term.left_factor < 0 or term.right_factor < 0 for term in terms):
        raise ValueError("dot-product trees require non-negative paired factors")

    nodes_per_candidate = len(terms) - 1
    if limits.max_node_pricing_probes < nodes_per_candidate:
        raise ValueError("dot-product node-pricing limit cannot price the mandatory baseline tree")

    original_axes = tuple(term.axis for term in terms)
    baseline = _left_fold_dot_product_tree(terms)
    candidates = [
        DotProductTreeCandidate(
            terms, baseline,
            DotProductOriginalOrderEvaluation(original_axes, original_axes),
        )
    ]
    reasons: list[DotProductTreeTruncationReason] = []
    pairs_examined = 0
    candidate_limit_reached = False
    node_pricing_limit_reached = False
    total_pairs = len(terms) * (len(terms) - 1) // 2

    for left_index in range(len(terms)):
        for right_index in range(left_index + 1, len(terms)):
            if pairs_examined >= limits.max_pair_probes:
                reasons.append(DotProductTreeTruncationReason.PAIR_PROBE_LIMIT)
                break
            pairs_examined += 1
            candidate_root = _pair_grouped_dot_product_tree(terms, left_index, right_index)
            if candidate_root == baseline:
                continue
            pair = (terms[left_index].axis, terms[right_index].axis)
            witness = DotProductPairRegroupingWitness(
                original_axes, candidate_root.source_axes, pair,
            )
            candidate = DotProductTreeCandidate(terms, candidate_root, witness)
            if len(candidates) >= limits.max_candidates:
                candidate_limit_reached = True
                break
            if (len(candidates) + 1) * nodes_per_candidate > limits.max_node_pricing_probes:
                node_pricing_limit_reached = True
                break
            candidates.append(candidate)
        if reasons or candidate_limit_reached or node_pricing_limit_reached:
            break

    if candidate_limit_reached:
        reasons.append(DotProductTreeTruncationReason.CANDIDATE_LIMIT)
    if node_pricing_limit_reached:
        reasons.append(DotProductTreeTruncationReason.NODE_PRICING_LIMIT)
    if pairs_examined < total_pairs and not reasons:
        reasons.append(DotProductTreeTruncationReason.PAIR_PROBE_LIMIT)
    if reasons:
        return DotProductTreeGenerationTruncated(
            tuple(candidates), pairs_examined, tuple(dict.fromkeys(reasons)),
        )
    return DotProductTreeGenerationComplete(tuple(candidates), pairs_examined)


def _left_fold_dot_product_tree(
    terms: tuple[DotProductTerm, ...],
) -> DotProductEvaluationNode:
    node: DotProductEvaluationNode = DotProductTermLeaf(terms[0])
    for term in terms[1:]:
        node = DotProductAdditionNode(node, DotProductTermLeaf(term))
    return node


def _pair_grouped_dot_product_tree(
    terms: tuple[DotProductTerm, ...],
    left_index: int,
    right_index: int,
) -> DotProductEvaluationNode:
    pair = DotProductAdditionNode(
        DotProductTermLeaf(terms[left_index]),
        DotProductTermLeaf(terms[right_index]),
    )
    pieces: list[DotProductEvaluationNode] = []
    for index, term in enumerate(terms):
        if index == left_index:
            pieces.append(pair)
        elif index != right_index:
            pieces.append(DotProductTermLeaf(term))
    node = pieces[0]
    for piece in pieces[1:]:
        node = DotProductAdditionNode(node, piece)
    return node


def _pair_grouped_order(
    original_axes: tuple[AxisId, ...],
    left_index: int,
    right_index: int,
) -> tuple[AxisId, ...]:
    result: list[AxisId] = []
    for index, axis in enumerate(original_axes):
        if index == left_index:
            result.extend((axis, original_axes[right_index]))
        elif index != right_index:
            result.append(axis)
    return tuple(result)


def _validate_axis_order(
    original_axes: tuple[AxisId, ...],
    evaluation_axes: tuple[AxisId, ...],
) -> None:
    if not isinstance(original_axes, tuple) or len(original_axes) < 2:
        raise ValueError("dot-product source axes must contain at least two AxisIds")
    if any(not isinstance(axis, AxisId) for axis in original_axes):
        raise TypeError("dot-product source axes contain an invalid AxisId")
    if len(set(original_axes)) != len(original_axes):
        raise ValueError("dot-product source AxisIds must be unique")
    if not isinstance(evaluation_axes, tuple):
        raise TypeError("dot-product evaluation axes must be immutable")
    if len(evaluation_axes) != len(original_axes) or set(evaluation_axes) != set(original_axes):
        raise ValueError("dot-product evaluation axes must be a permutation of source AxisIds")


def _validate_source_terms(terms: tuple[DotProductTerm, ...]) -> None:
    if not isinstance(terms, tuple) or len(terms) < 2:
        raise ValueError("dot-product generation requires at least two immutable axis terms")
    if any(not isinstance(term, DotProductTerm) for term in terms):
        raise TypeError("dot-product terms must be DotProductTerm values")
    axes = tuple(term.axis for term in terms)
    if len(set(axes)) != len(axes):
        raise ValueError("dot-product source AxisIds must be unique")


def _validate_generation(
    candidates: tuple[DotProductTreeCandidate, ...],
    pairs_examined: int,
) -> None:
    if not isinstance(candidates, tuple):
        raise TypeError("dot-product candidates must be immutable")
    if any(not isinstance(item, DotProductTreeCandidate) for item in candidates):
        raise TypeError("dot-product generation contains an invalid candidate")
    identities = tuple(item.strategy_id for item in candidates)
    if len(set(identities)) != len(identities):
        raise ValueError("dot-product generation contains duplicate candidate identities")
    if type(pairs_examined) is not int or not 0 <= pairs_examined <= 2016:
        raise ValueError("dot-product pair-probe count must be between zero and 2016")
    if candidates:
        source_terms = candidates[0].source_terms
        if any(item.source_terms != source_terms for item in candidates[1:]):
            raise ValueError("dot-product candidates must share one source AxisId/factor tuple")
        total_pairs = len(source_terms) * (len(source_terms) - 1) // 2
        if pairs_examined > total_pairs:
            raise ValueError("dot-product pair-probe count exceeds its source-axis pair family")



def _tree_identity(node: DotProductEvaluationNode) -> str:
    """Fold the closed AxisId-labelled tree into a stable structural identity."""
    if isinstance(node, DotProductTermLeaf):
        term = node.term
        return (
            f"axis:{term.axis.value}"
            f"({term.left_factor}*{term.right_factor})"
        )
    if isinstance(node, DotProductAdditionNode):
        return f"add({_tree_identity(node.left)},{_tree_identity(node.right)})"
    assert_never(node)
