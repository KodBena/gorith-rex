# Arithmetic strategy corpus-to-semantics audit

Status: Stage 2 corpus-to-semantics audit of the vocabulary submitted with
gorith-rex#20, maintained against the active Stage 2 implementation branch.
It classifies each proposal by exact source/domain semantics and evidence. It
does not claim that every proposal is implemented, empirically calibrated, or
expressible by the same DSL construct.

Status vocabulary: **Supported** means existing/new typed semantics exactly
represent and replay the proposal; **Unsupported** means a required source
shape, primitive, domain proof, witness, cost interpretation, or resource bound
does not exist; **Ambiguous** means some pieces map to existing types but a
semantic or cognitive distinction remains unspecified.

| Proposal | Source shape / arity | Domain and total guard | Semantics and exact witness | Cost evidence | Resource bound | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Decimal shifts | Unary exact-integer operand and signed decimal-place count | Source magnitude at most 64 digits; places in [-64, 64]; right shifts require exact divisibility; negative values preserve sign; left results bounded to 128 digits | `DecimalShiftTrace` and first-class `DecimalShift` expression preserve direction/places and replay exact integer results. `expression_operations` emits a distinct `PrimitiveKind.DECIMAL_SHIFT`; `EvaluationDecimalShift` preserves it in pending evaluation. TOML v3 admits a unary `decimal_shift` template node with exact signed places; bounded example guards multiplier exactly 30 and replays `shift10(factor, +1) × 3`. | Separate provisional relative weight 0.1, reflecting a qualitative near-free prior only; no empirical or person-specific cost evidence | 64 source digits, ±64 places, 128 result digits; template counts against 128-node / 32-depth budget | Supported for exact semantics and the bounded v3 declarative procedure; not empirically calibrated for user fluency |
| Width-guarded concatenation | Ordered prefix, suffix, and suffix width | Non-negative blocks and 0 <= suffix < 10**width | No concatenation primitive, width witness, or replay contract | No concatenation evidence | No declared width bound | Unsupported |
| Halving | Unary operand or binary derived step | Exact half requires evenness; odd case must be refused or distinct | ExactQuotient and parity/divisibility guards can express exact integer result; no half primitive or strategy trace | No distinct half cost | Existing template node/depth bound | Ambiguous |
| Doubling | Unary operand or binary derived step | Integer domain must be explicit | Existing multiplication/addition procedures can replay derived doubling; a DSL multiplication by two is not a distinct cognitive doubling primitive | Existing procedure trace only | Existing template/candidate bounds | Ambiguous |
| Complements / make-base | Unary value plus base or binary pair | Base and range (typically 0 <= x <= base) required | Existing complement-to-ten grouping recognition is not a general complement primitive/witness | Current grouping recognition only | Pair-probe/candidate limits only | Unsupported |
| Exact rational scaling | Unary rational transformation or exact quotient | Denominator nonzero; integral output where target is integer-valued | ExactQuotient supports exact integral semantics; rational intermediates are absent | Existing exact arithmetic pricing; no rational-specific cost | Template shape/depth | Ambiguous |
| Addition / multiplication fact retrieval | Binary canonical fact | Non-negative ArithmeticFactKey operands | ArithmeticFactKey, immutable ArithmeticFluencyProfile, explicit fallback, and direct retrieval candidates are implemented | Item-level latency/reliability or explicit fallback | Profile and candidate bounds | Supported |
| Individual digit-fact retrieval | Binary single-digit addition fact | Digit operands 0–9 | ColumnAdditionTrace resolves digit pairs through the addition profile; no separate digit repertoire exists | Existing digit-pair profile evidence only | Trace bounded by operand width when width-limited | Ambiguous |
| Square lookup | Unary square key | Exact non-negative operand and explicit square-key repertoire membership | Binary multiplication lookup at (x,x) may reproduce the value but is not a unary square-fact witness | Existing multiplication profile only | No unary square repertoire bound | Ambiguous |
| Sparse memorized constants | Unary exact constant key | Exact key and explicit bounded repertoire membership | No typed constant-lookup primitive, repertoire, or replay witness | No sparse-constant evidence | No sparse-table size bound | Unsupported |
| Sparse-cache reuse | Strategy DAG / repeated fact or subexpression lookup keys | Cache identity, capacity, hit/miss state, eviction policy, and key equality must be explicit | No cache-state type or hit/miss operation trace; sharing a source expression node is not evidence of a cache hit | No cache hit/miss cost evidence | No cache capacity or probe bound | Unsupported |
| Parity | One integer | Total for all exact integers | OperandParityGuard | No cost; guard controls admission | Constant-time | Supported |
| Exact divisibility | Ordered dividend/divisor | Nonzero divisor and zero remainder | ExactDivisibilityGuard | No cost; guard controls admission | One remainder operation | Supported |
| Decimal digit count | One integer | Absolute-value decimal digits; zero has one digit; declared width 1–64 | OperandDigitCountGuard and ArithmeticDigitWidth | No cost; admission only | 64 digits maximum | Supported on this branch |
| Decimal digit position / final digit | One integer and units-first position | Typed ArithmeticDigitPosition in 0–63 and less than declared width; digit 0–9; absolute value within width; absent places zero-padded | OperandDigitAtPositionGuard | No cost; admission only | Width 64 maximum | Supported on this branch |
| Outgoing carry count | Two ordered operands of addition | Non-negative, each within declared 1–64 digit width; Addition source pattern only | AdditionCarryCountGuard computed by exact ColumnAdditionTrace replay; one count per outgoing column carry | No procedure cost; cannot infer carry fluency | At most 64 source columns plus final carry-output column | Supported on this branch |
| Outgoing borrow count | Ordered subtraction operands / multi-column subtraction | Natural-number operands; minuend >= subtrahend; each fits the declared 1–64 digit width | SubtractionBorrowCountGuard uses immutable ColumnSubtractionTrace with units-first incoming/outgoing borrow state and exact difference replay | No borrow-specific measurement or cost evidence; the guard adds no procedure cost | At most 64 columns; expected borrow count is bounded by width minus one | Supported on this branch as an exact feature/trace, not a calibrated cognitive procedure |
| Signed subtraction magnitude branch | Ordered signed integer minuend and subtrahend | Each source magnitude fits the declared 1–64 digit width; strictly opposite nonzero signs use magnitude addition, otherwise magnitude difference | SignedColumnSubtractionTrace retains the original ordered operands and a closed magnitude-operation union (ColumnAdditionTrace or ColumnSubtractionTrace); result sign is derived from the original operands. SignedSubtractionBranchGuard matches the exact branch and ordered source bindings. | No cost: exact semantic/admission evidence, not proof of the person's procedure or a calibrated cost event | At most 64 magnitude digits per source operand; magnitude addition may emit a 65th result column | Supported as exact signed semantics and an admission feature; not a calibrated cognitive procedure |
| Working-memory occupancy | A complete candidate strategy tree or procedure tree, not a single operand | Intermediate counts must be non-negative and peak liveness cannot exceed distinct intermediates | Existing WorkingMemoryFootprint and exact tree traversals count distinct intermediates and peak live values for bounded candidate trees; there is no DSL source guard or plan-wide EvaluationPlan liveness witness | Existing working_memory_cost contract; no new empirically calibrated occupancy coefficient | Traversal is bounded by the generated strategy tree; plan-wide liveness remains outside this type | Ambiguous |
| Nonzero digit count | One integer | Sign and zero conventions need definition | No typed feature | No cost evidence | No bound | Unsupported |
| Trailing-zero count | One integer | Zero needs an explicit convention | No typed feature | No cost evidence | No bound | Ambiguous |
| Powers of two | One integer | Sign, zero, and positive-domain semantics | No typed feature/witness | No cost evidence | No bound | Unsupported |
| Roundness | One integer plus base/policy | Base and trailing-zero semantics need declaration | "Round" has multiple meanings; no typed feature | No cost evidence | No bound | Ambiguous |
| Compensation / bridging | Binary addition pair for the verified subset; more general methods may use several source terms | Verified instance: first addend has exactly two digits ending in 9; second addend is positive and exactly two digits | Versioned declarative rule expresses (a+1)+(b-1) with a bounded typed guard and exact three-operation replay witness. General bases, directions, adjustments, and n-ary compensation trees have no dedicated algebra/witness | Existing declarative-rule execution / recognition / selection cost hooks; no compensation-specific empirical coefficient | Current parser and template bounds plus two-digit guards for this instance; no general multi-step compensation bound | Ambiguous: one bounded binary instance is supported; the general family is not |
| Near doubles | Two addends or multiplicands plus a derived step | Existing addition near-double requires adjacent non-negative addends; multiplication has typed derivations | Existing NearDoubleAdditionExecution, product doubling/factor increment procedures and witnesses | Existing ArithmeticStrategyCostModel | Existing repetition/candidate limits | Supported in existing built-in procedure layer; not a new DSL primitive |
| Special multipliers | Two factors, pattern-specific | Per-multiplier factor domain/identity needed | No generic source pattern or procedure-step union | No technique-specific cost evidence | No family bound | Unsupported |
| Near-base multiplication | Two factors and explicit base | Factor ranges, signed deviations, exact correction required | No typed base/deviation primitives or correction trace | No measured or explicit cost | No step bound | Unsupported |
| Square identities | Structured square or neighbouring value | Identity and sign/range conditions vary by identity | Some polynomial templates are possible but there is no square-method source shape or strategy witness | No separate recognition/step evidence | Template bound only | Ambiguous |
| Factor migration | Multi-factor source expression | Exact divisibility, sign and zero rules | ExactQuotient covers one operation only; no factor-identity witness/tree | No cost evidence | No factor-tree bound | Unsupported |
| Signed-digit methods | Multi-digit signed representation and state | Radix, digit range, sign and normalization required | No signed-digit representation, transition algebra, or canonical replay | No calibrated evidence | No width/state bound | Unsupported |
| Carry elimination (including carry-save methods) | Multi-operand digit columns and carry state | Radix, source arity, column state, normalization policy, and final output semantics must be explicit | No carry-elimination primitive, carry-save transducer, or replayable state-transition witness | No measured carry-elimination execution cost; transition count is insufficient | No column, operand-count, or state bound | Unsupported |
| Dot-product accumulation trees | Ordered `DotProduct` axes, each with a paired left/right factor and scalar product | At least two axes; every paired factor non-negative; axis count within `DotProductTreeLimits.max_axes`; source pairing comes only from `DotProduct.axis_pairs` | `DotProductTerm` retains AxisId and both factors; exact baseline and bounded single-pair regrouping trees replay the same scalar sum; each internal addition node retains child values and AxisId-set provenance. All component multiplications are priced once at their original AxisId site. | Existing binary addition/product procedure alternatives, tree-level selection/reorganization, and tree-local working memory; no dot-product composite latency is assigned to primitive facts | Pair probes, candidate count, axis count, and total node-pricing probes are explicit and included in terminal model identity; no exhaustive binary-tree/permutation search | Supported for this bounded non-negative subset; signed and over-bound inputs retain sequential evaluation |

## Consequences for Stage 2

The new digit predicates are candidate-admission guards, not digit-arithmetic
procedures. Digit count and digit position cover the corresponding bounded
length/final-digit features. Carry count uses the existing exact
column-addition trace as verifiable feature evidence. It does not assert that a
person uses column addition or price carry handling separately. Subtraction
borrow features now have a separate bounded `ColumnSubtractionTrace` with
typed incoming/outgoing borrow state and exact replay. The corresponding guard
is candidate-admission evidence only; it does not provide a measured borrow
cost or imply that arbitrary natural-number subtraction rules use column
subtraction.

Decimal shifts now have an exact bounded primitive trace and first-class
expression representation. A positive signed place count shifts left; a
negative count shifts right only when exactly divisible. Their operation site
and signed places are retained in the primitive witness, and the terminal
evaluator uses a typed fallback until the declarative strategy DSL gains a
shift template node. The default profile's 0.1 shift weight is a provisional
qualitative prior, not empirical or person-specific evidence. The custom
primitive profile schema is now version 2; legacy profiles must be explicitly
migrated rather than silently assigning an uncalibrated cost. TOML format v3
now admits a closed unary decimal-shift template node with typed places,
bounded by the existing template limits. Versions 1 and 2 refuse that node.
The bounded multiplier-20 example is exactly replayable, but it does not
establish that a person uses the procedure or has a measured shift cost.

Signed subtraction has a separate `SignedColumnSubtractionTrace`. Opposite
nonzero signs select exact magnitude addition; all other sign combinations
select exact magnitude difference. The result sign is derived from the original
ordered signed operands, so it cannot be selected independently of the source.
The signed branch guard is only a rule-admission predicate. Neither this trace
nor the branch guard asserts that a person used the represented method or
provides a cognitive cost coefficient. The older outgoing-borrow guard remains
limited to its natural-number, minuend-at-least-subtrahend domain.

The existing WorkingMemoryFootprint is a tree-local metric: it is derived from
a bounded candidate's exact procedure/evaluation tree and records distinct
intermediates and peak live intermediates. It does not implement a user-authored
working-memory predicate, model plan-wide EvaluationPlan liveness, or establish
an empirical cost coefficient. Likewise, sparse expression-node sharing is not
a cache hit: sparse-cache reuse needs explicit cache state and hit/miss evidence.

Before adding a strategy family, define its typed source pattern, total guard,
operation/state algebra, replay witness, cost ownership, and generation bound.
Signed subtraction is now represented by its separate exact trace and branch
guard; explicit borrow-mutating techniques beyond the current conventional
column trace remain unsupported. Decimal shifts now include a bounded v3
declarative procedure-template node; next add width-safe concatenation
primitives. Add explicit cache state before
admitting sparse-cache reuse. A working-memory DSL feature should be defined
against source-identified evaluation trees, without conflating the existing
candidate-local WorkingMemoryFootprint with plan-wide liveness. Extend the bounded parser/elaborator only after any additional semantic
constructors are verified. Version 1 preserves its prior syntax; version 2
adds only the signed-subtraction branch guard. The source-identified sum-tree extension now includes same-place-value pair
recognition for two operands that are each exactly one nonzero digit at the same
non-units decimal place, plus bounded combinations of multiple disjoint
recognized pairs. Both preserve source identities and exact intermediate
operands. This does not decompose arbitrary multi-digit addends into digit
columns. A bounded two-digit make-next-ten compensation rule is also supported
through the declarative strategy DSL; general compensation trees remain
outstanding.

The source-identified product-tree algebra now includes terminal integration:
associative Product spines with at least three non-negative factors become
bounded source-identified tree alternatives. Every internal node is separately
priced using the actual left/right intermediate values and retains its local
procedure alternatives and generation evidence. Tree-level selection,
reorganization, and an evaluation-order-aware working-memory footprint are
priced once per candidate tree. The total node-pricing budget is explicit and
is part of model identity; truncation and unpriceable-node evidence are
preserved in terminal evidence. AxisId-preserving dot-product accumulation
is now integrated at the actual terminal-evaluation boundary for the bounded
non-negative subset in the table: component factors remain paired by
`AxisId`, component multiplication is priced exactly once, each internal
addition is locally priced, and tree generation/pricing evidence is retained.
The generator explores only a source-order baseline and bounded single-pair
regroupings; it does not claim exhaustive association or permutation coverage.
Signed and over-axis-bound inputs retain sequential accumulation.

The bounded version-1 TOML elaborator now serializes only the supported
closed algebra. It is not a semantic escape hatch: shifts, concatenation,
cache state, nonzero-digit counts, and other unsupported proposals remain
refused until their own typed contracts exist.

The bounded two-digit make-next-ten compensation instance is verified through
the existing declarative-rule algebra: guarded adjustment operands and an exact
replay witness preserve the three intermediate operations. General
compensation, arbitrary adjustment bases, and compensation reduction trees
remain separate semantic work.

No provisional relative-cost coefficient is changed by this audit.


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
