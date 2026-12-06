"""Tests for .addon command packs and the :add_customs REPL command."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import addons  # noqa: E402
from voltz.repl import Repl  # noqa: E402

STARTER = ROOT / "addons" / "text-tools.addon"


def make_addon(**overrides):
    data = {
        "format": "voltz-addon",
        "name": "test-pack",
        "version": "1.0.0",
        "commands": [
            {
                "name": "hello",
                "usage": "<name>",
                "description": "Say hello.",
                "code": "print('hello, ' + arg + '!');",
            }
        ],
    }
    data.update(overrides)
    return data


class AddonFileTests(unittest.TestCase):
    def test_starter_addon_is_valid(self):
        addon = addons.load_addon(STARTER)
        self.assertEqual(addon.name, "text-tools")
        self.assertEqual(addon.display_name, "Text Tools")
        self.assertGreaterEqual(len(addon.commands), 10)
        names = {command.command for command in addon.commands}
        self.assertIn(":upper", names)
        self.assertIn(":table", names)

    def test_file_command_needs_no_code(self):
        addon = addons.parse_addon(
            make_addon(
                commands=[
                    {
                        "name": "demo",
                        "file": "examples/gui/catch_the_dot.voltz",
                    }
                ]
            )
        )
        self.assertEqual(
            addon.commands[0].file, "examples/gui/catch_the_dot.voltz"
        )

    def test_command_cannot_have_code_and_file(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(
                make_addon(
                    commands=[
                        {
                            "name": "demo",
                            "code": "print(1);",
                            "file": "examples/gui/catch_the_dot.voltz",
                        }
                    ]
                )
            )

    def test_command_needs_code_or_file(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(
                make_addon(commands=[{"name": "demo"}])
            )

    def test_absolute_file_is_rejected(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(
                make_addon(
                    commands=[
                        {"name": "demo", "file": "C:\\secret.voltz"}
                    ]
                )
            )

    def test_parent_path_file_is_rejected(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(
                make_addon(
                    commands=[
                        {"name": "demo", "file": "../secret.voltz"}
                    ]
                )
            )

    def test_command_names_are_normalised(self):
        addon = addons.parse_addon(
            make_addon(
                commands=[
                    {
                        "name": ":Hello",
                        "code": "print(arg);",
                    }
                ]
            )
        )
        self.assertEqual(addon.commands[0].name, "hello")
        self.assertEqual(addon.commands[0].command, ":hello")

    def test_missing_format_is_rejected(self):
        data = make_addon()
        del data["format"]
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(data)

    def test_wrong_format_is_rejected(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(make_addon(format="something-else"))

    def test_missing_name_is_rejected(self):
        data = make_addon()
        del data["name"]
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(data)

    def test_bad_name_is_rejected(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(make_addon(name="../evil"))

    def test_empty_commands_is_rejected(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(make_addon(commands=[]))

    def test_duplicate_command_is_rejected(self):
        command = {"name": "hello", "code": "print(arg);"}
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(make_addon(commands=[command, command]))

    def test_bad_command_name_is_rejected(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(
                make_addon(commands=[{"name": "1bad", "code": "print(1);"}])
            )

    def test_missing_code_is_rejected(self):
        with self.assertRaises(addons.AddonError):
            addons.parse_addon(
                make_addon(commands=[{"name": "hello", "code": ""}])
            )

    def test_invalid_json_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.addon"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(addons.AddonError) as caught:
                addons.load_addon(path)
        self.assertIn("not valid JSON", str(caught.exception))


class AddonStorageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patcher = mock.patch.dict(
            os.environ, {"VOLTZ_ADDONS_DIR": self.folder.name}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, data, name="test-pack.addon"):
        sources = Path(self.folder.name) / "sources"
        sources.mkdir(exist_ok=True)
        path = sources / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_install_and_discover(self):
        source = self.write(make_addon())
        addon, destination = addons.install_addon(source)
        self.assertEqual(addon.name, "test-pack")
        self.assertTrue(destination.is_file())
        found = addons.discover()
        self.assertEqual(len(found), 1)
        self.assertIsNone(found[0][2])
        self.assertEqual(found[0][1].name, "test-pack")

    def test_install_overwrites_same_name(self):
        source = self.write(make_addon())
        addons.install_addon(source)
        addons.install_addon(source)
        self.assertEqual(len(addons.discover()), 1)

    def test_remove_by_name_and_stem(self):
        source = self.write(make_addon())
        addons.install_addon(source)
        removed = addons.remove_addon("test-pack")
        self.assertIsNotNone(removed)
        self.assertEqual(addons.discover(), [])

    def test_remove_missing_returns_none(self):
        self.assertIsNone(addons.remove_addon("ghost"))

    def test_broken_file_is_reported(self):
        (Path(self.folder.name) / "broken.addon").write_text(
            "{", encoding="utf-8"
        )
        found = addons.discover()
        self.assertEqual(len(found), 1)
        self.assertIsNone(found[0][1])
        self.assertTrue(found[0][2])


class ReplAddonTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patcher = mock.patch.dict(
            os.environ, {"VOLTZ_ADDONS_DIR": self.folder.name}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_repl(self, load_addons=True):
        out = io.StringIO()
        return (
            Repl(
                color=False,
                stdout=out,
                load_addons=load_addons,
            ),
            out,
        )

    def write(self, data, name="test-pack.addon"):
        sources = Path(self.folder.name) / "sources"
        sources.mkdir(exist_ok=True)
        path = sources / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_install_and_run_command(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(make_addon())
        repl._command(f":add_customs {source}")
        text = out.getvalue()
        self.assertIn("installed addon 'test-pack'", text)
        self.assertIn(":hello <name>", text)

        out.truncate(0)
        out.seek(0)
        repl._command(":hello Ada")
        self.assertEqual(out.getvalue().strip(), "hello, Ada!")

    def test_bundled_addon_installs_by_name(self):
        repl, out = self.make_repl(load_addons=False)
        repl._command(":add_customs text-tools")
        self.assertIn("installed addon 'Text Tools'", out.getvalue())
        out.truncate(0)
        out.seek(0)
        repl._command(":upper hi")
        self.assertEqual(out.getvalue().strip(), "HI")

    def test_installed_addon_loads_in_new_session(self):
        first, _ = self.make_repl(load_addons=False)
        source = self.write(make_addon())
        first._command(f":add_customs {source}")

        second, out = self.make_repl()
        second._command(":hello Voltz")
        self.assertEqual(out.getvalue().strip(), "hello, Voltz!")

    def test_command_names_are_case_insensitive(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(make_addon())
        repl._command(f":add_customs {source}")
        out.truncate(0)
        out.seek(0)
        repl._command(":HELLO Ada")
        self.assertEqual(out.getvalue().strip(), "hello, Ada!")

    def test_addon_can_use_argv(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(
            make_addon(
                commands=[
                    {
                        "name": "total",
                        "code": "print(sum(argv.map(fn(x) => float(x))));",
                    }
                ]
            )
        )
        repl._command(f":add_customs {source}")
        out.truncate(0)
        out.seek(0)
        repl._command(":total 1 2 3 4")
        self.assertEqual(out.getvalue().strip(), "10")

    def test_builtin_collision_is_refused(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(
            make_addon(
                commands=[{"name": "help", "code": "print('nope');"}]
            )
        )
        repl._command(f":add_customs {source}")
        self.assertIn("built-in command", out.getvalue())
        self.assertNotIn(":help", repl.custom_commands)
        self.assertEqual(addons.discover(), [])

    def test_duplicate_addon_command_is_refused(self):
        repl, out = self.make_repl(load_addons=False)
        first = self.write(make_addon(), name="first.addon")
        second = self.write(
            make_addon(name="second-pack"), name="second.addon"
        )
        repl._command(f":add_customs {first}")
        out.truncate(0)
        out.seek(0)
        repl._command(f":add_customs {second}")
        self.assertIn("already provided", out.getvalue())

    def test_list_and_remove(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(make_addon())
        repl._command(f":add_customs {source}")
        out.truncate(0)
        out.seek(0)
        repl._command(":addons")
        self.assertIn("Installed addons (1)", out.getvalue())
        self.assertIn(":hello", out.getvalue())

        out.truncate(0)
        out.seek(0)
        repl._command(":add_customs remove test-pack")
        self.assertIn("removed addon", out.getvalue())

        out.truncate(0)
        out.seek(0)
        repl._command(":hello Ada")
        self.assertIn("unknown command", out.getvalue())

    def test_help_lists_custom_commands(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(make_addon())
        repl._command(f":add_customs {source}")
        out.truncate(0)
        out.seek(0)
        repl._command(":help")
        text = out.getvalue()
        self.assertIn("Custom commands", text)
        self.assertIn(":hello <name>", text)
        self.assertIn("test-pack", text)

    def test_addon_setup_runs(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(
            make_addon(
                setup="let greeting = 'hi';",
                commands=[
                    {
                        "name": "hi",
                        "code": "print(greeting + ', ' + arg);",
                    }
                ],
            )
        )
        repl._command(f":add_customs {source}")
        out.truncate(0)
        out.seek(0)
        repl._command(":hi Ada")
        self.assertEqual(out.getvalue().strip(), "hi, Ada")

    def test_reset_keeps_addon_setup(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(
            make_addon(
                setup="let greeting = 'hi';",
                commands=[
                    {
                        "name": "hi",
                        "code": "print(greeting + ', ' + arg);",
                    }
                ],
            )
        )
        repl._command(f":add_customs {source}")
        repl._command(":reset")
        out.truncate(0)
        out.seek(0)
        repl._command(":hi Ada")
        self.assertEqual(out.getvalue().strip(), "hi, Ada")

    def test_interactive_install_prompts_for_path(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(make_addon())
        with mock.patch("builtins.input", return_value=str(source)) as ask:
            repl._command(":add_customs")
        self.assertEqual(ask.call_count, 1)
        self.assertIn("Path to the .addon file", ask.call_args.args[0])
        self.assertIn("installed addon", out.getvalue())

    def test_bad_addon_is_rejected(self):
        repl, out = self.make_repl(load_addons=False)
        source = self.write(make_addon(format="wrong"))
        repl._command(f":add_customs {source}")
        self.assertIn("could not install addon", out.getvalue())
        self.assertEqual(repl.custom_commands, {})


if __name__ == "__main__":
    unittest.main()
