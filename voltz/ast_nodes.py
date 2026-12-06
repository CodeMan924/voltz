"""Abstract syntax tree node definitions.

Every node carries the source position of its first token so the interpreter
can point at the right place when something goes wrong.
"""

from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class Literal:
    value: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class StringExpr:
    """A string that may contain interpolated ``${expr}`` parts."""

    parts: list[object]  # str | expression node
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class ArrayLit:
    items: list[object]
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class MapLit:
    pairs: list[tuple[object, object]]
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Variable:
    name: str
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Assign:
    target: object
    op: str
    value: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Binary:
    op: str
    left: object
    right: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Logical:
    op: str
    left: object
    right: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Unary:
    op: str
    operand: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Ternary:
    test: object
    then_branch: object
    else_branch: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Call:
    callee: object
    args: list[object]
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class GetIndex:
    obj: object
    index: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class GetProperty:
    obj: object
    name: str
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Function:
    params: list[str]
    body: "Block"
    name: str | None = None
    line: int = 0
    col: int = 0


# ---------------------------------------------------------------------------
# Statements
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class ExprStmt:
    expr: object
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Let:
    name: str
    value: object
    const: bool = False
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Block:
    statements: list[object]
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class If:
    test: object
    then_branch: Block
    else_branch: "Block | If | None" = None
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class While:
    test: object
    body: Block
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class For:
    variable: str
    iterable: object
    body: Block
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Break:
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Continue:
    line: int = 0
    col: int = 0


@dataclass(slots=True)
class Return:
    value: object
    line: int = 0
    col: int = 0
