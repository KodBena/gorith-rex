# Architecture and contracts

## Design objective

Compositionality is the primary architectural property. The arithmetic syntax,
vector operations, individual rewrite rules, evaluation planning, cost policy,
and search strategy are separate collaborators. Each must be replaceable
without reconstructing information owned by another.

The governing design law is type-first: legal states and collaborator contracts
are established by types before control flow. This architecture applies the
repository's ADR-0000 and ADR-0012.

## Arithmetic syntax as an initial algebra

The immutable `Expression` sum type is the syntax of the arithmetic language.
Its constructors include integer literals, named triangular numbers, paired-vector
dot products, vector sums, ordinary sums, differences, products, exact quotients,
and powers. The
constructors preserve structure rather than normalizing expressions to their
integer denotation.

`ExpressionAlgebra[T]` describes an interpretation of every constructor,
including a distinct triangular-number case rather than flattening that
memorized expression into an integer-literal case. `fold_expression` is its
catamorphism: a caller supplies an algebra and the same syntax can be
interpreted as an exact integer, a node count, a rendering, or another derived
view. `expression_value` is the exact-integer
interpretation.

`fold_expression` accepts an optional `ExpressionMemo` that recalls and
records the result for a compound node. `expression_value` uses one that
caches the integer in a slot on the node itself. The slot is derived data of
an immutable node: it is excluded from construction, equality, and
representation, so it can never change what a node is, only how often its value
is computed. Rewriting a subtree reuses unchanged sibling nodes, so they keep
their cached values and the whole-expression value check made for every
`RewriteApplication` costs the changed path rather than the whole expression.
A memo is only for algebras whose results are never `None`.

Equal integer values do not imply interchangeable expression states. The
optimizer searches structurally distinct expressions; it does not quotient
them by denotation. This is intentional: equivalent expressions can have
different derivations, vector axes, operation trees, pending work, and human
evaluation costs.

## Vectors and dot products

`LinearForm` is the validated input boundary for the initial MAC shape: a
non-empty immutable sequence of positive integer weight/coefficient pairs
with strictly increasing weights. `expression_from_linear_form` translates it
to a first-class `DotProduct`; it does not flatten the paired vectors into a
sum of products.

`Vector` is an immutable ordered sequence of integer components, each carrying
a stable `AxisId`. An axis identity is not inferred from its current tuple
position. Selection, component changes, and factor transposition preserve the
original identities. `DotProduct` requires both vectors to have exactly the
same axis-identity set. Pairing is by `AxisId`, not incidental storage order;
the left vector's order is the canonical presentation and evaluation order.
`DotProduct.aligned_vectors` exposes that canonical order to consumers.

`ShiftedVector` represents a vector as a base vector plus one uniform integer
offset on every component. It is not eagerly expanded into unrelated integer
literals. A block split can therefore retain a relationship such as
`[1 2 3] + 5 × [1 1 1]`, including when the source vector already had an
independent offset.

`VectorSum` is an explicit expression constructor for summing a vector's
components. In particular, an all-ones dot-product reduction produces
`VectorSum` rather than flattening the vector into literals. This preserves a
shifted vector's source structure, axis identities, and per-axis offset
operations for subsequent interpreters.

Intermediate vectors can contain zero or signed integer components where a
rewrite requires them. The stricter positive-value and ordering conditions
belong to `LinearForm`, not to every intermediate representation.

## Rewrite contract and typed evidence

A `RewriteRule` has a stable `rule_id` and returns finite local
`RuleCandidate` values for one expression node. It owns its algebra and exact
applicability conditions; it does not own search, evaluation planning, or cost
policy. `RewriteCatalogue` composes rules immutably, and `extend()` returns a
new catalogue.

Every `RewriteApplication` carries:

- the before and after whole expressions;
- the path and the before/after matched subexpressions;
- a human-readable explanation;
- a typed `RuleWitness` containing mathematical/rule-specific evidence; and
- a mandatory immutable `RewriteFootprint` describing rule-independent structural provenance.

The path plus matched source/result subexpressions form the **rewrite
envelope**: the exact subtree replaced in the full expression. The footprint
is a separate projection over that envelope. It may identify smaller regions,
or explicitly identify the whole envelope when that is the most precise honest
description. It is not inferred by a generic diff.

The public footprint algebra is a closed union:

- `LocalizedFootprint` contains an immutable ordered tuple of disjoint regions.
  `LocalizedCorrespondence` relates non-empty source and result address
  groups; their cardinalities may differ when a rewrite coalesces or distributes
  structure. `LocalizedInsertion` and `LocalizedRemoval` are separate
  variants, not missing/null endpoints.
- `BroadFootprint` identifies an enclosing source and result expression
  address and requires a rationale for its coarse scope.
- `UnlocalizableFootprint` explicitly records that the rule cannot establish
  a stable localized correspondence and requires a rationale.

`ExpressionAddress` uses child paths relative to the envelope for scalar
expression nodes. Vector components use `VectorAxisAddress`, which identifies
the owning expression path, vector role, and stable `AxisId`; component tuple
positions are not provenance identifiers. Addresses are validated against the
exact before/after matched subexpressions when a `RewriteApplication` is
constructed. Stale paths, absent axes, wrong vector roles, and overlapping
localized regions are rejected.

The footprint is not a replacement for `RuleWitness`: the witness remains
available to mathematical interpreters and cost models, while the footprint
can be consumed without importing rule-specific witness schemas or parsing
explanations. Each rule supplies its disposition at candidate construction.
There is no implicit default meaning “nothing changed” or “unknown.”

The native kernel remains a search accelerator and does not implement a
second provenance algebra. Its accepted rule/path steps are replayed through
the authoritative Python rule contracts; that replay constructs and validates
the same `RewriteApplication` and its footprint. The C ABI and wire format
therefore remain unchanged.

The application boundary checks path validity, copy-on-write replacement,
witness/rule identity, footprint addresses/disjointness, and exact
whole-expression value preservation before search receives an application. A
candidate that violates its preconditions must not be emitted; a
value-changing candidate or stale footprint is rejected at this boundary.

Rules are local. Composition is achieved by applying one checked result as the
next rule's input. In particular, local factor transposition, GCD extraction,
unit coefficient extraction, ones-vector reduction, and block splitting are
separate applications rather than one macro hidden inside the optimizer.

## Evaluation plans: residual tasks and pending operations

`EvaluationPlan` is separate from both `Expression` and `RewritePlan`'s
mathematical derivation. It contains:

- independently resolvable `EvaluationTask` values, each holding a residual
  expression;
- an assembly expression made from literals, named task references, explicit
  pending arithmetic operations, and a distinct unary `EvaluationDecimalShift`; and
- an explicit task resolution order.

The assembly is a multi-hole expression context. It may retain arbitrary
subexpressions and combine any number of task results; it is not restricted to
a single accumulator or one continuation hole. For example, an assembly can
retain `5 + 3 × □t1`, or combine three independent tasks as
`□t1 + □t2 + 5 × □t3`. A pending operation is inspectable data, not an opaque
Python closure.

The default evaluation planner identifies dot products and vector sums as
residual tasks, and can isolate sums beneath multiplication while retaining
the multiplier in the assembly. It produces a conservative schedule in
expression order. `EvaluationPlanner` is an independent injected protocol, so a
later scheduler can choose another decomposition or task order without
changing the `EvaluationPlan` representation.

The plan validates that task references are bound to declared task IDs and
that resolving the complete assembly produces the source expression's exact
value. Its trace records the focus task and the pending assembly before and
after each substitution. The human-facing renderer shows those pending
operations and residual tasks explicitly.

The rewrite derivation explains why the expression is equivalent. The
evaluation plan explains what the human evaluates and what remains to be done
with each result. They must not be conflated.

## Cost model and structural preservation

`CostModel` is injected and must provide a stable identity and stable costs for
the duration of one search. `rewrite_cost` receives the complete
`RewriteApplication`, including its typed witness. `primitive_cost` receives a
`PrimitiveOperation` with operation kind, exact operands and result, plus an
`OperationSite` containing expression path, optional `AxisId`, and optional
vector side. The shared `expression_operations` function owns construction of
the primitive-operation trace and its structural sites; legacy
`expression_cost` prices that trace rather than reconstructing it independently.

A dot product is interpreted as per-axis multiplications followed by additions
in retained axis order. Shifted-vector component construction is exposed as a
per-axis addition with its source side recorded. A `VectorSum` is interpreted
as its per-axis offset additions, if any, followed by ordered additions of the
components. Thus a future interpreter can price transposition per axis,
inspect operand magnitudes, or estimate carry propagation without reconstructing
axes or operation order from a scalar result.

A `DecimalShift` is a first-class unary expression constructor over an exact
integer operand and a signed `DecimalShiftPlaces` value bounded to ±64. Positive
places shift left; negative places shift right only when the source is exactly
divisible by the corresponding power of ten. The source magnitude is bounded
to 64 decimal digits and the maximum left-shift result to 128 digits.
`DecimalShiftTrace` owns the exact replay contract. The expression algebra,
traversal, rendering, evaluation plan, and `expression_operations` retain the
shift as its own operation, with `OperationSite` provenance; it is not erased
into multiplication or division. Terminal evaluation prices the explicit
`DECIMAL_SHIFT` primitive while preserving a typed unsupported-procedure
fallback. Native wire format v2 does not contain this constructor, so the
native admission boundary refuses such trees and normal execution falls back
to the Python backend.

The initial `CostProfile` is a strict, versioned TOML table with separate
rewrite and primitive-operation prices. Adding `decimal_shift` makes its custom
TOML schema version 2; version-1 profiles require explicit migration by adding
that primitive price. The packaged shift price is deliberately provisional
and low (0.1), reflecting a qualitative near-free prior only; it is not
empirically calibrated or person-specific. All packaged values remain
provisional relative-effort weights, not empirically calibrated human
measurements. Custom
`CostModel` implementations can inspect richer facts of one operation or one
application without changing rules or the optimizer. A model whose prices depend
on more than that is non-local; see the next section.

The current search objective prices rewrite applications and the explicit
primitive-operation tree. It preserves the `EvaluationPlan` and its task order,
but does not yet assign a separate cost to working-memory occupancy or task
scheduling. Those are future interpretations of preserved structure, not
claims already covered by the current objective.

## Arithmetic fluency snapshots and verified procedures

`ArithmeticFluencyProfile` is an immutable calibration snapshot bound to an
opaque person identity, a stable profile identity, and a positive version.
One optimization run must retain one snapshot; new observations produce a
later version rather than mutating the profile under an active search.

`ArithmeticFactKey` gives each binary fact one canonical identity.
Addition and multiplication normalize operand order because they are
commutative; subtraction and exact division preserve order. Exact-division
keys reject zero denominators and non-integral results. Profiles contain
item-specific measured entries in canonical order, with duplicate keys
rejected.

A measured entry keeps retrieval latency and correctness reliability as
separate uncertainty intervals, together with sample count and calibration
provenance. Lookup of an absent fact returns a typed fallback result. A profile
must choose either an explicit uncertain fallback estimate or a
procedural-only disposition; absence is never interpreted as a memorized /
not-memorized boolean, a fabricated measurement, or an untagged null. This
supports individual facts differing within one person's profile while keeping
unmeasured items honest.

`ColumnAdditionTrace` is a candidate mental procedure, not a universal
assumption about how a person adds. Its least-significant-first columns expose
both input digits, incoming carry, column total, result digit, and outgoing
carry. Each column validates its local arithmetic, and the complete trace is
recomputed from the exact non-negative operands and checked by replay. A
consumer can therefore price digit-fact retrieval, carry creation, and carry
propagation without reconstructing the evidence from a scalar operation.

These types record the current-state observations and one exact procedural
witness; they do not yet infer a latent strategy, select among procedures, or
map latency / correctness to the optimizer's relative-effort unit. That
projection and the strategy-selection contract must be explicit and versioned.
The packaged cost table remains provisional. Its new decimal-shift price is a
qualitative low prior, not a measured per-person coefficient. These types do
not make memory- or derivation-history-dependent costs admissible to the rewrite
search: `NON_LOCAL` models remain refused until the state, dominance, and
pruning contracts below support them.

## User-authored arithmetic strategy contract

Scalar arithmetic procedures are a separate rule domain from mathematical
expression rewrites. The immutable `ArithmeticStrategyCatalogue` is composed
over Rex's existing exact `Expression` algebra and `expression_value`
interpreter, but is never registered in `RewriteCatalogue` or the rewrite
search frontier. Its rules describe a human-executable procedure for one
binary addition, subtraction, or multiplication; rewrite rules continue to describe
value-preserving transformations of vector/dot-product expressions.

A rule declaration contains:

- `ArithmeticStrategyRuleId` and positive `ArithmeticStrategyRuleVersion`;
  a repertoire reference names the exact pair, and a catalogue cannot contain
  two versions of one identity at once;
- a closed binary `ArithmeticSourcePattern` with two distinct named operand
  bindings;
- a total, typed guard expression over those bindings (integer-domain,
  parity, exact-divisibility, bounded decimal digit-count / digit-position,
  addition carry-count, natural-number subtraction borrow-count,
  signed-subtraction magnitude-branch, and conjunction forms);
- a closed `ArithmeticProcedureTemplate` whose leaves are bound operands or
  exact integer constants and whose internal nodes are exact arithmetic
  operations, including the bounded unary decimal shift introduced in DSL v3; and
- no host-language callback, source fragment, parser expression, or evaluated
  code.

Signed subtraction has a separate exact semantic trace from natural-number
column subtraction. A `SignedColumnSubtractionTrace` retains ordered signed
source operands and chooses a closed magnitude-operation branch: opposite
nonzero signs use `ColumnAdditionTrace` over both magnitudes; same-sign and
zero cases use `ColumnSubtractionTrace` over the larger and smaller
magnitudes. Its result sign is derived from the original ordered operands,
not stored as independently selectable branch data.
`SignedSubtractionBranchGuard` is admission evidence only; it does not assert
which procedure a person used or provide a cognitive cost. The bounded strategy
TOML parser admits this guard only in format version 2; version 1 retains its
earlier syntax.

The procedure template is materialized into the shared immutable expression
algebra. Instantiation retains the exact `ArithmeticStrategyRule` definition
(including its ID/version, source pattern, guard, and procedure template),
source bindings, materialized expression, exact result, and a
`PrimitiveOperation` trace in `ArithmeticProcedureExecutionWitness`.
Witness construction validates binding names against the rule pattern,
re-evaluates the typed guard, rematerializes the exact template, and replays
the operation trace. The rule cannot be cross-wired to a different source
pattern or template while retaining a valid witness. A false guard simply makes a rule inapplicable; a template that
cannot be materialized in its exact integer domain or fails the source identity
is refused with a typed rejection reason. Declarative witnesses obtain their
operation trace from the same `expression_operations` contract as legacy
expression costing; terminal Sum fallbacks use that trace as well, preserving
the established right-term-index convention for each left-fold addition.

The user's `ArithmeticStrategyRepertoire` is a distinct immutable declaration
of available rule versions. Catalogue membership does not imply user
availability; availability does not imply person-specific fluency; fluency
does not prove which strategy was used on a trial; and a candidate selected by
the optimizer is not a verified observation of the person's actual method.
Observed strategy is fallible evidence and may later be modelled as a latent
variable with posterior uncertainty. Stage 1 does not perform that inference.

The repertoire is a set of available rule versions, not a priority sequence.
Construction canonicalizes its immutable tuple by stable rule ID and version
before any bounded generation occurs. Thus authoring order cannot silently
change which rule survives an inspection budget or produce different terminal
prices under one model identity. A future priority policy must be a separate
typed input and part of the cost-model identity.

Candidate generation is scoped to one exact binary source operation. Both
catalogue size and repertoire size are bounded at 256; per-invocation rule
inspection is bounded at 256 and generated candidates at 256 (default 64).
The result distinguishes complete generation from truncation and retains
typed rejection and truncation reasons. Stage 0 establishes semantics and
type contracts before syntax. Stage 2 adds `parse_arithmetic_strategy_toml`,
a bounded UTF-8 TOML boundary with format versions 1, 2, and 3. Version 1
retains the original closed algebra; version 2 adds the signed-subtraction
branch guard; version 3 adds the unary `decimal_shift` procedure-template node
with typed signed places bounded to ±64. The node contributes to the existing
128-node / 32-depth template budget, materializes to the exact `DecimalShift`
expression, and remains distinguishable in the primitive-operation witness.
Versions 1 and 2 explicitly refuse this node. The parser accepts at most 64 KiB,
256 rules and repertoire entries, 4096 combined guard and template nodes,
guard depth 16, and template depth 32. Every table has an exact key set;
unsupported guards, operators, keys, malformed fields, and unresolved
repertoire references are refused. The parser does not evaluate expressions,
import callbacks, or invoke host-language code. It returns an
`ArithmeticStrategyDocument` containing the resolved immutable catalogue and
the separately canonicalized repertoire. A bounded two-digit make-next-ten
compensation rule demonstrates that the existing template algebra can express
(a+1)+(b-1) with explicit digit/domain guards and exact intermediate replay.
This is one binary user-declared instance, not a general compensation tree or
new cost primitive. The v3 decimal-shift node permits a bounded declarative
procedure to retain an exact shift step; it does not supply empirical evidence
that the represented method is familiar or fluent for a particular person.
The template algebra remains intentionally small; other operations, stateful
digit transducers, wider source patterns, and candidate families require
separately verified typed extensions.

The Stage 2 feature-guard extension adds the immutable
ArithmeticDigitWidth bound (1–64 decimal digits) and the immutable
ArithmeticDigitPosition index (units-at-zero, 0–63), plus operand digit-count
and digit-at-position predicates, an addition-only outgoing-carry-count
predicate, and a subtraction-only outgoing-borrow-count predicate. The latter
uses the immutable ColumnSubtractionTrace: natural-number operands with
minuend >= subtrahend, at most 64 digits, and exact per-column incoming and
outgoing borrow state. Its replay reconstructs the exact difference. The
strategy guard does not assign a borrow-specific cost or claim that all
subtraction strategies use this procedure. The position index must also be less than the guard's declared
width. Digit positions are units-first and zero-padded; digit features operate
on the absolute value (the sign is not a decimal digit). Values outside the
declared width do not match. Carry count is derived from the exact
ColumnAdditionTrace and counts each column's outgoing carry once, including
carry propagation. A carry guard is rejected on a non-addition source pattern.
These predicates affect candidate admission and are retained in the versioned
rule definition; they add no cost coefficient or procedure primitive. They do
not represent a carry-execution strategy or a general digit transducer.

This boundary shares exact expression semantics and replay with Rex but does
not share the vector rewrite catalogue or its global frontier. It is the
semantic home for user-authored strategies; cost policy remains in the
person-specific `ArithmeticStrategyCostModel`, and optimization consumes only
validated candidates admitted by the person's repertoire.

## Arithmetic procedure and evaluation-strategy layer

The arithmetic fluency types are consumed by a separate evaluation-procedure
layer. A procedure is not a mathematical expression rewrite: the expression
and its derivation continue to answer *why the transformation is equivalent*;
a `SumStrategyPlan` or `MultiplicationProcedureCandidate` records *how a
person may execute the arithmetic*. Candidate plans are immutable and replay
to the exact source value.

Addition exposes distinct direct fact retrieval, verified column addition, and
near-double composition. A procedural-only fluency lookup suppresses direct
retrieval for that fact; the column procedure remains available and retains
the typed status of each digit fact. A near-double route composes the double
and increment as two independently checked addition methods. The
procedure-aware terminal adapter prices these verified alternatives instead
of also charging the same primitive addition through the base model.

Multiplication generation compares direct retrieval with a bounded collection
of exact routes: one-factor increment, doubling an even factor, repeated
addition, and the zero / identity cases. A derived-fact route requires the
subfact to have a retrievable measured or explicitly estimated fluency entry;
the target itself need not be directly retrievable. Recognition evidence is
checked against the procedure it accompanies. Repeated addition is bounded by
its repetition count, and candidate exhaustion is returned as a typed
incomplete result.

The source-identified product-tree generator provides an expression-order
left fold and bounded one-pair regroupings over original factors, preserving
source-path identities and exact intermediate operands/results. Its search is
bounded by pair, candidate, factor-count, and total node-pricing limits; it
does not enumerate arbitrary factor permutations or all binary-tree shapes.

Terminal evaluation flattens only an associative `Product` spine with at least
three non-negative source factors. Each generated product tree becomes a
terminal alternative. Every internal node independently generates and prices
its exact binary multiplication procedures at the node's actual child values.
Node-level selection evidence retains the tree identity, binary tree path,
candidate count, selected method, and generation completeness. The whole tree
retains a separate selection event and is priced from node-local retrieval,
execution, recognition, and selection, plus one tree-level selection,
reorganization, and an evaluation-order-aware working-memory footprint.
The product-tree and per-node procedure budgets participate in model identity;
truncation and nodes with no viable method remain explicit in terminal evidence.
Binary Product expressions and negative-factor products retain their prior
pricing path.

An n-term sum retains one stable identity per original addend. Evaluation trees
retain those identities at their leaves, and the regrouping witness carries the
original order, actual evaluation order, and selected pair. The candidate family compares expression-order left fold with one recognized
source pair grouped first (units complements to ten, doubles, near-doubles,
and same-place-value pairs whose operands are each exactly one nonzero digit at
that non-units decimal place), and combinations of multiple disjoint
recognized source pairs. Multi-pair
alternatives retain a typed witness for every source pair, their canonical
source order, and the resulting evaluation order. The generator enumerates
combinations of recognized source pairs, not permutations of source terms;
the independent `max_multi_pair_probes` budget is part of
`SumStrategyLimits`, hence part of procedure-aware terminal model identity.
The result exposes the number of grouping probes and reports
`MULTI_PAIR_PROBE_LIMIT` when the declared grouping family was not fully
examined. Each internal addition remains priced from its actual child values. A
place-value group is a recognition over two original source addends only; it
does not split an addend into synthetic digit fragments or claim a full
place-value decomposition procedure.
Pair probes and final procedure candidates have independent deterministic
bounds. Too many source terms, exhausted pair probes, or exhausted candidate
budgets produce a typed truncated result, never a result labelled complete.
Candidate expansion is lazy under the candidate budget.

`ArithmeticStrategyCostModel` is an injected immutable policy. It prices
retrieval observations, procedure/carry execution, pattern recognition,
candidate selection, reorganization, and working-memory occupancy separately.
The resulting breakdown is inspectable and rankings retain whether candidate
generation was complete. No strategy cost coefficients are guessed or added to
the provisional rewrite `CostProfile`.

The current procedure set is an explicit initial catalogue, not a claim that
people use one universal method. An additional triangular-formula candidate is
available only when the source addends are an exact permutation of 1..n and
the immutable person profile permits measured or estimated recognition of
that sequence length. Its recognition witness preserves source identities and
order; the formula-execution witness is separately priced from recognition.
A procedural-only pattern fallback does not invent recognition fluency and
therefore suppresses this candidate.

Compensation, place-value transformations, larger/multi-pair associations,
strategy self-report calibration, and latent strategy inference remain
additional obligations. Until suitable observations and a separate inference
contract exist, time / accuracy observations are not converted into asserted
strategy labels. These procedure costs remain separate from the vector/dot-product
`RewriteCatalogue`; Stage 1 composes them into terminal evaluation without
merging the rule domains or changing the expression-only rewrite frontier.
Global plan-wide and history-dependent search costs remain refused.

## Procedure-aware terminal evaluation

`ProcedureAwareCostModel` is a distinct optimizer model variant.
The common `RewriteCostModel` protocol owns rewrite-edge pricing; legacy
`CostModel` extends it with primitive-operation pricing. The optimizer accepts
an explicit union of legacy `CostModel` and `ProcedureAwareCostModel`. The
procedure-aware variant does not implement `CostModel` or expose
`primitive_cost`, so it cannot be passed to the legacy `expression_cost`
interpreter and silently omit terminal strategy costs. No optional terminal
hook is added to the legacy protocol.

For a supported binary addition or multiplication, the selected verified
procedure cost **replaces** the base model's `primitive_cost` for that same
operation. It is not added to it. Rewrite costs delegate unchanged to the
wrapped legacy model; subtraction, exact division, powers, and explicit
fallback operations also retain that model's primitive prices. Existing direct
`CostModel` implementations are unchanged.

The terminal result is `ProcedureAwareTerminalEvaluation`. It retains the
exact terminal `Expression` and `EvaluationPlan`, typed person identity and the existing typed fluency profile ID/version,
both cost-model identities, exact denotation,
the complete cost breakdown, and typed decisions. Each `TerminalOperationPricing` records its
`OperationSite`, exact operands/result, all priced alternatives, the selected
least-cost typed procedure/tree, and the complete or truncated candidate
generation result. If no candidate can be admitted, a
`TerminalPrimitiveFallback` records the exact operation(s), reason, and
generation evidence while delegating only those operations to the base model.

The binary addition and multiplication paths consume the verified PR #19
candidate families and the Stage 0 repertoire-enabled `ArithmeticStrategyCatalogue`.
For n-term `Sum` expressions, every generated `SumStrategyPlan` prices each
internal node from that node's actual child values and method witness. The
existing bounded family remains expression-order left fold plus the recognised
source-pair alternatives; a truncated family remains visibly incomplete.
Stage 1 does not enumerate arbitrary associations or product trees.

Dot products retain their original `axis_pairs` pairing. Each component
multiplication and each accumulation addition is priced from its actual
operands, and its `OperationSite` retains the source `AxisId`; shifted-vector
offset additions retain their vector side as well. This consumes only
independently available per-fact profile evidence. A measured composite
dot-product latency is not a fact fluency and is never projected into an
individual multiplication or addition entry. The dot product and its
`EvaluationPlan` remain the composite source task.

The breakdown keeps fact retrieval, procedure execution, recognition,
candidate selection, reorganization, strategy-tree working memory, and legacy
primitive fallback as separate cost components. For the user-authored closed
templates, execution and recognition have explicit required methods on
`ArithmeticStrategyCostModel`; they are not an optional hook. Implementations
of that strategy-cost protocol must provide the full contract.

The strategy-tree working-memory footprint is scoped to the selected bounded
operation strategy. It is not a global liveness/scheduling price over the full
`EvaluationPlan`, and does not price derivation length or shared values across
separate terminal operations. Global plan-wide working memory and task
scheduling remain reserved work. Cumulative axis/history-sensitive costs remain
refused.

The adapter deliberately declares no `cost_locality`. Consequently, the
optimizer disables locality-dependent leaf pruning and best-first replacement
shortcuts and recomputes exact terminal cost for each expression. The terminal
price is nevertheless a pure function of the exact current expression and the
fixed immutable profile/catalogue/cost snapshots, not the rewrite history.
Expression-only frontier identity and the existing depth/cost dominance relation
therefore remain valid. A base model declaring `NON_LOCAL` is rejected: adding
history-dependent state, transitions, dominance, and admissible pruning bounds
is outside this stage. The native kernel accepts only a flat `CostProfile` and
continues to decline this adapter; the verified Python reference/best-first
paths are used instead.

## The teacher objective and the cost components it requires

The optimizer is a teacher: it should present the derivation that is cheapest
for a human mind evaluating the pairing, so cost means human cognitive effort,
not machine operations or algebraic steps alone. The motivation and acceptance
criteria are recorded in `docs/work-orders/human-cost-model.md`.

A model that claims to serve this objective must be able to charge for each of
the five components below. Their numerical constants are secondary and
provisional; the structure must already admit them.

| # | Component | What its price depends on | Status in the contracts |
|---|---|---|---|
| 1 | Local arithmetic of the terminal expression | each `PrimitiveOperation`: kind, operands, result, site; for supported binary addition/multiplication, the verified procedure candidate and its typed execution/selection evidence | Legacy models use `primitive_cost`. `ProcedureAwareCostModel` replaces that charge for supported addition/multiplication with a separate retrieval/execution/recognition/selection/reorganization/strategy-tree breakdown; all other operations delegate to the base model. |
| 2 | Per-rewrite structural cost | the `RewriteApplication` and its typed witness (axes touched, residual size) | Local. Serviced unchanged by `rewrite_cost`. |
| 3 | Working-memory occupancy across the whole terminal expression and derivation length | the whole terminal expression and its `EvaluationPlan`; step count where charged | Global plan-wide liveness/scheduling and derivation length remain unimplemented. The existing arithmetic-strategy breakdown prices only the bounded candidate tree's local footprint, not shared values or task liveness across the complete plan. |
| 4 | Cumulative axis and permutation bookkeeping | the sequence of axis-sensitive applications so far, not only one witness | Non-local and history-dependent. Needs the extended search state below. |
| 5 | Task and evaluation-plan scheduling: order of resolution and pending operations held at once | the `EvaluationPlan` | Non-local and plan-wide. `EvaluationPlan` preserves the structure, but a global scheduling price remains unimplemented. |

The legacy objective continues to price components 1 and 2 through local
callbacks. The explicit procedure-aware adapter refines component 1 for binary
addition and multiplication while leaving component 2 unchanged. Global
plan-wide components 3 and 5, plus history-dependent component 4, remain
outside the objective; the candidate-local working-memory contribution must not
be described as a global EvaluationPlan price.

A model declares what its prices may depend on with `cost_locality`
(`CostLocality.LOCAL` or `CostLocality.NON_LOCAL`). The optimizer accepts local
models, and models that declare nothing, which are assumed to honour only the
per-operation and per-application contract. It refuses a `NON_LOCAL` model
rather than search it with contracts that would be unsound for it.

Calibrating the constants takes roughly ten hours of end-user measurement
(timing, error rates, subjective load on representative forms). It is a backlog
item for the end user, not a prerequisite for structural work. The packaged
profile stays provisional, and a `CostModel` is injected per run, so different
people can use different tables.

## Optimizer contract

The objective is accumulated rewrite cost plus the primitive-operation cost of
the terminal expression.

The initial strategy is bounded Dijkstra search over the directed graph of
exact, value-preserving rewrite applications. It has explicit limits on
expansions, rewrite depth, expression size, and generated applications. The
per-expression frontier retains non-dominated labels by rewrite depth and
accumulated rewrite cost.

### State identity and derivation multiplicity

The frontier key is full structural `Expression` equality, not integer
denotation and not rewrite history. This merge is sound for the current
contracts for four reasons:

1. A `RewriteRule` is a pure, stable function of its input expression. The
   same expression therefore has the same ordered set of outgoing
   `RuleCandidate` values regardless of how it was reached.
2. Each edge cost is a pure, stable function of that complete
   `RewriteApplication`. It may inspect the current edge's explanation and
   witness, so two applications with the same destination may have different
   prices. It cannot depend on the preceding derivation history.
3. Terminal primitive-operation cost and evaluation planning depend on the
   current expression, not on the path used to reach it.
4. The only path-dependent search resource is rewrite depth. The frontier
   therefore retains the Pareto labels `(depth, accumulated rewrite cost)`
   for each expression. A label dominates another only when it is no deeper
   and no more expensive, leaving at least as much remaining rewrite budget
   and no worse accumulated objective.

Consequently, all derivations reaching the same expression have the same
possible continuations and the same continuation costs. The optimizer prices
each `RewriteApplication` **before** applying frontier dominance. Thus a
witness-sensitive cost model can choose the cheaper of two applications that
produce an equal expression; the more expensive one cannot improve any
continuation from that expression.

There are two deliberately different multiplicity contracts:

- `applications_for` enumerates every non-identity candidate application,
  including candidates with equal replacements but distinct explanations or
  witnesses. This is where derivation identity is preserved.
- `OptimizationResult` contains one `RewritePlan`, not the family of all
  optimal derivations. At an identical `(expression, depth, cost)` label, the
  optimizer retains the first discovered representative. Discovery order is
  determined by queue order, expression traversal, catalogue order, and the
  rule's stable candidate-tuple order. This loses alternative witnesses from
  the returned plan when they tie exactly, by design of the single-plan
  contract; it does not lose a cheaper witness-sensitive route.

This equivalence would cease to hold if a future rule depended on prior
applications, if edge pricing depended on prior witnesses, or if terminal
planning/cost depended on derivation history. Such a feature must add its
history-dependent context to the typed search state and its relevant
collaborator signatures before changing the algorithm; retaining an
expression-only key in that model would be unsound. A caller that needs every
optimal derivation likewise needs an explicit multi-plan result contract,
rather than relying on the current single-plan optimizer.

A complete result means the reachable graph within the invocation's explicit
bounds was exhausted or pruned by the cost bound. An expansion or application
limit means search was truncated. A truncated result remains a valid
best-known replayable plan but is not claimed to be globally cheapest.

The callable `Optimizer` protocol is the search-strategy seam. The
`EvaluationPlanner` is a separate seam. Replacing either does not require
changing the arithmetic syntax, rule contracts, or evaluation-plan
representation.

### Leaf pruning and cost locality

A state at the rewrite-depth limit is never expanded, so its total (accumulated
rewrite cost plus terminal primitive-operation cost) is known when it is
generated. The optimizer does not queue such a leaf when it is provably
strictly worse than the incumbent; it could neither win nor tie, so the
returned plan, the first-discovered tie rule, and `generated_applications` are
unchanged. `expanded_states` counts states actually dequeued and evaluated, so
it is lower than before; a search that used to stop at a limit may now run
further and finish.

The proof relies on **cost locality**, which a `CostModel` declares with
`cost_locality = CostLocality.LOCAL`: a primitive operation is priced from that
`PrimitiveOperation` alone (kind, operands, result, and site), and a rewrite from
its `RewriteApplication` alone. A value-preserving rewrite leaves every operation outside the
replaced subtree unchanged, including its operands and its path, so

    T(after) = T(before) - T(replaced subtree) + T(replacement),

each subtree costed at its own path. Dropping the non-negative last term gives
a floor that needs no costing of the replacement. The optimizer discards a leaf
only when its floor, or its exact total, exceeds the incumbent by a relative
margin of 10^-12, far above the rounding of 28-digit `Decimal` sums, so a
discarded leaf is strictly worse in exact arithmetic.

Leaf pruning therefore runs only for a model that declares `LOCAL`. A model that
declares nothing receives the same plan with no pruning, and a `NON_LOCAL` model
is refused (see "Extended contracts for non-local models"). The test suite
checks locality for a flat profile and for a model whose prices depend on
operand size, axis, and path, and checks that pruned and unpruned searches
return identical plans across tie-heavy, zero-cost, and operand-aware models.

### Extended contracts for non-local models

A `NON_LOCAL` model is refused until the optimizer implements the contract for
its kind. Neither kind may be run by retaining an expression-only frontier key
while charging for derivation history; that would be unsound for the reasons
above.

**Plan-wide and history-free (components 3 and 5).** The terminal price is still
a function of the current expression, so the frontier key, the dominance
relation, and the single-plan result contract stay as they are. What must be
added: a plan-level pricing hook on `CostModel` that prices an `EvaluationPlan`
and is added to the terminal cost; terminal costing through that hook instead of
incremental per-operation costing; and either no leaf pruning or a
model-supplied lower bound on the plan price that is proved sound under every
rewrite.

**History-dependent (component 4).** The model must supply a typed context `C`:

- an initial context;
- a transition from `(context, application)` to the next context;
- a dominance order on contexts, where `c` precedes `c'` only if no continuation
  can cost more from `c` than from `c'` (a monotonicity obligation the model
  author must prove);
- an edge price that is a function of `(application, context)`.

The algorithm must then change before such a model may be used. Each search
node carries its context. The frontier key becomes `(expression, context)`, with
Pareto labels over `(depth, accumulated cost, context)` under the model's
order. The terminal price may take the context. Leaf pruning needs a
model-supplied floor that is sound under the context, or it is disabled. The
statement above that an edge price depends only on the current
`RewriteApplication` is relaxed to include the context.

### Search strategies

`Optimizer` is an injectable strategy over the shared expression, rule, and cost
contracts, and every strategy must preserve them: the same objective, the same
state identity and `(depth, accumulated cost)` dominance, the same limits and
stop reasons, and the same refusal of inputs and models
(`check_search_inputs`). `optimize` is the exact reference. A new strategy is
tested differentially against it.

`optimize_best_first` orders its queue by the projected total, the accumulated
rewrite cost plus the state's own terminal cost, instead of by accumulated cost.
Every generated state is a valid plan, so it is evaluated as a candidate when it
is generated. A state is skipped only when its accumulated rewrite cost already
reaches the incumbent total, so a search that is not truncated is exhaustive and
returns the same optimal total as `optimize`. Three differences are part of its
contract:

- Among plans that tie exactly it may return a different one, because discovery
  order differs. The first-discovered tie rule of `optimize` does not apply.
- It cannot stop early on the incumbent, because its queue is not ordered by
  accumulated cost, so completing a search can cost somewhat more than
  `optimize`. Its advantage is the plan quality reached under a small
  application or expansion budget.
- For a model that declares `CostLocality.LOCAL` it derives a state's terminal
  cost from its parent's by locality to order the queue. Every plan it records is
  re-costed exactly. For a model that declares nothing it costs every state
  exactly.

### Native accelerator and published capabilities

The C++20 kernel is a candidate generator for the best-first strategy, not an
independent source of truth. It proposes a derivation as stable rule IDs,
application indices, and expression paths. Python replays every proposed
application against the selected typed catalogue, rebuilds the
`RewritePlan`, recomputes exact costs, and checks the search result before it
is accepted. A native defect can therefore damage search quality, but it
cannot cause an unverified plan to be returned.

Execution policy is explicit. `execute(..., preference=NATIVE_REQUIRED)`
raises `NativeExecutionRefused` when the request cannot be served natively.
`PREFER_NATIVE` returns a Python execution receipt carrying the exact native
refusal, and `PYTHON_ONLY` makes no native attempt. The receipt identifies the
backend that actually served the request. Unsupported selected rules are
refused; the kernel never silently drops one to make a request appear
supported.

Native availability is a runtime capability, not an architectural assumption
to be copied into prose. The built-in rule registry
(`RULE_DEFINITIONS`, including each definition's `native_expected` contract)
owns stable rule metadata and the expected native-registration set.
`discover_capabilities()` reads the loaded kernel's actual exported rule IDs,
ABI facts, and limits; when a kernel is present, it checks the actual ID set
against that registry contract and fails on drift. It then publishes the
versioned `CapabilityManifest`. Consumers should inspect that manifest for
the installed engine's actual capabilities. The canonical schema and field
semantics are documented in [`docs/capabilities.md`](capabilities.md); this
architecture chapter deliberately does not maintain a second availability
table or a separate statement of which catalogue is native.

The public ABI and wire representation are versioned contracts. Changes to
their layout or meaning require the corresponding version change and
differential verification. The C++ layer remains an accelerator behind the
typed Python boundary, rather than a second implementation authority.
 
## Presentation

The original `DotProduct` problem is rendered as two aligned square-bracket
vector rows, one above the other. Intermediate vector states retain that form,
including explicit factors and affine shifts. Each rewrite step is presented
with its rule identity and explanation. The final evaluation presentation
exposes residual tasks and pending operations instead of hiding them in an
opaque continuation.

Presentation is a pure projection of `OptimizationResult`. It owns no session,
persistence, or UI state.

## Adding a rule

State the exact identity and integral preconditions first. Implement one
independently reviewable rule module, emit finite candidates only when the
preconditions hold, attach a structured witness for facts later interpreters
may need, register the rule in an explicit catalogue, add a cost to each
profile enabling it, and test applicability, refusal, exact value preservation,
and composition. Update the rewrite-rule concordance in the same change. The
optimizer should not need modification merely because a rule is added.

## Non-associative human cost of n-ary arithmetic

Associativity of integer addition or multiplication is a mathematical equivalence; it is not a human-cost equivalence. A reduction over an ordered collection of summands or factors must be represented by an explicit evaluation tree whose internal nodes retain their exact operands and selected arithmetic procedures.

For example, the source terms 6, 5, and 4 can be evaluated as either:

- `(6 + 5) + 4`: the first operation produces 11 and has a units-column carry;
- `(6 + 4) + 5`: the first operation produces 10; a conventional column trace has units total 10, result digit 0, and outgoing carry 1.

Both trees produce 15, but they expose different intermediate facts and procedure traces. The conventional 6+4 column operation does carry into the tens column; the complement-to-ten recognition is separate evidence, not a reason to falsify that trace. The cost model must price every internal operation from that node's exact operands and profile evidence, then separately account for the selected pattern's recognition, selection, and reorganization where applicable. A list-level cost based only on the operand multiset, number of operators, or final value would erase this distinction and is not an admissible representation of human arithmetic effort.

The new `SumStrategyPlan` therefore preserves original addend identities at leaves and exact binary addition methods at internal nodes. The current bounded generator explores expression-order left fold and bounded combinations of disjoint recognized source-pair groupings, including same-place-value pairs; it does not claim exhaustive enumeration of all binary associations or pair partitions. The declarative catalogue also contains one guarded two-digit make-next-ten instance, not a general compensation/bridging tree family. Multiplication over a factor sequence is priced with analogous source-identified product trees. Dot-product products remain paired by stable `AxisId`; accumulation alternatives preserve those source pairings within the bounded domain described below.

This operation-tree cost is distinct from rewrite cost. A rewrite application establishes mathematical equivalence; an evaluation tree specifies the human calculation. Do not charge a cognitive event twice merely because it can be described both as a rewrite and as an evaluation strategy.

See [the arithmetic procedure integration work order](work-orders/arithmetic-procedure-cost-integration.md) for the staged terminal-cost integration, bounded candidate expansion, measurement projection, SPA acquisition, and eventual non-local search work.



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
