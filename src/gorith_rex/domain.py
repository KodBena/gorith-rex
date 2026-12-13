"""Initial arithmetic syntax and validated values for exact integer computation.

The expression constructors form the syntax.  ``fold_expression`` is its
catamorphism: independent algebras can interpret the same preserved syntax as
an integer, a cost, a rendering, or another derived view.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, TypeAlias, TypeVar, cast

from .decimal_shift import DecimalShiftPlaces, DecimalShiftTrace


def _value_cache() -> int | None:
    """Declare a lazily filled exact-integer-value slot, excluded from init, repr and equality.

    Nodes are immutable, so a node's integer value is a pure function of its
    fields.  It is cached on the node itself; rewriting one subtree shares the
    unchanged siblings, which therefore keep their cached values.  Typed as the
    slot's own type, as ``dataclasses.field`` types its default.
    """
    return field(default=None, init=False, repr=False, compare=False)


@dataclass(frozen=True, slots=True, order=True)
class PositiveInteger:
    """A strictly positive integer; booleans are not integers at this boundary."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or self.value <= 0:
            raise ValueError("positive integer values must be strictly positive integers")


@dataclass(frozen=True, slots=True, order=True)
class AxisId:
    """Stable identity of one paired coordinate, independent of vector order."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int or self.value < 0:
            raise ValueError("axis identity must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class VectorComponent:
    """One exact integer value attached to a stable vector axis."""

    axis: AxisId
    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.axis, AxisId):
            raise TypeError("vector component axis must be an AxisId")
        if type(self.value) is not int:
            raise TypeError("vector component value must be an integer")


@dataclass(frozen=True, slots=True)
class Vector:
    """An ordered, non-empty vector whose components retain their axis identities."""

    components: tuple[VectorComponent, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.components, tuple) or not self.components:
            raise ValueError("a vector requires a non-empty immutable component tuple")
        if any(not isinstance(component, VectorComponent) for component in self.components):
            raise TypeError("vectors contain only VectorComponent values")
        axes = tuple(component.axis for component in self.components)
        if len(set(axes)) != len(axes):
            raise ValueError("vector axis identities must be unique")

    @classmethod
    def from_values(cls, values: tuple[int, ...]) -> Vector:
        """Create a vector whose initial axis identities are its source positions."""
        if not isinstance(values, tuple) or not values:
            raise ValueError("vector values must be a non-empty tuple")
        return cls(tuple(
            VectorComponent(AxisId(index), value)
            for index, value in enumerate(values)
        ))

    @property
    def axes(self) -> tuple[AxisId, ...]:
        return tuple(component.axis for component in self.components)

    @property
    def values(self) -> tuple[int, ...]:
        return tuple(component.value for component in self.components)

    def value_at(self, axis: AxisId) -> int:
        for component in self.components:
            if component.axis == axis:
                return component.value
        raise KeyError(f"axis {axis.value} is not present in this vector")

    def with_value(self, axis: AxisId, value: int) -> Vector:
        """Return a vector with one component changed and all axis identities retained."""
        if type(value) is not int:
            raise TypeError("vector component value must be an integer")
        found = False
        updated: list[VectorComponent] = []
        for component in self.components:
            if component.axis == axis:
                updated.append(VectorComponent(axis, value))
                found = True
            else:
                updated.append(component)
        if not found:
            raise KeyError(f"axis {axis.value} is not present in this vector")
        return Vector(tuple(updated))

    def select(self, axes: tuple[AxisId, ...]) -> Vector:
        """Select a non-empty ordered block without renumbering its original axes."""
        if not isinstance(axes, tuple) or not axes:
            raise ValueError("vector selection requires a non-empty axis tuple")
        by_axis = {component.axis: component for component in self.components}
        try:
            return Vector(tuple(by_axis[axis] for axis in axes))
        except KeyError as exc:
            raise ValueError(f"selected axis {exc.args[0].value} is not present") from exc


@dataclass(frozen=True, slots=True)
class ShiftedVector:
    """A vector expression adding one exact integer offset to every base component."""

    base: Vector
    offset: int

    def __post_init__(self) -> None:
        if not isinstance(self.base, Vector):
            raise TypeError("shifted-vector base must be a Vector")
        if type(self.offset) is not int:
            raise TypeError("shifted-vector offset must be an integer")

    @property
    def components(self) -> tuple[VectorComponent, ...]:
        return tuple(
            VectorComponent(component.axis, component.value + self.offset)
            for component in self.base.components
        )

    @property
    def axes(self) -> tuple[AxisId, ...]:
        return self.base.axes

    @property
    def values(self) -> tuple[int, ...]:
        return tuple(component.value + self.offset for component in self.base.components)

    def value_at(self, axis: AxisId) -> int:
        return self.base.value_at(axis) + self.offset

    def with_value(self, axis: AxisId, value: int) -> ShiftedVector:
        """Change one effective component while retaining the shared offset form."""
        if type(value) is not int:
            raise TypeError("vector component value must be an integer")
        return ShiftedVector(self.base.with_value(axis, value - self.offset), self.offset)

    def select(self, axes: tuple[AxisId, ...]) -> ShiftedVector:
        return ShiftedVector(self.base.select(axes), self.offset)


VectorExpression: TypeAlias = Vector | ShiftedVector


@dataclass(frozen=True, slots=True)
class LinearTerm:
    """One positive weight/coefficient pair in a sparse linear form."""

    weight: PositiveInteger
    coefficient: PositiveInteger

    def __post_init__(self) -> None:
        if not isinstance(self.weight, PositiveInteger):
            raise TypeError("linear-term weight must be a PositiveInteger")
        if not isinstance(self.coefficient, PositiveInteger):
            raise TypeError("linear-term coefficient must be a PositiveInteger")


@dataclass(frozen=True, slots=True)
class LinearForm:
    """A non-empty sparse positive integer linear form with unique ordered weights."""

    terms: tuple[LinearTerm, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.terms, tuple) or not self.terms:
            raise ValueError("a linear form requires a non-empty tuple of terms")
        if any(not isinstance(term, LinearTerm) for term in self.terms):
            raise TypeError("linear forms contain only LinearTerm values")
        if any(
            left.weight.value >= right.weight.value
            for left, right in zip(self.terms, self.terms[1:])
        ):
            raise ValueError("linear-form weights must be strictly increasing")

    @classmethod
    def from_pairs(cls, pairs: tuple[tuple[int, int], ...]) -> LinearForm:
        """Translate primitive pairs through the validated domain constructors."""
        return cls(tuple(
            LinearTerm(PositiveInteger(weight), PositiveInteger(coefficient))
            for weight, coefficient in pairs
        ))

    @property
    def value(self) -> int:
        return sum(
            term.weight.value * term.coefficient.value
            for term in self.terms
        )


@dataclass(frozen=True, slots=True)
class IntegerLiteral:
    """An exact signed integer literal in an arithmetic expression."""

    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("integer literals require an int, not a bool or numeric proxy")


@dataclass(frozen=True, slots=True)
class TriangularNumber:
    """The n-th triangular number, retained as a named memorized integer family."""

    index: int

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        if type(self.index) is not int or self.index < 0:
            raise ValueError("triangular-number index must be a non-negative integer")

    @property
    def value(self) -> int:
        """Return T_n = n(n + 1)/2 exactly."""
        return self.index * (self.index + 1) // 2


@dataclass(frozen=True, slots=True)
class DotProduct:
    """A scalar product retaining vector expressions and their paired axis identities."""

    left: VectorExpression
    right: VectorExpression

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        if not isinstance(self.left, (Vector, ShiftedVector)) or not isinstance(self.right, (Vector, ShiftedVector)):
            raise TypeError("dot-product operands must be Vector or ShiftedVector values")
        if set(self.left.axes) != set(self.right.axes):
            raise ValueError("dot-product vectors must contain exactly the same axis identities")

    @property
    def aligned_vectors(self) -> tuple[VectorExpression, VectorExpression]:
        """Return both operands in the left vector's axis order.

        This is the canonical presentation order for a dot product.  Consumers
        must use it instead of independently traversing the vectors' storage
        tuples, which may have different orders while denoting the same pairing.
        """
        return self.left, self.right.select(self.left.axes)

    @property
    def axis_pairs(self) -> tuple[tuple[AxisId, int, int], ...]:
        """Paired factors in left-vector presentation order, retaining axis provenance."""
        right_values = {component.axis: component.value for component in self.right.components}
        return tuple(
            (component.axis, component.value, right_values[component.axis])
            for component in self.left.components
        )


@dataclass(frozen=True, slots=True)
class VectorSum:
    """The explicit sum of a vector's components, retaining its vector syntax."""

    vector: VectorExpression

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        if not isinstance(self.vector, (Vector, ShiftedVector)):
            raise TypeError("vector sum requires a Vector or ShiftedVector")


@dataclass(frozen=True, slots=True)
class Sum:
    """A sum of at least two expressions; operand order is part of the syntax."""

    terms: tuple[Expression, ...]

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        if not isinstance(self.terms, tuple) or len(self.terms) < 2:
            raise ValueError("a Sum requires at least two expression terms")
        if any(not isinstance(term, EXPRESSION_TYPES) for term in self.terms):
            raise TypeError("Sum terms must be arithmetic expressions")


@dataclass(frozen=True, slots=True)
class Difference:
    """Exact subtraction; negative intermediate values are permitted."""

    minuend: Expression
    subtrahend: Expression

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        _require_expressions((self.minuend, self.subtrahend))


@dataclass(frozen=True, slots=True)
class Product:
    """A displayed multiplication; operand order and identity factors are retained."""

    left: Expression
    right: Expression

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        _require_expressions((self.left, self.right))


@dataclass(frozen=True, slots=True)
class ExactQuotient:
    """Integer division whose denominator is non-zero and divides exactly."""

    numerator: Expression
    denominator: Expression

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        _require_expressions((self.numerator, self.denominator))
        numerator = expression_value(self.numerator)
        denominator = expression_value(self.denominator)
        if denominator == 0:
            raise ValueError("exact quotient denominator must not be zero")
        if numerator % denominator != 0:
            raise ValueError("exact quotient numerator must be divisible by denominator")


@dataclass(frozen=True, slots=True)
class DecimalShift:
    """Shift the exact integer value of an operand by a signed decimal-place count."""

    operand: Expression
    places: DecimalShiftPlaces

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        _require_expressions((self.operand,))
        if not isinstance(self.places, DecimalShiftPlaces):
            raise TypeError("decimal shift expression requires DecimalShiftPlaces")
        DecimalShiftTrace.from_operands(expression_value(self.operand), self.places)


@dataclass(frozen=True, slots=True)
class Power:
    """An integer power with a non-negative, explicit exponent."""

    base: Expression
    exponent: int

    _value: int | None = _value_cache()

    def __post_init__(self) -> None:
        _require_expressions((self.base,))
        if type(self.exponent) is not int or self.exponent < 0:
            raise ValueError("power exponent must be a non-negative integer")
        if self.exponent == 0 and expression_value(self.base) == 0:
            raise ValueError("zero to the zero power is not defined in this expression language")


Expression: TypeAlias = (
    IntegerLiteral | TriangularNumber | DotProduct | VectorSum | Sum | Difference | Product | ExactQuotient | DecimalShift | Power
)
EXPRESSION_TYPES = (
    IntegerLiteral, TriangularNumber, DotProduct, VectorSum, Sum, Difference, Product, ExactQuotient, DecimalShift, Power,
)
T = TypeVar("T")


class ExpressionAlgebra(Protocol[T]):
    """An interpretation of every constructor in the arithmetic syntax."""

    def integer(self, value: int) -> T: ...
    def triangular_number(self, index: int) -> T: ...
    def dot_product(self, left: VectorExpression, right: VectorExpression) -> T: ...
    def vector_sum(self, vector: VectorExpression) -> T: ...
    def sum(self, terms: tuple[T, ...]) -> T: ...
    def difference(self, minuend: T, subtrahend: T) -> T: ...
    def product(self, left: T, right: T) -> T: ...
    def exact_quotient(self, numerator: T, denominator: T) -> T: ...
    def decimal_shift(self, operand: T, places: DecimalShiftPlaces) -> T: ...
    def power(self, base: T, exponent: int) -> T: ...


class ExpressionMemo(Protocol[T]):
    """Recalls and records a fold result for a compound node (never for a literal).

    ``recall`` returns ``None`` when nothing is recorded, so a memo is only for
    algebras whose results are never ``None``.
    """

    def recall(self, expression: Expression) -> T | None: ...
    def remember(self, expression: Expression, result: T) -> None: ...


def fold_expression(
    expression: Expression,
    algebra: ExpressionAlgebra[T],
    memo: ExpressionMemo[T] | None = None,
) -> T:
    """Interpret the initial expression algebra with a caller-provided algebra.

    A memo, when given, short-circuits compound nodes whose result it already
    holds and records the ones computed here; it must be a pure function of the
    node for the given algebra.
    """
    if isinstance(expression, IntegerLiteral):
        return algebra.integer(expression.value)
    if memo is not None:
        recalled = memo.recall(expression)
        if recalled is not None:
            return recalled
        computed = _fold_compound(expression, algebra, memo)
        memo.remember(expression, computed)
        return computed
    return _fold_compound(expression, algebra, None)


def _fold_compound(
    expression: Expression,
    algebra: ExpressionAlgebra[T],
    memo: ExpressionMemo[T] | None,
) -> T:
    if isinstance(expression, TriangularNumber):
        return algebra.triangular_number(expression.index)
    if isinstance(expression, DotProduct):
        return algebra.dot_product(expression.left, expression.right)
    if isinstance(expression, VectorSum):
        return algebra.vector_sum(expression.vector)
    if isinstance(expression, Sum):
        return algebra.sum(tuple(fold_expression(term, algebra, memo) for term in expression.terms))
    if isinstance(expression, Difference):
        return algebra.difference(
            fold_expression(expression.minuend, algebra, memo),
            fold_expression(expression.subtrahend, algebra, memo),
        )
    if isinstance(expression, Product):
        return algebra.product(
            fold_expression(expression.left, algebra, memo),
            fold_expression(expression.right, algebra, memo),
        )
    if isinstance(expression, ExactQuotient):
        return algebra.exact_quotient(
            fold_expression(expression.numerator, algebra, memo),
            fold_expression(expression.denominator, algebra, memo),
        )
    if isinstance(expression, DecimalShift):
        return algebra.decimal_shift(
            fold_expression(expression.operand, algebra, memo),
            expression.places,
        )
    if isinstance(expression, Power):
        return algebra.power(fold_expression(expression.base, algebra, memo), expression.exponent)
    raise TypeError(f"unsupported expression type: {type(expression).__name__}")


class VectorExpressionAlgebra(Protocol[T]):
    """An interpretation of the vector constructors and their stable axes."""

    def vector(self, components: tuple[VectorComponent, ...]) -> T: ...
    def shift(self, base: T, offset: int) -> T: ...


def fold_vector_expression(
    expression: VectorExpression,
    algebra: VectorExpressionAlgebra[T],
) -> T:
    """Interpret vector syntax while preserving axis-bearing component payloads."""
    if isinstance(expression, Vector):
        return algebra.vector(expression.components)
    if isinstance(expression, ShiftedVector):
        return algebra.shift(fold_vector_expression(expression.base, algebra), expression.offset)
    raise TypeError(f"unsupported vector expression type: {type(expression).__name__}")


class _IntegerAlgebra(ExpressionAlgebra[int]):
    def integer(self, value: int) -> int:
        return value

    def triangular_number(self, index: int) -> int:
        return index * (index + 1) // 2

    def dot_product(self, left: VectorExpression, right: VectorExpression) -> int:
        return sum(left_value * right_value for _, left_value, right_value in DotProduct(left, right).axis_pairs)

    def vector_sum(self, vector: VectorExpression) -> int:
        return sum(vector.values)

    def sum(self, terms: tuple[int, ...]) -> int:
        return sum(terms)

    def difference(self, minuend: int, subtrahend: int) -> int:
        return minuend - subtrahend

    def product(self, left: int, right: int) -> int:
        return left * right

    def exact_quotient(self, numerator: int, denominator: int) -> int:
        if denominator == 0 or numerator % denominator != 0:
            raise ValueError("expression contains an invalid exact quotient")
        return numerator // denominator

    def decimal_shift(self, operand: int, places: DecimalShiftPlaces) -> int:
        return DecimalShiftTrace.from_operands(operand, places).result

    def power(self, base: int, exponent: int) -> int:
        # Power nodes validate non-negative integer exponents; the builtin
        # operation is therefore an exact int even on stubs with a broad return.
        return cast(int, base ** exponent)


def _require_expressions(values: tuple[object, ...]) -> None:
    if any(not isinstance(value, EXPRESSION_TYPES) for value in values):
        raise TypeError("arithmetic operands must be Expression values")


class _NodeValueMemo(ExpressionMemo[int]):
    """Stateless adapter over each compound node's own ``_value`` slot."""

    def recall(self, expression: Expression) -> int | None:
        # ``getattr`` keeps an unsupported operand reaching the fold's own TypeError.
        recorded: int | None = getattr(expression, "_value", None)
        return recorded

    def remember(self, expression: Expression, result: int) -> None:
        object.__setattr__(expression, "_value", result)


_NODE_VALUES: ExpressionMemo[int] = _NodeValueMemo()


def expression_value(expression: Expression) -> int:
    """Interpret the syntax as an exact, arbitrary-precision integer."""
    return fold_expression(expression, _IntegerAlgebra(), _NODE_VALUES)
