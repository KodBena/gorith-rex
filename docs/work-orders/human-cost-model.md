# Work order: human-cognitive cost model for the rewrite optimizer

Status: open  
Branch: `feat/composable-expression-optimizer`  
Date recorded: 2026-12-02

## Purpose of the optimizer

The optimizer is a *teacher*. Its job is to present the end user with the derivation that is most efficient *for a human mind* evaluating an integer bilinear pairing (the original MAC / linear-form problem).

Efficiency is therefore measured in human cognitive cost, not in machine operations or abstract algebraic steps alone. A plan that is short in rewrite count but forces the reader to keep many intermediate results, axis permutations, or non-local relationships alive in working memory is more expensive than a plan whose intermediate results are few, named, and locally checkable.

## Required cost components the model must service

The cost model must be able to charge for at least the following distinct contributions. Exact numerical constants are secondary (see backlog below); the *structure* of the cost must already admit them.

1. **Local arithmetic cost of the terminal expression**  
   The primitive operations (addition, multiplication, …) that remain after the rewrite plan, priced by kind, operand magnitudes, and site (path / axis). This is already present.

2. **Per-rewrite structural cost**  
   The immediate cognitive price of applying one rule: reading the witness, verifying the local identity, performing the axis swaps or coefficient movements the rule demands. A rule that touches many axes or produces a large residual should cost more than a simple ones-vector reduction. The typed `RuleWitness` already supplies the raw facts; the cost function must be allowed to use them.

3. **Derivation-length / working-memory occupancy**  
   Each additional rewrite step that the human must keep in mind (or on paper) taxes working memory. A three-step decomposition that leaves three live intermediate sums is more expensive than a single-step rewrite that produces a named multiple of one sum, even when the final arithmetic is identical. The human treats a repeated sub-expression as a memoised thunk once it has been written down; the cost model must therefore be sensitive to *how many distinct intermediate results remain live* across the plan, not merely to the number of rule applications.

4. **Cumulative axis / permutation bookkeeping**  
   Axis-changing operations (transpositions, block splits that reorder, radix digit moves, …) impose a continuous memory tax. The more axis identities the human must track simultaneously, and the more times those identities are re-ordered, the higher the cost. A constant factor on the order of 0.2 (relative to a baseline arithmetic step of 1.0) is a plausible starting weight; the important requirement is that the cost can grow with the *sequence* of axis-sensitive steps, not only with the size of a single witness.

5. **Task / evaluation-plan scheduling cost (future but already foreshadowed)**  
   The `EvaluationPlan` already separates residual tasks from the assembly. When a human evaluates, the order in which tasks are resolved and the number of pending operations that must be held simultaneously also cost working memory. The present objective does not yet price this; the cost model contract must leave room for it without forcing a redesign of the search state later.

## Consequences for current contracts

- Pure locality of terminal cost (the assumption hardened by the leaf-pruning change) is insufficient for components 3 and 4. A history-sensitive or path-sensitive cost component is required.
- Edge costs that depend only on the current `RewriteApplication` are likewise insufficient once cumulative working-memory load is admitted.
- The search state (frontier key, dominance relation, leaf pruning) must therefore be extended to carry the additional cognitive context before any non-local cost model can be sound. Retaining an expression-only frontier key while charging for derivation history would be unsound, exactly as the existing architecture document already warns.

Any implementation that claims to realise the human-cognitive objective must either:

- make the non-local components explicit in the typed search state, or
- document, with a clear contract break, that it is optimising a strictly weaker (local-only) approximation.

## Empirical calibration (backlog)

Collecting accurate numerical constants for the components above is deliberately secondary. It requires roughly ten hours of focused end-user measurement (timing, error rates, subjective load ratings on representative forms). Until that data exists, provisional relative weights are acceptable provided the *structure* of the cost model already admits the components listed here. Do not block the structural work on the absence of calibrated numbers.

## Acceptance criteria for this work order

- The architecture / cost-model contract explicitly lists the five components (or a refined equivalent) as first-class obligations of any model that claims to serve the teacher objective.
- The search-state and frontier contracts state what additional context a history- or memory-sensitive model must supply, and what must change in the algorithm before such a model may be used.
- Leaf pruning and any other locality-dependent optimisations are either made conditional on a purely local cost model or are accompanied by a proof obligation that they remain sound under the full human-cognitive model.
- Empirical constant collection is recorded as a backlog item for the end user, not as a prerequisite for the structural work.

## Non-goals for this work order

- Implementing the full non-local cost model in this change set.
- Gathering the ten-hour empirical data set.
- Changing the default provisional TOML profile numbers.
