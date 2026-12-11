"""Build a macOS source tarball that works on Apple Silicon and Intel.

Unlike the native tarballs this can be built anywhere, including Windows, and
install.sh needs nothing beyond Python 3.10+ already on the Mac.
"""

from __future__ import annotations

import hashlib
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import __version__  # noqa: E402

ITEMS = (
    "voltz",
    "examples",
    "addons",
    "docs",
    "assets",
    "README.md",
    "LICENSE",
    "pyproject.toml",
)
SCRIPTS = (
    "install.sh",
    "uninstall.sh",
    "install.command",
    "Voltz Shell.command",
)


def _filter(member: tarfile.TarInfo) -> tarfile.TarInfo | None:
    parts = Path(member.name).parts
    if "__pycache__" in parts or member.name.endswith((".pyc", ".DS_Store")):
        return None

    member.uid = 0
    member.gid = 0
    member.uname = ""
    member.gname = ""
    if member.isdir():
        member.mode = 0o755
    elif member.name.endswith((".sh", ".command")):
        member.mode = 0o755
    else:
        member.mode = 0o644
    return member


def main() -> int:
    stage = f"Voltz-{__version__}-macos-source"
    release = ROOT / "release"
    release.mkdir(parents=True, exist_ok=True)
    target = release / f"{stage}.tar.gz"

    with tarfile.open(target, "w:gz") as archive:
        for item in ITEMS:
            path = ROOT / item
            if path.exists():
                archive.add(path, arcname=f"{stage}/{item}", filter=_filter)
        for script in SCRIPTS:
            path = ROOT / "packaging" / script
            archive.add(path, arcname=f"{stage}/{script}", filter=_filter)

    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    checksum = target.with_name(target.name + ".sha256")
    checksum.write_text(f"{digest}  {target.name}\n", encoding="ascii")

    print(target)
    print(checksum)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
