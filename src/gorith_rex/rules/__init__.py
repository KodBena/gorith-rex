"""Composable rewrite-rule API and built-in rule implementations."""
from .abel import AbelSuffixRule
from .api import RewriteApplication, RewriteCatalogue, RewriteRule, RuleCandidate, RuleId
from .baseline import MinimumBaselinePeelingRule
from .block_split import ConstantCoefficientBlockSplitRule
from .catalogue import catalogue_for, default_catalogue, vector_sum_catalogue
from .registry import RULE_DEFINITIONS, RuleDefinition, rule_definitions
from .provenance import (
    BroadFootprint, ExpressionAddress, LocalizedCorrespondence, LocalizedFootprint,
    LocalizedInsertion, LocalizedRemoval, LocalizedRegion, RewriteFootprint,
    StructuralAddress, UnlocalizableFootprint, VectorAxisAddress, VectorRole,
    whole_envelope_footprint,
)
from .vector_sum_multiplicity import VectorSumMultiplicityCoalescingRule
from .vector_sum_odd_square import VectorSumOddSquareRecognitionRule
from .vector_sum_periodic import VectorSumPeriodicBlockReductionRule
from .vector_sum_triangular import VectorSumTriangularRecognitionRule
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
    VectorSumMultiplicityWitness,
    VectorSumOddSquareWitness,
    VectorSumPeriodicBlockWitness,
    VectorSumSourceComponent,
    VectorSumTriangularWitness,
    VectorSumValueGroup,
)

__all__ = [
    "AbelSuffixRule",
    "BroadFootprint", "ExpressionAddress", "LocalizedCorrespondence", "LocalizedFootprint",
    "LocalizedInsertion", "LocalizedRemoval", "LocalizedRegion",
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
    "RuleId", "RewriteFootprint", "StructuralAddress", "UnlocalizableFootprint",
    "VectorAxisAddress", "VectorRole", "whole_envelope_footprint",
    "RuleDefinition",
    "RULE_DEFINITIONS",
    "catalogue_for",
    "rule_definitions",
    "RuleWitness",
    "UnitCoefficientExtractionRule",
    "UniformVectorOffsetDistributionRule",
    "UnitCoefficientExtractionWitness",
    "UniformVectorOffsetDistributionWitness",
    "VectorGcdExtractionWitness",
    "VectorSide",
    "VectorSumMultiplicityCoalescingRule",
    "VectorSumMultiplicityWitness",
    "VectorSumOddSquareRecognitionRule",
    "VectorSumOddSquareWitness",
    "VectorSumPeriodicBlockReductionRule",
    "VectorSumPeriodicBlockWitness",
    "VectorSumSourceComponent",
    "VectorSumTriangularRecognitionRule",
    "VectorSumTriangularWitness",
    "VectorSumValueGroup",
    "default_catalogue",
    "vector_sum_catalogue",
]
