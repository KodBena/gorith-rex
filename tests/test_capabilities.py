from __future__ import annotations

import json
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from unittest.mock import patch

import pytest

from gorith_rex import (
    CAPABILITY_SCHEMA_VERSION,
    Cost,
    CostProfile,
    PrimitiveKind,
    RuleId,
    catalogue_for,
    default_catalogue,
    discover_capabilities,
    load_default_cost_profile,
    make_cost_profile,
    validate_cost_profile,
    verify_capability_manifest,
)
from gorith_rex.rules import RULE_DEFINITIONS, vector_sum_catalogue


PRIMITIVE_PRICES = {
    PrimitiveKind.ADDITION: Decimal("1.0"),
    PrimitiveKind.SUBTRACTION: Decimal("1.1"),
    PrimitiveKind.MULTIPLICATION: Decimal("1.2"),
    PrimitiveKind.EXACT_DIVISION: Decimal("1.3"),
    PrimitiveKind.POWER: Decimal("1.4"),
    PrimitiveKind.DECIMAL_SHIFT: Decimal("0.1"),
}


def test_default_and_opt_in_catalogues_are_derived_from_the_single_registry() -> None:
    registered_ids = tuple(definition.rule_id for definition in RULE_DEFINITIONS)
    default_ids = tuple(RuleId(rule.rule_id) for rule in default_catalogue().rules)
    vector_ids = tuple(RuleId(rule.rule_id) for rule in vector_sum_catalogue().rules)

    assert len(registered_ids) == 14
    assert len(set(registered_ids)) == len(registered_ids)
    assert len(default_ids) == 10
    assert len(vector_ids) == 4
    assert default_ids + vector_ids == registered_ids
    assert all(definition.factory().rule_id == definition.rule_id.value for definition in RULE_DEFINITIONS)


def test_catalogue_selection_preserves_order_and_rejects_unknown_or_duplicate_ids() -> None:
    selected = (
        RuleId("vector_sum_multiplicity_coalescing"),
        RuleId("vector_sum_triangular_recognition"),
        RuleId("ones_vector_reduction"),
    )
    catalogue = catalogue_for(selected)
    assert tuple(rule.rule_id for rule in catalogue.rules) == tuple(item.value for item in selected)

    with pytest.raises(ValueError, match="unknown built-in"):
        catalogue_for(("not_a_registered_rule",))
    with pytest.raises(ValueError, match="duplicate"):
        catalogue_for((selected[0], selected[0]))
    with pytest.raises(ValueError, match="lowercase ASCII"):
        RuleId("Not-A-Rule")
    with pytest.raises(TypeError, match="not one string"):
        catalogue_for("ones_vector_reduction")  # type: ignore[arg-type]


def test_cost_profile_snapshot_requires_exact_rule_selection_and_all_primitives() -> None:
    selected = (
        RuleId("vector_sum_triangular_recognition"),
        RuleId("vector_sum_multiplicity_coalescing"),
    )
    catalogue = catalogue_for(selected)
    profile = make_cost_profile(
        catalogue,
        identity="gorith-preferences:v1",
        rewrite_prices={
            selected[0]: Decimal("0.250"),
            selected[1].value: 2,
        },
        primitive_prices=PRIMITIVE_PRICES,
    )

    assert profile.identity == "gorith-preferences:v1"
    assert tuple(rule_id for rule_id, _ in profile.rewrite_costs) == tuple(item.value for item in selected)
    snapshot_prices = dict(profile.rewrite_costs)
    assert snapshot_prices["vector_sum_triangular_recognition"] == Cost(Decimal("0.250"))
    assert snapshot_prices["vector_sum_multiplicity_coalescing"] == Cost(Decimal("2"))
    assert validate_cost_profile(profile, catalogue) is profile

    with pytest.raises(FrozenInstanceError):
        profile.identity = "mutated"  # type: ignore[misc]

    with pytest.raises(ValueError, match="missing"):
        make_cost_profile(
            catalogue,
            identity="missing-price:v1",
            rewrite_prices={selected[0]: Decimal("1")},
            primitive_prices=PRIMITIVE_PRICES,
        )
    with pytest.raises(ValueError, match="extra"):
        make_cost_profile(
            catalogue,
            identity="extra-price:v1",
            rewrite_prices={
                selected[0]: Decimal("1"),
                selected[1]: Decimal("1"),
                "gcd_extraction": Decimal("1"),
            },
            primitive_prices=PRIMITIVE_PRICES,
        )
    with pytest.raises(ValueError, match="primitive price selection mismatch"):
        make_cost_profile(
            catalogue,
            identity="missing-primitive:v1",
            rewrite_prices={item: Decimal("1") for item in selected},
            primitive_prices={key: value for key, value in PRIMITIVE_PRICES.items() if key is not PrimitiveKind.POWER},
        )


@pytest.mark.parametrize(
    ("bad_value", "error"),
    [
        (True, TypeError),
        (0.1, TypeError),
        (Decimal("-0.01"), ValueError),
        (Decimal("NaN"), ValueError),
        (Decimal("Infinity"), ValueError),
    ],
)
def test_cost_profile_boundary_rejects_non_exact_or_invalid_prices(
    bad_value: object,
    error: type[Exception],
) -> None:
    catalogue = catalogue_for((RuleId("vector_sum_triangular_recognition"),))
    with pytest.raises(error):
        make_cost_profile(
            catalogue,
            identity="invalid:v1",
            rewrite_prices={RuleId("vector_sum_triangular_recognition"): bad_value},  # type: ignore[dict-item]
            primitive_prices=PRIMITIVE_PRICES,
        )


def test_default_profile_prices_every_registered_rule_and_remains_compatible_with_default_catalogue() -> None:
    profile = load_default_cost_profile()
    all_ids = {definition.rule_id.value for definition in RULE_DEFINITIONS}
    assert profile.identity == "provisional-relative-effort-v4"
    assert {rule_id for rule_id, _ in profile.rewrite_costs} == all_ids
    assert validate_cost_profile(profile, default_catalogue()) is profile


def test_capability_manifest_is_json_serializable_and_runtime_derived_from_native_registry(
    native_library,
) -> None:
    with patch("gorith_rex.capabilities.load_native_library", return_value=native_library):
        manifest = discover_capabilities()
        verify_capability_manifest(manifest)

    assert manifest.schema_version == CAPABILITY_SCHEMA_VERSION
    assert manifest.source_revision.startswith("sha256:")
    assert {rule.rule_id.value for rule in manifest.rules} == {
        definition.rule_id.value for definition in RULE_DEFINITIONS
    }
    assert all(rule.python_available for rule in manifest.rules)
    assert len(manifest.default_catalogue_rule_ids) == 10
    assert len(manifest.opt_in_catalogue_rule_ids) == 4
    assert manifest.native.available
    assert manifest.native.abi_version == 2
    assert manifest.native.wire_format_version == 2
    assert {rule_id.value for rule_id in manifest.native.rule_ids} == {
        rule.rule_id.value for rule in manifest.rules
    }
    assert all(rule.native_available for rule in manifest.rules)
    assert manifest.native.limits is not None
    assert manifest.native.limits.max_axes == 64
    assert manifest.native.limits.max_rewrites == 64
    assert manifest.native.limits.max_path == 32
    assert manifest.native.limits.max_price_decimals == 9
    assert manifest.native.limits.max_expansions == (1 << 53) - 1
    assert manifest.native.limits.integer_width_bits == 64

    encoded = json.dumps(manifest.to_dict(), sort_keys=True)
    decoded = json.loads(encoded)
    assert decoded["schema_version"] == 1
    assert decoded["native"]["rule_ids"] == [rule.value for rule in manifest.native.rule_ids]
    assert all("applicability" in rule for rule in decoded["rules"])
    assert "does not promise a match" in decoded["input_applicability_note"]

    with patch("gorith_rex.capabilities.load_native_library", return_value=native_library):
        with pytest.raises(ValueError, match="differs from"):
            verify_capability_manifest(replace(manifest, package_version="drifted"))


def test_capability_manifest_reports_native_unavailable_instead_of_inventing_support() -> None:
    with patch("gorith_rex.capabilities.load_native_library", return_value=None):
        manifest = discover_capabilities()

    assert not manifest.native.available
    assert manifest.native.abi_version is None
    assert manifest.native.rule_ids == ()
    assert all(rule.python_available for rule in manifest.rules)
    assert all(not rule.native_available for rule in manifest.rules)
