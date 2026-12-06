"""The Voltz lexer: source text in, tokens out.

Hand-written on purpose - there is no parser or lexer generator anywhere in
this project.
"""

from __future__ import annotations

from .errors import VoltzError
from .tokens import (
    KEYWORDS,
    MULTI_CHAR_OPERATORS,
    SINGLE_CHAR_OPERATORS,
    Token,
)


class Lexer:
    def __init__(self, source: str, filename: str = "<input>") -> None:
        self.source = source
        self.filename = filename
        self.pos = 0
        self.line = 1
        self.col = 1

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def scan(self) -> list[Token]:
        tokens: list[Token] = []
        while True:
            self._skip_ignored()
            if self._at_end():
                break
            tokens.append(self._scan_token())
        tokens.append(Token("EOF", "", None, self.line, self.col))
        return tokens

    # ------------------------------------------------------------------
    # Cursor helpers
    # ------------------------------------------------------------------
    def _at_end(self) -> bool:
        return self.pos >= len(self.source)

    def _peek(self, offset: int = 0) -> str:
        index = self.pos + offset
        return self.source[index] if index < len(self.source) else "\0"

    def _advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def _error(self, message: str, line: int, col: int, hint: str | None = None):
        raise VoltzError(
            message,
            kind="SyntaxError",
            filename=self.filename,
            source=self.source,
            line=line,
            col=col,
            hint=hint,
        )

    # ------------------------------------------------------------------
    # Whitespace and comments
    # ------------------------------------------------------------------
    def _skip_ignored(self) -> None:
        while not self._at_end():
            ch = self._peek()
            if ch in " \t\r\n":
                self._advance()
            elif ch == "/" and self._peek(1) == "/":
                self._skip_line_comment()
            elif ch == "#":
                self._skip_line_comment()
            elif ch == "/" and self._peek(1) == "*":
                self._skip_block_comment()
            else:
                return

    def _skip_line_comment(self) -> None:
        while not self._at_end() and self._peek() != "\n":
            self._advance()

    def _skip_block_comment(self) -> None:
        line, col = self.line, self.col
        self._advance()  # /
        self._advance()  # *
        while not self._at_end():
            if self._peek() == "*" and self._peek(1) == "/":
                self._advance()
                self._advance()
                return
            self._advance()
        self._error("Unterminated block comment", line, col, "Add '*/' to close it.")

    # ------------------------------------------------------------------
    # Token scanners
    # ------------------------------------------------------------------
    def _scan_token(self) -> Token:
        line, col = self.line, self.col
        ch = self._peek()

        if ch.isdigit():
            return self._scan_number()
        if ch in "\"'":
            return self._scan_string()
        if ch.isalpha() or ch == "_":
            return self._scan_identifier()
        return self._scan_operator()

    def _scan_number(self) -> Token:
        line, col = self.line, self.col
        raw: list[str] = []

        while self._peek().isdigit() or self._peek() == "_":
            raw.append(self._advance())

        is_float = False

        if self._peek() == "." and self._peek(1).isdigit():
            is_float = True
            raw.append(self._advance())
            while self._peek().isdigit() or self._peek() == "_":
                raw.append(self._advance())

        if self._peek() in "eE":
            lookahead = 1
            if self._peek(1) in ("+", "-"):
                lookahead = 2
            if self._peek(lookahead).isdigit():
                is_float = True
                for _ in range(lookahead):
                    raw.append(self._advance())
                while self._peek().isdigit() or self._peek() == "_":
                    raw.append(self._advance())

        text = "".join(raw).replace("_", "")
        try:
            literal: object = float(text) if is_float else int(text, 10)
        except ValueError:  # pragma: no cover - defensive
            self._error(f"Invalid number literal '{text}'", line, col)

        return Token("NUMBER", text, literal, line, col)

    def _scan_string(self) -> Token:
        line, col = self.line, self.col
        quote = self._advance()
        chars: list[str] = []

        while not self._at_end() and self._peek() != quote:
            ch = self._advance()
            if ch == "\\" and not self._at_end():
                chars.append(ch)
                chars.append(self._advance())
                continue

            if ch == "$" and self._peek() == "{":
                chars.append(ch)
                chars.append(self._advance())  # consume '{'
                depth = 1
                inner_quote: str | None = None
                while not self._at_end() and depth > 0:
                    current = self._advance()
                    chars.append(current)
                    if inner_quote is not None:
                        if current == "\\" and not self._at_end():
                            chars.append(self._advance())
                        elif current == inner_quote:
                            inner_quote = None
                    elif current in "\"'":
                        inner_quote = current
                    elif current == "{":
                        depth += 1
                    elif current == "}":
                        depth -= 1
                if depth > 0:
                    self._error(
                        "Unclosed interpolation in string",
                        line,
                        col,
                        "Add a matching '}'.",
                    )
                continue

            chars.append(ch)

        if self._at_end():
            self._error(
                "Unterminated string",
                line,
                col,
                f"Add a closing {quote} quote.",
            )

        self._advance()  # closing quote
        text = "".join(chars)
        return Token("STRING", text, text, line, col)

    def _scan_identifier(self) -> Token:
        line, col = self.line, self.col
        chars: list[str] = []
        while True:
            ch = self._peek()
            if ch.isalnum() or ch == "_":
                chars.append(self._advance())
            else:
                break
        text = "".join(chars)
        token_type = text if text in KEYWORDS else "IDENT"
        return Token(token_type, text, text, line, col)

    def _scan_operator(self) -> Token:
        line, col = self.line, self.col
        for operator in MULTI_CHAR_OPERATORS:
            if self.source.startswith(operator, self.pos):
                for _ in operator:
                    self._advance()
                return Token(operator, operator, operator, line, col)

        ch = self._peek()
        if ch in SINGLE_CHAR_OPERATORS:
            self._advance()
            return Token(ch, ch, ch, line, col)

        self._error(
            f"Unexpected character {ch!r}",
            line,
            col,
            "Remove it or escape it inside a string.",
        )
        raise AssertionError("unreachable")
