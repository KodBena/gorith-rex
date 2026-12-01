# AGENTS.md — gorith-rex contributor instructions

## Mission and repository boundary

gorith-rex is an independent Python library for exact-integer arithmetic expression rewriting, intended initially to recommend lower-effort evaluations of gorith MAC allocations. It is deliberately a side repository: preserve that independence.

- Do not add runtime imports from gorith. The integration boundary is a validated arithmetic value translated into gorith-rex's own domain types; see [docs/integration.md](docs/integration.md).
- Do not import cache, board, exercise-session, persistence, clock, terminal, or web-UI concepts into the rewrite engine.
- Keep the library useful without gorith. A different caller should be able to construct a LinearForm, inject a catalogue and cost model, and consume an OptimizationResult.
- Read [consult.md](consult.md) as a research source, not as the executable specification. A proposal's presence there does not establish that its identity, preconditions, cost unit, or claimed usefulness have been proven.

## Governing design law

Read the repository copies of [ADR-0000](docs/adr/0000-the-alpha-and-the-omega-type-driven-design.md) and [ADR-0012](docs/adr/0012-compositional-and-structural-hygiene.md) in full before substantial structural work. They are governing documents, not optional style guidance. Also read [ADR-0013](docs/adr/0013-execution-integrity.md) when accepting a multi-step work order or reviewing task completion.

The practical consequences for this repository are:

1. **Types establish the design.** Before implementation, define the domain values, valid states, and collaborator contracts. Prefer constructors and boundary decoders that reject values they cannot honour. Do not let comments or control flow carry contracts that belong in types.
2. **One fact, one change-sized home.** Keep each rule's identity and implementation in one rule module; keep the catalogue composition in its catalogue module; keep cost policy in the cost model/profile; keep the concordance in its single documentation home. Avoid second hand-maintained copies.
3. **Explicit seams and one-owner collaborators.** Rules do not own search or costs. The optimizer does not own rule algebra. The domain does not import the optimizer. Presentation does not own sessions or persistence.
4. **Functional core.** Arithmetic values and rewrite applications are immutable. Rewrites return values; they do not mutate an expression in place. Effects belong at explicit caller boundaries.
5. **Exactness and loud refusal.** Use integer arithmetic and explicit exact quotients. A candidate that violates its preconditions must not be emitted. Never turn a failed divisibility/parity/pattern check into a plausible-looking approximation or float.
6. **No speculative weakening.** Do not weaken typing, validation, search bounds, or verification merely to make a local change convenient. If a constraint is real, name it and represent it honestly.

Before fixing a defect, ask both questions in order:
- What general defect class is this, and what type or typing discipline would have made that class unrepresentable?
- What operational lapse allowed this instance to be introduced or remain undetected?

A symptom-only patch that leaves the defect class representable is not an acceptable default remedy.

## Architectural map

The intended dependency direction is:

- **Domain:** immutable input and expression values in `src/gorith_rex/domain.py`.
- **Expression operations:** constructors, traversal, copy-on-write replacement, exact evaluation, and rendering helpers in `src/gorith_rex/expression.py`.
- **Rule API:** the `RewriteRule`, `RuleCandidate`, `RewriteApplication`, and `RewriteCatalogue` contracts in `src/gorith_rex/rules/api.py`.
- **Rule implementations:** one independently reviewable module per rule under `src/gorith_rex/rules/`.
- **Default composition:** `src/gorith_rex/rules/catalogue.py`; a new rule is not available in the default engine until deliberately registered there.
- **Costs:** `src/gorith_rex/costs.py` and the packaged `src/gorith_rex/default-costs.toml`.
- **Search:** `src/gorith_rex/optimizer.py`; the initial bounded-Dijkstra strategy is replaceable through the `Optimizer` contract.
- **Presentation:** `src/gorith_rex/presentation.py`; render the derivation/result without adding UI or session ownership.
- **Public API:** `src/gorith_rex/__init__.py`; export a type only when it is intended to be part of the supported package interface.

See [docs/architecture.md](docs/architecture.md) for the dependency and search contracts. Preserve these seams when extending the system; a new rule should not require editing optimizer control flow.

## Rewrite-rule change protocol

Whenever a new rewrite rule is implemented:

1. Give it a stable, descriptive rule ID and a dedicated implementation module. Keep its algebra, applicability conditions, and explanation together.
2. State the exact identity and all integral preconditions before coding: positivity/sign requirements, parity, divisibility, non-zero denominators, index/block structure, and any bounds on parameters. Identify whether the rule is atomic or a macro.
3. Add focused tests for valid applications, refused/non-applicable cases, exact value preservation, and composition with another rule where composition is part of its purpose. Test a counterexample to each non-trivial precondition.
4. Register the rule deliberately in the intended catalogue, export it only if it belongs in the public API, and add its configured cost wherever the enabled catalogue requires one. Missing prices must fail loudly.
5. **Update [docs/rewrite-catalogue.md](docs/rewrite-catalogue.md) in the same change.** This is the canonical rewrite-rule concordance. Add the rule in the appropriate section, mark it Implemented, state its behaviour and effective preconditions in your own words, link to the originating consult passage or derivation when one exists, and preserve important mathematical caveats. If it is not in consult.md, mark its provenance as a new proposal; do not fabricate a source link.
6. Keep [consult.md](consult.md) as the consult/source record unless the maintainer explicitly asks to revise it. Do not copy its prose verbatim into the concordance.
7. Update the rule tests and concordance together; stale status is a defect. If a rule is removed or materially changes meaning, update the status and record the disposition rather than leaving an obsolete entry looking current.

The converse also applies: merely adding a paragraph to the concordance does not implement a rule. The status must reflect the code actually registered in the relevant catalogue.

## Cost-model discipline

- Costs apply to both rewrite applications and terminal primitive operations. They are estimates of human effort, not algebraic facts.
- Keep costs configurable; do not encode fixed rule priorities in the optimizer or individual rule implementations.
- Cost-model callbacks receive the application/operation context. Do not reduce the abstraction to a flat rule-name lookup if the task requires contextual calibration.
- Use an immutable cost-model snapshot for one optimization run. A model that changes during search undermines reproducibility and the non-negative-edge assumptions used by bounded Dijkstra.
- The packaged default profile is provisional. Never describe its values as empirically calibrated until exercise data supports that claim.
- Define the observation unit before collecting calibration data. In particular, do not label a multi-step rewrite sequence as one atomic application unless that macro is itself the explicitly defined action.

## Search and result semantics

The initial strategy is bounded Dijkstra over a directed graph of exact, value-preserving rewrite applications. It minimizes accumulated rewrite cost plus the primitive-operation cost of the terminal expression.

- Keep all edge costs finite and non-negative when using Dijkstra.
- Preserve explicit bounds on expansions, rewrite depth, expression size, and generated applications.
- A truncated search returns a best-known plan, not a proven global optimum. Preserve and expose the reason the search stopped.
- Keep a derivation replayable: each application must identify its source expression, location, replacement/result, rule identity, and explanation.
- Do not silently discard equally valuable or structurally distinct derivations if doing so changes the declared search contract.

If replacing the search strategy, retain the shared input/output contract and document any changed optimality or completion guarantees.

## Verification and working practice

- Use strict type annotations on public and internal functions; the project config targets `mypy --strict`. Fix typing at the design boundary rather than layering casts over an unclear contract.
- Run the focused rule tests first, then the full test suite: `python -m pytest`. Run `python -m mypy --strict` when available. Run under the declared Python floor (currently Python 3.14+) before claiming version compatibility.
- If a tool is unavailable, state that it was not run; do not imply a passing result. Do not relax the Python version floor merely to accommodate an older local runner.
- For changes to exact arithmetic, independently check representative identities with direct evaluation and include boundary/counterexample tests.
- Keep commits coherent and bisectable. Do not amend or force-push shared history; use append-only commits. Do not touch unrelated branches or merge into main unless explicitly requested.
- Work on the requested feature branch. Before publishing, verify the diff against its actual base and ensure the tests/gates relevant to the change pass.
- Do the commissioned work rather than substituting a status memo for implementation. Report what changed, what was tested, and what remains unverified precisely.

## Documentation ownership

- `consult.md` is the accumulated research conversation/work order and source context.
- `docs/rewrite-catalogue.md` is the canonical rule concordance and current implementation-status register.
- `docs/architecture.md` owns the architecture/search contracts.
- `docs/integration.md` owns the caller boundary with gorith.
- `src/gorith_rex/default-costs.toml` owns the provisional packaged cost values.

When in doubt, update the one document that owns the fact; do not create a second catalogue or duplicate a cost table in prose.
