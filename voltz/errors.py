"""Source-aware error values and their terminal formatting."""

from __future__ import annotations

from dataclasses import dataclass

from . import style


@dataclass(slots=True)
class Frame:
    """One entry in a runtime call stack."""

    name: str
    filename: str
    line: int


class VoltzError(Exception):
    """A syntax or runtime error with enough context to print a source snippet."""

    def __init__(
        self,
        message: str,
        *,
        kind: str = "SyntaxError",
        filename: str = "<input>",
        source: str = "",
        line: int | None = None,
        col: int | None = None,
        hint: str | None = None,
        stack: list[Frame] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.filename = filename
        self.source = source
        self.line = line
        self.col = col
        self.hint = hint
        self.stack = stack or []

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message


def format_error(err: VoltzError, color: bool = False) -> str:
    """Render *err* as a multi-line, compiler-style diagnostic."""
    out: list[str] = []
    out.append(
        f"{style.red(err.kind + ':', color)} {style.bold(err.message, color)}"
    )

    if err.line is not None:
        location = f"{err.filename}:{err.line}"
        if err.col is not None:
            location += f":{err.col}"
        out.append(f"  {style.cyan('-->', color)} {location}")

        lines = err.source.splitlines()
        index = err.line - 1
        if 0 <= index < len(lines):
            text = lines[index]
            number = str(err.line)
            pad = " " * len(number)
            out.append(f" {pad} {style.grey('|', color)}")
            out.append(f" {number} {style.grey('|', color)} {text}")
            if err.col is not None:
                caret = " " * max(0, err.col - 1)
                out.append(
                    f" {pad} {style.grey('|', color)} {caret}{style.red('^', color)}"
                )

    if err.hint:
        out.append(f"  {style.yellow('hint:', color)} {err.hint}")

    if err.stack:
        out.append(f"  {style.yellow('stack trace:', color)}")
        for frame in reversed(err.stack):
            name = frame.name or "<anonymous>"
            out.append(
                f"    {style.grey('at', color)} {name} "
                f"({frame.filename}:{frame.line})"
            )

    return "\n".join(out)
