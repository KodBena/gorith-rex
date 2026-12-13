"""Bounded source-identified product reduction trees.

This module enumerates the expression-order left fold and alternatives that
group one disjoint pair of original factors. It enumerates factor pairs, not
arbitrary permutations or all binary tree shapes. Every internal node retains
its exact operands, result, and source-factor identities.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias


@dataclass(frozen=True, slots=True, order=True)
class ProductFactorIdentity:
    """Stable identity of one original factor, expressed as its source path."""

    source_path: tuple[int, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.source_path, tuple) or not self.source_path:
            raise ValueError("product factor identity requires a non-empty source path")
        if any(type(index) is not int or index < 0 for index in self.source_path):
            raise ValueError("product factor source paths contain non-negative integer indices")
        if len(self.source_path) > 128:
            raise ValueError("product factor source path exceeds its depth bound")


@dataclass(frozen=True, slots=True)
class ProductFactor:
    """One exact non-negative source factor with its immutable identity."""

    identity: ProductFactorIdentity
    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.identity, ProductFactorIdentity):
            raise TypeError("product factor requires a ProductFactorIdentity")
        if type(self.value) is not int:
            raise TypeError("product factor value must be an exact integer")
        if self.value < 0:
            raise ValueError("product factors must be non-negative integers")


@dataclass(frozen=True, slots=True)
class ProductFactorLeaf:
    """Leaf of a product evaluation tree, retaining its original source identity."""

    factor: ProductFactor

    def __post_init__(self) -> None:
        if not isinstance(self.factor, ProductFactor):
            raise TypeError("product factor leaf requires a ProductFactor")

    @property
    def value(self) -> int:
        return self.factor.value

    @property
    def source_factors(self) -> tuple[ProductFactorIdentity, ...]:
        return (self.factor.identity,)


@dataclass(frozen=True, slots=True)
class ProductMultiplicationNode:
    """Exact binary multiplication with source identities inherited from its children."""

    left: ProductEvaluationNode
    right: ProductEvaluationNode

    def __post_init__(self) -> None:
        if not isinstance(self.left, (ProductFactorLeaf, ProductMultiplicationNode)):
            raise TypeError("product multiplication left child is not a product-tree node")
        if not isinstance(self.right, (ProductFactorLeaf, ProductMultiplicationNode)):
            raise TypeError("product multiplication right child is not a product-tree node")
        if set(self.left.source_factors).intersection(self.right.source_factors):
            raise ValueError("product tree cannot consume one source factor more than once")

    @property
    def left_operand(self) -> int:
        return self.left.value

    @property
    def right_operand(self) -> int:
        return self.right.value

    @property
    def value(self) -> int:
        return self.left_operand * self.right_operand

    @property
    def source_factors(self) -> tuple[ProductFactorIdentity, ...]:
        return self.left.source_factors + self.right.source_factors


ProductEvaluationNode: TypeAlias = ProductFactorLeaf | ProductMultiplicationNode


@dataclass(frozen=True, slots=True)
class ProductOriginalOrderEvaluation:
    """The source factors are multiplied by an expression-order left fold."""

    original_order: tuple[ProductFactorIdentity, ...]
    evaluation_order: tuple[ProductFactorIdentity, ...]

    def __post_init__(self) -> None:
        _validate_source_order(self.original_order, self.evaluation_order)
        if self.original_order != self.evaluation_order:
            raise ValueError("original product evaluation must preserve source factor order")


@dataclass(frozen=True, slots=True)
class ProductPairRegroupingWitness:
    """Group one source-ordered factor pair before the remaining factors."""

    original_order: tuple[ProductFactorIdentity, ...]
    evaluation_order: tuple[ProductFactorIdentity, ...]
    selected_pair: tuple[ProductFactorIdentity, ProductFactorIdentity]

    def __post_init__(self) -> None:
        _validate_source_order(self.original_order, self.evaluation_order)
        if (
            not isinstance(self.selected_pair, tuple)
            or len(self.selected_pair) != 2
            or any(not isinstance(item, ProductFactorIdentity) for item in self.selected_pair)
        ):
            raise TypeError("product pair witness requires exactly two factor identities")
        left, right = self.selected_pair
        if left == right or left not in self.original_order or right not in self.original_order:
            raise ValueError("product pair witness must identify two distinct source factors")
        left_index = self.original_order.index(left)
        right_index = self.original_order.index(right)
        if left_index >= right_index:
            raise ValueError("product pair witness must preserve source order within the pair")
        expected_order = _pair_grouped_order(self.original_order, left_index, right_index)
        if self.evaluation_order != expected_order:
            raise ValueError("product pair witness evaluation order does not match its selected pair")


ProductReorganizationWitness: TypeAlias = (
    ProductOriginalOrderEvaluation | ProductPairRegroupingWitness
)


@dataclass(frozen=True, slots=True)
class ProductTreeCandidate:
    """One exact, replayable source-identified product evaluation tree."""

    original_factors: tuple[ProductFactor, ...]
    root: ProductEvaluationNode
    reorganization: ProductReorganizationWitness

    def __post_init__(self) -> None:
        _validate_product_factors(self.original_factors)
        if not isinstance(self.root, (ProductFactorLeaf, ProductMultiplicationNode)):
            raise TypeError("product-tree candidate requires a typed evaluation root")
        if not isinstance(
            self.reorganization,
            (ProductOriginalOrderEvaluation, ProductPairRegroupingWitness),
        ):
            raise TypeError("product-tree candidate requires a typed reorganization witness")
        if self.root.source_factors != self.reorganization.evaluation_order:
            raise ValueError("product-tree root source identities differ from its witness")
        original_order = tuple(factor.identity for factor in self.original_factors)
        if self.reorganization.original_order != original_order:
            raise ValueError("product-tree witness does not match the original factor order")
        expected_value = _product(tuple(factor.value for factor in self.original_factors))
        if self.root.value != expected_value:
            raise ValueError("product-tree candidate does not reproduce the source product")
        if isinstance(self.reorganization, ProductOriginalOrderEvaluation):
            expected_root = _left_fold_product_tree(self.original_factors)
            if self.root != expected_root:
                raise ValueError("original product candidate must retain the expression-order left fold")
        else:
            pair_positions = tuple(
                original_order.index(identity) for identity in self.reorganization.selected_pair
            )
            expected_root = _pair_grouped_product_tree(self.original_factors, *pair_positions)
            if self.root != expected_root:
                raise ValueError("product-tree root does not match its source-pair regrouping witness")

    @property
    def strategy_id(self) -> str:
        tree_identity = _tree_identity(self.root)
        if isinstance(self.reorganization, ProductOriginalOrderEvaluation):
            return f"expression-order:{tree_identity}"
        return (
            f"grouped-pair:{_factor_pair_identity(self.reorganization.selected_pair)}:"
            f"{tree_identity}"
        )


class ProductTreeTruncationReason(StrEnum):
    PAIR_PROBE_LIMIT = "pair_probe_limit"
    CANDIDATE_LIMIT = "candidate_limit"
    NODE_PRICING_LIMIT = "node_pricing_limit"


@dataclass(frozen=True, slots=True)
class ProductTreeLimits:
    """Explicit deterministic limits for source-factor tree generation."""

    max_pair_probes: int = 256
    max_candidates: int = 256
    max_factors: int = 64
    max_node_pricing_probes: int = 4096

    def __post_init__(self) -> None:
        if type(self.max_pair_probes) is not int or not 1 <= self.max_pair_probes <= 256:
            raise ValueError("product pair-probe limit must be between 1 and 256")
        if type(self.max_candidates) is not int or not 1 <= self.max_candidates <= 256:
            raise ValueError("product tree candidate limit must be between 1 and 256")
        if type(self.max_factors) is not int or not 2 <= self.max_factors <= 64:
            raise ValueError("product factor limit must be between 2 and 64")
        if (
            type(self.max_node_pricing_probes) is not int
            or not 1 <= self.max_node_pricing_probes <= 16_128
        ):
            raise ValueError("product node-pricing probe limit must be between 1 and 16128")


@dataclass(frozen=True, slots=True)
class ProductTreeGenerationComplete:
    candidates: tuple[ProductTreeCandidate, ...]
    pairs_examined: int

    def __post_init__(self) -> None:
        _validate_generation(self.candidates, self.pairs_examined)
        if not self.candidates:
            raise ValueError("complete product-tree generation requires at least one candidate")
        factor_count = len(self.candidates[0].original_factors)
        if self.pairs_examined != factor_count * (factor_count - 1) // 2:
            raise ValueError("complete product-tree generation must examine every source pair")


@dataclass(frozen=True, slots=True)
class ProductTreeGenerationTruncated:
    candidates: tuple[ProductTreeCandidate, ...]
    pairs_examined: int
    reasons: tuple[ProductTreeTruncationReason, ...]

    def __post_init__(self) -> None:
        _validate_generation(self.candidates, self.pairs_examined)
        if not isinstance(self.reasons, tuple) or not self.reasons:
            raise ValueError("truncated product-tree generation requires typed reasons")
        if any(not isinstance(reason, ProductTreeTruncationReason) for reason in self.reasons):
            raise TypeError("product-tree truncation reasons must be typed")


ProductTreeGeneration: TypeAlias = ProductTreeGenerationComplete | ProductTreeGenerationTruncated


def generate_product_trees(
    factors: tuple[ProductFactor, ...],
    limits: ProductTreeLimits = ProductTreeLimits(),
) -> ProductTreeGeneration:
    """Generate an expression-order tree and bounded one-pair regroupings.

    Pairs are probed in lexicographic source-index order. The pair is grouped at
    its left source position; all unpaired factors retain their relative source
    order. The candidate search never enumerates arbitrary permutations.
    """
    if not isinstance(limits, ProductTreeLimits):
        raise TypeError("product-tree generation requires ProductTreeLimits")
    _validate_product_factors(factors)
    if len(factors) > limits.max_factors:
        raise ValueError("source product exceeds the configured factor limit")
    nodes_per_candidate = len(factors) - 1
    if limits.max_node_pricing_probes < nodes_per_candidate:
        raise ValueError(
            "product node-pricing probe limit cannot price the mandatory baseline tree"
        )

    original_order = tuple(factor.identity for factor in factors)
    baseline_root = _left_fold_product_tree(factors)
    candidates: list[ProductTreeCandidate] = [
        ProductTreeCandidate(
            factors,
            baseline_root,
            ProductOriginalOrderEvaluation(original_order, original_order),
        )
    ]
    reasons: list[ProductTreeTruncationReason] = []
    pairs_examined = 0
    candidate_limit_reached = False
    node_pricing_limit_reached = False
    total_pairs = len(factors) * (len(factors) - 1) // 2

    for left_index in range(len(factors)):
        for right_index in range(left_index + 1, len(factors)):
            if pairs_examined >= limits.max_pair_probes:
                reasons.append(ProductTreeTruncationReason.PAIR_PROBE_LIMIT)
                break
            pairs_examined += 1
            candidate_root = _pair_grouped_product_tree(factors, left_index, right_index)
            if candidate_root == baseline_root:
                continue
            pair = (factors[left_index].identity, factors[right_index].identity)
            evaluation_order = candidate_root.source_factors
            witness = ProductPairRegroupingWitness(
                original_order, evaluation_order, pair,
            )
            candidate = ProductTreeCandidate(
                factors,
                candidate_root,
                witness,
            )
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
        reasons.append(ProductTreeTruncationReason.CANDIDATE_LIMIT)
    if node_pricing_limit_reached:
        reasons.append(ProductTreeTruncationReason.NODE_PRICING_LIMIT)
    if pairs_examined < total_pairs and not reasons:
        reasons.append(ProductTreeTruncationReason.PAIR_PROBE_LIMIT)

    if reasons:
        return ProductTreeGenerationTruncated(
            tuple(candidates), pairs_examined, tuple(dict.fromkeys(reasons)),
        )
    return ProductTreeGenerationComplete(tuple(candidates), pairs_examined)


def _left_fold_product_tree(factors: tuple[ProductFactor, ...]) -> ProductEvaluationNode:
    node: ProductEvaluationNode = ProductFactorLeaf(factors[0])
    for factor in factors[1:]:
        node = ProductMultiplicationNode(node, ProductFactorLeaf(factor))
    return node


def _pair_grouped_product_tree(
    factors: tuple[ProductFactor, ...],
    left_index: int,
    right_index: int,
) -> ProductEvaluationNode:
    pieces: list[ProductEvaluationNode] = []
    selected_pair = ProductMultiplicationNode(
        ProductFactorLeaf(factors[left_index]),
        ProductFactorLeaf(factors[right_index]),
    )
    for index, factor in enumerate(factors):
        if index == left_index:
            pieces.append(selected_pair)
        elif index != right_index:
            pieces.append(ProductFactorLeaf(factor))
    node = pieces[0]
    for piece in pieces[1:]:
        node = ProductMultiplicationNode(node, piece)
    return node


def _pair_grouped_order(
    original_order: tuple[ProductFactorIdentity, ...],
    left_index: int,
    right_index: int,
) -> tuple[ProductFactorIdentity, ...]:
    result: list[ProductFactorIdentity] = []
    for index, identity in enumerate(original_order):
        if index == left_index:
            result.extend((identity, original_order[right_index]))
        elif index != right_index:
            result.append(identity)
    return tuple(result)


def _validate_source_order(
    original_order: tuple[ProductFactorIdentity, ...],
    evaluation_order: tuple[ProductFactorIdentity, ...],
) -> None:
    if not isinstance(original_order, tuple) or len(original_order) < 2:
        raise ValueError("product source order requires at least two factor identities")
    if any(not isinstance(identity, ProductFactorIdentity) for identity in original_order):
        raise TypeError("product source order contains an invalid identity")
    if len(set(original_order)) != len(original_order):
        raise ValueError("product source factor identities must be unique")
    if not isinstance(evaluation_order, tuple):
        raise TypeError("product evaluation order must be immutable")
    if len(evaluation_order) != len(original_order) or set(evaluation_order) != set(original_order):
        raise ValueError("product evaluation order must be a permutation of the source factors")


def _validate_product_factors(factors: tuple[ProductFactor, ...]) -> None:
    if not isinstance(factors, tuple) or len(factors) < 2:
        raise ValueError("product-tree generation requires at least two immutable factors")
    if any(not isinstance(factor, ProductFactor) for factor in factors):
        raise TypeError("product-tree factors must be ProductFactor values")
    identities = tuple(factor.identity for factor in factors)
    if len(set(identities)) != len(identities):
        raise ValueError("product-tree factor identities must be unique")


def _validate_generation(
    candidates: tuple[ProductTreeCandidate, ...],
    pairs_examined: int,
) -> None:
    if not isinstance(candidates, tuple):
        raise TypeError("product-tree candidates must be immutable")
    if any(not isinstance(candidate, ProductTreeCandidate) for candidate in candidates):
        raise TypeError("product-tree generation contains an invalid candidate")
    identities = tuple(candidate.strategy_id for candidate in candidates)
    if len(set(identities)) != len(identities):
        raise ValueError("product-tree generation contains duplicate candidate identities")
    if type(pairs_examined) is not int or not 0 <= pairs_examined <= 2016:
        raise ValueError("product-tree pair-probe count must be between zero and 2016")
    if candidates:
        source_factors = candidates[0].original_factors
        if any(candidate.original_factors != source_factors for candidate in candidates[1:]):
            raise ValueError("product-tree candidates must share one original source-factor tuple")
        total_pairs = len(source_factors) * (len(source_factors) - 1) // 2
        if pairs_examined > total_pairs:
            raise ValueError("product-tree pair-probe count exceeds its source pair family")


def _product(values: tuple[int, ...]) -> int:
    result = 1
    for value in values:
        result *= value
    return result


def _tree_identity(node: ProductEvaluationNode) -> str:
    if isinstance(node, ProductFactorLeaf):
        return f"factor:{node.factor.identity.source_path!r}"
    return f"multiply({_tree_identity(node.left)},{_tree_identity(node.right)})"


def _factor_pair_identity(pair: tuple[ProductFactorIdentity, ProductFactorIdentity]) -> str:
    return f"{pair[0].source_path!r}*{pair[1].source_path!r}"
