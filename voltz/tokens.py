"""Token definitions shared by the lexer and the parser."""

from __future__ import annotations

from dataclasses import dataclass

KEYWORDS = {
    "let",
    "const",
    "fn",
    "return",
    "if",
    "else",
    "while",
    "for",
    "in",
    "break",
    "continue",
    "true",
    "false",
    "nil",
    "and",
    "or",
    "not",
}

# Longest operators must be matched first by the lexer.
MULTI_CHAR_OPERATORS = (
    "**",
    "==",
    "!=",
    "<=",
    ">=",
    "&&",
    "||",
    "=>",
    "+=",
    "-=",
    "*=",
    "/=",
    "%=",
)

SINGLE_CHAR_OPERATORS = set("+-*/%=<>!()[]{},;:.?")


@dataclass(slots=True)
class Token:
    """A single lexical unit.

    ``type`` is either a punctuation/operator string (for example ``"("`` or
    ``"**"``), one of ``NUMBER``/``STRING``/``IDENT``/``EOF``, or the keyword
    itself (for example ``"let"``).
    """

    type: str
    lexeme: str
    literal: object
    line: int
    col: int

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.type!r}, {self.lexeme!r}, {self.line}:{self.col})"
