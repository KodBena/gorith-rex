"""Stable caller-facing catalogue and cost-profile construction API."""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import TypeAlias

from .costs import Cost, CostProfile, PrimitiveKind
from .rules import RewriteCatalogue, RuleId

ExactCostInput: TypeAlias = int | Decimal
RulePriceKey: TypeAlias = RuleId | str
PrimitivePriceKey: TypeAlias = PrimitiveKind | str


def _exact_cost(value: object, *, label: str) -> Cost:
    """Translate exact caller values into validated Decimal-backed Cost values."""
    if type(value) is int:
        return Cost(Decimal(value))
    if isinstance(value, Decimal):
        return Cost(value)
    if isinstance(value, float):
        raise TypeError(f"{label} must use int or Decimal, not binary floating point")
    raise TypeError(f"{label} must use int or Decimal")


def _normalize_rule_prices(
    prices: Mapping[RulePriceKey, ExactCostInput],
) -> dict[str, Cost]:
    if not isinstance(prices, Mapping):
        raise TypeError("rewrite_prices must be a mapping keyed by RuleId or string IDs")
    normalized: dict[str, Cost] = {}
    for key, value in prices.items():
        rule_id = key.value if isinstance(key, RuleId) else key
        if not isinstance(rule_id, str):
            raise TypeError("rewrite price keys must be RuleId values or strings")
        if rule_id in normalized:
            raise ValueError(f"duplicate rewrite price for rule ID {rule_id!r}")
        normalized[rule_id] = _exact_cost(value, label=f"rewrite price for {rule_id!r}")
    return normalized


def _normalize_primitive_prices(
    prices: Mapping[PrimitivePriceKey, ExactCostInput],
) -> dict[PrimitiveKind, Cost]:
    if not isinstance(prices, Mapping):
        raise TypeError("primitive_prices must be a mapping keyed by PrimitiveKind")
    normalized: dict[PrimitiveKind, Cost] = {}
    for key, value in prices.items():
        try:
            kind = key if isinstance(key, PrimitiveKind) else PrimitiveKind(key)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"unknown primitive operation kind {key!r}") from exc
        if kind in normalized:
            raise ValueError(f"duplicate primitive price for {kind.value!r}")
        normalized[kind] = _exact_cost(value, label=f"primitive price for {kind.value!r}")
    return normalized


def validate_cost_profile(profile: CostProfile, catalogue: RewriteCatalogue) -> CostProfile:
    """Validate that a snapshot prices every selected rule and all primitive operations.

    A profile may contain prices for additional registered rules so the packaged
    all-built-in profile can serve the unchanged ten-rule default catalogue.
    """
    if not isinstance(profile, CostProfile):
        raise TypeError("profile must be an immutable CostProfile")
    if not isinstance(catalogue, RewriteCatalogue):
        raise TypeError("catalogue must be a RewriteCatalogue")
    profile.validate_catalogue(catalogue)
    return profile


def make_cost_profile(
    catalogue: RewriteCatalogue,
    *,
    identity: str,
    rewrite_prices: Mapping[RulePriceKey, ExactCostInput],
    primitive_prices: Mapping[PrimitivePriceKey, ExactCostInput],
) -> CostProfile:
    """Create an immutable exact cost snapshot for exactly the selected rule set.

    Values must be Python integers or Decimal instances; floats are refused to
    prevent accidental binary floating-point contamination. All five primitive
    operation prices are mandatory. The caller owns identity/version changes
    whenever any price changes.
    """
    if not isinstance(catalogue, RewriteCatalogue):
        raise TypeError("catalogue must be a RewriteCatalogue")
    if not isinstance(identity, str) or not identity.strip():
        raise ValueError("cost profile identity must not be empty")

    selected_ids = tuple(rule.rule_id for rule in catalogue.rules)
    normalized_rules = _normalize_rule_prices(rewrite_prices)
    required_ids = set(selected_ids)
    supplied_ids = set(normalized_rules)
    missing = required_ids - supplied_ids
    extra = supplied_ids - required_ids
    if missing or extra:
        raise ValueError(
            "rewrite price selection mismatch; "
            f"missing={sorted(missing)}, extra={sorted(extra)}",
        )

    normalized_primitives = _normalize_primitive_prices(primitive_prices)
    required_primitives = set(PrimitiveKind)
    supplied_primitives = set(normalized_primitives)
    missing_primitives = required_primitives - supplied_primitives
    extra_primitives = supplied_primitives - required_primitives
    if missing_primitives or extra_primitives:
        raise ValueError(
            "primitive price selection mismatch; "
            f"missing={sorted(kind.value for kind in missing_primitives)}, "
            f"extra={sorted(str(kind) for kind in extra_primitives)}",
        )

    profile = CostProfile(
        identity=identity,
        rewrite_costs=tuple((rule_id, normalized_rules[rule_id]) for rule_id in selected_ids),
        primitive_costs=tuple((kind, normalized_primitives[kind]) for kind in PrimitiveKind),
    )
    return validate_cost_profile(profile, catalogue)


__all__ = [
    "ExactCostInput",
    "PrimitivePriceKey",
    "RulePriceKey",
    "make_cost_profile",
    "validate_cost_profile",
]
