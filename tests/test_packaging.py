"""Checks for the macOS packaging scripts and release automation."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import __version__  # noqa: E402


class MacPackagingTests(unittest.TestCase):
    def test_macos_scripts_are_present(self):
        for name in (
            "install.sh",
            "uninstall.sh",
            "install.command",
            "Voltz Shell.command",
            "build_release_macos.sh",
            "build_release_macos_source.py",
        ):
            self.assertTrue(
                (ROOT / "packaging" / name).is_file(), f"missing {name}"
            )

    def test_installer_handles_native_and_source_builds(self):
        text = (ROOT / "packaging" / "install.sh").read_text(encoding="utf-8")
        self.assertIn("Installing the native Voltz binary", text)
        self.assertIn("Installing Voltz from the bundled source", text)
        self.assertIn("voltz-shell", text)

    def test_macos_workflow_builds_both_architectures(self):
        text = (ROOT / ".github" / "workflows" / "macos-release.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("macos-latest", text)
        self.assertIn("macos-15-intel", text)
        self.assertIn("release/Voltz-*-macos-", text)

    def test_version_matches_pyproject(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{__version__}"', text)


if __name__ == "__main__":
    unittest.main()
