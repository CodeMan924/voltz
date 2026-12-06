"""Installable command packs for the Voltz REPL.

An addon is a small JSON document with a ``.addon`` extension.  It lists one
or more commands; each command carries a short Voltz snippet that runs when the
command is typed.  The snippet sees three extra variables:

    arg     the raw text typed after the command
    argv    that text split on whitespace
    addon   the name of the addon that supplied the command

Example ``.addon`` file::

    {
      "format": "voltz-addon",
      "name": "text-tools",
      "version": "1.0.0",
      "commands": [
        {
          "name": "upper",
          "usage": "<text>",
          "description": "Print TEXT in uppercase.",
          "code": "print(arg.upper());"
        }
      ]
    }

Installed addons live in ``%LOCALAPPDATA%\\Voltz\\addons`` on Windows and in
``~/.local/share/voltz/addons`` elsewhere.  Set ``VOLTZ_ADDONS_DIR`` to use a
different folder (the test suite does this).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path, PureWindowsPath

from .runtime import resource_path

ADDON_FORMAT = "voltz-addon"
ADDON_EXTENSION = ".addon"

_ADDON_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_COMMAND_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


class AddonError(Exception):
    """Raised when an addon file is missing, malformed or unsafe."""


@dataclass(frozen=True)
class AddonCommand:
    """One ``:command`` supplied by an addon.

    A command either carries a short Voltz ``code`` snippet or names a bundled
    Voltz ``file`` to run.  Exactly one of the two is required.
    """

    name: str
    code: str = ""
    file: str = ""
    usage: str = ""
    description: str = ""

    @property
    def command(self) -> str:
        return ":" + self.name


@dataclass(frozen=True)
class Addon:
    """A parsed ``.addon`` file."""

    name: str
    commands: tuple[AddonCommand, ...]
    version: str = "1.0.0"
    title: str = ""
    author: str = ""
    description: str = ""
    setup: str = ""
    path: Path | None = None

    @property
    def display_name(self) -> str:
        return self.title or self.name

    @property
    def summary(self) -> str:
        bits = [self.display_name, self.version]
        if self.author:
            bits.append("by " + self.author)
        return " ".join(bits)


def addons_dir() -> Path:
    """Return the folder that stores installed addons."""
    override = os.environ.get("VOLTZ_ADDONS_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        if not base:
            base = str(Path.home() / "AppData" / "Local")
        return Path(base) / "Voltz" / "addons"
    base = os.environ.get("XDG_DATA_HOME")
    if base:
        return Path(base) / "voltz" / "addons"
    return Path.home() / ".local" / "share" / "voltz" / "addons"


def _string(data: dict, key: str, *, required: bool = False, default: str = "") -> str:
    value = data.get(key, default)
    if value is None:
        value = default
    if not isinstance(value, str):
        raise AddonError(f'"{key}" must be a string')
    value = value.strip() if key != "code" and key != "setup" else value
    if required and not value:
        raise AddonError(f'"{key}" is required')
    return value


def _command(data: object, index: int) -> AddonCommand:
    where = f"command {index + 1}"
    if not isinstance(data, dict):
        raise AddonError(f"{where} must be an object")

    raw_name = _string(data, "name", required=True)
    name = raw_name.lstrip(":").strip().lower()
    if not _COMMAND_NAME.match(name):
        raise AddonError(
            f"{where} has an invalid name {raw_name!r}; use letters, digits "
            "and _ and start with a letter"
        )

    code = _string(data, "code")
    file = _string(data, "file")
    if not code and not file:
        raise AddonError(f'{where} needs either "code" or "file"')
    if code and file:
        raise AddonError(f'{where} cannot have both "code" and "file"')
    if file:
        location = Path(file)
        # Check both host and Windows semantics so a pack file validates the
        # same way everywhere (for example ``C:\\secret.voltz`` is absolute on
        # Windows but looks relative to POSIX ``Path``).
        windows = PureWindowsPath(file)
        if (
            location.is_absolute()
            or windows.is_absolute()
            or location.anchor
            or windows.anchor
            or ".." in location.parts
            or ".." in windows.parts
        ):
            raise AddonError(
                f'{where} "file" must be a relative path inside the addon'
            )

    usage = _string(data, "usage")
    description = _string(data, "description")
    return AddonCommand(
        name=name,
        code=code,
        file=file,
        usage=usage,
        description=description,
    )


def parse_addon(data: object, path: Path | None = None) -> Addon:
    """Validate decoded JSON and turn it into an :class:`Addon`."""
    if not isinstance(data, dict):
        raise AddonError("the addon must be a JSON object")

    fmt = data.get("format")
    if fmt != ADDON_FORMAT:
        raise AddonError(
            f'missing or wrong "format"; expected "{ADDON_FORMAT}"'
        )

    name = _string(data, "name", required=True)
    if not _ADDON_NAME.match(name):
        raise AddonError(
            "the addon name must start with a letter or digit and contain "
            "only letters, digits, dots, dashes and underscores"
        )

    raw_commands = data.get("commands")
    if not isinstance(raw_commands, list) or not raw_commands:
        raise AddonError('"commands" must be a non-empty array')

    commands: list[AddonCommand] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_commands):
        command = _command(item, index)
        if command.name in seen:
            raise AddonError(
                f"command {command.command} appears more than once"
            )
        seen.add(command.name)
        commands.append(command)

    return Addon(
        name=name,
        commands=tuple(commands),
        version=_string(data, "version", default="1.0.0") or "1.0.0",
        title=_string(data, "title"),
        author=_string(data, "author"),
        description=_string(data, "description"),
        setup=_string(data, "setup"),
        path=path,
    )


def load_addon(path: str | Path) -> Addon:
    """Read and validate one ``.addon`` file."""
    location = Path(path).expanduser()
    try:
        text = location.read_text(encoding="utf-8")
    except OSError as error:
        raise AddonError(
            f"could not read {location}: {error.strerror or error}"
        ) from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise AddonError(
            f"{location.name} is not valid JSON (line {error.lineno}, "
            f"column {error.colno})"
        ) from None
    return parse_addon(data, path=location)


def _slug(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-._")
    return cleaned or "addon"


def resolve_addon_path(value: str | Path) -> Path:
    """Find an addon by path, or by name in the bundled/installed folders.

    This lets ``:add_customs text-tools`` work from any directory, even when
    the starter pack lives next to the installed executable.
    """
    text = str(value).strip().strip('"').strip("'")
    candidate = Path(text).expanduser()
    if candidate.is_file():
        return candidate

    filename = (
        text if text.lower().endswith(ADDON_EXTENSION) else text + ADDON_EXTENSION
    )
    for folder in (resource_path("addons"), addons_dir()):
        candidate = folder / filename
        if candidate.is_file():
            return candidate
    return Path(text).expanduser()


def install_addon(
    source: str | Path, dest: Path | None = None
) -> tuple[Addon, Path]:
    """Validate ``source`` and copy it into the addons folder."""
    addon = load_addon(source)
    folder = dest or addons_dir()
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / (_slug(addon.name) + ADDON_EXTENSION)
    origin = Path(source).expanduser()
    try:
        if origin.resolve() != destination.resolve():
            destination.write_bytes(origin.read_bytes())
    except OSError as error:
        raise AddonError(
            f"could not install into {folder}: {error.strerror or error}"
        ) from None
    return replace(addon, path=destination), destination


def remove_addon(name: str, dest: Path | None = None) -> Path | None:
    """Delete an installed addon by name (or by file stem)."""
    folder = dest or addons_dir()
    if not folder.is_dir():
        return None
    wanted = name.strip().lstrip(":").lower()
    for path in sorted(folder.glob("*" + ADDON_EXTENSION)):
        matches = path.stem.lower() == wanted
        if not matches:
            try:
                matches = load_addon(path).name.lower() == wanted
            except AddonError:
                matches = False
        if matches:
            try:
                path.unlink()
            except OSError:
                return None
            return path
    return None


def discover(
    dest: Path | None = None,
) -> list[tuple[Path, Addon | None, str | None]]:
    """Return ``(path, addon, error)`` for every installed addon file."""
    folder = dest or addons_dir()
    if not folder.is_dir():
        return []
    found: list[tuple[Path, Addon | None, str | None]] = []
    for path in sorted(folder.glob("*" + ADDON_EXTENSION)):
        try:
            found.append((path, load_addon(path), None))
        except AddonError as error:
            found.append((path, None, str(error)))
    return found
