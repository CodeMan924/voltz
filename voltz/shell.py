"""The Voltz command prompt: a small shell for Windows, macOS and Linux.

Start it with ``voltz shell`` or the ``voltz-shell`` entry point.  Built-in
commands handle everyday navigation; anything else is handed to the operating
system's shell (``cmd.exe`` on Windows, ``/bin/sh`` elsewhere).

The shell is deliberately dependency-free and uses only the standard library.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__, style
from .errors import VoltzError, format_error
from .interpreter import Interpreter
from .parser import Parser

try:  # arrow-key history on macOS and Linux
    import readline
except ImportError:  # pragma: no cover - Windows
    readline = None


HELP = """\
Voltz shell commands
  help                 show this help (also: ?)
  cd [dir]             change directory (no arg: home, -: previous)
  pwd                  print the working directory
  ls [dir]             list a directory (also: dir)
  cat <file...>        print files (also: type)
  echo <text>          print text
  env [name[=value]]   show or set environment variables (also: export)
  which <command>      locate a command on PATH (also: where)
  history [n|clear]    browse this session
  clear                clear the screen (also: cls)
  run <file> [args]    run a Voltz program
  repl                 open the Voltz REPL
  ide [file]           open the Voltz desktop IDE
  voltz <args...>      run any voltz command
  version              print the version
  exit [code]          leave the shell
Anything else is passed to your operating system's shell.
"""


def _split(line: str) -> list[str]:
    """Split a command line, keeping quoted arguments together."""
    tokens: list[str] = []
    current: list[str] = []
    quote = ""
    index = 0

    while index < len(line):
        char = line[index]
        if quote:
            if (
                char == "\\"
                and index + 1 < len(line)
                and line[index + 1] == quote
            ):
                current.append(quote)
                index += 2
                continue
            if char == quote:
                quote = ""
            else:
                current.append(char)
        elif char in "\"'":
            quote = char
        elif char.isspace():
            if current:
                tokens.append("".join(current))
                current = []
        else:
            current.append(char)
        index += 1

    if current:
        tokens.append("".join(current))
    return tokens


class Shell:
    def __init__(
        self,
        color: bool = True,
        stdout=None,
        stdin=None,
        load_history: bool = True,
    ) -> None:
        self.out = stdout or sys.stdout
        self.color = color
        self.history: list[str] = []
        self.previous_dir: str | None = None
        self.last_status = 0
        self._readline = readline
        self._persist_history = load_history
        if load_history and self._readline is not None:
            try:
                self._readline.read_history_file(self._history_file())
            except OSError:
                pass

    # ------------------------------------------------------------------
    def run(self) -> int:
        self._banner()
        try:
            while True:
                try:
                    line = input(self.prompt_text())
                except EOFError:
                    self.out.write("\n")
                    return self.last_status
                except KeyboardInterrupt:
                    self.out.write("\n")
                    continue

                text = line.strip()
                if not text:
                    continue

                self.history.append(text)
                if self._readline is not None:
                    self._readline.add_history(text)

                status = self._command(text)
                if status is not None:
                    return status
        finally:
            self._save_history()

    # ------------------------------------------------------------------
    def _banner(self) -> None:
        title = style.bold("Voltz Shell", self.color) + style.cyan(
            f" {__version__}", self.color
        )
        self.out.write(
            title
            + style.grey(" - a small language with a spark", self.color)
            + "\n"
        )
        self.out.write(
            style.grey(
                "Type help for commands, exit to leave. "
                "External commands run in your OS shell.",
                self.color,
            )
            + "\n\n"
        )

    def prompt_text(self) -> str:
        shown = self._format_cwd(os.getcwd())
        if not self.color:
            return f"voltz {shown}> "
        return (
            style.cyan("voltz", True)
            + " "
            + style.blue(shown, True)
            + style.grey("> ", True)
        )

    @staticmethod
    def _format_cwd(path: str) -> str:
        home = str(Path.home())
        try:
            relative = os.path.relpath(path, home)
        except ValueError:  # different drive on Windows
            return path
        if relative == ".":
            return "~"
        if relative == ".." or relative.startswith(".." + os.sep):
            return path
        return "~" + os.sep + relative

    @staticmethod
    def _history_file() -> Path:
        return Path.home() / ".voltz_shell_history"

    def _save_history(self) -> None:
        if self._readline is None or not self._persist_history:
            return
        try:
            self._readline.set_history_length(1000)
            self._readline.write_history_file(self._history_file())
        except OSError:
            pass

    # ------------------------------------------------------------------
    def _note(self, message: str) -> None:
        self.out.write(style.grey(message, self.color) + "\n")

    def _error(self, message: str) -> None:
        self.out.write(style.red(message, self.color) + "\n")

    def _command(self, line: str) -> int | None:
        tokens = _split(line)
        if not tokens:
            return None

        word = tokens[0]
        arguments = tokens[1:]
        lowered = word.lower().lstrip(":")

        if lowered in ("exit", "quit", "logout"):
            if arguments:
                try:
                    return int(arguments[0])
                except ValueError:
                    self._error("exit: code must be a whole number")
                    return None
            return self.last_status

        if lowered in ("help", "?"):
            self.out.write(HELP)
            return None

        if lowered in ("version", "-v", "--version"):
            self.out.write(
                f"Voltz Shell {__version__} on Python "
                f"{sys.version.split()[0]}\n"
            )
            return None

        if lowered in ("clear", "cls"):
            self.out.write("\033[2J\033[H")
            return None

        if lowered == "cd":
            self._cd(arguments)
            return None
        if lowered == "pwd":
            self.out.write(os.getcwd() + "\n")
            self.last_status = 0
            return None
        if lowered in ("ls", "dir"):
            self._ls(arguments)
            return None
        if lowered in ("cat", "type"):
            self._cat(arguments)
            return None
        if lowered == "echo":
            self.out.write(" ".join(arguments) + "\n")
            self.last_status = 0
            return None
        if lowered in ("env", "export"):
            self._env(arguments)
            return None
        if lowered in ("which", "where"):
            self._which(arguments)
            return None
        if lowered == "history":
            self._show_history(arguments)
            return None
        if lowered == "run":
            self._run_command(arguments)
            return None
        if lowered == "repl":
            from .repl import Repl

            self.last_status = Repl(color=self.color).run()
            return None
        if lowered == "ide":
            self._launch_ide(arguments)
            return None
        if lowered == "voltz":
            self._voltz(arguments)
            return None

        self._external(line)
        return None

    # ------------------------------------------------------------------
    # Built-in commands
    # ------------------------------------------------------------------
    def _cd(self, arguments: list[str]) -> None:
        current = os.getcwd()

        if not arguments:
            target = str(Path.home())
        elif arguments[0] == "-":
            if self.previous_dir is None:
                self._note("cd: no previous directory")
                self.last_status = 1
                return
            target = self.previous_dir
        else:
            target = " ".join(arguments)

        path = Path(os.path.expandvars(target)).expanduser()
        try:
            os.chdir(path)
        except OSError as error:
            self._error(f"cd: {target}: {error.strerror or error}")
            self.last_status = 1
            return

        self.previous_dir = current
        self.last_status = 0
        if arguments and arguments[0] == "-":
            self.out.write(os.getcwd() + "\n")

    def _ls(self, arguments: list[str]) -> None:
        target = arguments[0] if arguments else "."
        path = Path(os.path.expandvars(target)).expanduser()
        if not path.is_dir():
            self._error(f"ls: {target}: not a directory")
            self.last_status = 1
            return

        try:
            entries = sorted(
                path.iterdir(),
                key=lambda entry: (not entry.is_dir(), entry.name.lower()),
            )
        except OSError as error:
            self._error(f"ls: {target}: {error.strerror or error}")
            self.last_status = 1
            return

        if not entries:
            self._note("(empty directory)")
        for entry in entries[:200]:
            marker = "/" if entry.is_dir() else ""
            self.out.write(f"{entry.name}{marker}\n")
        if len(entries) > 200:
            self._note(f"... and {len(entries) - 200} more")
        self.last_status = 0

    def _cat(self, arguments: list[str]) -> None:
        if not arguments:
            self._note("usage: cat <file...>")
            self.last_status = 1
            return

        for name in arguments:
            path = Path(os.path.expandvars(name)).expanduser()
            if not path.is_file():
                self._error(f"cat: {name}: not a file")
                self.last_status = 1
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as error:
                self._error(f"cat: {name}: {error.strerror or error}")
                self.last_status = 1
                continue
            self.out.write(text)
            if text and not text.endswith("\n"):
                self.out.write("\n")
        self.last_status = 0

    def _env(self, arguments: list[str]) -> None:
        if not arguments:
            for name in sorted(os.environ):
                self.out.write(f"{name}={os.environ[name]}\n")
            self.last_status = 0
            return

        text = " ".join(arguments)
        if "=" in text:
            name, value = text.split("=", 1)
            name = name.strip()
            if not name:
                self._note("env: a variable name is required")
                self.last_status = 1
                return
            os.environ[name] = value
            self.out.write(f"{name}={value}\n")
            self.last_status = 0
            return

        name = text.strip()
        if name in os.environ:
            self.out.write(f"{name}={os.environ[name]}\n")
            self.last_status = 0
        else:
            self._note(f"env: {name} is not set")
            self.last_status = 1

    def _which(self, arguments: list[str]) -> None:
        if not arguments:
            self._note("usage: which <command>")
            self.last_status = 1
            return

        target = " ".join(arguments)
        found = shutil.which(target)
        if found:
            self.out.write(found + "\n")
            self.last_status = 0
        else:
            self._error(f"which: {target}: not found")
            self.last_status = 1

    def _show_history(self, arguments: list[str]) -> None:
        text = arguments[0].lower() if arguments else ""
        if text in ("clear", "reset"):
            self.history.clear()
            if self._readline is not None:
                try:
                    self._readline.clear_history()
                except AttributeError:  # pragma: no cover - platform dependent
                    pass
            self._note("history cleared")
            return

        limit = 20
        if text:
            try:
                limit = max(1, int(text))
            except ValueError:
                self._note("usage: history [count|clear]")
                return

        if not self.history:
            self._note("no history yet")
            return

        start = max(0, len(self.history) - limit)
        for number, entry in enumerate(self.history[start:], start + 1):
            self.out.write(f"{number:>4}  {entry}\n")

    # ------------------------------------------------------------------
    # Voltz integration
    # ------------------------------------------------------------------
    def _run_command(self, arguments: list[str]) -> None:
        if not arguments:
            self._note("usage: run <file.voltz> [args...]")
            self.last_status = 1
            return
        self.last_status = self._run_program(arguments[0], arguments[1:])

    def _run_program(self, name: str, arguments: list[str]) -> int:
        path = Path(os.path.expandvars(name)).expanduser()
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as error:
            self._error(f"run: {name}: {error.strerror or error}")
            return 2

        interpreter = Interpreter(
            filename=str(path), source=source, stdout=self.out
        )
        interpreter.globals.define("args", list(arguments))
        try:
            interpreter.run(Parser(source, str(path)).parse())
        except VoltzError as error:
            self.out.write(format_error(error, color=self.color) + "\n")
            return 1
        except SystemExit as signal:
            code = signal.code
            return int(code) if isinstance(code, int) else 0
        except RecursionError:
            self.out.write(
                format_error(
                    VoltzError(
                        "Maximum recursion depth reached",
                        kind="RuntimeError",
                        filename=str(path),
                        source=source,
                        hint="Check that your recursive function eventually stops.",
                    ),
                    color=self.color,
                )
                + "\n"
            )
            return 1
        except KeyboardInterrupt:
            self.out.write("\n")
            return 130
        return 0

    def _voltz(self, arguments: list[str]) -> None:
        from .cli import main as cli_main

        try:
            self.last_status = int(cli_main(list(arguments)))
        except SystemExit as signal:
            code = signal.code
            self.last_status = int(code) if isinstance(code, int) else 0
        except KeyboardInterrupt:
            self.out.write("\n")
            self.last_status = 130

    def _launch_ide(self, arguments: list[str]) -> None:
        from . import ide

        try:
            ide.launch(arguments[0] if arguments else None)
        except OSError as error:
            self._error(f"ide: {error}")
            self.last_status = 1
            return
        self.last_status = 0

    # ------------------------------------------------------------------
    def _external(self, line: str) -> None:
        try:
            completed = subprocess.run(line, shell=True)
            self.last_status = int(completed.returncode)
        except KeyboardInterrupt:
            self.out.write("\n")
            self._note("^C")
            self.last_status = 130
        except OSError as error:
            self._error(f"could not run: {error}")
            self.last_status = 127


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    color = style.supports_color(sys.stdout)
    if "--no-color" in arguments:
        color = False
    return Shell(color=color).run()
