# Work order: compose arithmetic procedures with tree-sensitive terminal cost

Status: active implementation work order  
Implementation branch: `feat/20-terminal-arithmetic-cost-composition`  
Base: `ce054f89c1e7b27d8af9e4d2308226470b69155a` (gorith-rex main after PR #19 merge)  
Umbrella: [gorith-rex#10](https://github.com/KodBena/gorith-rex/issues/10)  
Gorith measurement: [gorith PR #15](https://github.com/KodBena/gorith/pull/15)  
Gorith SPA acquisition: [gorith#16](https://github.com/KodBena/gorith/issues/16)  
Foundation: [gorith-rex PR #19](https://github.com/KodBena/gorith-rex/pull/19)

## Purpose

Compose the operation-procedure and evaluation-strategy layer introduced by PR #19 with Rex's existing optimizer objective. Preserve the distinction between mathematical rewrites, human evaluation trees, and the procedures used to execute individual arithmetic operations.

This work must make tree-shape-dependent arithmetic cost an explicit contract. Addition and multiplication over operand lists are mathematically associative where their domains permit it, but human effort is not associative: reassociation changes intermediate operands, fact retrievals, carries, and opportunities for recognizable patterns.

## The governing example: reduction cost is not associative

For source addends with stable identities a=6, b=5, c=4, both of these trees produce 15:

~~~text
Expression-order tree: (a + b) + c
    6 + 5  -> 11   [the units column creates a carry]
    11 + 4 -> 15

Regrouped tree: (a + c) + b
    6 + 4  -> 10   [no carry]
    10 + 5 -> 15
~~~

The two candidate evaluation trees contain different binary operations. A human-cost model must price the exact operands and procedure at every internal node. It must not assign one cost to the unordered operand set {6,5,4}, count only two plus signs, or assume reassociation preserves cost.

The cost of a candidate tree is composed from its node-level operation costs plus the applicable strategy-level costs (pattern recognition, candidate selection, reorganization, and any admitted working-memory contribution). No category may be charged twice. In particular, do not charge a complement recognition once as a rewrite and again as strategy discovery unless the model identifies two distinct cognitive events.

The same rule applies to multi-factor products. Different binary trees expose different intermediate products; a person's retrieval fluency for those products and the available derived procedures can differ substantially. Dot-product multiplication remains paired by stable AxisId, and any accumulation reordering must preserve source-axis identity.

## Starting point after PR #19

PR #19 supplies:

- Immutable, versioned ArithmeticFluencyProfile snapshots and canonical ArithmeticFactKey identities.
- Measured latency and correctness-reliability intervals, plus explicit estimated and procedural-only fallbacks.
- Verified, replayable ColumnAdditionTrace values exposing every column's digits, incoming carry, total, output digit, and outgoing carry.
- Typed candidate methods for addition (direct retrieval, column addition, near-double composition).
- Typed multiplication procedure candidates (direct retrieval, factor increment, doubling, repeated addition, zero/identity).
- SumStrategyPlan binary evaluation trees with stable source-addend identities. Each internal SumAdditionNode carries a method whose exact operands are checked against its child results.
- A bounded, deterministic sum generator that compares expression-order left fold with one recognized pair grouped first. Initial recognition patterns are complement-to-ten, double, and near-double.
- Explicit complete/truncated generation results and auditable costs for retrieval, procedure execution, recognition, selection, reorganization, and working memory.
- Person-dependent triangular-sequence recognition priced separately from exact formula execution.

The PR does **not** yet wire ArithmeticStrategyCostModel into the existing rewrite CostModel's terminal-expression objective. Its sum generator does not enumerate every binary association, all disjoint pair partitions, or multi-stage compensation/place-value strategies. Multiplication procedure generation currently handles one binary product; it is not yet a strategy tree for an arbitrary factor sequence.

## Design constraints

1. **Types precede algorithms.** Establish the public result and cost contracts before implementing candidate expansion or optimizer control flow.
2. **Preserve all source identities.** Each summand/factor must occur exactly once in a candidate evaluation tree. Equal numeric values do not erase operand identity.
3. **Preserve exact intermediate values.** Every internal operation node records its exact operands, result, selected procedure, and supporting evidence. Carry traces must replay from those operands.
4. **Separate mathematical equivalence from human execution.** A SumStrategyPlan is not an Expression rewrite. The rewrite derivation explains equivalence; the evaluation tree explains the selected calculation.
5. **Keep generation bounded and honest.** Candidate limits, pair-probe limits, and factor/tree limits must be explicit. Truncation must remain visible in the returned type and in any ranking.
6. **Keep profiles immutable during one optimization.** One invocation consumes one identified profile version. New observations create a new profile snapshot.
7. **No fabricated calibration.** Do not invent relative-effort coefficients or modify the provisional default profile without empirical evidence.
8. **Do not smuggle non-local costs through a local hook.** The current rewrite frontier has an expression-only key and locality-dependent pruning. Plan-wide working-memory/scheduling and history-dependent axis costs remain refused until their search contracts are extended.

## Work sequence

### Stage 1 — integrate operation strategies into terminal evaluation (next task)

Define a typed terminal-evaluation contract that can represent:

- the exact terminal Expression / EvaluationPlan being priced;
- the selected procedure for each primitive arithmetic operation;
- the selected binary evaluation tree for each reducible n-ary sum;
- the person's immutable fluency-profile identity and version;
- the cost breakdown and candidate-generation completeness;
- the distinction between local procedure execution and plan-wide contributions.

Determine how this contract composes with the existing CostModel without double-counting primitive_cost and strategy costs. Preserve a clear legacy/local path for models that only implement primitive_cost, or make the contract migration explicit and complete; do not introduce ambiguous optional hooks whose absence silently changes semantics.

Initially integrate binary addition and multiplication procedure selection and the current bounded n-term sum strategy candidates. Use deterministic synthetic profiles and a test cost model so the structural behavior is testable before real measurements arrive.

Required behavioral examples:

- 37 + 58: compare direct retrieval with a verified column-addition trace, showing the exact carry evidence and separate fact/procedure contributions.
- 7 × 8: compare direct retrieval against at least one valid derived-fact route when its subfacts are retrievable under the profile; procedural-only evidence must forbid direct retrieval.
- sum(6,5,4): compare (6+5)+4 against (6+4)+5. Ensure the first intermediate 6+5 carries while 6+4 does not, and demonstrate that the model can rank them differently for reasons attributable to their typed procedure traces, recognition/selection, and reorganization evidence.
- A multi-digit n-term sum: verify that the cost follows the actual intermediate operands at each node, rather than a precomputed cost attached to the original operand list.
- A composite dot product: preserve axis pairing and distinguish the composite measured task from primitive-operation fluencies.

Acceptance criteria:

- The terminal evaluation result retains the selected procedure/tree as typed, replayable data; it does not return only a scalar score.
- Candidate ranking reports whether the candidate family was complete or truncated.
- Replaying every selected procedure yields the exact source expression value.
- Equal-denotation candidate trees can have different costs.
- The chosen total objective does not charge the same arithmetic operation or pattern-recognition event twice.
- The existing Dijkstra/best-first differential and pruning guarantees remain valid. Disable locality-dependent pruning or prove a valid lower bound for any newly admitted terminal-plan contribution.
- Existing local CostModel implementations retain explicitly specified behavior; no model is silently treated as having a person profile it does not possess.

### Stage 2 — broaden reduction trees without factorial search

Extend the candidate catalogue only where the corresponding strategy has an explicit witness and a cost component:

- Sum trees: additional binary associations, disjoint multiple-pair grouping, compensation, and place-value-friendly groups.
- Product trees: source-identified factor associations and supported derived-product procedures at every internal node.
- Dot products: per-axis products and bounded alternatives for accumulation order, preserving AxisId-to-factor pairing.
- Any additional n-ary operation: specify its source-identity, domain, and exact replay contract before adding it.

Do not enumerate all permutations by default. Choose a deterministic bounded candidate family with declared probe/candidate budgets. Report incomplete generation whenever a bound prevents exhaustive coverage of the declared family. A best-known candidate from a truncated search must never be labelled globally cheapest.

### Stage 3 — define observation-to-profile projection

Coordinate with Gorith without adding a Gorith runtime dependency to Rex.

Define a versioned interchange/projection contract that converts eligible Gorith observations into Rex profile evidence. It must preserve:

- participant pseudonymous identity and profile identity/version;
- source session, operation-family ID/version, item/variant ID, exact operands and generated attributes;
- correctness and elapsed latency as separate observations;
- sample count, uncertainty, source ledger identity, and projection/model version;
- participant strategy/effort reports as self-reports, distinct from inferred strategy labels or verified procedure traces.

A dot-product latency is composite-task evidence. It must not be copied as an individual multiplication latency or an individual addition latency. Establish which controlled task designs can identify component-level facts and which can only inform a composite model.

Define fallback semantics for unmeasured facts and patterns. A missing observation must never be converted into a fabricated retrieval latency or certainty. Preserve reproducibility: historical optimization runs must name the exact profile snapshot and projection version they consumed.

### Stage 4 — implement the Gorith SPA acquisition workflow

Continue under [gorith#16](https://github.com/KodBena/gorith/issues/16) after the acquisition contract is clear.

- Build the SPA workflow on the existing OperationCatalogue, prompt, session, and ledger contracts; do not invent a parallel measurement schema.
- Expose selected controlled task families, session settings, and opt-in post-answer strategy/effort follow-ups.
- Keep the timed-answer boundary unchanged: prompt rendering precedes timing; accepted answer persistence and timer stop precede all follow-up interactions.
- Preserve decline, unsure, not-collected, and interrupted states distinctly.
- Test the SPA-to-ledger lifecycle, including the invariant that follow-up time is excluded from response latency.
- Keep the default exercise flow unchanged unless the participant explicitly enters psychometrics collection.

### Stage 5 — estimate models and distinguish current fluency from learning objectives

Only after suitable data exists:

- Estimate item-specific retrieval and procedural execution with uncertainty and appropriate partial pooling.
- Keep strategy selection distinct from strategy execution; latency alone does not identify a unique strategy.
- Treat self-reports as imperfect observations rather than truth labels.
- Keep immediate arithmetic assistance distinct from an instructional policy intended to improve future fluency.
- Version the fitted model, data, profile snapshot, and recommendation policy. Test held-out items and later time periods, not only random splits within one stationary session.

### Stage 6 — extend search contracts for truly non-local objectives

The current architecture refuses non-local cost models. Preserve this refusal.

Before admitting plan-wide or history-sensitive costs, define their dependencies and extend the algorithm accordingly:

- For plan-wide, history-free costs (for example peak working-memory occupancy over the whole EvaluationPlan), add terminal-plan pricing and either disable locality-based leaf pruning or provide a proven admissible lower bound.
- For history-dependent costs (for example cumulative axis/permutation bookkeeping), add typed context to search nodes, context transitions, a sound dominance relation, context-aware edge and terminal costs, and context-safe pruning bounds.
- Differentially verify exact optimality, best-first quality under limits, dominance, and pruning against the reference strategy.
- Do not use expression-only frontier identity for a cost that depends on prior rewrite history.

## Explicit non-goals

- Changing the default provisional relative-effort profile without measurements.
- Claiming participant self-report is the actual algorithm used.
- Treating dot-product latency as independent primitive latencies.
- Exhaustively enumerating all operand permutations.
- Enabling non-local optimizer costs before their search-state and dominance contracts are proved.
- Making Rex import Gorith at runtime.

## Definition of done

The first task (Stage 1) is done when exact operation alternatives and n-term evaluation trees are retained in a typed terminal-evaluation result, correctly priced and selected under a stable profile snapshot, and integrated into terminal-expression costing without double counting or breaking search soundness. Later stages remain independently tracked obligations under gorith-rex#10 and gorith#16.
