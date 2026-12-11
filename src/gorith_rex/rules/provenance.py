"""Rule-independent, validated structural provenance for rewrite applications."""
from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias
from ..domain import AxisId, DotProduct, Expression, VectorSum
from ..expression import at_path

class VectorRole(StrEnum):
    """The vector field addressed within a DotProduct or VectorSum expression."""
    LEFT = "left"
    RIGHT = "right"
    VECTOR = "vector"

@dataclass(frozen=True, slots=True)
class ExpressionAddress:
    """Address a scalar expression node relative to a rewrite envelope."""
    path: tuple[int, ...]
    def __post_init__(self) -> None:
        _validate_path(self.path, "expression address")

@dataclass(frozen=True, slots=True)
class VectorAxisAddress:
    """Address a vector component by expression path, vector role, and stable AxisId."""
    path: tuple[int, ...]
    role: VectorRole
    axis: AxisId
    def __post_init__(self) -> None:
        _validate_path(self.path, "vector-axis address")
        if not isinstance(self.role, VectorRole):
            raise TypeError("vector-axis address requires a VectorRole")
        if not isinstance(self.axis, AxisId):
            raise TypeError("vector-axis address requires a stable AxisId")

StructuralAddress: TypeAlias = ExpressionAddress | VectorAxisAddress

@dataclass(frozen=True, slots=True)
class LocalizedCorrespondence:
    """A localized source/result group; source and result cardinalities may differ."""
    sources: tuple[StructuralAddress, ...]
    results: tuple[StructuralAddress, ...]
    def __post_init__(self) -> None:
        _validate_address_tuple(self.sources, "correspondence sources")
        _validate_address_tuple(self.results, "correspondence results")

@dataclass(frozen=True, slots=True)
class LocalizedInsertion:
    """A result region with no corresponding source region."""
    result: StructuralAddress
    def __post_init__(self) -> None:
        if not isinstance(self.result, (ExpressionAddress, VectorAxisAddress)):
            raise TypeError("localized insertion requires a structural result address")

@dataclass(frozen=True, slots=True)
class LocalizedRemoval:
    """A source region with no corresponding result region."""
    source: StructuralAddress
    def __post_init__(self) -> None:
        if not isinstance(self.source, (ExpressionAddress, VectorAxisAddress)):
            raise TypeError("localized removal requires a structural source address")

LocalizedRegion: TypeAlias = LocalizedCorrespondence | LocalizedInsertion | LocalizedRemoval

@dataclass(frozen=True, slots=True)
class LocalizedFootprint:
    """An ordered, immutable collection of disjoint localized regions."""
    regions: tuple[LocalizedRegion, ...]
    def __post_init__(self) -> None:
        if not isinstance(self.regions, tuple) or not self.regions:
            raise ValueError("localized footprint requires a non-empty immutable region tuple")
        if any(not isinstance(region, (LocalizedCorrespondence, LocalizedInsertion, LocalizedRemoval)) for region in self.regions):
            raise TypeError("localized footprint contains an unsupported region variant")

@dataclass(frozen=True, slots=True)
class BroadFootprint:
    """A coarse source/result expression region, with a rationale for its scope."""
    source: ExpressionAddress
    result: ExpressionAddress
    rationale: str
    def __post_init__(self) -> None:
        if not isinstance(self.source, ExpressionAddress) or not isinstance(self.result, ExpressionAddress):
            raise TypeError("broad footprint requires expression-level source and result addresses")
        _validate_rationale(self.rationale, "broad footprint")

@dataclass(frozen=True, slots=True)
class UnlocalizableFootprint:
    """An explicit statement that no stable localized correspondence is established."""
    rationale: str
    def __post_init__(self) -> None:
        _validate_rationale(self.rationale, "unlocalizable footprint")

RewriteFootprint: TypeAlias = LocalizedFootprint | BroadFootprint | UnlocalizableFootprint

def whole_envelope_footprint(rationale: str) -> BroadFootprint:
    """Explicitly describe the entire matched subtree as the coarse footprint."""
    return BroadFootprint(ExpressionAddress(()), ExpressionAddress(()), rationale)

def validate_footprint(footprint: RewriteFootprint, before: Expression, after: Expression) -> None:
    """Validate all provenance addresses against the exact before/after envelope."""
    if isinstance(footprint, BroadFootprint):
        _validate_address(footprint.source, before, "source")
        _validate_address(footprint.result, after, "result")
        return
    if isinstance(footprint, UnlocalizableFootprint):
        return
    if not isinstance(footprint, LocalizedFootprint):
        raise TypeError("rewrite footprint must be a supported provenance variant")
    sources: list[StructuralAddress] = []
    results: list[StructuralAddress] = []
    for region in footprint.regions:
        if isinstance(region, LocalizedCorrespondence):
            for address in region.sources:
                _validate_address(address, before, "source")
                sources.append(address)
            for address in region.results:
                _validate_address(address, after, "result")
                results.append(address)
        elif isinstance(region, LocalizedRemoval):
            _validate_address(region.source, before, "source")
            sources.append(region.source)
        elif isinstance(region, LocalizedInsertion):
            _validate_address(region.result, after, "result")
            results.append(region.result)
        else:
            raise TypeError("localized footprint contains an unsupported region variant")
    _validate_disjoint(sources, "source")
    _validate_disjoint(results, "result")

def _validate_path(path: tuple[int, ...], label: str) -> None:
    if not isinstance(path, tuple) or any(type(index) is not int or index < 0 for index in path):
        raise ValueError(f"{label} path must contain non-negative integer child indices")

def _validate_address_tuple(addresses: tuple[StructuralAddress, ...], label: str) -> None:
    if not isinstance(addresses, tuple) or not addresses:
        raise ValueError(f"{label} must be a non-empty immutable tuple")
    if any(not isinstance(address, (ExpressionAddress, VectorAxisAddress)) for address in addresses):
        raise TypeError(f"{label} must contain structural addresses")
    if len(set(addresses)) != len(addresses):
        raise ValueError(f"{label} must not repeat an address")

def _validate_rationale(rationale: str, label: str) -> None:
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError(f"{label} requires a non-empty rationale")

def _validate_address(address: StructuralAddress, expression: Expression, side: str) -> None:
    node = at_path(expression, address.path)
    if isinstance(address, ExpressionAddress):
        return
    if address.role is VectorRole.VECTOR:
        if not isinstance(node, VectorSum):
            raise ValueError(f"{side} vector-axis address at {address.path!r} does not resolve to a VectorSum")
        vector = node.vector
    else:
        if not isinstance(node, DotProduct):
            raise ValueError(f"{side} vector-axis address at {address.path!r} does not resolve to a DotProduct")
        vector = node.left if address.role is VectorRole.LEFT else node.right
    if address.axis not in vector.axes:
        raise ValueError(f"{side} vector-axis address at {address.path!r} names absent AxisId {address.axis.value}")

def _validate_disjoint(addresses: list[StructuralAddress], side: str) -> None:
    for index, left in enumerate(addresses):
        for right in addresses[index + 1:]:
            if _addresses_overlap(left, right):
                raise ValueError(f"localized {side} footprint regions overlap: {left!r} and {right!r}")

def _addresses_overlap(left: StructuralAddress, right: StructuralAddress) -> bool:
    if isinstance(left, ExpressionAddress) and isinstance(right, ExpressionAddress):
        return _path_prefix(left.path, right.path) or _path_prefix(right.path, left.path)
    if isinstance(left, VectorAxisAddress) and isinstance(right, VectorAxisAddress):
        return left.path == right.path and left.role is right.role and left.axis == right.axis
    expression_address = left if isinstance(left, ExpressionAddress) else right
    vector_address = right if isinstance(left, ExpressionAddress) else left
    return _path_prefix(expression_address.path, vector_address.path) or _path_prefix(vector_address.path, expression_address.path)

def _path_prefix(prefix: tuple[int, ...], path: tuple[int, ...]) -> bool:
    return len(prefix) <= len(path) and path[:len(prefix)] == prefix
