"""Tests for REPL helpers and the interactive session object."""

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

from voltz import __version__  # noqa: E402
from voltz.repl import Repl, needs_more  # noqa: E402


class TestNeedsMore(unittest.TestCase):
    def test_complete_statements(self):
        self.assertFalse(needs_more("let x = 1;"))
        self.assertFalse(needs_more("print(1)"))
        self.assertFalse(needs_more(""))

    def test_open_constructs(self):
        self.assertTrue(needs_more("fn f() {"))
        self.assertTrue(needs_more("let xs = [1, 2,"))
        self.assertTrue(needs_more("if true {"))
        self.assertTrue(needs_more("let x = 1 +"))
        self.assertTrue(needs_more("let x ="))

    def test_braces_in_strings_do_not_count(self):
        self.assertFalse(needs_more('print("{");'))
        self.assertFalse(needs_more('print("hello"); // }'))
        self.assertFalse(needs_more('let xs = [1, 2]; // ]'))

    def test_comments_are_ignored(self):
        self.assertFalse(needs_more("// just a comment"))
        self.assertFalse(needs_more("/* } */ let x = 1;"))


class TestReplSession(unittest.TestCase):
    def make_repl(self) -> tuple[Repl, io.StringIO]:
        out = io.StringIO()
        return Repl(color=False, stdout=out), out

    def test_echoes_expression_results(self):
        repl, out = self.make_repl()
        repl.execute("1 + 1", "<repl>")
        self.assertEqual(out.getvalue().strip(), "2")

    def test_does_not_echo_nil(self):
        repl, out = self.make_repl()
        repl.execute("let x = 1;", "<repl>")
        self.assertEqual(out.getvalue().strip(), "")

    def test_state_persists(self):
        repl, out = self.make_repl()
        repl.execute("fn double(x) => x * 2;", "<repl>")
        repl.execute("double(21)", "<repl>")
        self.assertEqual(out.getvalue().strip(), "42")

    def test_errors_are_printed_not_raised(self):
        repl, out = self.make_repl()
        repl.execute("1 / 0", "<repl>")
        text = out.getvalue()
        self.assertIn("RuntimeError", text)
        self.assertIn("Division by zero", text)

    def test_functions_keep_their_original_source(self):
        repl, out = self.make_repl()
        repl.execute("fn boom() {\n  return missing;\n}", "<repl>")
        repl.execute("boom()", "<repl>")
        text = out.getvalue()
        self.assertIn("Undefined variable 'missing'", text)
        self.assertIn("return missing", text)

    def test_multiline_function_definition(self):
        repl, out = self.make_repl()
        repl.execute("fn add(a, b) {\n  return a + b;\n}", "<repl>")
        repl.execute("add(20, 22)", "<repl>")
        self.assertEqual(out.getvalue().strip(), "42")


class TestVariableCommands(unittest.TestCase):
    def make_repl(self) -> tuple[Repl, io.StringIO]:
        out = io.StringIO()
        return Repl(color=False, stdout=out), out

    def value(self, repl: Repl, name: str):
        found, value = repl.interp.globals.get(name)
        self.assertTrue(found, f"{name} was not defined")
        return value

    # -- :var_build ----------------------------------------------------
    def test_build_with_arguments(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 5")
        text = out.getvalue()
        self.assertIn("count = 5", text)
        self.assertIn("created variable 'count'", text)
        self.assertEqual(self.value(repl, "count"), 5)

    def test_build_defaults_to_zero(self):
        repl, out = self.make_repl()
        repl._command(":var_build score")
        self.assertEqual(self.value(repl, "score"), 0)
        self.assertIn("score = 0", out.getvalue())

    def test_build_accepts_none(self):
        repl, out = self.make_repl()
        repl._command(":var_build score none")
        self.assertEqual(self.value(repl, "score"), 0)

    def test_build_accepts_decimals_and_negatives(self):
        repl, out = self.make_repl()
        repl._command(":var_build ratio 1.5")
        repl._command(":var_build debt -20")
        self.assertEqual(self.value(repl, "ratio"), 1.5)
        self.assertEqual(self.value(repl, "debt"), -20)

    def test_build_interactive(self):
        repl, out = self.make_repl()
        with mock.patch("builtins.input", side_effect=["lives", "3"]) as ask:
            repl._command(":var_build")
        self.assertEqual(ask.call_count, 2)
        self.assertIn(
            "What would you like to name your variable?",
            ask.call_args_list[0].args[0],
        )
        self.assertIn(
            "Start number", ask.call_args_list[1].args[0]
        )
        self.assertEqual(self.value(repl, "lives"), 3)
        self.assertIn("lives = 3", out.getvalue())

    def test_build_interactive_blank_start_is_zero(self):
        repl, out = self.make_repl()
        with mock.patch("builtins.input", side_effect=["points", ""]):
            repl._command(":var_build")
        self.assertEqual(self.value(repl, "points"), 0)

    def test_build_cancels_on_eof(self):
        repl, out = self.make_repl()
        with mock.patch("builtins.input", side_effect=EOFError):
            repl._command(":var_build")
        self.assertIn("cancelled", out.getvalue())

    def test_build_rejects_invalid_name(self):
        repl, out = self.make_repl()
        repl._command(":var_build 1x 5")
        self.assertIn("names must start", out.getvalue())
        self.assertFalse(repl.interp.globals.get("1x")[0])

    def test_build_rejects_keywords(self):
        repl, out = self.make_repl()
        repl._command(":var_build if 5")
        self.assertIn("keyword", out.getvalue())

    def test_build_rejects_builtins(self):
        repl, out = self.make_repl()
        repl._command(":var_build print 5")
        self.assertIn("built-in", out.getvalue())

    def test_build_rejects_existing_variable(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 1")
        out.truncate(0)
        out.seek(0)
        repl._command(":var_build count 2")
        self.assertIn("already exists", out.getvalue())
        self.assertEqual(self.value(repl, "count"), 1)

    def test_build_rejects_bad_number(self):
        repl, out = self.make_repl()
        repl._command(":var_build count abc")
        self.assertIn("not a number", out.getvalue())
        self.assertFalse(repl.interp.globals.get("count")[0])

    # -- :var_change ---------------------------------------------------
    def test_change_with_arguments(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 1")
        out.truncate(0)
        out.seek(0)
        repl._command(":var_change count 9")
        self.assertIn("count = 9", out.getvalue())
        self.assertEqual(self.value(repl, "count"), 9)

    def test_change_interactive(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 1")
        with mock.patch("builtins.input", side_effect=["count", "42"]) as ask:
            repl._command(":var_change")
        self.assertEqual(ask.call_count, 2)
        self.assertIn(
            "What is the name of your variable?",
            ask.call_args_list[0].args[0],
        )
        self.assertEqual(self.value(repl, "count"), 42)

    def test_change_prompts_for_value_when_missing(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 1")
        with mock.patch("builtins.input", side_effect=["7"]):
            repl._command(":var_change count")
        self.assertEqual(self.value(repl, "count"), 7)

    def test_change_missing_variable(self):
        repl, out = self.make_repl()
        repl._command(":var_change ghost 1")
        self.assertIn("no variable named 'ghost'", out.getvalue())

    def test_change_constant_is_refused(self):
        repl, out = self.make_repl()
        repl._command(":var_change Math 1")
        self.assertIn("constant", out.getvalue())

    def test_change_blank_value_cancels(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 1")
        with mock.patch("builtins.input", side_effect=[""]):
            repl._command(":var_change count")
        self.assertIn("cancelled", out.getvalue())
        self.assertEqual(self.value(repl, "count"), 1)

    # -- :var_show / :var_delete / :var_add ---------------------------
    def test_show_variable(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 3")
        out.truncate(0)
        out.seek(0)
        repl._command(":var_show count")
        self.assertEqual(out.getvalue().strip(), "count = 3")

    def test_show_missing_variable(self):
        repl, out = self.make_repl()
        repl._command(":var_show ghost")
        self.assertIn("no variable named 'ghost'", out.getvalue())

    def test_delete_variable(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 3")
        repl._command(":var_delete count")
        self.assertIn("deleted variable 'count'", out.getvalue())
        self.assertFalse(repl.interp.globals.get("count")[0])

    def test_delete_refuses_builtin(self):
        repl, out = self.make_repl()
        repl._command(":var_delete print")
        self.assertIn("built-in", out.getvalue())
        self.assertTrue(repl.interp.globals.get("print")[0])

    def test_add_to_variable(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 10")
        repl._command(":var_add count 5")
        self.assertEqual(self.value(repl, "count"), 15)
        repl._command(":var_add count -20")
        self.assertEqual(self.value(repl, "count"), -5)

    def test_add_defaults_to_one(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 10")
        with mock.patch("builtins.input", side_effect=[""]):
            repl._command(":var_add count")
        self.assertEqual(self.value(repl, "count"), 11)

    def test_add_rejects_non_number(self):
        repl, out = self.make_repl()
        repl.execute('let name = "Voltz";', "<repl>")
        repl._command(":var_add name 1")
        self.assertIn("is not a number", out.getvalue())

    def test_var_list_alias(self):
        repl, out = self.make_repl()
        repl._command(":var_build count 2")
        out.truncate(0)
        out.seek(0)
        repl._command(":var_list")
        self.assertIn("count = 2", out.getvalue())

    # -- extra commands ------------------------------------------------
    def test_examples_command(self):
        repl, out = self.make_repl()
        repl._command(":examples")
        text = out.getvalue()
        self.assertIn("hello.voltz", text)
        self.assertIn("hello_window.voltz", text)

    def test_version_command(self):
        repl, out = self.make_repl()
        repl._command(":version")
        self.assertIn(f"Voltz {__version__}", out.getvalue())

    def test_about_command(self):
        repl, out = self.make_repl()
        repl._command(":about")
        self.assertIn("Hand-written lexer", out.getvalue())

    def test_help_lists_variable_commands(self):
        repl, out = self.make_repl()
        repl._command(":help")
        text = out.getvalue()
        for command in (":var_build", ":var_change", ":var_show",
                        ":var_delete", ":var_add", ":examples",
                        ":builtins", ":time", ":history"):
            self.assertIn(command, text)


class TestInspectionCommands(unittest.TestCase):
    def make_repl(self) -> tuple[Repl, io.StringIO]:
        out = io.StringIO()
        return Repl(color=False, stdout=out), out

    def test_builtins_lists_functions_and_values(self):
        repl, out = self.make_repl()
        repl._command(":builtins")
        text = out.getvalue()
        self.assertIn("print (function)", text)
        self.assertIn("Math (map)", text)
        self.assertIn("args (array)", text)

    def test_type_command(self):
        repl, out = self.make_repl()
        repl._command(":type 1 + 2")
        repl._command(':type "hi"')
        repl._command(":type [1, 2]")
        lines = [
            line.strip()
            for line in out.getvalue().splitlines()
            if line.strip()
        ]
        self.assertEqual(lines[:3], ["number", "string", "array"])

    def test_time_command(self):
        repl, out = self.make_repl()
        repl._command(":time 1 + 1")
        text = out.getvalue()
        self.assertIn("2", text)
        self.assertIn("took", text)

    def test_tokens_command(self):
        repl, out = self.make_repl()
        repl._command(":tokens let x = 1;")
        text = out.getvalue()
        self.assertIn("IDENT", text)
        self.assertIn("'x'", text)

    def test_ast_command(self):
        repl, out = self.make_repl()
        repl._command(":ast 1 + 2")
        self.assertIn("Binary", out.getvalue())

    def test_history_can_be_limited_and_cleared(self):
        repl, out = self.make_repl()
        repl.history.extend(["one", "two", "three"])

        repl._command(":history 2")
        text = out.getvalue()
        self.assertIn("two", text)
        self.assertIn("three", text)
        self.assertNotIn("one", text)

        out.truncate(0)
        out.seek(0)
        repl._command(":history clear")
        self.assertEqual(repl.history, [])
        self.assertIn("history cleared", out.getvalue())

    def test_cd_pwd_and_ls(self):
        repl, out = self.make_repl()
        original = os.getcwd()

        with tempfile.TemporaryDirectory() as folder:
            try:
                Path(folder, "note.txt").write_text("hi", encoding="utf-8")
                Path(folder, "sub").mkdir()

                repl._command(f":cd {folder}")
                self.assertTrue(os.path.samefile(os.getcwd(), folder))

                out.truncate(0)
                out.seek(0)
                repl._command(":pwd")
                self.assertIn(folder, out.getvalue())

                out.truncate(0)
                out.seek(0)
                repl._command(":ls")
                listing = out.getvalue()
                self.assertIn("note.txt", listing)
                self.assertIn("sub/", listing)
            finally:
                # Windows cannot remove a directory that is still the cwd.
                os.chdir(original)

    def test_help_for_one_command(self):
        repl, out = self.make_repl()
        repl._command(":help time")
        text = out.getvalue()
        self.assertIn(":time <code>", text)
        self.assertIn("how long it took", text)

    def test_help_with_unknown_topic(self):
        repl, out = self.make_repl()
        repl._command(":help nope")
        self.assertIn("unknown command", out.getvalue())

    def test_run_is_an_alias_for_load(self):
        repl, out = self.make_repl()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "demo.voltz")
            path.write_text('print("from a file");', encoding="utf-8")
            repl._command(f":run {path}")
        text = out.getvalue()
        self.assertIn("from a file", text)
        self.assertIn("loaded", text)


if __name__ == "__main__":
    unittest.main()
