"""Cost models shared by the optimizer-strategy tests."""
from __future__ import annotations

from decimal import Decimal

from gorith_rex.costs import (
    Cost,
    CostLocality,
    CostModel,
    CostProfile,
    PrimitiveKind,
    PrimitiveOperation,
)
from gorith_rex.rules.api import RewriteApplication


class OperandAwareModel:
    """A non-flat cost model: operand sizes, axis ids and expression paths all change prices."""

    identity = "operand-aware"
    cost_locality = CostLocality.LOCAL

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        return Cost(Decimal(1) + Decimal(len(application.path)) / 4 + Decimal(len(application.rule_id)) / 64)

    def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
        digits = sum(len(str(abs(value))) for value in operation.operands)
        axis = 0 if operation.site.axis_id is None else operation.site.axis_id.value
        factor = {
            PrimitiveKind.ADDITION: 1,
            PrimitiveKind.SUBTRACTION: 1,
            PrimitiveKind.MULTIPLICATION: 3,
            PrimitiveKind.EXACT_DIVISION: 4,
            PrimitiveKind.POWER: 5,
            PrimitiveKind.DECIMAL_SHIFT: 0.1,
        }[operation.kind]
        return Cost(
            Decimal(factor) * Decimal(digits) / 8
            + Decimal(len(operation.site.expression_path)) / 16
            + Decimal(axis) / 32
        )


def constant_profile(identity: str, rewrite: str, primitive: str, template: CostProfile) -> CostProfile:
    return CostProfile(
        identity,
        tuple((rule_id, Cost(Decimal(rewrite))) for rule_id, _ in template.rewrite_costs),
        tuple((kind, Cost(Decimal(primitive))) for kind in PrimitiveKind),
    )


class UndeclaredModel:
    """Another model's prices, with no locality declaration at all."""

    identity = "undeclared"

    def __init__(self, prices: CostModel) -> None:
        self._prices = prices

    def rewrite_cost(self, application: RewriteApplication) -> Cost:
        return self._prices.rewrite_cost(application)

    def primitive_cost(self, operation: PrimitiveOperation) -> Cost:
        return self._prices.primitive_cost(operation)
