"""Runtime helpers for normal installs and frozen (PyInstaller) releases."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """True when Voltz is running from a bundled executable."""
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Directory that holds bundled data such as examples and the README.

    PyInstaller extracts one-file bundles into ``sys._MEIPASS``; one-folder
    bundles place data next to the executable.  A normal source checkout uses
    the project root.
    """
    if is_frozen():
        location = getattr(sys, "_MEIPASS", None)
        if location:
            return Path(location)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Return the path of a bundled resource."""
    return bundle_root().joinpath(*parts)
