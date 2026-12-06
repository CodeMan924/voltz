"""Tiny ANSI styling helpers used by the CLI and the REPL."""

from __future__ import annotations

import os
import sys

_RESET = "\033[0m"

_windows_vt_checked = False
_windows_vt_enabled = False


def _enable_windows_vt() -> bool:
    """Turn on ANSI escape processing for the current Windows console.

    Legacy ``cmd.exe`` consoles accept colour codes only after
    ``ENABLE_VIRTUAL_TERMINAL_PROCESSING`` is set.  If the call fails (for
    example when output is redirected) we fall back to plain text.
    """
    global _windows_vt_checked, _windows_vt_enabled

    if _windows_vt_checked:
        return _windows_vt_enabled
    _windows_vt_checked = True

    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetStdHandle.argtypes = [ctypes.c_ulong]
        kernel32.GetStdHandle.restype = ctypes.c_void_p
        kernel32.GetConsoleMode.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        kernel32.GetConsoleMode.restype = ctypes.c_int
        kernel32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.SetConsoleMode.restype = ctypes.c_int

        enable_virtual_terminal = 0x0004
        for identifier in (-11, -12):  # stdout, stderr
            handle = kernel32.GetStdHandle(ctypes.c_ulong(identifier))
            if not handle:
                return False
            mode = ctypes.c_uint32()
            if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                return False
            if not kernel32.SetConsoleMode(
                handle, mode.value | enable_virtual_terminal
            ):
                return False

        _windows_vt_enabled = True
    except Exception:
        _windows_vt_enabled = False

    return _windows_vt_enabled


def supports_color(stream=None) -> bool:
    """Return True when ANSI colours should be used for *stream*."""
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    if os.environ.get("TERM") == "dumb":
        return False

    stream = stream or sys.stdout
    if not bool(getattr(stream, "isatty", lambda: False)()):
        return False

    if os.name == "nt":
        return _enable_windows_vt()
    return True


def paint(text: str, code: str, enabled: bool = True) -> str:
    if not enabled or not code:
        return text
    return f"\033[{code}m{text}{_RESET}"


def bold(text: str, enabled: bool = True) -> str:
    return paint(text, "1", enabled)


def dim(text: str, enabled: bool = True) -> str:
    return paint(text, "2", enabled)


def red(text: str, enabled: bool = True) -> str:
    return paint(text, "31", enabled)


def green(text: str, enabled: bool = True) -> str:
    return paint(text, "32", enabled)


def yellow(text: str, enabled: bool = True) -> str:
    return paint(text, "33", enabled)


def blue(text: str, enabled: bool = True) -> str:
    return paint(text, "34", enabled)


def magenta(text: str, enabled: bool = True) -> str:
    return paint(text, "35", enabled)


def cyan(text: str, enabled: bool = True) -> str:
    return paint(text, "36", enabled)


def grey(text: str, enabled: bool = True) -> str:
    return paint(text, "90", enabled)
