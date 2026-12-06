"""The Voltz tree-walking interpreter."""

from __future__ import annotations

import difflib
import functools
import sys

from . import ast_nodes as ast
from .builtins import install_builtins
from .environment import Environment
from .errors import Frame, VoltzError
from .values import (
    NativeFunction,
    VoltzFunction,
    equals,
    is_callable,
    is_int,
    is_number,
    is_truthy,
    type_name,
    voltz_repr,
    voltz_str,
)


class _Return(Exception):
    def __init__(self, value: object) -> None:
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class Interpreter:
    def __init__(
        self,
        filename: str = "<input>",
        source: str = "",
        stdout=None,
    ) -> None:
        self.filename = filename
        self.source = source
        self.lines = source.splitlines()
        self.stdout = stdout or sys.stdout
        self.globals = Environment()
        self.env = self.globals
        self.frames: list[Frame] = []
        self.echo = False
        self.nesting = 0
        install_builtins(self)

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------
    def set_source(self, filename: str, source: str) -> None:
        self.filename = filename
        self.source = source
        self.lines = source.splitlines()

    def run(self, program: ast.Block) -> None:
        self.env = self.globals
        self.execute_block(program.statements, self.globals, nested=False)

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------
    def rt(self, message: str, node, hint: str | None = None) -> VoltzError:
        return VoltzError(
            message,
            kind="RuntimeError",
            filename=self.filename,
            source=self.source,
            line=getattr(node, "line", None),
            col=getattr(node, "col", None),
            hint=hint,
            stack=list(self.frames),
        )

    # ------------------------------------------------------------------
    # Statement execution
    # ------------------------------------------------------------------
    def execute_block(
        self, statements: list[object], env: Environment, nested: bool = True
    ) -> None:
        previous_env = self.env
        previous_nesting = self.nesting
        self.env = env
        if nested:
            self.nesting += 1
        try:
            for statement in statements:
                self.execute(statement)
        finally:
            self.env = previous_env
            self.nesting = previous_nesting

    def execute(self, statement) -> None:
        if isinstance(statement, ast.ExprStmt):
            value = self.evaluate(statement.expr)
            if self.echo and self.nesting == 0 and value is not None:
                self.stdout.write(voltz_repr(value) + "\n")
                self.stdout.flush()
            return

        if isinstance(statement, ast.Let):
            value = self.evaluate(statement.value)
            if statement.name in self.env.consts:
                raise self.rt(
                    f"Cannot redeclare constant '{statement.name}'", statement
                )
            if isinstance(value, VoltzFunction) and value.name is None:
                value.name = statement.name
            self.env.define(statement.name, value, const=statement.const)
            return

        if isinstance(statement, ast.Block):
            self.execute_block(
                statement.statements, Environment(self.env)
            )
            return

        if isinstance(statement, ast.If):
            if is_truthy(self.evaluate(statement.test)):
                branch = statement.then_branch
            else:
                branch = statement.else_branch
            if branch is None:
                return
            if isinstance(branch, ast.Block):
                self.execute_block(
                    branch.statements, Environment(self.env)
                )
            else:
                self.execute(branch)
            return

        if isinstance(statement, ast.While):
            while is_truthy(self.evaluate(statement.test)):
                try:
                    self.execute_block(
                        statement.body.statements, Environment(self.env)
                    )
                except _Continue:
                    continue
                except _Break:
                    break
            return

        if isinstance(statement, ast.For):
            iterable = self.evaluate(statement.iterable)
            if isinstance(iterable, list):
                items = list(iterable)
            elif isinstance(iterable, str):
                items = list(iterable)
            elif isinstance(iterable, dict):
                items = list(iterable.keys())
            else:
                raise self.rt(
                    f"Cannot iterate over {type_name(iterable)}",
                    statement,
                    "Loops work on arrays, strings and maps.",
                )

            for item in items:
                loop_env = Environment(self.env)
                loop_env.define(statement.variable, item)
                try:
                    self.execute_block(statement.body.statements, loop_env)
                except _Continue:
                    continue
                except _Break:
                    break
            return

        if isinstance(statement, ast.Return):
            raise _Return(self.evaluate(statement.value))

        if isinstance(statement, ast.Break):
            raise _Break()

        if isinstance(statement, ast.Continue):
            raise _Continue()

        raise self.rt(
            f"Internal error: unknown statement {type(statement).__name__}",
            statement,
        )

    # ------------------------------------------------------------------
    # Expression evaluation
    # ------------------------------------------------------------------
    def evaluate(self, expression):
        if isinstance(expression, ast.Literal):
            return expression.value

        if isinstance(expression, ast.StringExpr):
            chunks: list[str] = []
            for part in expression.parts:
                if isinstance(part, str):
                    chunks.append(part)
                else:
                    chunks.append(voltz_str(self.evaluate(part)))
            return "".join(chunks)

        if isinstance(expression, ast.ArrayLit):
            return [self.evaluate(item) for item in expression.items]

        if isinstance(expression, ast.MapLit):
            result: dict[str, object] = {}
            for key_expr, value_expr in expression.pairs:
                key = self.evaluate(key_expr)
                if not isinstance(key, str):
                    raise self.rt(
                        f"Map keys must be strings, got {type_name(key)}",
                        key_expr,
                        "Use a quoted string such as {\"name\": 1}.",
                    )
                result[key] = self.evaluate(value_expr)
            return result

        if isinstance(expression, ast.Variable):
            return self._get_variable(expression.name, expression)

        if isinstance(expression, ast.Assign):
            return self._evaluate_assign(expression)

        if isinstance(expression, ast.Binary):
            left = self.evaluate(expression.left)
            right = self.evaluate(expression.right)
            return self._binop(expression.op, left, right, expression)

        if isinstance(expression, ast.Logical):
            left = self.evaluate(expression.left)
            if expression.op in ("||", "or"):
                if is_truthy(left):
                    return left
            else:
                if not is_truthy(left):
                    return left
            return self.evaluate(expression.right)

        if isinstance(expression, ast.Unary):
            value = self.evaluate(expression.operand)
            if expression.op == "-":
                if not is_number(value):
                    raise self.rt(
                        f"Unary '-' expects a number, got {type_name(value)}",
                        expression,
                    )
                return -value
            return not is_truthy(value)

        if isinstance(expression, ast.Ternary):
            if is_truthy(self.evaluate(expression.test)):
                return self.evaluate(expression.then_branch)
            return self.evaluate(expression.else_branch)

        if isinstance(expression, ast.Call):
            callee = self.evaluate(expression.callee)
            args = [self.evaluate(arg) for arg in expression.args]
            return self.call_value(callee, args, expression)

        if isinstance(expression, ast.GetIndex):
            obj = self.evaluate(expression.obj)
            index = self.evaluate(expression.index)
            return self._index_get(obj, index, expression)

        if isinstance(expression, ast.GetProperty):
            obj = self.evaluate(expression.obj)
            return self._get_property(obj, expression.name, expression)

        if isinstance(expression, ast.Function):
            return VoltzFunction(
                name=expression.name,
                params=expression.params,
                body=expression.body,
                closure=self.env,
                filename=self.filename,
                source=self.source,
            )

        raise self.rt(
            f"Internal error: unknown expression {type(expression).__name__}",
            expression,
        )

    # ------------------------------------------------------------------
    # Variables
    # ------------------------------------------------------------------
    def _get_variable(self, name: str, node):
        found, value = self.env.get(name)
        if not found:
            hint = None
            matches = difflib.get_close_matches(
                name, self.env.all_names(), n=1, cutoff=0.6
            )
            if matches:
                hint = f"Did you mean '{matches[0]}'?"
            raise self.rt(f"Undefined variable '{name}'", node, hint)
        return value

    def _set_variable(self, name: str, value: object, node) -> None:
        status = self.env.assign(name, value)
        if status == "missing":
            raise self.rt(
                f"Undefined variable '{name}'",
                node,
                f"Declare it first with 'let {name} = ...'.",
            )
        if status == "const":
            raise self.rt(f"Cannot assign to constant '{name}'", node)

    def _evaluate_assign(self, node: ast.Assign):
        target = node.target

        if isinstance(target, ast.Variable):
            if node.op == "=":
                value = self.evaluate(node.value)
                self._set_variable(target.name, value, node)
                return value
            current = self._get_variable(target.name, target)
            value = self.evaluate(node.value)
            result = self._binop(node.op[:-1], current, value, node)
            self._set_variable(target.name, result, node)
            return result

        if isinstance(target, ast.GetIndex):
            obj = self.evaluate(target.obj)
            index = self.evaluate(target.index)
            if node.op == "=":
                value = self.evaluate(node.value)
                self._index_set(obj, index, value, node)
                return value
            current = self._index_get(obj, index, target)
            value = self.evaluate(node.value)
            result = self._binop(node.op[:-1], current, value, node)
            self._index_set(obj, index, result, node)
            return result

        if isinstance(target, ast.GetProperty):
            obj = self.evaluate(target.obj)
            name = target.name
            if node.op == "=":
                value = self.evaluate(node.value)
                self._property_set(obj, name, value, node)
                return value
            if not isinstance(obj, dict):
                raise self.rt(
                    f"Cannot read property '{name}' of {type_name(obj)}",
                    target,
                )
            current = obj.get(name)
            value = self.evaluate(node.value)
            result = self._binop(node.op[:-1], current, value, node)
            self._property_set(obj, name, result, node)
            return result

        raise self.rt("Invalid assignment target", node)

    # ------------------------------------------------------------------
    # Operators
    # ------------------------------------------------------------------
    def _binop(self, op: str, left: object, right: object, node):
        if op == "+":
            if is_number(left) and is_number(right):
                return left + right
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if isinstance(left, list) and isinstance(right, list):
                return left + right
            if isinstance(left, dict) and isinstance(right, dict):
                merged = dict(left)
                merged.update(right)
                return merged
            raise self.rt(
                f"Cannot add {type_name(left)} and {type_name(right)}",
                node,
                "Use str(x) to turn a value into text.",
            )

        if op in ("-", "*", "/", "%", "**"):
            if op == "*":
                if is_number(left) and is_number(right):
                    return self._numeric(op, left, right, node)
                if isinstance(left, str) and is_int(right):
                    return left * right
                if is_int(left) and isinstance(right, str):
                    return right * left
                if isinstance(left, list) and is_int(right):
                    return left * right
                if is_int(left) and isinstance(right, list):
                    return right * left
            elif is_number(left) and is_number(right):
                return self._numeric(op, left, right, node)

            raise self.rt(
                f"Operator '{op}' needs two numbers, "
                f"got {type_name(left)} and {type_name(right)}",
                node,
            )

        if op == "==":
            return equals(left, right)
        if op == "!=":
            return not equals(left, right)

        if op in ("<", "<=", ">", ">="):
            if is_number(left) and is_number(right):
                pass
            elif isinstance(left, str) and isinstance(right, str):
                pass
            else:
                raise self.rt(
                    f"Cannot compare {type_name(left)} and {type_name(right)}",
                    node,
                    "Comparison works on two numbers or two strings.",
                )
            if op == "<":
                return left < right
            if op == "<=":
                return left <= right
            if op == ">":
                return left > right
            return left >= right

        raise self.rt(f"Internal error: unknown operator '{op}'", node)

    def _numeric(self, op: str, left, right, node):
        try:
            if op == "-":
                return left - right
            if op == "*":
                return left * right
            if op == "/":
                return left / right
            if op == "%":
                return left % right
            return left**right
        except ZeroDivisionError:
            raise self.rt("Division by zero", node)
        except OverflowError:
            raise self.rt("Number overflow", node)
        except ValueError:
            raise self.rt("Invalid numeric operation", node)

    # ------------------------------------------------------------------
    # Indexing and properties
    # ------------------------------------------------------------------
    def _as_index(self, index: object, length: int, label: str, node) -> int:
        if not is_int(index):
            raise self.rt(
                f"{label} indexes must be whole numbers, "
                f"got {type_name(index)}",
                node,
            )
        normalized = index + length if index < 0 else index
        if normalized < 0 or normalized >= length:
            raise self.rt(
                f"{label} index {index} is out of range (length {length})",
                node,
            )
        return normalized

    def _index_get(self, obj: object, index: object, node):
        if isinstance(obj, list):
            return obj[self._as_index(index, len(obj), "Array", node)]
        if isinstance(obj, str):
            return obj[self._as_index(index, len(obj), "String", node)]
        if isinstance(obj, dict):
            if not isinstance(index, str):
                raise self.rt(
                    f"Map keys must be strings, got {type_name(index)}", node
                )
            return obj.get(index)
        raise self.rt(
            f"Cannot index into {type_name(obj)}", node,
            "Indexing works on arrays, strings and maps.",
        )

    def _index_set(self, obj: object, index: object, value: object, node) -> None:
        if isinstance(obj, list):
            obj[self._as_index(index, len(obj), "Array", node)] = value
            return
        if isinstance(obj, dict):
            if not isinstance(index, str):
                raise self.rt(
                    f"Map keys must be strings, got {type_name(index)}", node
                )
            obj[index] = value
            return
        if isinstance(obj, str):
            raise self.rt(
                "Strings are immutable and cannot be modified in place",
                node,
                "Build a new string with + or replace() instead.",
            )
        raise self.rt(f"Cannot assign into {type_name(obj)}", node)

    def _property_set(
        self, obj: object, name: str, value: object, node
    ) -> None:
        if isinstance(obj, dict):
            obj[name] = value
            return
        raise self.rt(
            f"Cannot assign property '{name}' on {type_name(obj)}",
            node,
            "Only maps support property assignment.",
        )

    def _get_property(self, obj: object, name: str, node):
        if isinstance(obj, dict):
            if name in obj:
                return obj[name]
            return self._map_property(obj, name, node)
        if isinstance(obj, str):
            return self._string_property(obj, name, node)
        if isinstance(obj, list):
            return self._array_property(obj, name, node)
        raise self.rt(
            f"{type_name(obj)} has no property '{name}'", node
        )

    # ------------------------------------------------------------------
    # Methods
    # ------------------------------------------------------------------
    @staticmethod
    def _method(name: str, func, min_arity: int, max_arity: int | None):
        return NativeFunction(name, func, min_arity, max_arity)

    def _expect_string(self, value: object, label: str, node) -> str:
        if not isinstance(value, str):
            raise self.rt(f"{label} must be a string, got {type_name(value)}", node)
        return value

    def _expect_int(self, value: object, label: str, node) -> int:
        if not is_int(value):
            raise self.rt(
                f"{label} must be a whole number, got {type_name(value)}", node
            )
        return value

    def _expect_function(self, value: object, label: str, node):
        if not is_callable(value):
            raise self.rt(
                f"{label} expects a function, got {type_name(value)}", node
            )
        return value

    def _call_callback(self, callback, args: list[object], node):
        """Call a callback, dropping extra positional values it does not want.

        Array methods offer ``(item, index)``; callbacks that only declare
        ``(item)`` should still work, which is how most people write them.
        """
        if isinstance(callback, VoltzFunction) and len(callback.params) < len(args):
            args = args[: len(callback.params)]
        return self.call_value(callback, args, node)

    def _slice_args(self, args: list[object], node):
        start = self._expect_int(args[0], "slice start", node)
        end = None
        if len(args) > 1:
            end = self._expect_int(args[1], "slice end", node)
        return start, end

    def _string_property(self, text: str, name: str, node):
        if name == "length":
            return len(text)

        if name == "upper":
            return self._method("upper", lambda i, a, n: text.upper(), 0, 0)
        if name == "lower":
            return self._method("lower", lambda i, a, n: text.lower(), 0, 0)
        if name == "trim":
            return self._method("trim", lambda i, a, n: text.strip(), 0, 0)
        if name == "trimStart":
            return self._method("trimStart", lambda i, a, n: text.lstrip(), 0, 0)
        if name == "trimEnd":
            return self._method("trimEnd", lambda i, a, n: text.rstrip(), 0, 0)
        if name == "chars":
            return self._method("chars", lambda i, a, n: list(text), 0, 0)

        if name == "split":
            def split(interp, args, call_node):
                if not args:
                    return text.split()
                separator = self._expect_string(args[0], "split() separator", call_node)
                if separator == "":
                    raise self.rt("split() separator cannot be empty", call_node)
                return text.split(separator)

            return self._method("split", split, 0, 1)

        if name == "replace":
            def replace(interp, args, call_node):
                old = self._expect_string(args[0], "replace() old text", call_node)
                new = self._expect_string(args[1], "replace() new text", call_node)
                return text.replace(old, new)

            return self._method("replace", replace, 2, 2)

        if name in ("contains", "startsWith", "endsWith", "indexOf"):
            def search(interp, args, call_node):
                needle = self._expect_string(args[0], f"{name}() text", call_node)
                if name == "contains":
                    return needle in text
                if name == "startsWith":
                    return text.startswith(needle)
                if name == "endsWith":
                    return text.endswith(needle)
                return text.find(needle)

            return self._method(name, search, 1, 1)

        if name == "slice":
            def slice_text(interp, args, call_node):
                start, end = self._slice_args(args, call_node)
                return text[start:end]

            return self._method("slice", slice_text, 1, 2)

        if name == "repeat":
            def repeat(interp, args, call_node):
                count = self._expect_int(args[0], "repeat() count", call_node)
                if count < 0:
                    raise self.rt("repeat() count cannot be negative", call_node)
                return text * count

            return self._method("repeat", repeat, 1, 1)

        if name in ("padStart", "padEnd"):
            def pad(interp, args, call_node):
                width = self._expect_int(args[0], f"{name}() width", call_node)
                fill = " "
                if len(args) > 1:
                    fill = self._expect_string(args[1], f"{name}() fill", call_node)
                    if not fill:
                        raise self.rt(f"{name}() fill cannot be empty", call_node)
                if name == "padStart":
                    return text.rjust(width, fill[0])
                return text.ljust(width, fill[0])

            return self._method(name, pad, 1, 2)

        raise self.rt(
            f"String has no property '{name}'",
            node,
            "Try .length, .upper(), .lower(), .split(), .slice() or .contains().",
        )

    def _array_property(self, items: list, name: str, node):
        if name == "length":
            return len(items)

        if name == "push":
            def push(interp, args, call_node):
                items.append(args[0])
                return items

            return self._method("push", push, 1, 1)

        if name == "pop":
            def pop(interp, args, call_node):
                if not items:
                    raise self.rt("Cannot pop() from an empty array", call_node)
                return items.pop()

            return self._method("pop", pop, 0, 0)

        if name == "join":
            def join(interp, args, call_node):
                separator = ","
                if args:
                    separator = self._expect_string(
                        args[0], "join() separator", call_node
                    )
                return separator.join(voltz_str(item) for item in items)

            return self._method("join", join, 0, 1)

        if name == "slice":
            def slice_array(interp, args, call_node):
                start, end = self._slice_args(args, call_node)
                return items[start:end]

            return self._method("slice", slice_array, 1, 2)

        if name == "contains":
            def contains(interp, args, call_node):
                return any(equals(item, args[0]) for item in items)

            return self._method("contains", contains, 1, 1)

        if name == "indexOf":
            def index_of(interp, args, call_node):
                for index, item in enumerate(items):
                    if equals(item, args[0]):
                        return index
                return -1

            return self._method("indexOf", index_of, 1, 1)

        if name == "reverse":
            def reverse(interp, args, call_node):
                return list(reversed(items))

            return self._method("reverse", reverse, 0, 0)

        if name == "sort":
            def sort(interp, args, call_node):
                if args:
                    if not is_callable(args[0]):
                        raise self.rt(
                            "sort() expects a comparator function", call_node
                        )
                    comparator = args[0]

                    def compare(a, b):
                        result = self._call_callback(comparator, [a, b], call_node)
                        if not is_number(result):
                            raise self.rt(
                                "sort() comparator must return a number",
                                call_node,
                            )
                        if result < 0:
                            return -1
                        if result > 0:
                            return 1
                        return 0

                    return sorted(items, key=functools.cmp_to_key(compare))

                if all(is_number(item) for item in items):
                    return sorted(items)
                if all(isinstance(item, str) for item in items):
                    return sorted(items)
                raise self.rt(
                    "sort() needs all numbers or all strings",
                    call_node,
                    "Pass a comparator function to sort other values.",
                )

            return self._method("sort", sort, 0, 1)

        if name in ("map", "filter", "forEach", "find", "some", "every", "reduce"):
            def higher_order(interp, args, call_node):
                callback = self._expect_function(
                    args[0], f"{name}() callback", call_node
                )

                if name == "map":
                    return [
                        self._call_callback(callback, [item, index], call_node)
                        for index, item in enumerate(items)
                    ]

                if name == "filter":
                    return [
                        item
                        for index, item in enumerate(items)
                        if is_truthy(
                            self._call_callback(callback, [item, index], call_node)
                        )
                    ]

                if name == "forEach":
                    for index, item in enumerate(items):
                        self._call_callback(callback, [item, index], call_node)
                    return None

                if name == "find":
                    for index, item in enumerate(items):
                        if is_truthy(
                            self._call_callback(callback, [item, index], call_node)
                        ):
                            return item
                    return None

                if name == "some":
                    return any(
                        is_truthy(
                            self._call_callback(callback, [item, index], call_node)
                        )
                        for index, item in enumerate(items)
                    )

                if name == "every":
                    return all(
                        is_truthy(
                            self._call_callback(callback, [item, index], call_node)
                        )
                        for index, item in enumerate(items)
                    )

                # reduce
                if len(args) > 1:
                    accumulator = args[1]
                    start = 0
                else:
                    if not items:
                        raise self.rt(
                            "reduce() on an empty array needs a starting value",
                            call_node,
                        )
                    accumulator = items[0]
                    start = 1
                for index in range(start, len(items)):
                    accumulator = self._call_callback(
                        callback, [accumulator, items[index]], call_node
                    )
                return accumulator

            return self._method(
                name, higher_order, 1, 2 if name == "reduce" else 1
            )

        raise self.rt(
            f"Array has no property '{name}'",
            node,
            "Try .length, .push(), .pop(), .join(), .map() or .filter().",
        )

    def _map_property(self, mapping: dict, name: str, node):
        if name == "length":
            return len(mapping)

        if name == "keys":
            return self._method("keys", lambda i, a, n: list(mapping.keys()), 0, 0)
        if name == "values":
            return self._method("values", lambda i, a, n: list(mapping.values()), 0, 0)

        if name == "has":
            def has(interp, args, call_node):
                key = self._expect_string(args[0], "has() key", call_node)
                return key in mapping

            return self._method("has", has, 1, 1)

        if name == "get":
            def get(interp, args, call_node):
                key = self._expect_string(args[0], "get() key", call_node)
                if key in mapping:
                    return mapping[key]
                return args[1] if len(args) > 1 else None

            return self._method("get", get, 1, 2)

        if name == "delete":
            def delete(interp, args, call_node):
                key = self._expect_string(args[0], "delete() key", call_node)
                if key in mapping:
                    del mapping[key]
                    return True
                return False

            return self._method("delete", delete, 1, 1)

        # A missing key behaves like nil, the same as m["missing"].
        return None

    # ------------------------------------------------------------------
    # Calls
    # ------------------------------------------------------------------
    def call_value(self, value: object, args: list[object], node):
        if isinstance(value, VoltzFunction):
            expected = len(value.params)
            if len(args) != expected:
                name = f"Function '{value.name}'" if value.name else "Function"
                raise self.rt(
                    f"{name} expects {expected} argument"
                    f"{'' if expected == 1 else 's'}, got {len(args)}",
                    node,
                )

            call_env = Environment(value.closure)
            for param, argument in zip(value.params, args):
                call_env.define(param, argument)

            self.frames.append(
                Frame(value.name or "<anonymous>", self.filename, node.line)
            )
            saved = (self.filename, self.source, self.lines)
            self.filename = value.filename
            self.source = value.source
            self.lines = value.source.splitlines()
            try:
                self.execute_block(value.body.statements, call_env)
            except _Return as returned:
                return returned.value
            finally:
                self.filename, self.source, self.lines = saved
                self.frames.pop()
            return None

        if isinstance(value, NativeFunction):
            count = len(args)
            too_few = count < value.min_arity
            too_many = value.max_arity is not None and count > value.max_arity
            if too_few or too_many:
                raise self.rt(self._arity_message(value, count), node)
            return value.func(self, args, node)

        raise self.rt(
            f"Cannot call a {type_name(value)}", node,
            "Only functions and methods can be called.",
        )

    @staticmethod
    def _arity_message(function: NativeFunction, count: int) -> str:
        low = function.min_arity
        high = function.max_arity
        name = function.name
        if high is None:
            expected = f"at least {low} argument{'' if low == 1 else 's'}"
        elif low == high:
            expected = f"{low} argument{'' if low == 1 else 's'}"
        else:
            expected = f"{low} to {high} arguments"
        return f"{name}() expects {expected}, got {count}"
