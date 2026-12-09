"""Catalogue construction from the stable built-in rule registry."""
from __future__ import annotations

from collections.abc import Sequence

from .api import RewriteCatalogue, RuleId
from .registry import RULE_DEFINITIONS


def catalogue_for(rule_ids: Sequence[RuleId | str]) -> RewriteCatalogue:
    """Construct an ordered catalogue by stable ID; unknown and duplicate IDs refuse."""
    if isinstance(rule_ids, (str, bytes)):
        raise TypeError("catalogue selection must be a sequence of RuleId values, not one string")
    selected: list[RuleId] = []
    for value in rule_ids:
        selected.append(value if isinstance(value, RuleId) else RuleId(value))
    if len(set(selected)) != len(selected):
        raise ValueError("catalogue selection contains duplicate rule IDs")
    definitions = {definition.rule_id: definition for definition in RULE_DEFINITIONS}
    unknown = tuple(rule_id.value for rule_id in selected if rule_id not in definitions)
    if unknown:
        raise ValueError(f"unknown built-in rewrite rule IDs: {', '.join(unknown)}")
    return RewriteCatalogue(tuple(definitions[rule_id].factory() for rule_id in selected))


def default_catalogue() -> RewriteCatalogue:
    """Construct the ten-rule compatibility catalogue in its original stable order."""
    return catalogue_for(tuple(
        definition.rule_id
        for definition in RULE_DEFINITIONS
        if definition.default_catalogue
    ))


def vector_sum_catalogue() -> RewriteCatalogue:
    """Construct the four opt-in VectorSum recognizers without changing defaults."""
    return catalogue_for(tuple(
        definition.rule_id
        for definition in RULE_DEFINITIONS
        if not definition.default_catalogue
    ))
