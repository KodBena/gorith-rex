"""Composable rewrite-rule API and built-in rule implementations."""
from .abel import AbelSuffixRule
from .api import RewriteApplication, RewriteCatalogue, RewriteRule, RuleCandidate
from .baseline import MinimumBaselinePeelingRule
from .block_split import ConstantCoefficientBlockSplitRule
from .catalogue import default_catalogue
from .coalesce import EqualCoefficientCoalescingRule
from .gcd import GcdExtractionRule
from .ones import OnesVectorReductionRule
from .offset_distribution import UniformVectorOffsetDistributionRule
from .radix import RadixDigitTransposeRule
from .transposition import LocalFactorTranspositionRule
from .unit_extraction import UnitCoefficientExtractionRule
from .witnesses import (
    AbelSuffixWitness,
    AlgebraicRewriteWitness,
    ConstantCoefficientBlockSplitWitness,
    EqualCoefficientCoalescingWitness,
    FactorTranspositionWitness,
    MinimumBaselineWitness,
    OnesVectorReductionWitness,
    RadixDigitTransposeWitness,
    RuleWitness,
    UnitCoefficientExtractionWitness,
    UniformVectorOffsetDistributionWitness,
    VectorGcdExtractionWitness,
    VectorSide,
)

__all__ = [
    "AbelSuffixRule",
    "AbelSuffixWitness",
    "AlgebraicRewriteWitness",
    "ConstantCoefficientBlockSplitRule",
    "ConstantCoefficientBlockSplitWitness",
    "EqualCoefficientCoalescingRule",
    "EqualCoefficientCoalescingWitness",
    "FactorTranspositionWitness",
    "LocalFactorTranspositionRule",
    "GcdExtractionRule",
    "MinimumBaselinePeelingRule",
    "MinimumBaselineWitness",
    "OnesVectorReductionRule",
    "OnesVectorReductionWitness",
    "RadixDigitTransposeRule",
    "RadixDigitTransposeWitness",
    "RewriteApplication",
    "RewriteCatalogue",
    "RewriteRule",
    "RuleCandidate",
    "RuleWitness",
    "UnitCoefficientExtractionRule",
    "UniformVectorOffsetDistributionRule",
    "UnitCoefficientExtractionWitness",
    "UniformVectorOffsetDistributionWitness",
    "VectorGcdExtractionWitness",
    "VectorSide",
    "default_catalogue",
]
