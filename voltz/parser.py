"""Recursive-descent parser for Voltz.

The grammar is deliberately small and regular:

    program     := statement* EOF
    statement   := let | const | fn-decl | if | while | for | return
                 | break | continue | block | expression ";"
    expression  := assignment
    assignment  := ternary ( ("=" | "+=" | ...) assignment )?
    ternary     := logic-or ( "?" expression ":" assignment )?
    logic-or    := logic-and ( ("||" | "or") logic-and )*
    ...
"""

from __future__ import annotations

from . import ast_nodes as ast
from .errors import VoltzError
from .lexer import Lexer
from .tokens import Token

_SIMPLE_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "0": "\0",
    "b": "\b",
    "f": "\f",
    "v": "\v",
    "a": "\a",
    "\\": "\\",
    '"': '"',
    "'": "'",
    "$": "$",
}

_HEX_DIGITS = set("0123456789abcdefABCDEF")


class Parser:
    def __init__(self, source: str, filename: str = "<input>") -> None:
        self.source = source
        self.filename = filename
        self.tokens = Lexer(source, filename).scan()
        self.pos = 0
        self.loop_depth = 0
        self.fn_depth = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def parse(self) -> ast.Block:
        statements: list[ast.Block] = []
        while not self._check("EOF"):
            statements.append(self._statement())
        return ast.Block(statements, 1, 1)

    def parse_expression(self):
        expression = self._expression()
        if not self._check("EOF"):
            self._error(self._peek(), "Unexpected token after expression")
        return expression

    # ------------------------------------------------------------------
    # Token helpers
    # ------------------------------------------------------------------
    def _peek(self, offset: int = 0) -> Token:
        index = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[index]

    def _check(self, *types: str) -> bool:
        return self._peek().type in types

    def _match(self, *types: str) -> bool:
        if self._check(*types):
            self._advance()
            return True
        return False

    def _advance(self) -> Token:
        token = self._peek()
        if token.type != "EOF":
            self.pos += 1
        return token

    def _consume(self, token_type: str, message: str) -> Token:
        if self._check(token_type):
            return self._advance()
        self._error(self._peek(), message)
        raise AssertionError("unreachable")

    def _error(self, token: Token, message: str, hint: str | None = None):
        raise VoltzError(
            message,
            kind="SyntaxError",
            filename=self.filename,
            source=self.source,
            line=token.line,
            col=token.col,
            hint=hint,
        )

    def _end_statement(self, what: str = "statement") -> None:
        if self._match(";"):
            return
        if self._check("}", "EOF"):
            return
        self._error(self._peek(), f"Expected ';' after {what}")

    # ------------------------------------------------------------------
    # Statements
    # ------------------------------------------------------------------
    def _statement(self):
        token = self._peek()

        if token.type in ("let", "const"):
            return self._var_declaration()
        if token.type == "fn" and self._is_function_declaration():
            return self._function_declaration()
        if token.type == "return":
            return self._return_statement()
        if token.type == "if":
            return self._if_statement()
        if token.type == "while":
            return self._while_statement()
        if token.type == "for":
            return self._for_statement()
        if token.type == "break":
            self._advance()
            if self.loop_depth == 0:
                self._error(token, "'break' can only be used inside a loop")
            self._end_statement("'break'")
            return ast.Break(token.line, token.col)
        if token.type == "continue":
            self._advance()
            if self.loop_depth == 0:
                self._error(token, "'continue' can only be used inside a loop")
            self._end_statement("'continue'")
            return ast.Continue(token.line, token.col)
        if token.type == "{":
            block = self._block()
            self._match(";")
            return block

        expression = self._expression()
        self._end_statement("expression")
        return ast.ExprStmt(expression, expression.line, expression.col)

    def _is_function_declaration(self) -> bool:
        return (
            self._peek().type == "fn"
            and self._peek(1).type == "IDENT"
            and self._peek(2).type == "("
        )

    def _var_declaration(self) -> ast.Let:
        keyword = self._advance()
        name = self._consume("IDENT", f"Expected a variable name after '{keyword.type}'")
        self._consume("=", f"Expected '=' after '{name.lexeme}'")
        value = self._expression()
        self._end_statement("variable declaration")
        return ast.Let(name.lexeme, value, keyword.type == "const", keyword.line, keyword.col)

    def _function_declaration(self) -> ast.Let:
        keyword = self._advance()
        name = self._consume("IDENT", "Expected a function name")
        params = self._parameters()
        body = self._function_body()
        self._match(";")
        function = ast.Function(params, body, name.lexeme, keyword.line, keyword.col)
        return ast.Let(name.lexeme, function, False, keyword.line, keyword.col)

    def _return_statement(self) -> ast.Return:
        keyword = self._advance()
        if self.fn_depth == 0:
            self._error(keyword, "'return' can only be used inside a function")
        if self._check(";", "}", "EOF"):
            value = ast.Literal(None, keyword.line, keyword.col)
        else:
            value = self._expression()
        self._end_statement("'return'")
        return ast.Return(value, keyword.line, keyword.col)

    def _if_statement(self) -> ast.If:
        keyword = self._advance()
        test = self._expression()
        then_branch = self._block()

        else_branch = None
        if self._match("else"):
            if self._check("if"):
                else_branch = self._if_statement()
            else:
                else_branch = self._block()

        self._match(";")
        return ast.If(test, then_branch, else_branch, keyword.line, keyword.col)

    def _while_statement(self) -> ast.While:
        keyword = self._advance()
        test = self._expression()
        body = self._loop_body()
        self._match(";")
        return ast.While(test, body, keyword.line, keyword.col)

    def _for_statement(self) -> ast.For:
        keyword = self._advance()
        name = self._consume("IDENT", "Expected a loop variable name")
        self._consume("in", "Expected 'in' after the loop variable")
        iterable = self._expression()
        body = self._loop_body()
        self._match(";")
        return ast.For(name.lexeme, iterable, body, keyword.line, keyword.col)

    def _loop_body(self) -> ast.Block:
        self.loop_depth += 1
        try:
            return self._block()
        finally:
            self.loop_depth -= 1

    def _block(self) -> ast.Block:
        opening = self._consume("{", "Expected '{'")
        statements = []
        while not self._check("}"):
            if self._check("EOF"):
                self._error(opening, "Unclosed block", "Add a matching '}'.")
            statements.append(self._statement())
        self._consume("}", "Expected '}' to close the block")
        return ast.Block(statements, opening.line, opening.col)

    def _parameters(self) -> list[str]:
        self._consume("(", "Expected '(' before parameters")
        params: list[str] = []
        if not self._check(")"):
            while True:
                token = self._consume("IDENT", "Expected a parameter name")
                if token.lexeme in params:
                    self._error(token, f"Duplicate parameter '{token.lexeme}'")
                params.append(token.lexeme)
                if not self._match(","):
                    break
                if self._check(")"):
                    break
        self._consume(")", "Expected ')' after parameters")
        return params

    def _function_body(self) -> ast.Block:
        if self._match("=>"):
            expression = self._expression()
            return ast.Block(
                [ast.Return(expression, expression.line, expression.col)],
                expression.line,
                expression.col,
            )

        opening = self._consume(
            "{", "Expected '{' or '=>' after the function parameters"
        )
        saved_fn = self.fn_depth
        saved_loop = self.loop_depth
        self.fn_depth += 1
        self.loop_depth = 0
        statements = []
        try:
            while not self._check("}"):
                if self._check("EOF"):
                    self._error(opening, "Unclosed function body", "Add a matching '}'.")
                statements.append(self._statement())
            self._consume("}", "Expected '}' to close the function body")
        finally:
            self.fn_depth = saved_fn
            self.loop_depth = saved_loop
        return ast.Block(statements, opening.line, opening.col)

    # ------------------------------------------------------------------
    # Expressions
    # ------------------------------------------------------------------
    def _expression(self):
        return self._assignment()

    def _assignment(self):
        expression = self._ternary()
        if self._check("=", "+=", "-=", "*=", "/=", "%="):
            operator = self._advance()
            if not isinstance(
                expression, (ast.Variable, ast.GetIndex, ast.GetProperty)
            ):
                self._error(operator, "Invalid assignment target")
            value = self._assignment()
            return ast.Assign(
                expression, operator.type, value, expression.line, expression.col
            )
        return expression

    def _ternary(self):
        expression = self._logic_or()
        if self._match("?"):
            then_branch = self._ternary()
            self._consume(":", "Expected ':' in conditional expression")
            else_branch = self._assignment()
            return ast.Ternary(
                expression, then_branch, else_branch, expression.line, expression.col
            )
        return expression

    def _logic_or(self):
        expression = self._logic_and()
        while self._match("||", "or"):
            operator = self.tokens[self.pos - 1]
            right = self._logic_and()
            expression = ast.Logical(
                operator.type, expression, right, expression.line, expression.col
            )
        return expression

    def _logic_and(self):
        expression = self._equality()
        while self._match("&&", "and"):
            operator = self.tokens[self.pos - 1]
            right = self._equality()
            expression = ast.Logical(
                operator.type, expression, right, expression.line, expression.col
            )
        return expression

    def _equality(self):
        expression = self._comparison()
        while self._match("==", "!="):
            operator = self.tokens[self.pos - 1]
            right = self._comparison()
            expression = ast.Binary(
                operator.type, expression, right, expression.line, expression.col
            )
        return expression

    def _comparison(self):
        expression = self._term()
        while self._match("<", "<=", ">", ">="):
            operator = self.tokens[self.pos - 1]
            right = self._term()
            expression = ast.Binary(
                operator.type, expression, right, expression.line, expression.col
            )
        return expression

    def _term(self):
        expression = self._factor()
        while self._match("+", "-"):
            operator = self.tokens[self.pos - 1]
            right = self._factor()
            expression = ast.Binary(
                operator.type, expression, right, expression.line, expression.col
            )
        return expression

    def _factor(self):
        expression = self._unary()
        while self._match("*", "/", "%"):
            operator = self.tokens[self.pos - 1]
            right = self._unary()
            expression = ast.Binary(
                operator.type, expression, right, expression.line, expression.col
            )
        return expression

    def _unary(self):
        if self._match("!", "not", "-"):
            operator = self.tokens[self.pos - 1]
            operand = self._unary()
            return ast.Unary(operator.type, operand, operator.line, operator.col)
        return self._power()

    def _power(self):
        expression = self._postfix()
        if self._match("**"):
            right = self._unary()
            return ast.Binary("**", expression, right, expression.line, expression.col)
        return expression

    def _postfix(self):
        expression = self._primary()

        while True:
            if self._check("("):
                opening = self._advance()
                args = []
                if not self._check(")"):
                    while True:
                        args.append(self._expression())
                        if not self._match(","):
                            break
                        if self._check(")"):
                            break
                self._consume(")", "Expected ')' after arguments")
                expression = ast.Call(
                    expression, args, opening.line, opening.col
                )
            elif self._match("["):
                index = self._expression()
                self._consume("]", "Expected ']' after index")
                expression = ast.GetIndex(
                    expression, index, expression.line, expression.col
                )
            elif self._match("."):
                name = self._consume("IDENT", "Expected a property name after '.'")
                expression = ast.GetProperty(
                    expression, name.lexeme, expression.line, expression.col
                )
            else:
                break

        return expression

    def _primary(self):
        token = self._peek()

        if token.type == "NUMBER":
            self._advance()
            return ast.Literal(token.literal, token.line, token.col)
        if token.type == "STRING":
            self._advance()
            return self._string_expression(token)
        if token.type == "true":
            self._advance()
            return ast.Literal(True, token.line, token.col)
        if token.type == "false":
            self._advance()
            return ast.Literal(False, token.line, token.col)
        if token.type == "nil":
            self._advance()
            return ast.Literal(None, token.line, token.col)
        if token.type == "IDENT":
            self._advance()
            return ast.Variable(token.lexeme, token.line, token.col)
        if token.type == "(":
            self._advance()
            expression = self._expression()
            self._consume(")", "Expected ')' after expression")
            return expression
        if token.type == "[":
            self._advance()
            items = []
            if not self._check("]"):
                while True:
                    items.append(self._expression())
                    if not self._match(","):
                        break
                    if self._check("]"):
                        break
            self._consume("]", "Expected ']' to close the array")
            return ast.ArrayLit(items, token.line, token.col)
        if token.type == "{":
            return self._map_literal()
        if token.type == "fn":
            self._advance()
            params = self._parameters()
            body = self._function_body()
            return ast.Function(params, body, None, token.line, token.col)
        if token.type == "EOF":
            self._error(token, "Unexpected end of input")
        self._error(token, f"Unexpected token '{token.lexeme}'")

    def _map_literal(self) -> ast.MapLit:
        opening = self._advance()
        pairs: list[tuple[object, object]] = []
        if not self._check("}"):
            while True:
                if self._check("IDENT") and self._peek(1).type == ":":
                    key_token = self._advance()
                    key: object = ast.Literal(
                        key_token.lexeme, key_token.line, key_token.col
                    )
                else:
                    key = self._expression()
                self._consume(":", "Expected ':' after map key")
                value = self._expression()
                pairs.append((key, value))
                if not self._match(","):
                    break
                if self._check("}"):
                    break
        self._consume("}", "Expected '}' to close the map")
        return ast.MapLit(pairs, opening.line, opening.col)

    # ------------------------------------------------------------------
    # Strings and interpolation
    # ------------------------------------------------------------------
    def _string_expression(self, token: Token):
        raw: str = token.literal
        parts: list[object] = []
        buffer: list[str] = []
        index = 0

        def flush() -> None:
            if buffer:
                parts.append(self._unescape("".join(buffer), token))
                buffer.clear()

        while index < len(raw):
            char = raw[index]

            if char == "\\" and index + 1 < len(raw):
                buffer.append(raw[index : index + 2])
                index += 2
                continue

            if char == "$" and index + 1 < len(raw) and raw[index + 1] == "{":
                flush()
                depth = 1
                cursor = index + 2
                quote: str | None = None
                while cursor < len(raw):
                    current = raw[cursor]
                    if quote is not None:
                        if current == "\\":
                            cursor += 2
                            continue
                        if current == quote:
                            quote = None
                    else:
                        if current in "\"'":
                            quote = current
                        elif current == "{":
                            depth += 1
                        elif current == "}":
                            depth -= 1
                            if depth == 0:
                                break
                    cursor += 1

                if cursor >= len(raw):
                    self._error(token, "Unclosed interpolation in string")

                inner = raw[index + 2 : cursor]
                if not inner.strip():
                    self._error(token, "Empty interpolation in string")

                sub = Parser(inner, self.filename)
                expression = sub._expression()
                if not sub._check("EOF"):
                    sub._error(
                        sub._peek(), "Unexpected token in string interpolation"
                    )
                parts.append(expression)
                index = cursor + 1
                continue

            buffer.append(char)
            index += 1

        flush()
        if not parts:
            parts.append("")
        if len(parts) == 1 and isinstance(parts[0], str):
            return ast.Literal(parts[0], token.line, token.col)
        return ast.StringExpr(parts, token.line, token.col)

    def _unescape(self, text: str, token: Token) -> str:
        out: list[str] = []
        index = 0
        while index < len(text):
            char = text[index]
            if char != "\\":
                out.append(char)
                index += 1
                continue
            if index + 1 >= len(text):
                self._error(token, "String ends with a lone backslash")
            escape = text[index + 1]
            if escape in _SIMPLE_ESCAPES:
                out.append(_SIMPLE_ESCAPES[escape])
                index += 2
            elif escape == "u":
                digits = text[index + 2 : index + 6]
                if len(digits) != 4 or any(d not in _HEX_DIGITS for d in digits):
                    self._error(
                        token,
                        "Invalid unicode escape",
                        "Use \\uXXXX with four hex digits, for example \\u03bb.",
                    )
                out.append(chr(int(digits, 16)))
                index += 6
            else:
                self._error(
                    token,
                    f"Unknown escape sequence '\\{escape}'",
                    "Use \\\\ for a literal backslash.",
                )
        return "".join(out)
