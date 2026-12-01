"""Composable rewrite-rule API and built-in rule implementations."""
from .abel import AbelSuffixRule
from .api import RewriteApplication, RewriteCatalogue, RewriteRule, RuleCandidate
from .baseline import MinimumBaselinePeelingRule
from .catalogue import default_catalogue
from .coalesce import EqualCoefficientCoalescingRule
from .gcd import GcdExtractionRule
from .radix import RadixDigitTransposeRule
from .transposition import LocalFactorTranspositionRule

__all__ = [
    "AbelSuffixRule",
    "EqualCoefficientCoalescingRule",
    "LocalFactorTranspositionRule",
    "GcdExtractionRule",
    "MinimumBaselinePeelingRule",
    "RadixDigitTransposeRule",
    "RewriteApplication",
    "RewriteCatalogue",
    "RewriteRule",
    "RuleCandidate",
    "default_catalogue",
]
