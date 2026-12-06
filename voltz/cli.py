"""Command-line interface for Voltz."""

from __future__ import annotations

import sys

from . import __version__
from .errors import VoltzError, format_error
from .interpreter import Interpreter
from .parser import Parser
from .repl import Repl
from .style import supports_color

USAGE = """\
Voltz - a small programming language

Usage:
  voltz                       start the REPL
  voltz run <file.voltz>      run a program
  voltz <file.voltz>          same as run
  voltz repl                  start the REPL
  voltz shell                 open the Voltz command prompt
  voltz ide [file.voltz]      open the Voltz desktop IDE
  voltz --tokens <file>       print the token stream
  voltz --ast <file>          print the parsed syntax tree
  voltz --no-color            disable ANSI colours
  voltz --version             print the version
  voltz --help                show this help
"""


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    color = supports_color(sys.stdout)

    if not arguments:
        return Repl(color=color).run()

    if arguments[0] in ("-h", "--help", "help"):
        sys.stdout.write(USAGE)
        return 0

    if arguments[0] in ("-v", "--version", "version"):
        sys.stdout.write(f"Voltz {__version__}\n")
        return 0

    if arguments[0] == "repl":
        if "--no-color" in arguments:
            color = False
        return Repl(color=color).run()

    if arguments[0] in ("shell", "sh", "prompt"):
        from .shell import Shell

        if "--no-color" in arguments:
            color = False
        return Shell(color=color).run()

    if arguments[0] == "ide":
        from . import ide
        from .runtime import is_frozen

        rest = [argument for argument in arguments[1:] if argument != "--no-color"]
        if rest and rest[0] in ("-h", "--help"):
            sys.stdout.write(ide.USAGE)
            return 0

        if is_frozen():
            try:
                from .ide_app import run_app
            except ImportError as error:
                sys.stderr.write(
                    "Voltz IDE needs Tkinter, which is missing from this build:\n"
                    f"  {error}\n"
                )
                return 1
            return run_app(rest)

        try:
            ide.launch(rest[0] if rest else None)
        except OSError as error:
            sys.stderr.write(f"voltz: could not start the IDE: {error}\n")
            return 1
        return 0

    flags = [argument for argument in arguments if argument.startswith("--")]
    unknown = [
        flag for flag in flags if flag not in ("--tokens", "--ast", "--no-color")
    ]
    if unknown:
        sys.stderr.write(f"voltz: unknown option {unknown[0]}\n")
        return 2

    if "--no-color" in flags:
        color = False

    positional = [argument for argument in arguments if not argument.startswith("--")]
    if positional and positional[0] == "run":
        positional.pop(0)

    if not positional:
        if flags and all(flag == "--no-color" for flag in flags):
            return Repl(color=False).run()
        sys.stderr.write("voltz: no input file\n")
        sys.stderr.write(USAGE)
        return 2

    path = positional[0]
    program_args = positional[1:]

    try:
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
    except FileNotFoundError:
        sys.stderr.write(f"voltz: cannot find '{path}'\n")
        return 2
    except IsADirectoryError:
        sys.stderr.write(f"voltz: '{path}' is a directory\n")
        return 2
    except OSError as error:
        sys.stderr.write(f"voltz: cannot read '{path}': {error}\n")
        return 2
    except UnicodeDecodeError:
        sys.stderr.write(f"voltz: '{path}' is not valid UTF-8 text\n")
        return 2

    if "--tokens" in flags:
        from .lexer import Lexer

        for token in Lexer(source, path).scan():
            sys.stdout.write(
                f"{token.line:>4}:{token.col:<4} "
                f"{token.type:<12} {token.lexeme!r}\n"
            )
        return 0

    try:
        program = Parser(source, path).parse()
    except VoltzError as error:
        sys.stderr.write(
            format_error(error, color=supports_color(sys.stderr)) + "\n"
        )
        return 1

    if "--ast" in flags:
        sys.stdout.write(repr(program) + "\n")
        return 0

    interpreter = Interpreter(filename=path, source=source)
    interpreter.globals.define("args", program_args)

    try:
        interpreter.run(program)
    except VoltzError as error:
        sys.stderr.write(
            format_error(error, color=supports_color(sys.stderr)) + "\n"
        )
        return 1
    except SystemExit as exit_signal:
        code = exit_signal.code
        return int(code) if isinstance(code, int) else 0
    except RecursionError:
        sys.stderr.write(
            format_error(
                VoltzError(
                    "Maximum recursion depth reached",
                    kind="RuntimeError",
                    filename=path,
                    source=source,
                    hint="Check that your recursive function eventually stops.",
                ),
                color=supports_color(sys.stderr),
            )
            + "\n"
        )
        return 1
    except KeyboardInterrupt:
        return 130

    return 0
