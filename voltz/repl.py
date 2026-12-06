"""The interactive Voltz REPL."""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from . import addons as addon_lib
from . import style
from .environment import Environment
from .errors import VoltzError, format_error
from .interpreter import Interpreter
from .parser import Parser
from .runtime import resource_path
from .tokens import KEYWORDS
from .values import NativeFunction, is_number, type_name, voltz_repr

COMMANDS: tuple[tuple[str, str], ...] = (
    (":help [command]", "show this help, or help for one command"),
    (":vars", "list the variables you have defined"),
    (":var_build [name] [start]", "create a number variable"),
    (":var_change [name] [value]", "change a number variable"),
    (":var_show [name]", "show one variable"),
    (":var_delete [name]", "delete a variable"),
    (":var_add [name] [n]", "add n to a number variable (default 1)"),
    (":builtins", "list the built-in functions"),
    (":type <expression>", "print the type of an expression"),
    (":time <code>", "run code and report how long it took"),
    (":tokens <code>", "show the token stream for a snippet"),
    (":ast <code>", "show the parsed syntax tree for a snippet"),
    (":history [count|clear]", "show or clear this session's history"),
    (":load <file>", "run a Voltz file in this session"),
    (":run <file>", "alias for :load"),
    (":pwd", "print the current working directory"),
    (":cd [dir]", "change the working directory (default: home)"),
    (":ls [dir]", "list files in a directory"),
    (":add_customs [file]", "install commands from a .addon file"),
    (":addons", "list installed addons and their commands"),
    (":examples", "list the example programs"),
    (":voltz_ide [file]", "open the Voltz desktop IDE"),
    (":shell", "open the Voltz command prompt"),
    (":reset", "forget every variable and function"),
    (":clear", "clear the screen"),
    (":version", "print the version"),
    (":about", "about Voltz"),
    (":quit", "leave the REPL"),
)

_ALIASES = {
    ":q": ":quit",
    ":exit": ":quit",
    ":var_list": ":vars",
    ":var_del": ":var_delete",
}

HELP = (
    "Commands\n"
    + "".join(
        f"  {usage:<28} {description}\n" for usage, description in COMMANDS
    )
    + """\
Anything else is Voltz code.  Try:

  let name = "world";
  print("hello, ${name}!");
  [1, 2, 3].map(fn(x) => x * x)
"""
)

BUILTIN_COMMANDS = frozenset(
    {usage.split()[0] for usage, _ in COMMANDS} | set(_ALIASES)
)


def _format_seconds(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.2f} ms"
    if seconds < 60:
        return f"{seconds:.3f} s"
    minutes, rest = divmod(seconds, 60)
    return f"{int(minutes)} min {rest:.1f} s"


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")

_CONTINUATION_ENDINGS = (
    "+", "-", "*", "/", "%", "=", "==", "!=", "<", "<=", ">", ">=",
    "&&", "||", "!", ",", ".", "(", "[", "{", "?", ":", "=>",
)


def needs_more(source: str) -> bool:
    """Heuristically decide whether the REPL should wait for more input."""
    depth = 0
    index = 0
    quote: str | None = None
    line_comment = False
    block_comment = False

    while index < len(source):
        char = source[index]
        if line_comment:
            if char == "\n":
                line_comment = False
            index += 1
            continue
        if block_comment:
            if char == "*" and index + 1 < len(source) and source[index + 1] == "/":
                block_comment = False
                index += 2
                continue
            index += 1
            continue
        if quote is not None:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if char in "\"'":
            quote = char
            index += 1
            continue
        if char == "#" or (
            char == "/" and index + 1 < len(source) and source[index + 1] == "/"
        ):
            line_comment = True
            index += 1
            continue
        if char == "/" and index + 1 < len(source) and source[index + 1] == "*":
            block_comment = True
            index += 2
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        index += 1

    if depth > 0 or quote is not None:
        return True

    tail = source.rstrip()
    if not tail:
        return False
    if tail.endswith(_CONTINUATION_ENDINGS):
        return True

    last_word = tail.split()[-1]
    return last_word in {
        "let", "const", "fn", "return", "if", "else", "while", "for",
        "in", "and", "or", "not",
    }


class Repl:
    def __init__(
        self,
        color: bool = True,
        stdout=None,
        load_addons: bool = True,
    ) -> None:
        self.out = stdout or sys.stdout
        self.color = color
        self.interp = Interpreter(filename="<repl>", source="", stdout=self.out)
        self.interp.echo = True
        self.history: list[str] = []
        self.builtin_names = self._snapshot_builtins()
        self.addons: list[addon_lib.Addon] = []
        self.addon_errors: list[tuple[str, str]] = []
        self.custom_commands: dict[
            str, tuple[addon_lib.Addon, addon_lib.AddonCommand]
        ] = {}
        if load_addons:
            self._load_addons()

    # ------------------------------------------------------------------
    def run(self) -> int:
        self._banner()
        buffer: list[str] = []

        while True:
            prompt = "... " if buffer else ">>> "
            try:
                line = input(style.bold(prompt, self.color))
            except EOFError:
                self.out.write("\n")
                return 0
            except KeyboardInterrupt:
                buffer.clear()
                self.out.write("\n")
                self._note("interrupted")
                continue

            if not buffer and line.strip().startswith(":"):
                if line.strip():
                    self.history.append(line.rstrip())
                status = self._command(line.strip())
                if status is not None:
                    return status
                continue

            if line.strip():
                self.history.append(line.rstrip())
            buffer.append(line)
            source = "\n".join(buffer)
            if needs_more(source):
                continue

            buffer.clear()
            self.execute(source, "<repl>")

    # ------------------------------------------------------------------
    def execute(self, source: str, filename: str) -> bool:
        """Parse and run a snippet.  Returns True when it ran without errors."""
        return self._run_source(source, filename)

    def _run_source(
        self,
        source: str,
        filename: str,
        env: Environment | None = None,
    ) -> bool:
        """Parse and run ``source``, optionally inside a child environment."""
        self.interp.set_source(filename, source)
        try:
            program = Parser(source, filename).parse()
            if env is None:
                self.interp.run(program)
            else:
                self.interp.execute_block(
                    program.statements, env, nested=False
                )
            return True
        except VoltzError as error:
            self.out.write(format_error(error, color=self.color) + "\n")
            return False
        except SystemExit:
            raise
        except RecursionError:
            self.out.write(
                format_error(
                    VoltzError(
                        "Maximum recursion depth reached",
                        kind="RuntimeError",
                        filename=filename,
                        source=source,
                        hint="Check that your recursive function eventually stops.",
                    ),
                    color=self.color,
                )
                + "\n"
            )
            return False
        except KeyboardInterrupt:
            self.out.write("\n")
            self._note("interrupted")
            return False

    # ------------------------------------------------------------------
    def _banner(self) -> None:
        from . import __version__

        title = style.bold("Voltz", self.color) + style.cyan(
            f" {__version__}", self.color
        )
        self.out.write(title + style.grey(" - a small language with a spark", self.color) + "\n")
        self.out.write(
            style.grey(
                "Type :help for commands, Ctrl+D (Ctrl+Z on Windows) to exit.",
                self.color,
            )
            + "\n\n"
        )

    def _note(self, message: str) -> None:
        self.out.write(style.grey(message, self.color) + "\n")

    # ------------------------------------------------------------------
    def _command(self, line: str) -> int | None:
        parts = line.split(maxsplit=1)
        command = parts[0]
        argument = parts[1].strip() if len(parts) > 1 else ""

        if command in (":quit", ":q", ":exit"):
            return 0
        if command == ":help":
            self._show_help(argument)
            return None
        if command in (":vars", ":var_list"):
            self._show_vars()
            return None
        if command == ":var_build":
            self._var_build(argument)
            return None
        if command == ":var_change":
            self._var_change(argument)
            return None
        if command == ":var_show":
            self._var_show(argument)
            return None
        if command in (":var_delete", ":var_del"):
            self._var_delete(argument)
            return None
        if command == ":var_add":
            self._var_add(argument)
            return None
        if command == ":builtins":
            self._show_builtins()
            return None
        if command == ":type":
            self._show_type(argument)
            return None
        if command == ":time":
            self._time_source(argument)
            return None
        if command == ":tokens":
            self._tokens(argument)
            return None
        if command == ":ast":
            self._ast(argument)
            return None
        if command == ":history":
            self._history(argument)
            return None
        if command == ":pwd":
            self._pwd()
            return None
        if command == ":cd":
            self._cd(argument)
            return None
        if command == ":ls":
            self._ls(argument)
            return None
        if command == ":add_customs":
            self._add_customs(argument)
            return None
        if command == ":addons":
            self._show_addons()
            return None
        if command == ":examples":
            self._show_examples()
            return None
        if command == ":version":
            from . import __version__

            self.out.write(f"Voltz {__version__}\n")
            return None
        if command == ":about":
            self._about()
            return None
        if command == ":reset":
            self.interp = Interpreter(
                filename="<repl>", source="", stdout=self.out
            )
            self.interp.echo = True
            self.builtin_names = self._snapshot_builtins()
            for addon in self.addons:
                self._run_setup(addon)
            self._note("session reset")
            return None
        if command == ":clear":
            self.out.write("\033[2J\033[H")
            return None
        if command in (":load", ":run"):
            if not argument:
                self._note(f"usage: {command} <file.voltz>")
                return None
            self._load(argument)
            return None
        if command == ":voltz_ide":
            self._launch_ide(argument)
            return None
        if command == ":shell":
            from .shell import Shell

            Shell(color=self.color, stdout=self.out).run()
            self._note("back in the Voltz REPL")
            return None

        custom = self.custom_commands.get(command.lower())
        if custom is not None:
            self._run_custom(custom, argument)
            return None

        self._note(f"unknown command {command!r} - type :help")
        return None

    def _show_vars(self) -> None:
        visible = self.interp.globals.visible()
        shown = 0
        for name, value in visible.items():
            if isinstance(value, NativeFunction):
                continue
            if name in ("Math", "args") or name.startswith("__"):
                continue

            self.out.write(f"{name} = {voltz_repr(value)}\n")
            shown += 1
        if shown == 0:
            self._note("no variables yet")

    # ------------------------------------------------------------------
    # Inspection, timing and filesystem commands
    # ------------------------------------------------------------------
    def _snapshot_builtins(self) -> list[str]:
        """Names installed by ``install_builtins`` for the current session."""
        return sorted(self.interp.globals.consts)

    def _show_builtins(self) -> None:
        items: list[str] = []
        for name in self.builtin_names:
            found, value = self.interp.globals.get(name)
            if not found:
                continue
            label = (
                "function"
                if isinstance(value, NativeFunction)
                else type_name(value)
            )
            items.append(f"{name} ({label})")

        if not items:
            self._note("no built-ins found")
            return

        width = max(len(item) for item in items) + 2
        columns = 3 if width * 3 <= 90 else 2 if width * 2 <= 90 else 1
        for start in range(0, len(items), columns):
            row = items[start : start + columns]
            line = "".join(item.ljust(width) for item in row).rstrip()
            self.out.write(line + "\n")
        self._note(f"{len(items)} built-ins")

    def _show_type(self, argument: str) -> None:
        expression = argument.strip().rstrip(";").strip()
        if not expression:
            self._note("usage: :type <expression>")
            return

        previous_echo = self.interp.echo
        self.interp.echo = False
        try:
            self._run_source(f"print(type({expression}));", "<repl>")
        finally:
            self.interp.echo = previous_echo

    def _time_source(self, argument: str) -> None:
        source = argument.strip()
        if not source:
            self._note("usage: :time <code>")
            return

        started = time.perf_counter()
        ok = self._run_source(source, "<timer>")
        elapsed = time.perf_counter() - started
        if ok:
            self._note(f"took {_format_seconds(elapsed)}")

    def _tokens(self, argument: str) -> None:
        source = argument.strip()
        if not source:
            self._note("usage: :tokens <code>")
            return

        from .lexer import Lexer

        try:
            tokens = list(Lexer(source, "<repl>").scan())
        except VoltzError as error:
            self.out.write(format_error(error, color=self.color) + "\n")
            return

        for token in tokens:
            self.out.write(
                f"{token.line:>4}:{token.col:<4} "
                f"{token.type:<12} {token.lexeme!r}\n"
            )
        self._note(f"{len(tokens)} tokens")

    def _ast(self, argument: str) -> None:
        source = argument.strip()
        if not source:
            self._note("usage: :ast <code>")
            return

        try:
            program = Parser(source, "<repl>").parse()
        except VoltzError as error:
            self.out.write(format_error(error, color=self.color) + "\n")
            return

        self.out.write(repr(program) + "\n")

    def _history(self, argument: str) -> None:
        text = argument.strip().lower()
        if text in ("clear", "reset"):
            self.history.clear()
            self._note("history cleared")
            return

        limit = 20
        if text:
            try:
                limit = max(1, int(text))
            except ValueError:
                self._note("usage: :history [count|clear]")
                return

        if not self.history:
            self._note("no history yet")
            return

        start = max(0, len(self.history) - limit)
        for number, entry in enumerate(self.history[start:], start + 1):
            self.out.write(f"{number:>4}  {entry}\n")

    def _pwd(self) -> None:
        self.out.write(os.getcwd() + "\n")

    def _cd(self, argument: str) -> None:
        target = argument.strip() or str(Path.home())
        path = Path(target).expanduser()
        try:
            os.chdir(path)
        except OSError as error:
            self._note(f"could not change directory: {error}")
            return
        self.out.write(os.getcwd() + "\n")

    def _ls(self, argument: str) -> None:
        target = argument.strip() or "."
        path = Path(target).expanduser()
        if not path.is_dir():
            self._note(f"not a directory: {target}")
            return

        try:
            entries = sorted(
                path.iterdir(),
                key=lambda entry: (not entry.is_dir(), entry.name.lower()),
            )
        except OSError as error:
            self._note(f"could not list {target}: {error}")
            return

        if not entries:
            self._note("(empty directory)")
            return

        shown = entries[:200]
        for entry in shown:
            marker = "/" if entry.is_dir() else ""
            self.out.write(f"{entry.name}{marker}\n")
        if len(entries) > len(shown):
            self._note(f"... and {len(entries) - len(shown)} more")

    # ------------------------------------------------------------------
    # Help and addons
    # ------------------------------------------------------------------
    def _show_help(self, argument: str = "") -> None:
        topic = argument.strip()
        if topic:
            self._show_command_help(topic)
            return

        self.out.write(HELP)
        if not self.custom_commands:
            self._note(
                "no custom commands yet - install one with :add_customs"
            )
            return

        self.out.write("\nCustom commands\n")
        for key in sorted(self.custom_commands):
            addon, spec = self.custom_commands[key]
            usage = f" {spec.usage}" if spec.usage else ""
            label = f"  {key}{usage}"
            description = spec.description or "(no description)"
            self.out.write(
                f"{label:<28} {description}  [{addon.display_name}]\n"
            )

    def _show_command_help(self, topic: str) -> None:
        key = topic if topic.startswith(":") else f":{topic}"
        key = _ALIASES.get(key, key).lower()

        for usage, description in COMMANDS:
            if usage.split()[0].lower() == key:
                self.out.write(f"{usage}\n  {description}\n")
                if key == ":help":
                    self._note("example: :help var_build")
                return

        custom = self.custom_commands.get(key)
        if custom is not None:
            addon, spec = custom
            usage = f" {spec.usage}" if spec.usage else ""
            self.out.write(f"{spec.command}{usage}\n")
            if spec.description:
                self.out.write(f"  {spec.description}\n")
            self.out.write(f"  from addon {addon.display_name}\n")
            return

        self._note(f"unknown command {topic!r} - type :help")

    def _load_addons(self) -> None:
        for path, addon, error in addon_lib.discover():
            if addon is None:
                self.addon_errors.append(
                    (str(path), error or "invalid addon file")
                )
                continue
            self._register_addon(addon)
            self._run_setup(addon)

        for path, message in self.addon_errors:
            self._note(f"addon warning: {message}")

    def _register_addon(self, addon: addon_lib.Addon) -> None:
        for spec in addon.commands:
            key = spec.command
            if key in BUILTIN_COMMANDS:
                continue
            existing = self.custom_commands.get(key)
            if (
                existing is not None
                and existing[0].name.lower() != addon.name.lower()
            ):
                continue
            self.custom_commands[key] = (addon, spec)

        self.addons = [
            item
            for item in self.addons
            if item.name.lower() != addon.name.lower()
        ]
        self.addons.append(addon)

    def _run_setup(self, addon: addon_lib.Addon) -> None:
        if addon.setup:
            self.execute(addon.setup, f"<addon:{addon.name}>")

    def _command_conflicts(
        self, addon: addon_lib.Addon
    ) -> list[tuple[str, str]]:
        conflicts: list[tuple[str, str]] = []
        for spec in addon.commands:
            key = spec.command
            if key in BUILTIN_COMMANDS:
                conflicts.append((key, "is a built-in command"))
                continue
            existing = self.custom_commands.get(key)
            if (
                existing is not None
                and existing[0].name.lower() != addon.name.lower()
            ):
                conflicts.append(
                    (
                        key,
                        "is already provided by addon "
                        f"'{existing[0].display_name}'",
                    )
                )
        return conflicts

    def _run_custom(
        self,
        custom: tuple[addon_lib.Addon, addon_lib.AddonCommand],
        argument: str,
    ) -> None:
        addon, spec = custom
        if spec.file:
            path = resource_path(spec.file)
            if not path.is_file():
                self._note(f"addon file not found: {spec.file}")
                return
            self._load(str(path))
            return

        env = Environment(self.interp.globals)
        env.define("arg", argument, const=True)
        env.define("argv", argument.split(), const=True)
        env.define("addon", addon.name, const=True)
        self._run_source(spec.code, f"<addon:{addon.name}>", env)

    def _add_customs(self, argument: str) -> None:
        text = argument.strip()
        if not text:
            prompted = self._prompt(
                "Path to the .addon file (or 'list'): "
            )
            if prompted is None:
                return
            text = prompted.strip()

        if not text:
            self._note("no addon file given")
            return

        lowered = text.lower()
        if lowered in ("list", "ls", "installed"):
            self._show_addons()
            return
        if lowered in ("help", "?", "format"):
            self._addon_help()
            return
        if lowered in ("dir", "path", "folder"):
            self.out.write(str(addon_lib.addons_dir()) + "\n")
            return

        for prefix in ("remove ", "uninstall ", "delete ", "rm "):
            if lowered.startswith(prefix):
                self._remove_addon(text[len(prefix):].strip())
                return
        if lowered in ("remove", "uninstall", "delete", "rm"):
            prompted = self._prompt("Which addon should I remove? ")
            if prompted is None:
                return
            self._remove_addon(prompted.strip())
            return

        self._install_addon_file(text)

    def _install_addon_file(self, path: str) -> None:
        location = addon_lib.resolve_addon_path(path)
        try:
            addon = addon_lib.load_addon(location)
        except addon_lib.AddonError as error:
            self._note(f"could not install addon: {error}")
            return

        conflicts = self._command_conflicts(addon)
        if conflicts:
            self._note(
                f"cannot install '{addon.display_name}' - "
                "command conflicts:"
            )
            for key, reason in conflicts:
                self._note(f"  {key} {reason}")
            return

        try:
            installed, destination = addon_lib.install_addon(location)
        except addon_lib.AddonError as error:
            self._note(f"could not install addon: {error}")
            return

        self._register_addon(installed)
        self._run_setup(installed)
        self.out.write(
            f"installed addon '{installed.display_name}' "
            f"({len(installed.commands)} commands)\n"
        )
        for spec in installed.commands:
            usage = f" {spec.usage}" if spec.usage else ""
            self.out.write(f"  {spec.command}{usage}\n")
        self._note(f"saved to {destination}")

    def _show_addons(self) -> None:
        folder = addon_lib.addons_dir()
        if not self.addons and not self.addon_errors:
            self._note("no addons installed")
            self._note("install one with :add_customs <file.addon>")
            self._note(f"addons folder: {folder}")
            return

        self.out.write(f"Installed addons ({len(self.addons)})\n")
        for addon in self.addons:
            description = f" - {addon.description}" if addon.description else ""
            self.out.write(
                f"  {addon.display_name} {addon.version}{description}\n"
            )
            for spec in addon.commands:
                usage = f" {spec.usage}" if spec.usage else ""
                summary = f"  {spec.description}" if spec.description else ""
                self.out.write(f"    {spec.command}{usage}{summary}\n")

        if self.addon_errors:
            self.out.write("Problems\n")
            for path, message in self.addon_errors:
                self.out.write(f"  {path}: {message}\n")

        self._note(f"addons folder: {folder}")

    def _remove_addon(self, name: str) -> None:
        if not name:
            self._note("no addon name given")
            return

        removed = addon_lib.remove_addon(name)
        if removed is None:
            self._note(f"no addon named '{name}'")
            return

        wanted = name.strip().lstrip(":").lower()

        def belongs(addon: addon_lib.Addon) -> bool:
            if addon.name.lower() == wanted:
                return True
            return (
                addon.path is not None
                and addon.path.stem.lower() == wanted
            )

        self.custom_commands = {
            key: value
            for key, value in self.custom_commands.items()
            if not belongs(value[0])
        }
        self.addons = [
            addon for addon in self.addons if not belongs(addon)
        ]
        self._note(f"removed addon '{name}' ({removed.name})")

    def _addon_help(self) -> None:
        self.out.write(
            "Addon files are JSON with a .addon extension:\n"
            "{\n"
            '  "format": "voltz-addon",\n'
            '  "name": "my-commands",\n'
            '  "version": "1.0.0",\n'
            '  "commands": [\n'
            '    {"name": "hello", "usage": "<name>",\n'
            '     "description": "Say hello.",\n'
            '     "code": "print(\\"hello, \\" + arg + \\"!\\");"}\n'
            "  ]\n"
            "}\n"
        )
        self._note("inside code: arg is the raw text, argv is the word list")
        self._note("install with :add_customs <file.addon>")

    # ------------------------------------------------------------------
    # Variable commands
    # ------------------------------------------------------------------
    def _prompt(self, message: str) -> str | None:
        try:
            return input(style.cyan(message, self.color))
        except EOFError:
            self.out.write("\n")
            self._note("cancelled")
            return None
        except KeyboardInterrupt:
            self.out.write("\n")
            self._note("cancelled")
            return None

    @staticmethod
    def _parse_number(text: str) -> int | float:
        cleaned = text.strip().replace("_", "")
        if cleaned.lower() in ("none", "nil", "null"):
            return 0
        if any(char in cleaned for char in ".eE"):
            value = float(cleaned)
            if not (float("-inf") < value < float("inf")):
                raise ValueError
            return value
        return int(cleaned, 10)

    def _check_name(self, name: str) -> bool:
        if not name:
            self._note("a variable needs a name")
            return False
        if not _IDENTIFIER.match(name):
            self._note(
                "names must start with a letter or _ and contain only "
                "letters, digits and _"
            )
            return False
        if name in KEYWORDS:
            self._note(f"'{name}' is a keyword and cannot be a variable name")
            return False
        if name in self.interp.globals.consts:
            self._note(f"'{name}' is a built-in and cannot be replaced")
            return False
        return True

    def _var_build(self, argument: str) -> None:
        if argument:
            parts = argument.split(maxsplit=1)
            name = parts[0]
            start_text = parts[1] if len(parts) > 1 else ""
        else:
            prompted = self._prompt(
                "What would you like to name your variable? "
            )
            if prompted is None:
                return
            name = prompted.strip()
            prompted = self._prompt(
                "Start number (blank for 0, or 'none'): "
            )
            if prompted is None:
                return
            start_text = prompted

        if not self._check_name(name):
            return
        if name in self.interp.globals.values:
            self._note(
                f"variable '{name}' already exists - use :var_change {name} "
                f"or :var_delete {name}"
            )
            return

        if not start_text.strip():
            start: int | float = 0
        else:
            try:
                start = self._parse_number(start_text)
            except ValueError:
                self._note(f"'{start_text.strip()}' is not a number")
                return

        self.interp.globals.define(name, start, const=False)
        self.out.write(f"{name} = {voltz_repr(start)}\n")
        self._note(f"created variable '{name}'")

    def _var_change(self, argument: str) -> None:
        if argument:
            parts = argument.split(maxsplit=1)
            name = parts[0]
            value_text = parts[1] if len(parts) > 1 else None
        else:
            prompted = self._prompt("What is the name of your variable? ")
            if prompted is None:
                return
            name = prompted.strip()
            value_text = None

        if not name:
            self._note("a variable needs a name")
            return

        if value_text is None:
            prompted = self._prompt("New value: ")
            if prompted is None:
                return
            value_text = prompted

        if not value_text.strip():
            self._note("change cancelled - no value given")
            return

        try:
            value = self._parse_number(value_text)
        except ValueError:
            self._note(f"'{value_text.strip()}' is not a number")
            return

        status = self.interp.globals.assign(name, value)
        if status == "missing":
            self._note(
                f"no variable named '{name}' - use :var_build {name}"
            )
            return
        if status == "const":
            self._note(f"'{name}' is a constant and cannot be changed")
            return

        self.out.write(f"{name} = {voltz_repr(value)}\n")

    def _var_show(self, argument: str) -> None:
        name = argument.strip()
        if not name:
            prompted = self._prompt("Which variable? ")
            if prompted is None:
                return
            name = prompted.strip()
        if not name:
            self._note("a variable needs a name")
            return

        found, value = self.interp.globals.get(name)
        if not found:
            self._note(f"no variable named '{name}'")
            return
        self.out.write(f"{name} = {voltz_repr(value)}\n")

    def _var_delete(self, argument: str) -> None:
        name = argument.strip()
        if not name:
            prompted = self._prompt("Which variable should I delete? ")
            if prompted is None:
                return
            name = prompted.strip()
        if not name:
            self._note("a variable needs a name")
            return

        if name in self.interp.globals.consts:
            self._note(f"'{name}' is a built-in and cannot be deleted")
            return
        if name not in self.interp.globals.values:
            self._note(f"no variable named '{name}'")
            return

        del self.interp.globals.values[name]
        self.interp.globals.consts.discard(name)
        self._note(f"deleted variable '{name}'")

    def _var_add(self, argument: str) -> None:
        if argument:
            parts = argument.split(maxsplit=1)
            name = parts[0]
            amount_text = parts[1] if len(parts) > 1 else None
        else:
            prompted = self._prompt("Which variable should I add to? ")
            if prompted is None:
                return
            name = prompted.strip()
            amount_text = None

        if not name:
            self._note("a variable needs a name")
            return

        if amount_text is None:
            prompted = self._prompt("How much? (blank for 1): ")
            if prompted is None:
                return
            amount_text = prompted

        if not amount_text.strip():
            amount: int | float = 1
        else:
            try:
                amount = self._parse_number(amount_text)
            except ValueError:
                self._note(f"'{amount_text.strip()}' is not a number")
                return

        found, current = self.interp.globals.get(name)
        if not found:
            self._note(
                f"no variable named '{name}' - use :var_build {name}"
            )
            return
        if not is_number(current):
            self._note(f"'{name}' is not a number")
            return

        status = self.interp.globals.assign(name, current + amount)
        if status == "const":
            self._note(f"'{name}' is a constant and cannot be changed")
            return

        self.out.write(f"{name} = {voltz_repr(current + amount)}\n")

    # ------------------------------------------------------------------
    def _show_examples(self) -> None:
        root = resource_path("examples")
        if not root.is_dir():
            self._note("no examples are bundled with this install")
            return
        for path in sorted(root.rglob("*.voltz")):
            self.out.write(f"{path.relative_to(root)}\n")
        self._note("run one with :load <file> or voltz <file>")

    def _about(self) -> None:
        from . import __version__

        self.out.write(
            f"Voltz {__version__} - a small language with a spark\n"
        )
        self.out.write(
            "Hand-written lexer, parser and interpreter. No dependencies.\n"
        )
        self.out.write("https://github.com/CodeMan924/voltz\n")
        self.out.write("Type :help for commands.\n")

    # ------------------------------------------------------------------
    def _load(self, path: str) -> None:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
        except OSError as error:
            self._note(f"could not read {path}: {error.strerror or error}")
            return

        previous_echo = self.interp.echo
        self.interp.echo = False
        try:
            ok = self.execute(source, path)
        finally:
            self.interp.echo = previous_echo

        if ok:
            self._note(f"loaded {path}")

    def _launch_ide(self, argument: str) -> None:
        from . import ide

        target = argument or None
        try:
            ide.launch(target)
        except OSError as error:
            self._note(f"could not start the Voltz IDE: {error}")
            return

        if target:
            self._note(f"launching Voltz IDE with {target}")
        else:
            self._note("launching Voltz IDE - the REPL stays open")
