"""The explicit built-in rewrite-rule catalogue."""
from __future__ import annotations

from .abel import AbelSuffixRule
from .api import RewriteCatalogue
from .baseline import MinimumBaselinePeelingRule
from .block_split import ConstantCoefficientBlockSplitRule
from .coalesce import EqualCoefficientCoalescingRule
from .gcd import GcdExtractionRule
from .ones import OnesVectorReductionRule
from .offset_distribution import UniformVectorOffsetDistributionRule
from .radix import RadixDigitTransposeRule
from .transposition import LocalFactorTranspositionRule
from .unit_extraction import UnitCoefficientExtractionRule
from .vector_sum_multiplicity import VectorSumMultiplicityCoalescingRule
from .vector_sum_odd_square import VectorSumOddSquareRecognitionRule
from .vector_sum_periodic import VectorSumPeriodicBlockReductionRule
from .vector_sum_triangular import VectorSumTriangularRecognitionRule


def default_catalogue() -> RewriteCatalogue:
    """Construct the built-in catalogue in stable, reviewable order."""
    return RewriteCatalogue((
        GcdExtractionRule(),
        LocalFactorTranspositionRule(),
        EqualCoefficientCoalescingRule(),
        MinimumBaselinePeelingRule(),
        AbelSuffixRule(),
        RadixDigitTransposeRule(),
        UnitCoefficientExtractionRule(),
        OnesVectorReductionRule(),
        UniformVectorOffsetDistributionRule(),
        ConstantCoefficientBlockSplitRule(),
    ))



def vector_sum_catalogue() -> RewriteCatalogue:
    """Construct opt-in human-recognition rewrites for explicit VectorSum nodes.

    This catalogue is intentionally separate from default_catalogue(): the
    native ABI currently mirrors only the default ten-rule catalogue.
    """
    return RewriteCatalogue((
        VectorSumTriangularRecognitionRule(),
        VectorSumOddSquareRecognitionRule(),
        VectorSumPeriodicBlockReductionRule(),
        VectorSumMultiplicityCoalescingRule(),
    ))
