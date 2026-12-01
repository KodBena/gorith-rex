# Architecture and contracts

## Design objective

Compositionality is the primary architectural property. The arithmetic domain, each rewrite rule, the cost policy, and the search strategy should be independently replaceable. Types establish the contracts first; implementation follows. This design applies the repository's ADR-0000 and ADR-0012.

## Dependency direction

The integration caller translates its arithmetic value to LinearForm. The input adapter creates an Expression; the optimizer receives an immutable RewriteCatalogue, a CostModel, and explicit SearchLimits. Rules depend only on expression values and the rule API. The expression domain imports neither rules nor optimizer. Presentation is a pure projection of the result.

## Arithmetic values

LinearForm is the validated MAC input: a non-empty immutable sequence of positive integer weight/coefficient pairs with strictly increasing weights. Intermediate rewrites use the larger closed Expression union: signed integer literals, sums, differences, products, exact quotients, and non-negative powers. Exact quotients reject zero denominators and non-integral results at construction. Arithmetic and equivalence checks use arbitrary-precision integers only.

The wider expression type is intentional. Restricting every intermediate to positive sparse pairs would make subtraction corrections, signed recodings, and exact intermediate quotients unrepresentable.

## Rewrite contract

A RewriteRule has a stable rule_id and returns finite local RuleCandidate values for one expression node. It neither owns search nor costs. RewriteCatalogue composes rule implementations immutably; extend() returns a new catalogue and rejects duplicate IDs.

The application boundary builds a RewriteApplication containing the source expression, path, replacement, resulting expression, and explanation. Its constructor validates the path, validates copy-on-write replacement, and checks exact whole-expression value preservation before the optimizer can see the application.

## Optimizer contract

For a path P ending in expression E, the objective is the sum of rewrite-step costs plus the primitive-operation cost of E.

Rewrite and primitive-operation costs are non-negative. The default strategy is bounded Dijkstra search over the directed rewrite graph. Search is bounded by expansion count, rewrite depth, expression node count, and generated application count. It retains a Pareto frontier per expression over (rewrite depth, accumulated rewrite cost); a label dominated on both axes can be discarded without losing a continuation available to a shallower, no-more-expensive route.

The application budget is checked before requesting the next lazy RewriteApplication; no application beyond the configured count is constructed or value-checked. Reaching that budget is conservatively reported as application_limit, because the optimizer does not inspect one extra candidate merely to determine whether more work remained.

complete means the reachable graph within the invocation's explicit depth/size bounds was exhausted or pruned by the cost bound. expansion_limit and application_limit mean search was truncated. A truncated result remains a valid best-known replayable plan but is not claimed to be globally cheapest.

The callable Optimizer protocol is the search-strategy seam. Any replacement must return the same OptimizationResult contract.

## Cost model and calibration

CostModel is an injected deterministic policy with a stable identity, a rewrite-cost function receiving the complete RewriteApplication, and a primitive-cost function receiving operation kind, exact operands, and exact result. One invocation requires a stable immutable snapshot; changing costs during search invalidates the search assumptions and plan reproducibility.

The first concrete profile is a strict, versioned TOML table. Rewrite costs and primitive-operation costs are separate. Missing costs for enabled rules fail before search. The packaged profile is a provisional relative-effort prior, not measured human data. Future exercise-derived calibration can implement CostModel without changing the optimizer or rule contracts.

## Presentation

Presentation is a pure function of OptimizationResult. It renders the initial expression, each rule and intermediate expression, final evaluation, exact value, cost decomposition, and search-completion status. It owns no session, persistence, or UI state.

## Adding a rule

State mathematical preconditions and exact identity; implement one immutable RewriteRule; emit finite candidates only when the preconditions hold; add it to an explicit catalogue; add its price to each profile enabling it; test both applicability and refusal, exact value preservation, and composition with an existing rule where meaningful. The search implementation should not need modification merely because a rule is added.
