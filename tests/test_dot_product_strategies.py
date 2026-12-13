from __future__ import annotations

from itertools import product

import pytest

from gorith_rex import (
    AxisId,
    DotProductAdditionNode,
    DotProductOriginalOrderEvaluation,
    DotProductPairRegroupingWitness,
    DotProductTerm,
    DotProductTermLeaf,
    DotProductTreeGenerationComplete,
    DotProductTreeGenerationTruncated,
    DotProductTreeLimits,
    DotProductTreeTruncationReason,
    generate_dot_product_trees,
)


def _terms(
    axes_and_factors: tuple[tuple[int, int, int], ...],
) -> tuple[DotProductTerm, ...]:
    return tuple(
        DotProductTerm(AxisId(axis), left, right)
        for axis, left, right in axes_and_factors
    )


def test_dot_product_tree_preserves_axis_factor_pairing_and_exact_accumulation() -> None:
    terms = _terms(((9, 2, 3), (2, 4, 5), (5, 6, 7)))
    generated = generate_dot_product_trees(terms)
    assert isinstance(generated, DotProductTreeGenerationComplete)
    assert generated.pairs_examined == 3
    assert len(generated.candidates) == 3

    baseline = generated.candidates[0]
    assert isinstance(baseline.reorganization, DotProductOriginalOrderEvaluation)
    assert baseline.root.source_axes == (AxisId(9), AxisId(2), AxisId(5))
    assert isinstance(baseline.root, DotProductAdditionNode)
    assert isinstance(baseline.root.left, DotProductAdditionNode)
    leaves = (
        baseline.root.left.left,
        baseline.root.left.right,
        baseline.root.right,
    )
    assert all(isinstance(leaf, DotProductTermLeaf) for leaf in leaves)
    assert tuple(
        (leaf.term.axis, leaf.term.left_factor, leaf.term.right_factor, leaf.value)
        for leaf in leaves if isinstance(leaf, DotProductTermLeaf)
    ) == (
        (AxisId(9), 2, 3, 6),
        (AxisId(2), 4, 5, 20),
        (AxisId(5), 6, 7, 42),
    )
    assert baseline.root.value == 68

    grouped = next(
        candidate for candidate in generated.candidates
        if isinstance(candidate.reorganization, DotProductPairRegroupingWitness)
        and candidate.reorganization.selected_pair == (AxisId(9), AxisId(5))
    )
    assert grouped.reorganization.evaluation_axes == (AxisId(9), AxisId(5), AxisId(2))
    assert grouped.root.source_axes == (AxisId(9), AxisId(5), AxisId(2))
    assert isinstance(grouped.root, DotProductAdditionNode)
    assert grouped.root.left.value == 48
    assert grouped.root.right.value == 20
    assert grouped.root.value == 68


def test_dot_product_tree_pair_probe_and_node_pricing_budgets_are_visible() -> None:
    terms = _terms(((9, 2, 3), (2, 4, 5), (5, 6, 7)))
    truncated = generate_dot_product_trees(terms, DotProductTreeLimits(max_pair_probes=1))
    assert isinstance(truncated, DotProductTreeGenerationTruncated)
    assert truncated.pairs_examined == 1
    assert truncated.reasons == (DotProductTreeTruncationReason.PAIR_PROBE_LIMIT,)
    assert len(truncated.candidates) == 1

    node_limited = generate_dot_product_trees(
        terms, DotProductTreeLimits(max_node_pricing_probes=4),
    )
    assert isinstance(node_limited, DotProductTreeGenerationTruncated)
    assert node_limited.reasons == (DotProductTreeTruncationReason.NODE_PRICING_LIMIT,)
    assert len(node_limited.candidates) == 2

    candidate_limited = generate_dot_product_trees(
        terms, DotProductTreeLimits(max_candidates=1),
    )
    assert isinstance(candidate_limited, DotProductTreeGenerationTruncated)
    assert candidate_limited.reasons == (DotProductTreeTruncationReason.CANDIDATE_LIMIT,)
    assert len(candidate_limited.candidates) == 1


def test_dot_product_tree_exhaustive_small_nonnegative_pairs_replay_exact_sum() -> None:
    for values in product(range(3), repeat=6):
        axes = (AxisId(9), AxisId(2), AxisId(5))
        terms = tuple(
            DotProductTerm(axes[index], values[index * 2], values[index * 2 + 1])
            for index in range(3)
        )
        generated = generate_dot_product_trees(terms)
        expected = sum(term.left_factor * term.right_factor for term in terms)
        for candidate in generated.candidates:
            assert candidate.root.value == expected
            assert set(candidate.root.source_axes) == set(axes)
            assert len(candidate.root.source_axes) == len(axes)


def test_dot_product_tree_rejects_duplicate_axes_negative_factors_and_invalid_witnesses() -> None:
    with pytest.raises(ValueError, match="unique"):
        generate_dot_product_trees((
            DotProductTerm(AxisId(9), 2, 3),
            DotProductTerm(AxisId(9), 4, 5),
        ))
    with pytest.raises(ValueError, match="non-negative paired factors"):
        generate_dot_product_trees((
            DotProductTerm(AxisId(9), -2, 3),
            DotProductTerm(AxisId(2), 4, 5),
        ))
    terms = _terms(((9, 2, 3), (2, 4, 5), (5, 6, 7)))
    with pytest.raises(ValueError, match="does not match its selected axes"):
        DotProductPairRegroupingWitness(
            (AxisId(9), AxisId(2), AxisId(5)),
            (AxisId(9), AxisId(2), AxisId(5)),
            (AxisId(9), AxisId(5)),
        )
    with pytest.raises(ValueError, match="between 2 and 64"):
        DotProductTreeLimits(max_axes=65)
    with pytest.raises(ValueError, match="cannot price the mandatory baseline"):
        generate_dot_product_trees(terms, DotProductTreeLimits(max_node_pricing_probes=1))
