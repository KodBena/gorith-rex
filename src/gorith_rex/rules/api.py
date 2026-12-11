"""Public contracts for independently composable rewrite rules."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
import re
from typing import Protocol

from ..domain import EXPRESSION_TYPES, Expression
from .provenance import BroadFootprint, LocalizedFootprint, RewriteFootprint, UnlocalizableFootprint, validate_footprint
from .witnesses import AlgebraicRewriteWitness, RuleWitness


@dataclass(frozen=True, slots=True, order=True)
class RuleId:
    """Stable public identity of a built-in rewrite rule."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or re.fullmatch(r"[a-z][a-z0-9_]*", self.value) is None:
            raise ValueError("rule IDs must be lowercase ASCII snake_case identifiers")

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class RuleCandidate:
    """One local derivation offered by a rule for a matched expression node."""

    replacement: Expression
    explanation: str
    witness: RuleWitness | None = None
    footprint: RewriteFootprint = field(kw_only=True)

    def __post_init__(self) -> None:
        if not isinstance(self.replacement, EXPRESSION_TYPES):
            raise TypeError("rewrite candidate replacement must be an Expression")
        if not isinstance(self.explanation, str) or not self.explanation.strip():
            raise ValueError("rewrite candidates require an explanation")
        if not isinstance(self.footprint, (LocalizedFootprint, BroadFootprint, UnlocalizableFootprint)):
            raise TypeError("rewrite candidate requires an explicit structural footprint disposition")
        if self.witness is not None and (
            not isinstance(getattr(self.witness, "rule_id", None), str)
            or not self.witness.rule_id.strip()
        ):
            raise TypeError("rewrite candidate witness must expose a non-empty rule_id")


@dataclass(frozen=True, slots=True)
class RewriteApplication:
    """A checked, value-preserving replacement at one path in a full expression."""

    rule_id: str
    path: tuple[int, ...]
    before_expression: Expression
    after_expression: Expression
    before_subexpression: Expression
    after_subexpression: Expression
    explanation: str
    witness: RuleWitness
    footprint: RewriteFootprint

    def __post_init__(self) -> None:
        from ..domain import expression_value
        from ..expression import at_path, replace_at_path

        if not isinstance(self.rule_id, str) or not self.rule_id.strip():
            raise ValueError("rewrite application requires a stable rule id")
        if not isinstance(getattr(self.witness, "rule_id", None), str):
            raise TypeError("rewrite application requires typed rule evidence")
        if self.witness.rule_id != self.rule_id:
            raise ValueError("rewrite witness rule id does not match its application")
        if not isinstance(self.path, tuple) or any(type(index) is not int or index < 0 for index in self.path):
            raise ValueError("rewrite application path must contain non-negative integer indices")
        if at_path(self.before_expression, self.path) != self.before_subexpression:
            raise ValueError("rewrite application source does not match its expression path")
        if replace_at_path(self.before_expression, self.path, self.after_subexpression) != self.after_expression:
            raise ValueError("rewrite application result does not match its replacement")
        validate_footprint(self.footprint, self.before_subexpression, self.after_subexpression)
        if expression_value(self.before_expression) != expression_value(self.after_expression):
            raise ValueError(f"rule {self.rule_id!r} produced a value-changing rewrite")
        if not isinstance(self.explanation, str) or not self.explanation.strip():
            raise ValueError("rewrite application requires an explanation")


class RewriteRule(Protocol):
    """A pure rule that emits finite, stable local candidates.

    For equal input expressions, the candidate tuple must be stable and
    deterministically ordered, independent of prior optimizer history. Its
    order is the final tie-break when equal-cost derivations reach one state.
    """

    @property
    def rule_id(self) -> str:
        ...

    def candidates(self, expression: Expression) -> tuple[RuleCandidate, ...]:
        ...


@dataclass(frozen=True, slots=True)
class RewriteCatalogue:
    """An explicit, immutable composition of rewrite-rule implementations."""

    rules: tuple[RewriteRule, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.rules, tuple):
            raise TypeError("rewrite catalogue rules must be an immutable tuple")
        if any(not hasattr(rule, "rule_id") or not callable(getattr(rule, "candidates", None)) for rule in self.rules):
            raise TypeError("rewrite catalogue entries must implement the RewriteRule contract")
        identifiers = tuple(rule.rule_id for rule in self.rules)
        if any(not isinstance(identifier, str) or not identifier.strip() for identifier in identifiers):
            raise ValueError("rewrite rule ids must be non-empty strings")
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("rewrite catalogue rule ids must be unique")

    def extend(self, *rules: RewriteRule) -> RewriteCatalogue:
        """Return a new catalogue; the existing catalogue remains unchanged."""
        return RewriteCatalogue(self.rules + tuple(rules))


def applications_for(
    expression: Expression,
    catalogue: RewriteCatalogue,
) -> Iterator[RewriteApplication]:
    """Enumerate every checked derivation across the expression tree.

    Equal replacement expressions do not make candidates interchangeable:
    each candidate carries its own explanation and optional typed witness.
    """
    from ..expression import walk, replace_at_path

    for path, subexpression in walk(expression):
        for rule in catalogue.rules:
            for candidate in rule.candidates(subexpression):
                if candidate.replacement == subexpression:
                    continue
                after = replace_at_path(expression, path, candidate.replacement)
                yield RewriteApplication(
                    rule_id=rule.rule_id,
                    path=path,
                    before_expression=expression,
                    after_expression=after,
                    before_subexpression=subexpression,
                    after_subexpression=candidate.replacement,
                    explanation=candidate.explanation,
                    footprint=candidate.footprint,
                    witness=(
                        candidate.witness
                        if candidate.witness is not None
                        else AlgebraicRewriteWitness(rule.rule_id)
                    ),
                )
