"""Launcher for the Voltz desktop IDE.

The GUI lives in :mod:`voltz.ide_app` and imports Tkinter.  This module stays
import-safe so the CLI and REPL can offer the IDE without importing Tk, and
so ``:voltz_ide`` can start it as a separate background process.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .runtime import is_frozen, resource_path

USAGE = """\
Voltz IDE - a small editor for Voltz programs

Usage:
  voltz ide [file.voltz]      open the IDE, optionally with a file
  python -m voltz.ide [file] same thing
"""


def gui_python() -> str:
    """Return an executable that hosts the Tk GUI without a console."""
    if is_frozen():
        return sys.executable

    executable = Path(sys.executable)
    if os.name == "nt":
        candidate = executable.with_name("pythonw.exe")
        if candidate.exists():
            return str(candidate)
    return str(executable)


def console_python() -> str:
    """Return a Python executable suitable for running programs."""
    if is_frozen():
        return sys.executable

    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        candidate = executable.with_name("python.exe")
        if candidate.exists():
            return str(candidate)
    return str(executable)


def build_launch_command(path: str | None = None) -> list[str]:
    if is_frozen():
        command = [sys.executable, "ide"]
    else:
        command = [gui_python(), "-m", "voltz.ide"]
    if path:
        command.append(str(path))
    return command


def project_root() -> Path:
    return resource_path()


def launch(path: str | None = None) -> subprocess.Popen:
    """Start the IDE in its own process and return immediately."""
    environment = os.environ.copy()
    if not is_frozen():
        root = str(project_root())
        existing = environment.get("PYTHONPATH")
        environment["PYTHONPATH"] = root + (
            os.pathsep + existing if existing else ""
        )

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    log_path = Path(tempfile.gettempdir()) / "voltz-ide.log"

    # pythonw has no console; keep a log so startup failures are not invisible.
    log = open(log_path, "a", encoding="utf-8")
    try:
        process = subprocess.Popen(
            build_launch_command(path),
            cwd=os.getcwd(),
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            close_fds=True,
        )
    finally:
        log.close()
    return process


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] in ("-h", "--help"):
        sys.stdout.write(USAGE)
        return 0

    try:
        from .ide_app import run_app
    except ImportError as error:
        sys.stderr.write(
            "Voltz IDE needs Tkinter, which is missing from this Python:\n"
            f"  {error}\n\n"
            "Install the standard Windows Python build from python.org, or use\n"
            "the REPL and command line instead.\n"
        )
        return 1

    return run_app(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
