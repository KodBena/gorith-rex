"""Expression construction, traversal, replacement, rendering, and size."""
from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import IntEnum

from .domain import (
    DecimalShift,
    Difference,
    DotProduct,
    ExactQuotient,
    Expression,
    IntegerLiteral,
    LinearForm,
    TriangularNumber,
    Power,
    Product,
    Sum,
    VectorSum,
    ShiftedVector,
    Vector,
    VectorExpression,
)

ExpressionPath = tuple[int, ...]


def make_sum(terms: Sequence[Expression]) -> Expression:
    """Build the smallest sum node; unlike arithmetic normalization, retain all other syntax."""
    selected = tuple(terms)
    if not selected:
        return IntegerLiteral(0)
    if len(selected) == 1:
        return selected[0]
    return Sum(selected)


def make_product(left: Expression, right: Expression) -> Expression:
    """Construct multiplication without erasing identity factors or operand order."""
    return Product(left, right)


def expression_from_linear_form(form: LinearForm) -> Expression:
    """Translate a sparse form into its original paired-vector representation."""
    return DotProduct(
        Vector.from_values(tuple(term.weight.value for term in form.terms)),
        Vector.from_values(tuple(term.coefficient.value for term in form.terms)),
    )


def children(expression: Expression) -> tuple[Expression, ...]:
    """Return immediate scalar-expression children in stable presentation order.

    DotProduct vectors are structured payloads, not scalar expression children;
    their axes and values are inspected by vector-aware rules and interpreters.
    """
    if isinstance(expression, (IntegerLiteral, TriangularNumber, DotProduct, VectorSum)):
        return ()
    if isinstance(expression, Sum):
        return expression.terms
    if isinstance(expression, Difference):
        return (expression.minuend, expression.subtrahend)
    if isinstance(expression, Product):
        return (expression.left, expression.right)
    if isinstance(expression, ExactQuotient):
        return (expression.numerator, expression.denominator)
    if isinstance(expression, DecimalShift):
        return (expression.operand,)
    if isinstance(expression, Power):
        return (expression.base,)
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")


def walk(expression: Expression, path: ExpressionPath = ()) -> Iterator[tuple[ExpressionPath, Expression]]:
    """Yield the root and every scalar-expression descendant, in deterministic preorder."""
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
    """Return a copy with exactly one scalar-expression subtree replaced (copy-on-write)."""
    if not isinstance(replacement, (IntegerLiteral, TriangularNumber, DotProduct, VectorSum, Sum, Difference, Product, ExactQuotient, DecimalShift, Power)):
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
    if isinstance(expression, DecimalShift):
        return DecimalShift(updated[0], expression.places)
    if isinstance(expression, Power):
        return Power(updated[0], expression.exponent)
    raise ValueError("a leaf expression cannot have a child path")


def node_count(expression: Expression) -> int:
    """Count syntax nodes, including each retained vector component as a node."""
    if isinstance(expression, DotProduct):
        return 1 + _vector_node_count(expression.left) + _vector_node_count(expression.right)
    if isinstance(expression, VectorSum):
        return 1 + _vector_node_count(expression.vector)
    return 1 + sum(node_count(child) for child in children(expression))


def render_vector(vector: VectorExpression) -> str:
    """Render a literal or affine-shifted vector without expanding its structure."""
    if isinstance(vector, ShiftedVector):
        base = "[" + " ".join(str(value) for value in vector.base.values) + "]"
        ones = "[" + " ".join("1" for _ in vector.base.values) + "]"
        if vector.offset >= 0:
            shift = f" + {vector.offset} × {ones}"
        else:
            shift = f" − {abs(vector.offset)} × {ones}"
        return f"({base}{shift})"
    return "[" + " ".join(str(value) for value in vector.values) + "]"


def render_problem(expression: Expression) -> str:
    """Render an original dot-product problem as two vertically aligned square-bracket rows."""
    if isinstance(expression, VectorSum):
        if isinstance(expression.vector, ShiftedVector):
            return f"Σ({render_vector(expression.vector)})"
        return " + ".join(str(value) for value in expression.vector.values)
    if isinstance(expression, DotProduct):
        left_vector, right_vector = expression.aligned_vectors
        if isinstance(left_vector, ShiftedVector) or isinstance(right_vector, ShiftedVector):
            return render_vector(left_vector) + "\n" + render_vector(right_vector)
        left = tuple(str(value) for value in left_vector.values)
        right = tuple(str(value) for value in right_vector.values)
        widths = tuple(max(len(a), len(b)) for a, b in zip(left, right))
        left_row = "[ " + "  ".join(value.rjust(width) for value, width in zip(left, widths)) + " ]"
        right_row = "[ " + "  ".join(value.rjust(width) for value, width in zip(right, widths)) + " ]"
        return left_row + "\n" + right_row
    return render(expression)


class _RenderPrecedence(IntEnum):
    """Binding strength of the scalar operation represented by rendered syntax."""

    SUM = 1
    PRODUCT = 2
    POWER = 3
    ATOM = 4


@dataclass(frozen=True, slots=True)
class _RenderedExpression:
    """Rendered syntax paired with its actual scalar binding strength."""

    text: str
    precedence: _RenderPrecedence


def render(expression: Expression) -> str:
    """Render a compact, structurally faithful arithmetic expression."""
    return _render_expression(expression).text


def _render_expression(expression: Expression) -> _RenderedExpression:
    if isinstance(expression, IntegerLiteral):
        return _RenderedExpression(str(expression.value), _RenderPrecedence.ATOM)
    if isinstance(expression, TriangularNumber):
        return _RenderedExpression(f"T_{expression.index}", _RenderPrecedence.ATOM)
    if isinstance(expression, DotProduct):
        left_vector, right_vector = expression.aligned_vectors
        return _RenderedExpression(
            f"{render_vector(left_vector)} · {render_vector(right_vector)}",
            _RenderPrecedence.PRODUCT,
        )
    if isinstance(expression, VectorSum):
        precedence = (
            _RenderPrecedence.ATOM
            if isinstance(expression.vector, ShiftedVector)
            or len(expression.vector.components) == 1
            else _RenderPrecedence.SUM
        )
        return _RenderedExpression(render_problem(expression), precedence)
    if isinstance(expression, Sum):
        return _RenderedExpression(
            " + ".join(_render_child(term, parent="sum") for term in expression.terms),
            _RenderPrecedence.SUM,
        )
    if isinstance(expression, Difference):
        return _RenderedExpression(
            f"{_render_child(expression.minuend, parent='difference-left')} − "
            f"{_render_child(expression.subtrahend, parent='difference-right')}",
            _RenderPrecedence.SUM,
        )
    if isinstance(expression, Product):
        return _RenderedExpression(
            f"{_render_child(expression.left, parent='product')} × "
            f"{_render_child(expression.right, parent='product')}",
            _RenderPrecedence.PRODUCT,
        )
    if isinstance(expression, ExactQuotient):
        return _RenderedExpression(
            f"({_render_child(expression.numerator, parent='quotient')}) / "
            f"({_render_child(expression.denominator, parent='quotient')})",
            _RenderPrecedence.PRODUCT,
        )
    if isinstance(expression, DecimalShift):
        return _RenderedExpression(
            f"shift10({_render_child(expression.operand, parent='shift')}, {expression.places.value:+d})",
            _RenderPrecedence.ATOM,
        )
    if isinstance(expression, Power):
        return _RenderedExpression(
            f"{_render_child(expression.base, parent='power')}^{expression.exponent}",
            _RenderPrecedence.POWER,
        )
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")


def _render_child(expression: Expression, *, parent: str) -> str:
    rendered = _render_expression(expression)
    needs_grouping = (
        rendered.precedence is _RenderPrecedence.SUM
        and parent in {"sum", "product", "power", "quotient", "difference-right"}
    )
    needs_grouping = needs_grouping or (
        isinstance(expression, Difference) and parent == "difference-left"
    )
    needs_grouping = needs_grouping or (
        isinstance(expression, DotProduct) and parent in {"product", "power"}
    )
    needs_grouping = needs_grouping or (
        parent == "power"
        and isinstance(expression, (Product, ExactQuotient, Power))
    )
    needs_grouping = needs_grouping or (
        parent == "power"
        and isinstance(expression, IntegerLiteral)
        and expression.value < 0
    )
    return f"({rendered.text})" if needs_grouping else rendered.text


def _validate_path(path: ExpressionPath) -> None:
    if not isinstance(path, tuple) or any(type(index) is not int or index < 0 for index in path):
        raise ValueError("expression path must contain non-negative integer indices")


def _vector_node_count(vector: VectorExpression) -> int:
    """Count the vector constructor, its retained components, and affine wrapper."""
    wrapper = 1 if isinstance(vector, ShiftedVector) else 0
    return 1 + wrapper + len(vector.components)
