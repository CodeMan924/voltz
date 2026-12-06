"""Tests for the Voltz command prompt."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import __version__, cli  # noqa: E402
from voltz.shell import Shell, _split  # noqa: E402


class SplitTests(unittest.TestCase):
    def test_splits_on_whitespace(self):
        self.assertEqual(_split("cd  foo"), ["cd", "foo"])

    def test_keeps_quoted_arguments(self):
        self.assertEqual(
            _split(r'cd "C:\Program Files"'),
            ["cd", r"C:\Program Files"],
        )

    def test_single_quotes_and_escaped_quotes(self):
        self.assertEqual(_split("cat 'a b'"), ["cat", "a b"])
        self.assertEqual(
            _split(r'echo "say \"hi\""'),
            ["echo", 'say "hi"'],
        )

    def test_unquoted_backslashes_are_kept(self):
        self.assertEqual(_split(r"cd C:\Temp"), ["cd", r"C:\Temp"])


class PromptTests(unittest.TestCase):
    def test_home_becomes_tilde(self):
        self.assertEqual(Shell._format_cwd(str(Path.home())), "~")

    def test_subdirectory_of_home(self):
        shown = Shell._format_cwd(str(Path.home() / "projects"))
        self.assertTrue(shown.startswith("~" + os.sep))

    def test_outside_home_is_absolute(self):
        anchor = Path.home().anchor
        self.assertEqual(Shell._format_cwd(anchor), anchor)

    def test_prompt_contains_the_directory(self):
        shell = Shell(
            color=False, stdout=io.StringIO(), load_history=False
        )
        prompt = shell.prompt_text()
        self.assertTrue(prompt.startswith("voltz "))
        self.assertTrue(prompt.endswith("> "))


class CommandTests(unittest.TestCase):
    def make_shell(self) -> tuple[Shell, io.StringIO]:
        out = io.StringIO()
        shell = Shell(color=False, stdout=out, load_history=False)
        return shell, out

    def test_help_lists_commands(self):
        shell, out = self.make_shell()
        shell._command("help")
        text = out.getvalue()
        for command in ("cd", "pwd", "ls", "cat", "env", "run", "voltz"):
            self.assertIn(command, text)

    def test_pwd_and_cd(self):
        shell, out = self.make_shell()
        original = os.getcwd()
        with tempfile.TemporaryDirectory() as folder:
            try:
                shell._command("pwd")
                self.assertIn(original, out.getvalue())

                shell._command(f'cd "{folder}"')
                self.assertTrue(os.path.samefile(os.getcwd(), folder))

                out.truncate(0)
                out.seek(0)
                shell._command("pwd")
                self.assertIn(folder, out.getvalue())
            finally:
                os.chdir(original)

    def test_cd_previous_directory(self):
        shell, _ = self.make_shell()
        original = os.getcwd()
        with tempfile.TemporaryDirectory() as folder:
            try:
                shell._command(f'cd "{folder}"')
                shell._command("cd -")
                self.assertTrue(os.path.samefile(os.getcwd(), original))
            finally:
                os.chdir(original)

    def test_ls_and_cat(self):
        shell, out = self.make_shell()
        with tempfile.TemporaryDirectory() as folder:
            note = Path(folder, "note.txt")
            note.write_text("hello from a file\n", encoding="utf-8")
            Path(folder, "sub").mkdir()

            shell._command(f'ls "{folder}"')
            listing = out.getvalue()
            self.assertIn("note.txt", listing)
            self.assertIn("sub/", listing)

            out.truncate(0)
            out.seek(0)
            shell._command(f'cat "{note}"')
            self.assertIn("hello from a file", out.getvalue())

    def test_echo(self):
        shell, out = self.make_shell()
        shell._command('echo "hello world"')
        self.assertEqual(out.getvalue().strip(), "hello world")

    def test_env_can_set_and_read(self):
        shell, out = self.make_shell()
        name = "VOLTZ_SHELL_TEST"
        self.addCleanup(os.environ.pop, name, None)

        shell._command(f"env {name}=42")
        self.assertEqual(os.environ[name], "42")

        out.truncate(0)
        out.seek(0)
        shell._command(f"env {name}")
        self.assertIn(f"{name}=42", out.getvalue())

    def test_which_reports_missing_commands(self):
        shell, out = self.make_shell()
        shell._command("which voltz-definitely-not-a-command")
        self.assertIn("not found", out.getvalue())
        self.assertEqual(shell.last_status, 1)

    def test_history_can_be_limited_and_cleared(self):
        shell, out = self.make_shell()
        shell.history.extend(["one", "two", "three"])

        shell._command("history 2")
        text = out.getvalue()
        self.assertIn("two", text)
        self.assertIn("three", text)
        self.assertNotIn("one", text)

        out.truncate(0)
        out.seek(0)
        shell._command("history clear")
        self.assertEqual(shell.history, [])
        self.assertIn("history cleared", out.getvalue())

    def test_exit_code(self):
        shell, _ = self.make_shell()
        self.assertEqual(shell._command("exit 7"), 7)
        shell.last_status = 3
        self.assertEqual(shell._command("exit"), 3)

    def test_bad_exit_code_keeps_the_shell_open(self):
        shell, out = self.make_shell()
        self.assertIsNone(shell._command("exit abc"))
        self.assertIn("whole number", out.getvalue())

    def test_external_commands_go_to_the_os_shell(self):
        shell, _ = self.make_shell()
        with mock.patch("voltz.shell.subprocess.run") as run:
            run.return_value = mock.Mock(returncode=0)
            shell._command("some-tool --flag value")
        run.assert_called_once_with("some-tool --flag value", shell=True)
        self.assertEqual(shell.last_status, 0)

    def test_external_failure_updates_the_status(self):
        shell, _ = self.make_shell()
        with mock.patch("voltz.shell.subprocess.run") as run:
            run.return_value = mock.Mock(returncode=42)
            shell._command("false")
        self.assertEqual(shell.last_status, 42)

    def test_run_executes_a_voltz_file(self):
        shell, out = self.make_shell()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "demo.voltz")
            path.write_text("print(args[0]);", encoding="utf-8")
            shell._command(f'run "{path}" 9')
        self.assertIn("9", out.getvalue())
        self.assertEqual(shell.last_status, 0)

    def test_run_reports_a_missing_file(self):
        shell, out = self.make_shell()
        shell._command("run does-not-exist.voltz")
        self.assertIn("run: does-not-exist.voltz", out.getvalue())
        self.assertEqual(shell.last_status, 2)

    def test_version(self):
        shell, out = self.make_shell()
        shell._command("version")
        self.assertIn(__version__, out.getvalue())


class RunLoopTests(unittest.TestCase):
    def test_run_executes_lines_and_exits(self):
        out = io.StringIO()
        shell = Shell(color=False, stdout=out, load_history=False)
        with mock.patch(
            "builtins.input", side_effect=["echo hi", "exit 0"]
        ):
            self.assertEqual(shell.run(), 0)
        text = out.getvalue()
        self.assertIn("Voltz Shell", text)
        self.assertIn("hi", text)
        self.assertIn("echo hi", shell.history)

    def test_eof_returns_the_last_status(self):
        shell = Shell(
            color=False, stdout=io.StringIO(), load_history=False
        )
        shell.last_status = 5
        with mock.patch("builtins.input", side_effect=EOFError):
            self.assertEqual(shell.run(), 5)


class CliEntryTests(unittest.TestCase):
    def test_usage_mentions_the_shell(self):
        self.assertIn("voltz shell", cli.USAGE)

    def test_shell_subcommand_starts_the_shell(self):
        with mock.patch("voltz.shell.Shell.run", return_value=0) as run:
            self.assertEqual(cli.main(["shell"]), 0)
        run.assert_called_once_with()

    def test_shell_accepts_no_color(self):
        with mock.patch("voltz.shell.Shell.run", return_value=0):
            with mock.patch("voltz.shell.Shell.__init__", return_value=None) as init:
                cli.main(["shell", "--no-color"])
        self.assertFalse(init.call_args.kwargs["color"])


if __name__ == "__main__":
    unittest.main()
