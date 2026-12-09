"""Versioned, runtime-derived machine-readable engine capability manifest."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .costs import PrimitiveKind, load_default_cost_profile
from .native import NativeKernelInfo, inspect_native_kernel, load_native_library
from .rules import RULE_DEFINITIONS, RuleId

CAPABILITY_SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class RuleCapability:
    """Registered matcher metadata; applicability is a precondition, not a match promise."""

    rule_id: RuleId
    description: str
    applicability: str
    python_available: bool
    native_available: bool
    native_expected: bool
    default_catalogue: bool


@dataclass(frozen=True, slots=True)
class NativeLimits:
    """Actual finite request envelope reported by the loaded native kernel."""

    max_axes: int
    max_rewrites: int
    max_path: int
    max_expression_nodes: int
    max_applications: int
    max_expansions: int
    max_price_decimals: int
    integer_width_bits: int


@dataclass(frozen=True, slots=True)
class NativeCapability:
    """Native runtime availability and ABI facts, or an explicit unavailable state."""

    available: bool
    abi_version: int | None
    wire_format_version: int | None
    rule_ids: tuple[RuleId, ...]
    limits: NativeLimits | None
    binary_sha256: str | None


@dataclass(frozen=True, slots=True)
class CostCapability:
    """Exact cost-domain and native representability contract."""

    finite: bool
    non_negative: bool
    decimal_semantics: str
    accepted_python_inputs: tuple[str, ...]
    primitive_kinds: tuple[str, ...]
    native_max_decimal_places: int | None
    native_scaled_price_max: int | None
    default_profile_identity: str


@dataclass(frozen=True, slots=True)
class CapabilityManifest:
    """Immutable versioned description of this installed Rex engine."""

    schema_version: int
    package_version: str
    source_revision: str
    rules: tuple[RuleCapability, ...]
    default_catalogue_rule_ids: tuple[RuleId, ...]
    opt_in_catalogue_rule_ids: tuple[RuleId, ...]
    native: NativeCapability
    costs: CostCapability
    python_integer_domain: str
    native_integer_domain: str
    python_search_limits: tuple[str, ...]
    native_max_search_expansions: int | None

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable snapshot using only stable public names."""
        native_limits: dict[str, int] | None = None
        if self.native.limits is not None:
            native_limits = {
                "max_axes": self.native.limits.max_axes,
                "max_rewrites": self.native.limits.max_rewrites,
                "max_path": self.native.limits.max_path,
                "max_expression_nodes": self.native.limits.max_expression_nodes,
                "max_applications": self.native.limits.max_applications,
                "max_expansions": self.native.limits.max_expansions,
                "max_price_decimals": self.native.limits.max_price_decimals,
                "integer_width_bits": self.native.limits.integer_width_bits,
            }
        return {
            "schema_version": self.schema_version,
            "package_version": self.package_version,
            "source_revision": self.source_revision,
            "rules": [
                {
                    "id": rule.rule_id.value,
                    "description": rule.description,
                    "applicability": rule.applicability,
                    "python_available": rule.python_available,
                    "native_available": rule.native_available,
                    "native_expected": rule.native_expected,
                    "default_catalogue": rule.default_catalogue,
                }
                for rule in self.rules
            ],
            "catalogues": {
                "default": [rule_id.value for rule_id in self.default_catalogue_rule_ids],
                "opt_in": [rule_id.value for rule_id in self.opt_in_catalogue_rule_ids],
                "selection": "ordered stable rule IDs; unknown and duplicate IDs are rejected",
            },
            "native": {
                "available": self.native.available,
                "abi_version": self.native.abi_version,
                "wire_format_version": self.native.wire_format_version,
                "rule_ids": [rule_id.value for rule_id in self.native.rule_ids],
                "limits": native_limits,
                "binary_sha256": self.native.binary_sha256,
                "unsupported_request_behavior": "explicit refusal; no selected rule is silently omitted",
            },
            "costs": {
                "finite": self.costs.finite,
                "non_negative": self.costs.non_negative,
                "decimal_semantics": self.costs.decimal_semantics,
                "accepted_python_inputs": list(self.costs.accepted_python_inputs),
                "primitive_kinds": list(self.costs.primitive_kinds),
                "native_max_decimal_places": self.costs.native_max_decimal_places,
                "native_scaled_price_max": self.costs.native_scaled_price_max,
                "default_profile_identity": self.costs.default_profile_identity,
            },
            "integer_domains": {
                "python": self.python_integer_domain,
                "native": self.native_integer_domain,
            },
            "search_limits": {
                "python": list(self.python_search_limits),
                "native_max_expansions": self.native_max_search_expansions,
            },
            "input_applicability_note": (
                "Catalogue availability means an implementation is registered. "
                "The applicability string states matcher preconditions; it does not "
                "promise a match for every expression."
            ),
        }


def _package_version() -> str:
    try:
        return version("gorith-rex")
    except PackageNotFoundError:
        return "uninstalled-source-tree"


def _source_revision() -> str:
    """Fingerprint installed Python and native sources independent of install layout."""
    package_root = Path(__file__).resolve().parent
    repository_root = package_root.parents[1]
    entries: dict[str, Path] = {
        f"gorith_rex/{path.relative_to(package_root).as_posix()}": path
        for path in package_root.rglob("*")
        if path.is_file() and path.suffix in {".py", ".toml"}
    }
    bundled_native = package_root / "_native"
    repository_native = repository_root / "native"
    for filename in ("rex_kernel.cpp", "rex_kernel.h", "Makefile"):
        bundled = bundled_native / filename
        source = bundled if bundled.is_file() else repository_native / filename
        if source.is_file():
            entries[f"native/{filename}"] = source

    digest = hashlib.sha256()
    for logical_path, source_path in sorted(entries.items()):
        digest.update(logical_path.encode("utf-8"))
        digest.update(b"\\0")
        digest.update(source_path.read_bytes())
        digest.update(b"\\0")
    return f"sha256:{digest.hexdigest()}"


def _native_binary_sha256(library: object | None) -> str | None:
    if library is None:
        return None
    native_path = getattr(library, "_name", None)
    if not isinstance(native_path, str):
        return None
    path = Path(native_path)
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _native_manifest(info: NativeKernelInfo | None, library: object | None) -> NativeCapability:
    if info is None:
        return NativeCapability(False, None, None, (), None, None)
    limits = NativeLimits(
        max_axes=info.max_axes,
        max_rewrites=info.max_rewrites,
        max_path=info.max_path,
        max_expression_nodes=info.max_expression_nodes,
        max_applications=info.max_applications,
        max_expansions=info.max_expansions,
        max_price_decimals=info.max_price_decimals,
        integer_width_bits=info.integer_width_bits,
    )
    return NativeCapability(
        available=True,
        abi_version=info.abi_version,
        wire_format_version=info.wire_format_version,
        rule_ids=tuple(RuleId(rule_id) for rule_id in info.rule_ids),
        limits=limits,
        binary_sha256=_native_binary_sha256(library),
    )


def discover_capabilities() -> CapabilityManifest:
    """Discover installed Python rules, actual native registration, limits, and source identity."""
    library = load_native_library()
    native_info = inspect_native_kernel(library) if library is not None else None
    native_ids = set(native_info.rule_ids) if native_info is not None else set()
    expected_native_ids = {
        definition.rule_id.value for definition in RULE_DEFINITIONS if definition.native_expected
    }
    if native_info is not None and native_ids != expected_native_ids:
        missing = sorted(expected_native_ids - native_ids)
        unexpected = sorted(native_ids - expected_native_ids)
        raise ValueError(
            "native registry drift from Python rule contract; "
            f"missing={missing}, unexpected={unexpected}",
        )
    rules = tuple(
        RuleCapability(
            rule_id=definition.rule_id,
            description=definition.description,
            applicability=definition.applicability,
            python_available=callable(definition.factory),
            native_available=definition.rule_id.value in native_ids,
            native_expected=definition.native_expected,
            default_catalogue=definition.default_catalogue,
        )
        for definition in RULE_DEFINITIONS
    )
    default_ids = tuple(rule.rule_id for rule in rules if rule.default_catalogue)
    opt_in_ids = tuple(rule.rule_id for rule in rules if not rule.default_catalogue)
    native = _native_manifest(native_info, library)
    return CapabilityManifest(
        schema_version=CAPABILITY_SCHEMA_VERSION,
        package_version=_package_version(),
        source_revision=_source_revision(),
        rules=rules,
        default_catalogue_rule_ids=default_ids,
        opt_in_catalogue_rule_ids=opt_in_ids,
        native=native,
        costs=CostCapability(
            finite=True,
            non_negative=True,
            decimal_semantics="exact decimal arithmetic; no float conversion in make_cost_profile",
            accepted_python_inputs=("int", "decimal.Decimal"),
            primitive_kinds=tuple(kind.value for kind in PrimitiveKind),
            native_max_decimal_places=native_info.max_price_decimals if native_info else None,
            native_scaled_price_max=(2 ** (native_info.integer_width_bits - 1) - 1) if native_info else None,
            default_profile_identity=load_default_cost_profile().identity,
        ),
        python_integer_domain="arbitrary-precision integers",
        native_integer_domain=(
            f"signed {native_info.integer_width_bits}-bit integers" if native_info else "unavailable"
        ),
        python_search_limits=(
            "max_expansions: non-negative Python int",
            "max_rewrites: non-negative Python int",
            "max_expression_nodes: positive Python int",
            "max_applications: non-negative Python int",
        ),
        native_max_search_expansions=native_info.max_expansions if native_info else None,
    )


def verify_capability_manifest(manifest: CapabilityManifest) -> None:
    """Fail if a previously published manifest differs from executable registry/runtime facts."""
    if not isinstance(manifest, CapabilityManifest):
        raise TypeError("manifest must be a CapabilityManifest")
    current = discover_capabilities()
    if manifest != current:
        raise ValueError("published capability manifest differs from the installed executable engine")


__all__ = [
    "CAPABILITY_SCHEMA_VERSION",
    "CapabilityManifest",
    "CostCapability",
    "NativeCapability",
    "NativeLimits",
    "RuleCapability",
    "discover_capabilities",
    "verify_capability_manifest",
]
