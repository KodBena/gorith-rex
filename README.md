# gorith-rex

`gorith-rex` is an independent, typed expression-rewriting engine for human
arithmetic. It accepts a sparse positive-integer linear form (the shape of a
`gorith` MAC allocation), searches composable value-preserving rewrites, and
returns a replayable derivation plus a costed evaluation recommendation.

The repository is deliberately independent of `gorith`: it has no runtime
imports from that project, no cache/session/persistence code, and no UI
framework. A caller translates its own arithmetic input into `LinearForm` and
owns when and where to display the result.

## Install and try

The package targets Python 3.14 or newer and has no mandatory third-party
runtime dependencies.

```sh
python -m pip install -e '.[test]'
python -m pytest
python -m mypy --strict
```

A minimal use from Python:

```python
from gorith_rex import (
    LinearForm,
    default_catalogue,
    load_default_cost_profile,
    optimize_linear_form,
    render_optimization,
)

form = LinearForm.from_pairs(((3, 5), (7, 6), (10, 5)))
costs = load_default_cost_profile()
result = optimize_linear_form(form, default_catalogue(), costs)
print(render_optimization(result))
```

`src/gorith_rex/default-costs.toml` is an explicitly **provisional** relative-effort
profile. Its values are illustrative starting weights, not empirical claims
about any particular calculator. Replace it with a named profile once
exercise-derived estimates exist. A custom TOML profile can be loaded explicitly:

```python
from pathlib import Path
from gorith_rex import load_cost_profile

costs = load_cost_profile(Path("costs.toml"))
```

## Architectural contract

- Arithmetic expressions are immutable exact-integer values. The expression
  language includes sums, differences, products, exact quotients and powers;
  signed intermediate values are representable.
- A rewrite rule is an independent collaborator implementing the
  `RewriteRule` protocol. It proposes local `RuleCandidate` replacements and
  has no dependency on the optimizer.
- The rewrite boundary turns candidates into `RewriteApplication` values and
  checks that replacing the selected subtree preserves the value of the whole
  expression.
- A `RewriteCatalogue` composes rules explicitly. Extending it returns a new
  catalogue and never mutates the old one.
- The callable `Optimizer` contract separates search strategy from the domain,
  catalogue and costs. The initial bounded-Dijkstra implementation is
  replaceable without changing those collaborators; each strategy returns the
  same replayable `OptimizationResult` contract.
- Cost profiles separately price rewrite applications and primitive arithmetic
  operations. The `CostModel` protocol receives the full rewrite or operation
  context, so later calibrated models need not be limited to a flat per-rule
  price.

See [the architecture note](docs/architecture.md),
[the rule catalogue](docs/rewrite-catalogue.md), and
[the gorith integration seam](docs/integration.md).

## Search semantics

The first optimizer is bounded Dijkstra search over the directed rewrite graph.
Its objective is accumulated rewrite cost plus the primitive-operation cost of
the final expression. Search limits cap expansions, rewrite depth, expression
size, and generated applications. An incomplete search still returns the best
plan found, but identifies the limit that stopped exploration; it does not claim
a global optimum.

Every rule application is checked for exact value preservation before entering
the search. The initial expression and final plan are checked again at the plan
boundary. These are correctness guarantees; the estimated cost is a configurable
model, not a proof of human effort.

## Current scope

The first library contains global GCD extraction, local factor transposition,
equal-coefficient coalescing, minimum-baseline peeling, Abel suffix
transformation, and radix digit transposition. Other rules in `consult.md` are
candidates for subsequent independent additions, not silently assumed to be
implemented or proven by their presence in the consult.
