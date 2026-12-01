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
