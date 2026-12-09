"""Expression construction, traversal, replacement, rendering, and size."""
from __future__ import annotations

from collections.abc import Iterator, Sequence

from .domain import (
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
    if not isinstance(replacement, (IntegerLiteral, TriangularNumber, DotProduct, VectorSum, Sum, Difference, Product, ExactQuotient, Power)):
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


def render(expression: Expression) -> str:
    """Render a compact, structurally faithful arithmetic expression."""
    if isinstance(expression, IntegerLiteral):
        return str(expression.value)
    if isinstance(expression, TriangularNumber):
        return f"T_{expression.index}"
    if isinstance(expression, DotProduct):
        left_vector, right_vector = expression.aligned_vectors
        return f"{render_vector(left_vector)} · {render_vector(right_vector)}"
    if isinstance(expression, VectorSum):
        return render_problem(expression)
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
    if isinstance(expression, (Sum, Difference, VectorSum)) and parent in {
        "sum", "product", "power", "quotient", "difference-right",
    }:
        return f"({rendered})"
    if isinstance(expression, Difference) and parent == "difference-left":
        return f"({rendered})"
    if isinstance(expression, DotProduct) and parent in {"product", "power"}:
        return f"({rendered})"
    if parent == "power" and isinstance(expression, (Product, ExactQuotient, Power)):
        return f"({rendered})"
    if parent == "power" and isinstance(expression, IntegerLiteral) and expression.value < 0:
        return f"({rendered})"
    return rendered


def _validate_path(path: ExpressionPath) -> None:
    if not isinstance(path, tuple) or any(type(index) is not int or index < 0 for index in path):
        raise ValueError("expression path must contain non-negative integer indices")


def _vector_node_count(vector: VectorExpression) -> int:
    """Count the vector constructor, its retained components, and affine wrapper."""
    wrapper = 1 if isinstance(vector, ShiftedVector) else 0
    return 1 + wrapper + len(vector.components)
