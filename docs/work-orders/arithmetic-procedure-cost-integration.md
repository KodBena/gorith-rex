# Work order: compose arithmetic procedures with tree-sensitive terminal cost

Status: Stages 0 and 1 complete and merged; Stage 2 in progress. The typed digit/carry/borrow and signed-subtraction branch features, exact decimal-shift expression/primitive, bounded TOML v1/v2/v3 parser, bounded sum/product trees, and bounded AxisId-preserving dot-product terminal integration are implemented on the active Stage 2 branch. The v3 decimal-shift template is bounded and replayable; further corpus semantics remain open. Stages 3–6 are blocked/not started.
Programme tracker: [gorith-rex#10](https://github.com/KodBena/gorith-rex/issues/10)  
Next implementation stage: [gorith-rex#22](https://github.com/KodBena/gorith-rex/issues/22)  
Completed implementation: [gorith-rex PR #21](https://github.com/KodBena/gorith-rex/pull/21), merged to `main` at `263ce38572a24e8c7ea0022bbc62d36171748a95`  
Historical implementation branch: `feat/20-terminal-arithmetic-cost-composition` (completed and merged; not an active branch)  
PR #21 base: `ce054f89c1e7b27d8af9e4d2308226470b69155a` (gorith-rex `main` after PR #19)  
Gorith measurement foundation: [gorith PR #15](https://github.com/KodBena/gorith/pull/15), merged at `44d58af85ad2418101cf98ebeff4ab26f00347f8`  
Gorith SPA acquisition: [gorith#16](https://github.com/KodBena/gorith/issues/16) (open; SPA workflow remains outstanding)  
Earlier Rex foundation: [gorith-rex PR #19](https://github.com/KodBena/gorith-rex/pull/19)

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
    6 + 4  -> 10   [units total 10, result digit 0, outgoing carry 1]
    10 + 5 -> 15
~~~

**Trace precision:** the earlier "no carry" annotation for 6+4 was incorrect.
A conventional decimal `ColumnAdditionTrace` carries 1 from the units column
when adding 6+4; its output digit is 0. The first operations therefore both
carry, but their exact column totals and result digits differ (11/1 versus
10/0), and the (6,4) pair additionally admits complement-to-ten recognition.
A future make-ten procedure must have its own typed witness; it must not be
misrepresented as a conventional column trace.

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

## Newly identified requirement: a declarative strategy DSL

The strategy catalogue must not be limited to procedures hard-coded by the optimizer authors. A user may already know arithmetic tricks and how they execute particular forms; those known methods should be representable as user-owned, versioned strategy rules that can be matched against concrete operands.

The supplied mental-arithmetic corpora propose a useful starting vocabulary:

- Positional primitives: decimal shifts, width-guarded concatenation, halving/doubling, complements, and exact rational scaling.
- Retrieval primitives: digit facts, multiplication facts, squares, and sparse memorized constants, with person-specific availability and fluency.
- Guard features: carries/borrows, digit count, digit values, nonzero digits, trailing zeros, parity, powers of two, roundness, and final digits.
- Procedure families: compensation, bridging, near-doubles, special multipliers, near-base multiplication, square identities, factor migration, signed-digit methods, carry-save methods, and complement-based constructions.

These are candidate rules, not axioms to copy into the executable catalogue without review. Each proposed identity, guard, integer-domain condition, and cost assumption must be checked independently.

### Recommended architectural boundary

Reuse Rex's exact integer expression semantics, immutable expression nodes, typed cost values, and replay/validation infrastructure where their contracts fit. Do **not** immediately mix scalar human-procedure rules into the existing dot-product/vector `RewriteCatalogue` or its global search frontier.

Introduce a distinct `ArithmeticStrategyCatalogue` (or equivalently named procedure-rule catalogue) and a scoped candidate-generation contract. It should produce typed, replayable alternatives for a primitive operation or a source-identified n-ary evaluation tree. The existing dot-product rewrite catalogue continues to transform mathematical structure; the arithmetic strategy catalogue describes ways a human can execute the resulting arithmetic.

This is deliberately a shared semantic core with separate rule domains at first—not two independent arithmetic implementations, and not one unbounded global rule catalogue. Reconsider catalogue unification only if the contracts demonstrate that search identity, candidate semantics, witnesses, cost ownership, and resource bounds really coincide.

### Rule and procedure contract to design

A rule declaration should have a stable rule identity and version, a typed source pattern, a typed guard, and a typed procedure/result template. Its instantiated witness must retain source bindings, exact intermediate values, and the operations actually performed. A procedure may be a tree or an explicitly stateful digit-by-digit transducer; a Mealy-machine-style transition model is a possible representation for carry propagation and digit/string transformations, but transition count alone is not a cognitive cost.

The DSL must be a closed, parsed, typed language. Do not execute arbitrary Python, JavaScript, or user-supplied source code. Guards and feature expressions must be total over their declared operand domains, and candidate generation must be bounded. Every instantiated candidate must replay to the exact source integer result before it can be considered by the optimizer. Where symbolic identity is guaranteed by a built-in typed template, encode that guarantee in the template; otherwise require exact instance validation and retain the evidence.

The primitive semantics need explicit domain contracts. For example:

- `shift(x,k)` must distinguish exact integer scaling from division that leaves a remainder.
- `cat(a,b,w)` is a cheap concatenation only when the lower block is proven to fit the declared width (for non-negative values, `0 <= b < 10**w`). Overflow must not silently retain concatenation cost.
- `half(x)` must distinguish exact halving from a non-integral result; odd operands need an explicitly represented alternative if the domain permits it.
- `comp(x,B)` must state the base and digit/domain assumptions.
- Fact/square/product lookup must consult the person's versioned repertoire/fluency evidence; an absent observation is not automatically a cheap lookup.

Cost features such as `carries(a,b)`, `borrows(a,b)`, `len(x)`, `digit(x,i)`, `tz(x)`, and `held(plan)` should be typed observations over the instantiated execution witness, not arbitrary opaque callbacks. Shared subexpressions should be represented as DAG references when they are genuinely computed once; otherwise a tree would erase or double-charge the work.

### Repertoire, procedure, fluency, and selection are different facts

Keep these concepts separate in the types:

1. **Repertoire/availability:** the user knows or has enabled a strategy rule, so it may be considered.
2. **Procedure semantics:** the rule's instantiated execution trace, including exact operations and intermediate states.
3. **Fluency:** evidence about how reliably and quickly this person executes the rule or its component operations.
4. **Observed strategy:** a report or other observation about what the person actually used on a particular trial; self-report is fallible evidence, not ground truth.
5. **Recommendation/selection:** the optimizer's choice among available, validated candidates under the person's immutable cost model.

Knowing a trick must not imply that it is fast for that person. Conversely, a model must not recommend a rule the user has not declared available merely because its simulated primitive count looks attractive, unless the application explicitly offers a learning/teaching mode that introduces unfamiliar strategies.

### Psychometric estimation from simulated procedures

A candidate procedure can be simulated to produce an interpretable feature/operation trace: fact lookups, digit operations, shifts, concatenations, carries/borrows, intermediate values, state transitions, and simultaneously held results. That trace can become the predictor input for a person-specific cost model fitted from observed trials.

The fitting contract must not assume that every observed response identifies one candidate algorithm with certainty. The unobserved strategy is a latent variable, not an unknowable one: infer a posterior distribution over candidate strategies from operands, the person's declared repertoire, simulated procedure traces, response latency, correctness, subjective effort, and fallible self-reports. For example, the model may infer that compensation is likely for some operand patterns and column addition for others without asserting which method was used on each individual trial.

Use an explicit generative or latent-choice/mixture model. Strategy-specific execution models should predict distributions of outcomes (not just one deterministic time), while a strategy-selection model estimates which available method is likely to be chosen for a given problem and context. Marginalize over posterior strategy probabilities when estimating expected human cost or ranking recommendations; preserve posterior uncertainty and model uncertainty in the resulting profile. Do not collapse the posterior to a hard label and then treat that label as verified execution.

Gorith's strategy reports remain useful noisy evidence, not truth labels. Keep answer latency, correctness, subjective effort, and reported strategy as separate observations with uncertainty and provenance. Where data do not identify competing strategies, use informative controlled trials, repertoire information, repeated operand-pattern variation, hierarchical priors, or explicit regularization; report weak identifiability rather than manufacturing certainty. Validate posterior calibration and predictive performance on held-out operands/sessions before claiming calibrated candidate costs.

Composite task measurements remain composite. In particular, dot-product latency cannot be decomposed into independent multiplication and addition latencies without an experiment or model that identifies those contributions.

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

### Stage 0 — typed strategy-rule boundary

**Completed and merged to main by PR #21** (merge commit `263ce38572a24e8c7ea0022bbc62d36171748a95`). The canonical contract is `docs/architecture.md` §"User-authored arithmetic strategy
contract"; implementation is `src/gorith_rex/strategy_catalogue.py`.
The public contract includes versioned rule identity, typed bindings and
guards, closed exact procedure templates, replay witnesses that retain and
revalidate the exact rule definition, a distinct user repertoire, and bounded
generation with explicit rejection/truncation. No text parser, authoring UI,
arbitrary expression evaluator, or statistical strategy inference is part of
this stage.

### Stage 1 — integrate typed strategy candidates into terminal evaluation

**Completed and merged to main by PR #21** (merge commit `263ce38572a24e8c7ea0022bbc62d36171748a95`). The implementation is owned by
`src/gorith_rex/terminal_evaluation.py`, composed with the existing
`src/gorith_rex/strategy_costs.py`, and integrated through the optimizer's
existing terminal-price boundary.

- `ProcedureAwareCostModel` is a distinct optimizer model
  variant accepted by an explicit union with legacy `CostModel`; it does not
  implement that primitive-pricing protocol and exposes no `primitive_cost`
  method. It delegates rewrite prices unchanged; for verified
  addition/multiplication candidates, the selected procedure cost replaces
  that operation's legacy primitive charge. Unsupported operations and
  explicit fallbacks retain the base model's primitive prices. Existing direct
  `CostModel` implementations are unchanged.
- The terminal result retains the exact expression and `EvaluationPlan`,
  typed person/profile ID/version, cost-model identities, exact value,
  per-operation `OperationSite`, all priced alternatives, selected typed
  procedure/tree, component breakdown, and candidate-generation completeness
  or truncation evidence.
- The integrated candidate family is limited to PR #19's binary addition and
  multiplication procedures, its existing bounded sum-tree candidates, and
  the Stage 0 repertoire-enabled typed strategy rules. It does not enumerate
  arbitrary sum associations or multi-factor product trees.
- Dot-product factors and accumulations are priced at their actual operands
  and retain stable `AxisId` sites. Component fact fluencies are used only
  where present in the profile; composite dot-product latency is not
  decomposed into primitive multiplication/addition fluencies.
- The adapter intentionally declares no cost locality, so locality-dependent
  pruning/replacement shortcuts are disabled and terminal cost is recomputed
  for each expression. A base model declaring `NON_LOCAL` is refused.
  Candidate-local strategy-tree working memory is not represented as global
  `EvaluationPlan` liveness/scheduling cost.
- The packaged provisional cost profile is unchanged. No Gorith runtime
  dependency, measurement projection, statistical fitting, or native kernel
  implementation was added; the native backend continues to decline models
  other than its supported flat `CostProfile`.

Verification: [GitHub Actions run 49032448330](https://github.com/KodBena/gorith-rex/actions/runs/49032448330)
on Python 3.14 completed successfully. The focused arithmetic strategy and
terminal evaluation tests passed (41 in 10.86s), followed by the full suite
(259 in 37.32s). Strict mypy reported no issues in 41 source files. C11 ABI
verification, installed-wheel verification, native build, end-to-end
Python/native parity-and-timing benchmark, and the separate ASan/UBSan native
differential job all passed.

Define a typed terminal-evaluation contract that can represent:

- the exact terminal Expression / EvaluationPlan being priced;
- the selected procedure for each primitive arithmetic operation;
- the selected binary evaluation tree for each reducible n-ary sum;
- the person's immutable fluency-profile identity and version;
- the cost breakdown and candidate-generation completeness;
- the distinction between local procedure execution and plan-wide contributions.

Determine how this contract composes with the existing CostModel without double-counting primitive_cost and strategy costs. Preserve a clear legacy/local path for models that only implement primitive_cost, or make the contract migration explicit and complete; do not introduce ambiguous optional hooks whose absence silently changes semantics.

Initially integrate binary addition and multiplication procedure selection and the current bounded n-term sum strategy candidates. The terminal boundary must be able to consume candidates produced by the typed strategy-rule contract from Stage 0; a minimal closed set of typed declarative rules may be used for the vertical slice. Use deterministic synthetic profiles and a test cost model so the structural behavior is testable before real measurements arrive.

Required behavioral examples:

- 37 + 58: compare direct retrieval with a verified column-addition trace, showing the exact carry evidence and separate fact/procedure contributions.
- 7 × 8: compare direct retrieval against at least one valid derived-fact route when its subfacts are retrievable under the profile; procedural-only evidence must forbid direct retrieval.
- sum(6,5,4): compare (6+5)+4 against (6+4)+5. Preserve the conventional decimal traces: 6+5 has units total 11, result digit 1, outgoing carry 1; 6+4 has units total 10, result digit 0, outgoing carry 1. Distinguish their costs using the actual digit operations and separately typed complement recognition, selection, and reorganization evidence.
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

### Stage 2 — implement and broaden the declarative rule catalogue and reduction trees

**Current progress on feat/22-broaden-arithmetic-strategies-and-reduction-trees:** the initial corpus-to-semantics audit is recorded in
[`docs/work-orders/arithmetic-strategy-corpus-audit.md`](arithmetic-strategy-corpus-audit.md).
The first typed semantic slices add bounded digit-count and digit-position
guards (using `ArithmeticDigitPosition`), an addition outgoing-carry-count
guard, and a subtraction outgoing-borrow-count guard to the closed declarative
algebra. Subtraction is now a source operation in the strategy catalogue.
The immutable `ColumnSubtractionTrace` records exact units-first incoming and
outgoing borrow transitions for natural-number subtraction with minuend at
least the subtrahend, bounded to 64 digits; replay reconstructs the exact
difference. The borrow guard is valid only for subtraction source patterns and
must use the source's ordered operand bindings. These are exact feature
predicates and replayable primitive semantics, not calibrated cost events or
a claim that every natural-number subtraction strategy uses column subtraction.
Exhaustive two-digit reference tests and boundary tests cover the natural
borrow semantics.

Signed subtraction has a separate `SignedColumnSubtractionTrace` over exact
integer source operands. Strictly opposite nonzero signs use a
`ColumnAdditionTrace` over the ordered operand magnitudes; all other sign
combinations use a `ColumnSubtractionTrace` over the larger and smaller
magnitudes. The result sign is derived from the original ordered operands,
never from the unsigned magnitude trace. Each source operand is bounded to 64
magnitude digits; an opposite-sign addition may produce a 65-digit result.
The typed `SignedSubtractionBranchGuard` admits rules by this exact branch and
must use the source's ordered operand bindings. It is an admission feature, not
evidence that a person used that procedure or a calibrated cognitive cost.
The existing outgoing-borrow guard remains restricted to non-negative
minuend-at-least-subtrahend subtraction. Exhaustive signed two-digit reference
tests cover all ordered operand pairs and the branch distinction.

The bounded TOML parser/elaborator supports format versions 1, 2, and 3.
Version 1 retains its original closed syntax; version 2 adds the
signed-subtraction branch guard; version 3 adds the unary `decimal_shift`
procedure-template node. All versions produce immutable
`ArithmeticStrategyDocument` values containing a catalogue and separately
canonicalized repertoire, resolve every available rule/version, and reject
unsupported syntax or over-budget documents. None evaluates host-language
expressions. Decimal shifts have a separate exact trace, expression
constructor, primitive-operation witness, provisional profile price,
evaluation-plan node, and terminal fallback. The format-v3 template retains
the exact signed place count and is materialized to the same `DecimalShift`
expression, so the existing replay and costing contracts remain authoritative.
The primitive profile schema is version 2 because every complete profile must
price the new operation. Concatenation, cache state, and other unsupported
semantics remain refused.

The v3 parser tests also verify a bounded decimal-shift procedure: for the
multiplication source `factor × 30`, the template shifts the factor left one
decimal place and then multiplies by 3. Its multiplier guard requires exactly
the two-digit value 30; a nearby value such as 31 is refused. The witness
retains separate decimal-shift and multiplication operations in order and
exactly replays the source result. This is a bounded declarative example, not
empirical evidence of user fluency or a new calibrated coefficient.

The parser tests also verify a narrowly guarded, two-digit "make the first
addend the next ten" compensation rule: (39 + 1) + (28 - 1) = 67. Its
digit-count, final-digit, and positive-domain guards bound the inputs; its
ordinary typed expression template retains and replays all three actual
operations. This verifies one binary compensation instance in the declarative
DSL. It is not a general compensation/bridging tree family and introduces no
measured compensation coefficient.

The sum generator now recognizes bounded same-place-value source pairs (each
operand is exactly one nonzero digit at the same non-units place), and enumerates
bounded combinations of disjoint recognized source pairs, with typed witnesses
preserving every source identity and the actual evaluation order.

The source-identified product-tree generator now has an explicit total
node-pricing budget in addition to pair, candidate, and factor-count limits.
Terminal evaluation flattens only associative Product spines of at least three
non-negative factors; it prices each generated tree at every internal node
using the existing binary multiplication and declarative strategy generators.
Node-local procedure choices and whole-tree choice are separate typed
selection events. The tree-level breakdown aggregates node retrieval,
execution, recognition, and local selection; it adds one tree selection,
one reorganization charge, and a working-memory footprint that includes both
retained tree intermediates and each selected node procedure's own
intermediates. The exact source leaf paths and every internal node's operands
are retained. If both procedure generators refuse a node, a typed
ProductNodeProcedureRefusal retains its tree identity, node path, operands, and
generation results; that tree is not selected. Product-tree and node-pricing
truncation and refusal evidence are preserved in terminal evaluation and
model identity. The additional `max_multi_pair_probes` limit
is explicit in `SumStrategyLimits` and terminal model identity; generation
reports the probe count and a dedicated truncation reason. This explores
combinations of recognized pairs, not arbitrary source-term permutations.

**Active work package: [gorith-rex#22](https://github.com/KodBena/gorith-rex/issues/22).** This stage is intentionally broad; keep one implementation branch and make progress in independently reviewable, type-checking/tested slices. Read both [issue #20's original body](https://github.com/KodBena/gorith-rex/issues/20) (the DSL motivation and submitted technique corpus) and its [final Stage 0–1 handoff comment](https://github.com/KodBena/gorith-rex/issues/20#issuecomment-7662099912) (what was implemented, review hardening, and next-stage sequencing). They are context, not the active assignment.

Proceed in this order:

1. **Corpus-to-semantics coverage audit.** For every proposed arithmetic technique, identify source shape/arity, operand domain, total guard, executable primitive or stateful transition, exact replay witness, cost evidence, and resource bound. Mark proposals supported, unsupported, or ambiguous. Digit position and outgoing carry/borrow counts now have bounded typed guard/trace support as admission features; they do not establish that a person uses those procedures or supply calibrated procedure costs. Shifts, width-safe concatenation, and multi-step digit procedures remain unsupported until their own semantic contracts exist.
2. **Types and executable semantics.** Extend the closed algebra only for a selected, independently verified subset: source-pattern shapes, primitive domains, guards/features, procedure steps or digit-transducer states, and witness/replay contracts. Width/range restrictions must be enforceable preconditions. Carry/borrow procedures require typed state transitions and replayable traces, not heuristic transition counts. Add exhaustive small-domain and boundary tests for each new primitive before adding syntax.
3. **Bounded parser/elaborator.** Only after the closed typed algebra can express the selected subset, translate a bounded syntax into those types. Reject unsupported constructs, invalid domains, malformed inputs, and over-budget inputs at the boundary. Do not evaluate host-language expressions or build an unrestricted expression parser.
4. **Bounded reduction-tree expansion.** Source-identified sum trees now include bounded single/multi-pair and same-place-value groupings, plus one two-digit make-next-ten declarative instance; general compensation trees remain outstanding. Source-identified product trees are integrated into terminal evaluation. AxisId-preserving dot-product accumulation trees are also integrated for the bounded non-negative subset documented below. Every internal node is priced from its actual intermediate operands, source identities are preserved, and all candidate bounds/completeness remain visible. These generators are deliberately not exhaustive over all associations or permutations.

Do not enumerate all permutations by default. Candidate/probe budgets and ordering are semantic inputs: model identity, candidate admission, completeness, and truncation must agree. Deterministic truncation must remain visible downstream; no result from an incomplete search may be represented as globally cheapest.

The complete Stage 2 scope and acceptance criteria are recorded in [gorith-rex#22](https://github.com/KodBena/gorith-rex/issues/22). Do not begin Stage 3 while Stage 2 is incomplete.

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

### Stage 5 — simulate procedures and fit person-specific costs; distinguish fluency from learning objectives

Only after suitable data exists:

- Simulate every candidate procedure into typed operation/state traces and derive named predictor features (retrieval events, carries/borrows, shifts, safe concatenations, intermediate values, DAG reuse, and live working-memory values).
- Fit retrieval and procedure costs from person-specific observations with uncertainty and appropriate partial pooling. Establish whether the observed data identify the strategy used; use controlled strategy-labelled trials or an explicit latent-choice model where strategy labels are absent/noisy.
- Do not interpret a strategy self-report as a verified algorithm trace, and do not assign an unlabelled latency to the cheapest candidate by assumption.
- Keep strategy availability, procedure semantics, procedure fluency, observed strategy, and optimizer selection distinct; latency alone does not identify a unique strategy.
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

Stages 0 and 1 are complete. Stage 2 is complete only when the acceptance criteria in [gorith-rex#22](https://github.com/KodBena/gorith-rex/issues/22) are met across the selected corpus subset; an individual semantic or tree-integration slice does not close the stage. The parser and current sum/product/dot-product integrations are implemented, but unsupported and ambiguous corpus families remain. Stages 3–6 stay blocked until Stage 2 is complete and are separately sequenced under gorith-rex#10 and gorith#16.


### AxisId-preserving dot-product accumulation trees

The production terminal evaluator integrates this family at the
`ProcedureAwareCostModel.terminal_evaluation` boundary. For a dot product with
at least two non-negative paired component products within the configured axis
bound, it obtains the source terms only from `DotProduct.axis_pairs` and
retains each `(AxisId, left factor, right factor)` in a `DotProductTerm`.
It prices every component multiplication exactly once at
`OperationSite(path, AxisId)`; the existing left/right shifted-vector
adjustments remain separate operations at their original side-specific sites.

The generator currently explores a bounded source-order baseline and
single-pair regroupings. It does not enumerate every binary association or
permutation. Every internal addition node is priced using both the existing
sum-strategy and declarative-addition generators at its actual child values.
Node-local AxisId-set provenance and selection evidence, generation results,
tree-level selection/reorganization, and tree-local working-memory cost are
retained in `CostedDotProductTree` alternatives. The terminal boundary resolves
the recorded expression path and validates the retained terms against that
source `DotProduct.axis_pairs`; it also checks that alternatives belong to the
retained generation and that each component multiplication has exactly one
matching terminal pricing/fallback at its original AxisId site.

Pair-probe, candidate, axis-count, and total node-pricing limits are explicit
in `DotProductTreeLimits` and part of the versioned
`procedure-aware-terminal-v4` model identity. Truncation makes terminal
candidate completeness false. A node with no addition candidate produces typed
`DotProductNodeProcedureRefusal` evidence; an unpriceable tree is excluded,
and if no tree remains, sequential addition fallback runs over the already
priced component products without pricing them again. Signed products and
over-bound axis counts retain the prior sequential path. The real terminal
boundary tests exercise axis alignment, intermediate-value-dependent costs,
side-specific shifts, pair-probe and node-pricing truncation, refusal, and
exact product pricing. No new cognitive cost coefficient is introduced.
