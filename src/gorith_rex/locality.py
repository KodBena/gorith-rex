"""Exact incremental terminal costs for rewrites under a locally priced cost model.

Costs are local to the subtree a rewrite replaces.  Every primitive operation is
priced from that operation alone, and a value-preserving rewrite leaves every
operand and result outside the replaced subtree, and every path to it, unchanged.
So the terminal cost after a rewrite at ``path`` equals

    T(before) - T(subtree at path) + T(replacement at path),

each subtree costed at its own path.  This holds only for a model that declares
``CostLocality.LOCAL``; see ``docs/architecture.md``.
"""
from __future__ import annotations

from decimal import Decimal

from .costs import Cost, CostModel, expression_cost
from .rules.api import RewriteApplication

# A state is judged strictly worse than an incumbent only by more than this
# relative margin, vastly larger than the rounding of 28-digit Decimal sums.  A
# state so judged is strictly worse in exact arithmetic and can neither win nor tie.
DECISIVE_MARGIN = Decimal("1e-12")


def exceeds_incumbent(total: Decimal, incumbent: Cost) -> bool:
    """True when ``total`` is strictly worse than ``incumbent`` by a decisive margin."""
    return total > incumbent.amount + max(incumbent.amount, Decimal(1)) * DECISIVE_MARGIN


class ReplacementCosts:
    """Terminal costs of the states one rewrite away from a parent, from the parent's own cost.

    Created once per expanded parent: the cost outside each replaced path is
    computed once and shared by every application at that path.
    """

    __slots__ = ("_cost_model", "_outside_by_path", "_parent_terminal")

    def __init__(self, parent_terminal: Decimal, cost_model: CostModel) -> None:
        self._parent_terminal = parent_terminal
        self._cost_model = cost_model
        self._outside_by_path: dict[tuple[int, ...], Decimal] = {}

    def outside(self, application: RewriteApplication) -> Decimal:
        """The terminal cost that no rewrite at this application's path can change."""
        outside = self._outside_by_path.get(application.path)
        if outside is None:
            replaced = expression_cost(
                application.before_subexpression, self._cost_model, application.path,
            )
            outside = self._parent_terminal - replaced.amount
            self._outside_by_path[application.path] = outside
        return outside

    def after(self, application: RewriteApplication) -> Decimal:
        """The terminal cost of the rewritten state, up to Decimal rounding, never negative."""
        replacement = expression_cost(
            application.after_subexpression, self._cost_model, application.path,
        )
        return max(Decimal(0), self.outside(application) + replacement.amount)
