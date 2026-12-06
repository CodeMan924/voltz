"""Tests for the IDE launcher, the REPL command and the CLI entry point."""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import cli, ide  # noqa: E402
from voltz.repl import Repl  # noqa: E402


class TestIdeLauncher(unittest.TestCase):
    def test_launch_command_points_at_the_module(self):
        command = ide.build_launch_command()
        self.assertIn("-m", command)
        self.assertIn("voltz.ide", command)
        self.assertTrue(Path(command[0]).name.lower().endswith(("python.exe", "pythonw.exe")))

    def test_launch_command_includes_the_file(self):
        command = ide.build_launch_command("hello.voltz")
        self.assertEqual(command[-1], "hello.voltz")

    def test_usage_documents_the_command(self):
        self.assertIn("voltz ide", ide.USAGE)


class TestReplIdeCommand(unittest.TestCase):
    def make_repl(self) -> tuple[Repl, io.StringIO]:
        out = io.StringIO()
        return Repl(color=False, stdout=out), out

    def test_voltz_ide_launches_without_a_file(self):
        repl, out = self.make_repl()
        with mock.patch("voltz.ide.launch") as launch:
            repl._command(":voltz_ide")
        launch.assert_called_once_with(None)
        self.assertIn("launching Voltz IDE", out.getvalue())

    def test_voltz_ide_accepts_a_file(self):
        repl, out = self.make_repl()
        with mock.patch("voltz.ide.launch") as launch:
            repl._command(":voltz_ide hello.voltz")
        launch.assert_called_once_with("hello.voltz")
        self.assertIn("hello.voltz", out.getvalue())

    def test_voltz_ide_reports_launch_failures(self):
        repl, out = self.make_repl()
        with mock.patch("voltz.ide.launch", side_effect=OSError("nope")):
            repl._command(":voltz_ide")
        self.assertIn("could not start the Voltz IDE", out.getvalue())

    def test_help_lists_the_command(self):
        repl, out = self.make_repl()
        repl._command(":help")
        self.assertIn(":voltz_ide", out.getvalue())


class TestCliIdeCommand(unittest.TestCase):
    def test_ide_help_does_not_launch(self):
        buffer = io.StringIO()
        with mock.patch("voltz.ide.launch") as launch:
            with redirect_stdout(buffer):
                status = cli.main(["ide", "--help"])
        self.assertEqual(status, 0)
        launch.assert_not_called()
        self.assertIn("voltz ide", buffer.getvalue())

    def test_ide_passes_the_path(self):
        with mock.patch("voltz.ide.launch") as launch:
            status = cli.main(["ide", "hello.voltz"])
        self.assertEqual(status, 0)
        launch.assert_called_once_with("hello.voltz")

    def test_ide_reports_failures(self):
        error = io.StringIO()
        with mock.patch("voltz.ide.launch", side_effect=OSError("nope")):
            with mock.patch("sys.stderr", error):
                status = cli.main(["ide"])
        self.assertEqual(status, 1)
        self.assertIn("could not start the IDE", error.getvalue())


if __name__ == "__main__":
    unittest.main()
