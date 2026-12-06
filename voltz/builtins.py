"""Built-in functions available to every Voltz program."""

from __future__ import annotations

import math
import random
import sys
import time

from .errors import VoltzError
from .values import (
    NativeFunction,
    is_number,
    is_truthy,
    type_name,
    voltz_str,
)


def install_builtins(interp) -> None:
    """Register globals such as ``print``, ``range`` and ``Math``."""

    def define(name: str, value: object) -> None:
        interp.globals.define(name, value, const=True)

    def native(
        name: str, func, min_arity: int, max_arity: int | None
    ) -> NativeFunction:
        return NativeFunction(name, func, min_arity, max_arity)

    # -- output ---------------------------------------------------------
    def print_fn(interp, args, node):
        interp.stdout.write(" ".join(voltz_str(arg) for arg in args) + "\n")
        interp.stdout.flush()
        return None

    define("print", native("print", print_fn, 0, None))

    # -- conversion -----------------------------------------------------
    def str_fn(interp, args, node):
        return voltz_str(args[0])

    define("str", native("str", str_fn, 1, 1))

    def int_fn(interp, args, node):
        value = args[0]
        if is_number(value):
            return int(value)
        if isinstance(value, str):
            text = value.strip()
            try:
                return int(text, 10)
            except ValueError:
                raise interp.rt(
                    f"Cannot convert {value!r} to a whole number",
                    node,
                    "int() accepts digits like \"42\" or \"-7\".",
                )
        if isinstance(value, bool):
            return 1 if value else 0
        raise interp.rt(
            f"Cannot convert {type_name(value)} to a number", node
        )

    define("int", native("int", int_fn, 1, 1))

    def float_fn(interp, args, node):
        value = args[0]
        if is_number(value):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                raise interp.rt(
                    f"Cannot convert {value!r} to a number", node
                )
        if isinstance(value, bool):
            return 1.0 if value else 0.0
        raise interp.rt(
            f"Cannot convert {type_name(value)} to a number", node
        )

    define("float", native("float", float_fn, 1, 1))

    # -- reflection -----------------------------------------------------
    define("type", native("type", lambda i, a, n: type_name(a[0]), 1, 1))

    def len_fn(interp, args, node):
        value = args[0]
        if isinstance(value, (str, list, dict)):
            return len(value)
        raise interp.rt(
            f"len() does not work on {type_name(value)}",
            node,
            "Use len() on strings, arrays and maps.",
        )

    define("len", native("len", len_fn, 1, 1))

    # -- ranges ---------------------------------------------------------
    max_range = 1_000_000

    def range_fn(interp, args, node):
        if len(args) == 1:
            start, stop, step = 0, args[0], 1
        elif len(args) == 2:
            start, stop, step = args[0], args[1], 1
        else:
            start, stop, step = args[0], args[1], args[2]

        for label, value in (("start", start), ("stop", stop), ("step", step)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise interp.rt(
                    f"range() {label} must be a whole number", node
                )
        if step == 0:
            raise interp.rt("range() step cannot be zero", node)

        count = max(0, (stop - start + (step - (1 if step > 0 else -1))) // step)
        if count > max_range:
            raise interp.rt(
                f"range() would create {count} values", node,
                f"The limit is {max_range:,}.",
            )
        return list(range(start, stop, step))

    define("range", native("range", range_fn, 1, 3))

    # -- small numeric helpers -----------------------------------------
    def abs_fn(interp, args, node):
        if not is_number(args[0]):
            raise interp.rt("abs() expects a number", node)
        return abs(args[0])

    define("abs", native("abs", abs_fn, 1, 1))

    def min_max(interp, args, node, name):
        values = args[0] if len(args) == 1 and isinstance(args[0], list) else args
        if not values:
            raise interp.rt(f"{name}() needs at least one value", node)
        for value in values:
            if not is_number(value):
                raise interp.rt(
                    f"{name}() only works on numbers, got {type_name(value)}", node
                )
        return min(values) if name == "min" else max(values)

    define("min", native("min", lambda i, a, n: min_max(i, a, n, "min"), 1, None))
    define("max", native("max", lambda i, a, n: min_max(i, a, n, "max"), 1, None))

    def sum_fn(interp, args, node):
        values = args[0]
        if not isinstance(values, list):
            raise interp.rt("sum() expects an array", node)
        total = 0
        for value in values:
            if not is_number(value):
                raise interp.rt(
                    f"sum() found a {type_name(value)} in the array", node
                )
            total += value
        return total

    define("sum", native("sum", sum_fn, 1, 1))

    # -- environment ----------------------------------------------------
    define(
        "clock",
        native("clock", lambda i, a, n: time.perf_counter(), 0, 0),
    )

    def input_fn(interp, args, node):
        prompt = ""
        if args:
            if not isinstance(args[0], str):
                raise interp.rt("input() prompt must be a string", node)
            prompt = args[0]
        interp.stdout.write(prompt)
        interp.stdout.flush()
        line = sys.stdin.readline()
        if line == "":
            return ""
        return line.rstrip("\r\n")

    define("input", native("input", input_fn, 0, 1))

    def window_fn(interp, args, node):
        text = args[0]
        if not isinstance(text, str):
            raise interp.rt(
                f"window() text must be a string, got {type_name(text)}",
                node,
                'Try window("hello, world!");',
            )

        title = "Voltz"
        if len(args) > 1:
            if not isinstance(args[1], str):
                raise interp.rt("window() title must be a string", node)
            title = args[1]

        from .gui import GuiError, open_window

        try:
            open_window(text, title)
        except GuiError as error:
            raise interp.rt(
                f"Could not open a window: {error}",
                node,
                "Windows need Tkinter; install the standard Python build "
                "from python.org.",
            ) from None
        except Exception as error:
            raise interp.rt(
                f"Could not open a window: {error}", node
            ) from None
        return None

    define("window", native("window", window_fn, 1, 2))

    def game_fn(interp, args, node):
        settings = args[0]
        if not isinstance(settings, dict):
            raise interp.rt(
                "game() expects a map of settings",
                node,
                'Try game({ title: "My Game", draw: fn(state, screen) { '
                'screen.circle(100, 100, 20, "red"); } });',
            )

        from .game import Game, GameError

        try:
            Game(interp, settings, node).run()
        except VoltzError:
            raise
        except GameError as error:
            raise interp.rt(
                f"Could not start the game: {error}",
                node,
                "Games need Tkinter; install the standard Python build "
                "from python.org.",
            ) from None
        except Exception as error:
            raise interp.rt(
                f"Could not start the game: {error}", node
            ) from None
        return None

    define("game", native("game", game_fn, 1, 1))

    def game3d_fn(interp, args, node):
        settings = args[0]
        if not isinstance(settings, dict):
            raise interp.rt(
                "game3d() expects a map of settings",
                node,
                'Try game3d({ title: "3D", draw: fn(state, world) { '
                'world.cube(0, 0.5, 4, 1, "#00e5ff"); } });',
            )

        from .game import GameError
        from .game3d import Game3D

        try:
            Game3D(interp, settings, node).run()
        except VoltzError:
            raise
        except GameError as error:
            raise interp.rt(
                f"Could not start the 3D game: {error}",
                node,
                "3D games need Tkinter; install the standard Python build "
                "from python.org.",
            ) from None
        except Exception as error:
            raise interp.rt(
                f"Could not start the 3D game: {error}", node
            ) from None
        return None

    define("game3d", native("game3d", game3d_fn, 1, 1))

    def exit_fn(interp, args, node):
        code = 0
        if args:
            if not isinstance(args[0], int) or isinstance(args[0], bool):
                raise interp.rt("exit() code must be a whole number", node)
            code = args[0]
        raise SystemExit(code)

    define("exit", native("exit", exit_fn, 0, 1))

    def assert_fn(interp, args, node):
        if not is_truthy(args[0]):
            message = "Assertion failed"
            if len(args) > 1:
                if not isinstance(args[1], str):
                    raise interp.rt("assert() message must be a string", node)
                message = args[1]
            raise interp.rt(message, node)
        return None

    define("assert", native("assert", assert_fn, 1, 2))

    # -- math -----------------------------------------------------------
    def math_unary(name: str, func) -> NativeFunction:
        def wrapper(interp, args, node):
            value = args[0]
            if not is_number(value):
                raise interp.rt(f"Math.{name}() expects a number", node)
            try:
                return func(value)
            except (ValueError, OverflowError):
                raise interp.rt(f"Math.{name}() is undefined for {value}", node)

        return native(f"Math.{name}", wrapper, 1, 1)

    def math_pow(interp, args, node):
        base, exponent = args
        if not is_number(base) or not is_number(exponent):
            raise interp.rt("Math.pow() expects two numbers", node)
        try:
            return base ** exponent
        except (OverflowError, ZeroDivisionError):
            raise interp.rt("Math.pow() overflowed", node)

    math_map: dict[str, object] = {
        "PI": math.pi,
        "E": math.e,
        "TAU": math.tau,
        "sqrt": math_unary("sqrt", math.sqrt),
        "abs": math_unary("abs", abs),
        "floor": math_unary("floor", math.floor),
        "ceil": math_unary("ceil", math.ceil),
        "round": math_unary("round", round),
        "sin": math_unary("sin", math.sin),
        "cos": math_unary("cos", math.cos),
        "tan": math_unary("tan", math.tan),
        "log": math_unary("log", math.log),
        "log10": math_unary("log10", math.log10),
        "exp": math_unary("exp", math.exp),
        "pow": native("Math.pow", math_pow, 2, 2),
        "random": native("Math.random", lambda i, a, n: random.random(), 0, 0),
    }
    define("Math", math_map)

    # -- program arguments ---------------------------------------------
    define("args", [])
