"""Tests for the GUI game loop and the game() built-in."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz.errors import VoltzError  # noqa: E402
from voltz.game import Game  # noqa: E402
from voltz.interpreter import Interpreter  # noqa: E402
from voltz.values import NativeFunction  # noqa: E402


class FakeCanvas:
    def __init__(self, root, **options):
        self.root = root
        self.options = options
        self.calls = []

    def pack(self):
        pass

    def configure(self, **options):
        self.calls.append(("configure", options))

    def delete(self, what):
        self.calls.append(("delete", what))

    def create_rectangle(self, *args, **options):
        self.calls.append(("rect", args, options))
        return 1

    def create_oval(self, *args, **options):
        self.calls.append(("oval", args, options))
        return 2

    def create_line(self, *args, **options):
        self.calls.append(("line", args, options))
        return 3

    def create_text(self, *args, **options):
        self.calls.append(("text", args, options))
        return 4


class FakeRoot:
    def __init__(self):
        self.title_value = None
        self.after_calls = []
        self.destroyed = False
        self.bindings = {}
        self.protocols = {}

    def title(self, value):
        self.title_value = value

    def resizable(self, *args):
        pass

    def protocol(self, name, func):
        self.protocols[name] = func

    def bind(self, name, func):
        self.bindings[name] = func

    def focus_force(self):
        pass

    def after(self, delay, callback):
        self.after_calls.append((delay, callback))
        return len(self.after_calls)

    def after_cancel(self, ident):
        pass

    def destroy(self):
        self.destroyed = True

    def mainloop(self):
        pass


class FakeTk:
    class TclError(Exception):
        pass

    def __init__(self):
        self.root = FakeRoot()
        self.canvas = None

    def Tk(self):
        return self.root

    def Canvas(self, root, **options):
        self.canvas = FakeCanvas(root, **options)
        return self.canvas


class FakeEvent:
    def __init__(self, keysym):
        self.keysym = keysym


def make_interpreter():
    return Interpreter(filename="<game-test>", source="", stdout=io.StringIO())


def make_game(settings):
    interp = make_interpreter()
    fake = FakeTk()
    with mock.patch("voltz.game._load_tk", return_value=fake):
        game = Game(interp, settings, None)
    return game, fake, interp


class GameBuiltinTests(unittest.TestCase):
    def test_game_is_a_builtin(self):
        interp = make_interpreter()
        found, value = interp.globals.get("game")
        self.assertTrue(found)
        self.assertTrue(callable(value.func))

    def test_game_rejects_non_map_settings(self):
        interp = make_interpreter()
        found, game_fn = interp.globals.get("game")
        self.assertTrue(found)
        with self.assertRaises(VoltzError):
            interp.call_value(game_fn, ["nope"], None)


class GameValidationTests(unittest.TestCase):
    def test_defaults(self):
        game, fake, _ = make_game({})
        self.assertEqual(game.title, "Voltz Game")
        self.assertEqual(game.width, 640)
        self.assertEqual(game.height, 480)
        self.assertEqual(game.fps, 60)
        self.assertEqual(fake.root.title_value, "Voltz Game")
        self.assertEqual(fake.canvas.options["width"], 640)

    def test_bad_width_is_rejected(self):
        with self.assertRaises(VoltzError):
            make_game({"width": 0})

    def test_bad_draw_is_rejected(self):
        with self.assertRaises(VoltzError):
            make_game({"draw": 12})

    def test_bad_keys_is_rejected(self):
        with self.assertRaises(VoltzError):
            make_game({"keys": []})

    def test_bad_key_handler_is_rejected(self):
        with self.assertRaises(VoltzError):
            make_game({"keys": {"space": 1}})

    def test_fps_is_clamped(self):
        game, _, _ = make_game({"fps": 9999})
        self.assertEqual(game.fps, 240)


class GameDrawingTests(unittest.TestCase):
    def test_screen_methods(self):
        game, fake, interp = make_game({})
        screen = game.screen
        interp.call_value(screen["clear"], ["#000000"], None)
        interp.call_value(screen["rect"], [10, 20, 30, 40, "red"], None)
        interp.call_value(screen["circle"], [50, 60, 10, "blue"], None)
        interp.call_value(screen["line"], [0, 0, 100, 100, "white", 3], None)
        interp.call_value(screen["text"], ["hi", 5, 6, "white", 18], None)

        calls = fake.canvas.calls
        self.assertIn(("configure", {"bg": "#000000"}), calls)
        self.assertIn(("delete", "all"), calls)
        self.assertIn(
            ("rect", (10, 20, 40, 60), {"fill": "red", "outline": ""}),
            calls,
        )
        self.assertIn(
            ("oval", (40, 50, 60, 70), {"fill": "blue", "outline": ""}),
            calls,
        )
        self.assertIn(
            ("line", (0, 0, 100, 100), {"fill": "white", "width": 3}),
            calls,
        )
        self.assertIn(
            (
                "text",
                (5, 6),
                {
                    "text": "hi",
                    "fill": "white",
                    "font": ("Consolas", 18),
                    "anchor": "nw",
                },
            ),
            calls,
        )

    def test_screen_size_is_exposed(self):
        game, _, _ = make_game({"width": 320, "height": 200})
        self.assertEqual(game.screen["width"], 320)
        self.assertEqual(game.screen["height"], 200)


class GameLoopTests(unittest.TestCase):
    def test_frame_calls_update_and_draw(self):
        seen = {}

        def update(interp, args, node):
            seen["update"] = args
            return None

        def draw(interp, args, node):
            seen["draw"] = args
            interp.call_value(args[1]["circle"], [1, 2, 3, "red"], None)
            return None

        game, fake, _ = make_game(
            {
                "state": {"x": 1},
                "update": NativeFunction("update", update, 0, 3),
                "draw": NativeFunction("draw", draw, 0, 2),
            }
        )
        game._frame()

        self.assertEqual(seen["update"][0], {"x": 1})
        self.assertIsInstance(seen["update"][1], float)
        self.assertEqual(seen["update"][2], [])
        self.assertEqual(seen["draw"][0], {"x": 1})
        self.assertIn(
            ("oval", (-2, -1, 4, 5), {"fill": "red", "outline": ""}),
            fake.canvas.calls,
        )
        self.assertEqual(len(fake.root.after_calls), 1)
        self.assertGreaterEqual(fake.root.after_calls[0][0], 1)

    def test_key_press_and_release(self):
        events = []

        def handler(interp, args, node):
            events.append(args[0])
            return None

        game, _, _ = make_game(
            {"keys": {"Left": NativeFunction("left", handler, 0, 1)}}
        )
        game._key_down(FakeEvent("Left"))
        game._key_down(FakeEvent("Left"))
        self.assertEqual(len(events), 1)
        game._key_up(FakeEvent("Left"))
        game._key_down(FakeEvent("Left"))
        self.assertEqual(len(events), 2)

    def test_single_character_keys_are_lowercased(self):
        events = []

        def handler(interp, args, node):
            events.append(args[0])
            return None

        game, _, _ = make_game(
            {"keys": {"a": NativeFunction("a", handler, 0, 1)}}
        )
        game._key_down(FakeEvent("A"))
        self.assertEqual(len(events), 1)

    def test_close_destroys_window(self):
        game, fake, _ = make_game({})
        game.close()
        self.assertTrue(fake.root.destroyed)
        self.assertTrue(game._closed)


if __name__ == "__main__":
    unittest.main()
