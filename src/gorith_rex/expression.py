"""Expression construction, traversal, replacement, rendering, and size."""
from __future__ import annotations

from collections.abc import Iterator, Sequence

from .domain import (
    Difference,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    LinearForm,
    Power,
    Product,
    Sum,
)

ExpressionPath = tuple[int, ...]


def make_sum(terms: Sequence[Expression]) -> Expression:
    """Build the smallest sum node that preserves all supplied summands."""
    selected = tuple(terms)
    if not selected:
        return IntegerLiteral(0)
    if len(selected) == 1:
        return selected[0]
    return Sum(selected)


def make_product(left: Expression, right: Expression) -> Expression:
    """Build a product while removing multiplicative identity operands."""
    if isinstance(left, IntegerLiteral):
        if left.value == 0:
            return left
        if left.value == 1:
            return right
    if isinstance(right, IntegerLiteral):
        if right.value == 0:
            return right
        if right.value == 1:
            return left
    return Product(left, right)


def expression_from_linear_form(form: LinearForm) -> Expression:
    """Translate a validated sparse form into the general expression language."""
    terms = tuple(
        make_product(
            IntegerLiteral(term.weight.value),
            IntegerLiteral(term.coefficient.value),
        )
        for term in form.terms
    )
    return make_sum(terms)


def children(expression: Expression) -> tuple[Expression, ...]:
    """Return immediate children in stable presentation order."""
    if isinstance(expression, IntegerLiteral):
        return ()
    if isinstance(expression, Sum):
        return expression.terms
    if isinstance(expression, Difference):
        return (expression.minuend, expression.subtrahend)
    if isinstance(expression, Product):
        return (expression.left, expression.right)
    if isinstance(expression, ExactQuotient):
        return (expression.numerator, expression.denominator)
    if isinstance(expression, Power):
        return (expression.base,)
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")


def walk(expression: Expression, path: ExpressionPath = ()) -> Iterator[tuple[ExpressionPath, Expression]]:
    """Yield the root and every descendant, in deterministic preorder."""
    yield path, expression
    for index, child in enumerate(children(expression)):
        yield from walk(child, path + (index,))


def at_path(expression: Expression, path: ExpressionPath) -> Expression:
    """Resolve a child-index path, refusing a path that does not exist."""
    _validate_path(path)
    current = expression
    for index in path:
        current_children = children(current)
        if index < 0 or index >= len(current_children):
            raise ValueError(f"expression path {path!r} does not exist")
        current = current_children[index]
    return current


def replace_at_path(
    expression: Expression,
    path: ExpressionPath,
    replacement: Expression,
) -> Expression:
    """Return a copy with exactly one subtree replaced (copy-on-write)."""
    if not isinstance(replacement, (IntegerLiteral, Sum, Difference, Product, ExactQuotient, Power)):
        raise TypeError("replacement must be an Expression")
    _validate_path(path)
    if not path:
        return replacement
    index, *remaining = path
    current_children = children(expression)
    if index < 0 or index >= len(current_children):
        raise ValueError(f"expression path {path!r} does not exist")
    updated = list(current_children)
    updated[index] = replace_at_path(updated[index], tuple(remaining), replacement)
    if isinstance(expression, Sum):
        return Sum(tuple(updated))
    if isinstance(expression, Difference):
        return Difference(updated[0], updated[1])
    if isinstance(expression, Product):
        return Product(updated[0], updated[1])
    if isinstance(expression, ExactQuotient):
        return ExactQuotient(updated[0], updated[1])
    if isinstance(expression, Power):
        return Power(updated[0], expression.exponent)
    raise ValueError("an integer literal cannot have a child path")


def node_count(expression: Expression) -> int:
    """Count the full expression tree, including literal leaves."""
    return 1 + sum(node_count(child) for child in children(expression))


def render(expression: Expression) -> str:
    """Render a compact, unambiguous human-readable arithmetic expression."""
    if isinstance(expression, IntegerLiteral):
        return str(expression.value)
    if isinstance(expression, Sum):
        return " + ".join(_render_child(term, parent="sum") for term in expression.terms)
    if isinstance(expression, Difference):
        return (
            f"{_render_child(expression.minuend, parent='difference-left')} − "
            f"{_render_child(expression.subtrahend, parent='difference-right')}"
        )
    if isinstance(expression, Product):
        return (
            f"{_render_child(expression.left, parent='product')} × "
            f"{_render_child(expression.right, parent='product')}"
        )
    if isinstance(expression, ExactQuotient):
        return f"({_render_child(expression.numerator, parent='quotient')}) / ({_render_child(expression.denominator, parent='quotient')})"
    if isinstance(expression, Power):
        return f"{_render_child(expression.base, parent='power')}^{expression.exponent}"
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")


def _render_child(expression: Expression, *, parent: str) -> str:
    rendered = render(expression)
    if isinstance(expression, (Sum, Difference)) and parent in {
        "sum", "product", "power", "quotient", "difference-right",
    }:
        return f"({rendered})"
    if isinstance(expression, Difference) and parent == "difference-left":
        return f"({rendered})"
    if parent == "power" and isinstance(expression, (Product, ExactQuotient, Power)):
        return f"({rendered})"
    if parent == "power" and isinstance(expression, IntegerLiteral) and expression.value < 0:
        return f"({rendered})"
    return rendered


def _validate_path(path: ExpressionPath) -> None:
    if not isinstance(path, tuple) or any(type(index) is not int or index < 0 for index in path):
        raise ValueError("expression path must contain non-negative integer indices")
