# Integration boundary with gorith

gorith-rex is a side repository and has no import dependency on gorith. The caller translates only the mathematical content of a validated MAC allocation into LinearForm, calls the optimizer, and consumes the returned derivation.

For a gorith.mac.MacAllocation value, the adapter can be written on the gorith side as the following Python:

    from gorith.mac import MacAllocation
    from gorith_rex import (
        CostModel,
        LinearForm,
        default_catalogue,
        optimize_linear_form,
        render_optimization,
    )

    def recommend_mac_evaluation(
        allocation: MacAllocation,
        costs: CostModel,
    ) -> str:
        form = LinearForm.from_pairs(tuple(
            (term.weight, term.coefficient)
            for term in allocation.terms
        ))
        result = optimize_linear_form(form, default_catalogue(), costs)
        return render_optimization(result)

This adapter transfers no cache, cover, exercise identity, answer, clock, or session state. The repository boundary is the algebraic value, which both sides can state and test independently.

The example is illustrative and is not committed to gorith. The caller should load or construct one immutable cost-model snapshot and inject it; do not mutate or reload it during a search. Actual integration still needs a decision about invocation timing and presentation. The recommendation is explanatory assistance, not part of answer correctness or the performance ledger.
