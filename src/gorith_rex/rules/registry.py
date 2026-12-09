"""Single source of truth for built-in rewrite rule identity and applicability."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .abel import AbelSuffixRule
from .api import RewriteRule, RuleId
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


@dataclass(frozen=True, slots=True)
class RuleDefinition:
    """Public metadata and factory for one stable built-in rewrite rule."""

    rule_id: RuleId
    description: str
    applicability: str
    default_catalogue: bool
    factory: Callable[[], RewriteRule]
    native_expected: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.rule_id, RuleId):
            raise TypeError("rule definition requires a RuleId")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("rule definition requires a description")
        if not isinstance(self.applicability, str) or not self.applicability.strip():
            raise ValueError("rule definition requires mathematical applicability conditions")
        if type(self.default_catalogue) is not bool or not callable(self.factory):
            raise TypeError("rule definition requires a default-catalogue flag and factory")
        if type(self.native_expected) is not bool:
            raise TypeError("native_expected must be a bool")
        instance = self.factory()
        if instance.rule_id != self.rule_id.value:
            raise ValueError(
                f"rule factory for {self.rule_id} produced implementation {instance.rule_id!r}",
            )


RULE_DEFINITIONS: tuple[RuleDefinition, ...] = (
    RuleDefinition(
        RuleId("gcd_extraction"),
        "Extract common positive factors from the paired weights and coefficients.",
        "A DotProduct or literal-product Sum whose positive integer factor vectors have a non-trivial gcd.",
        True, GcdExtractionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("local_factor_transposition"),
        "Transpose paired factors on one or more matching axes.",
        "A DotProduct with at least one axis whose paired integer factors differ.",
        True, LocalFactorTranspositionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("equal_coefficient_coalescing"),
        "Collect equal coefficient factors while retaining the exact source-axis partition.",
        "A DotProduct or literal-product Sum containing at least two terms with an equal coefficient.",
        True, EqualCoefficientCoalescingRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("minimum_baseline_peeling"),
        "Extract the minimum positive coefficient and retain its residual expression.",
        "A positive DotProduct or literal-product Sum with a positive minimum coefficient.",
        True, MinimumBaselinePeelingRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("abel_suffix_transformation"),
        "Apply summation by parts using positive increasing weights and coefficient suffix sums.",
        "An unshifted positive DotProduct, or positive literal-product Sum, whose weights are strictly increasing in source order.",
        True, AbelSuffixRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("radix_digit_transpose"),
        "Expand positive coefficients in configured radix bases and collect equal digit positions.",
        "A positive DotProduct or literal-product Sum with at least one coefficient having a higher radix digit.",
        True, RadixDigitTransposeRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("unit_coefficient_extraction"),
        "Extract one unit-coefficient contribution while retaining the residual dot product.",
        "A DotProduct with a positive weight paired to a coefficient greater than one.",
        True, UnitCoefficientExtractionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("ones_vector_reduction"),
        "Reduce a dot product when either operand is the all-ones vector.",
        "A DotProduct whose effective values on one complete operand are all one.",
        True, OnesVectorReductionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("uniform_vector_offset_distribution"),
        "Distribute a non-zero uniform affine vector offset over the opposite operand sum.",
        "A DotProduct with a non-zero ShiftedVector on either side.",
        True, UniformVectorOffsetDistributionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("constant_coefficient_block_split"),
        "Split contiguous equal-coefficient runs into separate paired-vector blocks.",
        "A DotProduct with at least two contiguous coefficient runs, each containing at least two axes.",
        True, ConstantCoefficientBlockSplitRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("vector_sum_triangular_recognition"),
        "Recognize any permutation of a non-zero scaled complete run 1 through n as a triangular number.",
        "A VectorSum with at least three components whose effective values are exactly {k, 2k, ..., nk} for non-zero integer k.",
        False, VectorSumTriangularRecognitionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("vector_sum_odd_square_recognition"),
        "Recognize any permutation of a non-zero scaled complete run of the first n odd integers as a square.",
        "A VectorSum with at least three components whose effective values are exactly {k, 3k, ..., (2n-1)k} for non-zero integer k.",
        False, VectorSumOddSquareRecognitionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("vector_sum_periodic_block_reduction"),
        "Factor the shortest non-constant source-order period and preserve an incomplete final block.",
        "A VectorSum whose source-order values repeat a non-constant block of length at least two at least twice.",
        False, VectorSumPeriodicBlockReductionRule, native_expected=True,
    ),
    RuleDefinition(
        RuleId("vector_sum_multiplicity_coalescing"),
        "Compress repeated integer VectorSum values into a typed multiplicity DotProduct.",
        "An integer VectorSum with at least two distinct values and at least one value occurring more than once.",
        False, VectorSumMultiplicityCoalescingRule, native_expected=True,
    ),
)


def rule_definitions() -> tuple[RuleDefinition, ...]:
    """Return all registered built-in definitions in canonical registry order."""
    return RULE_DEFINITIONS
