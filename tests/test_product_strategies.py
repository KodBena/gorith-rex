from __future__ import annotations

from itertools import product

import pytest

from gorith_rex import (
    ProductFactor,
    ProductFactorIdentity,
    ProductMultiplicationNode,
    ProductOriginalOrderEvaluation,
    ProductPairRegroupingWitness,
    ProductTreeGenerationComplete,
    ProductTreeGenerationTruncated,
    ProductTreeLimits,
    ProductTreeTruncationReason,
    generate_product_trees,
)


def _factors(values: tuple[int, ...]) -> tuple[ProductFactor, ...]:
    return tuple(
        ProductFactor(ProductFactorIdentity((index,)), value)
        for index, value in enumerate(values)
    )


def _multiplication_nodes(node: object) -> tuple[ProductMultiplicationNode, ...]:
    if not isinstance(node, ProductMultiplicationNode):
        return ()
    return (
        *_multiplication_nodes(node.left),
        *_multiplication_nodes(node.right),
        node,
    )


def test_product_tree_generation_preserves_factors_and_actual_intermediates() -> None:
    factors = _factors((2, 3, 4))
    generated = generate_product_trees(factors)
    assert isinstance(generated, ProductTreeGenerationComplete)
    assert generated.pairs_examined == 3
    assert len(generated.candidates) == 3

    baseline = generated.candidates[0]
    assert isinstance(baseline.reorganization, ProductOriginalOrderEvaluation)
    assert baseline.root.source_factors == tuple(factor.identity for factor in factors)
    assert tuple(
        (node.left_operand, node.right_operand, node.value)
        for node in _multiplication_nodes(baseline.root)
    ) == ((2, 3, 6), (6, 4, 24))

    grouped = next(
        candidate for candidate in generated.candidates
        if isinstance(candidate.reorganization, ProductPairRegroupingWitness)
        and candidate.reorganization.selected_pair == (
            factors[0].identity, factors[2].identity,
        )
    )
    assert grouped.reorganization.evaluation_order == (
        factors[0].identity, factors[2].identity, factors[1].identity,
    )
    assert grouped.root.source_factors == grouped.reorganization.evaluation_order
    assert tuple(
        (node.left_operand, node.right_operand, node.value)
        for node in _multiplication_nodes(grouped.root)
    ) == ((2, 4, 8), (8, 3, 24))
    assert grouped.root.value == baseline.root.value == 24


def test_product_tree_pair_probe_limit_is_visible_and_deterministic() -> None:
    factors = _factors((2, 3, 4, 5))
    generated = generate_product_trees(factors, ProductTreeLimits(max_pair_probes=1))
    assert isinstance(generated, ProductTreeGenerationTruncated)
    assert generated.pairs_examined == 1
    assert generated.reasons == (ProductTreeTruncationReason.PAIR_PROBE_LIMIT,)
    assert len(generated.candidates) == 1

    repeated = generate_product_trees(factors, ProductTreeLimits(max_pair_probes=1))
    assert repeated == generated

    candidate_limited = generate_product_trees(
        factors, ProductTreeLimits(max_candidates=1),
    )
    assert isinstance(candidate_limited, ProductTreeGenerationTruncated)
    assert candidate_limited.reasons == (ProductTreeTruncationReason.CANDIDATE_LIMIT,)
    assert len(candidate_limited.candidates) == 1


def test_product_tree_exhaustive_small_factor_triples_replay_exact_product() -> None:
    for values in product(range(5), repeat=3):
        factors = _factors(values)
        generated = generate_product_trees(factors)
        for candidate in generated.candidates:
            assert candidate.root.value == values[0] * values[1] * values[2]
            assert candidate.root.source_factors == candidate.reorganization.evaluation_order
            assert set(candidate.root.source_factors) == {
                factor.identity for factor in factors
            }
            assert len(_multiplication_nodes(candidate.root)) == 2


def test_product_tree_contract_rejects_duplicate_or_invalid_factor_identity() -> None:
    identity = ProductFactorIdentity((0,))
    with pytest.raises(ValueError, match="non-negative integer indices"):
        ProductFactorIdentity((-1,))
    with pytest.raises(ValueError, match="non-empty source path"):
        ProductFactorIdentity(())
    with pytest.raises(ValueError, match="unique"):
        generate_product_trees((
            ProductFactor(identity, 2),
            ProductFactor(identity, 3),
        ))
    with pytest.raises(ValueError, match="non-negative"):
        ProductFactor(ProductFactorIdentity((1,)), -1)
    with pytest.raises(TypeError, match="exact integer"):
        ProductFactor(ProductFactorIdentity((1,)), True)


def test_product_tree_rejects_a_regrouping_witness_for_another_evaluation_order() -> None:
    factors = _factors((2, 3, 4))
    with pytest.raises(ValueError, match="does not match its selected pair"):
        ProductPairRegroupingWitness(
            tuple(factor.identity for factor in factors),
            tuple(factor.identity for factor in factors),
            (factors[0].identity, factors[2].identity),
        )


def test_product_tree_limits_are_typed_and_bounded() -> None:
    with pytest.raises(ValueError, match="between 1 and 256"):
        ProductTreeLimits(max_pair_probes=0)
    with pytest.raises(ValueError, match="between 1 and 256"):
        ProductTreeLimits(max_candidates=257)
    with pytest.raises(ValueError, match="between 2 and 64"):
        ProductTreeLimits(max_factors=65)


def test_product_tree_node_pricing_budget_truncates_generated_trees() -> None:
    factors = _factors((2, 3, 4))
    generated = generate_product_trees(
        factors, ProductTreeLimits(max_node_pricing_probes=4),
    )
    assert isinstance(generated, ProductTreeGenerationTruncated)
    assert generated.reasons == (ProductTreeTruncationReason.NODE_PRICING_LIMIT,)
    assert len(generated.candidates) == 2

    with pytest.raises(ValueError, match="cannot price the mandatory baseline"):
        generate_product_trees(
            factors, ProductTreeLimits(max_node_pricing_probes=1),
        )


def test_product_tree_source_factor_bound_is_enforced() -> None:
    factors = _factors(tuple(1 for _ in range(5)))
    with pytest.raises(ValueError, match="configured factor limit"):
        generate_product_trees(factors, ProductTreeLimits(max_factors=4))
