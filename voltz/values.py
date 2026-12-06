"""Voltz runtime value types and their textual forms."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class VoltzFunction:
    """A user-defined function value."""

    name: str | None
    params: list[str]
    body: object
    closure: object
    filename: str
    source: str


@dataclass(slots=True)
class NativeFunction:
    """A function implemented in Python."""

    name: str
    func: object
    min_arity: int = 0
    max_arity: int | None = 0


def is_callable(value: object) -> bool:
    return isinstance(value, (VoltzFunction, NativeFunction))


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def type_name(value: object) -> str:
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "bool"
    if is_number(value):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "map"
    if is_callable(value):
        return "function"
    return "value"


def format_number(value: int | float) -> str:
    if isinstance(value, int):
        return str(value)
    if value != value:  # NaN
        return "nan"
    if value == float("inf"):
        return "inf"
    if value == float("-inf"):
        return "-inf"
    if value == int(value) and abs(value) < 1e16:
        return str(int(value))
    return f"{value:.15g}"


def _quote(text: str) -> str:
    out = ['"']
    for ch in text:
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\0":
            out.append("\\0")
        elif ord(ch) < 32:
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def voltz_repr(value: object) -> str:
    """Developer-facing representation: strings keep their quotes."""
    if isinstance(value, str):
        return _quote(value)
    if isinstance(value, list):
        return "[" + ", ".join(voltz_repr(item) for item in value) + "]"
    if isinstance(value, dict):
        pairs = ", ".join(
            f"{voltz_repr(key)}: {voltz_repr(item)}" for key, item in value.items()
        )
        return "{" + pairs + "}"
    return voltz_str(value)


def voltz_str(value: object) -> str:
    """User-facing representation: strings print without quotes."""
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if is_number(value):
        return format_number(value)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "[" + ", ".join(voltz_repr(item) for item in value) + "]"
    if isinstance(value, dict):
        pairs = ", ".join(
            f"{voltz_repr(key)}: {voltz_repr(item)}" for key, item in value.items()
        )
        return "{" + pairs + "}"
    if isinstance(value, VoltzFunction):
        return f"<fn {value.name}>" if value.name else "<fn>"
    if isinstance(value, NativeFunction):
        return f"<native fn {value.name}>"
    return repr(value)


def is_truthy(value: object) -> bool:
    """Only ``nil`` and ``false`` are falsy - 0 and "" are truthy."""
    return not (value is None or value is False)


def equals(left: object, right: object) -> bool:
    if is_number(left) and is_number(right):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(
            equals(a, b) for a, b in zip(left, right)
        )
    if isinstance(left, dict):
        if left.keys() != right.keys():
            return False
        return all(equals(left[key], right[key]) for key in left)
    if isinstance(left, (str, bool, type(None))):
        return left == right
    return left is right
