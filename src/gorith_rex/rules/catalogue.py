"""The explicit built-in rewrite-rule catalogue."""
from __future__ import annotations

from .abel import AbelSuffixRule
from .api import RewriteCatalogue
from .baseline import MinimumBaselinePeelingRule
from .coalesce import EqualCoefficientCoalescingRule
from .gcd import GcdExtractionRule
from .radix import RadixDigitTransposeRule
from .transposition import LocalFactorTranspositionRule


def default_catalogue() -> RewriteCatalogue:
    """Construct the built-in catalogue in stable, reviewable order."""
    return RewriteCatalogue((
        GcdExtractionRule(),
        LocalFactorTranspositionRule(),
        EqualCoefficientCoalescingRule(),
        MinimumBaselinePeelingRule(),
        AbelSuffixRule(),
        RadixDigitTransposeRule(),
    ))
