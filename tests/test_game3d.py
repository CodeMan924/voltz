"""Tests for the software 3D renderer and the game3d() built-in."""

from __future__ import annotations

import io
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz.errors import VoltzError  # noqa: E402
from voltz.game3d import Game3D, _shade  # noqa: E402
from voltz.interpreter import Interpreter  # noqa: E402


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

    def create_polygon(self, *args, **options):
        self.calls.append(("poly", args, options))
        return 5


class FakeRoot:
    def __init__(self):
        self.after_calls = []
        self.destroyed = False

    def title(self, value):
        pass

    def resizable(self, *args):
        pass

    def protocol(self, name, func):
        pass

    def bind(self, name, func):
        pass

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


def make_interpreter():
    return Interpreter(filename="<game3d-test>", source="", stdout=io.StringIO())


def make_world(settings=None):
    interp = make_interpreter()
    fake = FakeTk()
    with mock.patch("voltz.game._load_tk", return_value=fake):
        game = Game3D(interp, settings or {}, None)
    return game, game.screen, interp, fake.canvas


class ShadeTests(unittest.TestCase):
    def test_darkens_hex_colour(self):
        self.assertEqual(_shade("#ffffff", 0.5), "#7f7f7f")

    def test_brightens_and_clamps(self):
        self.assertEqual(_shade("#808080", 4.0), "#ffffff")

    def test_ignores_non_hex_colours(self):
        self.assertEqual(_shade("red", 0.5), "red")


class Game3DBuiltinTests(unittest.TestCase):
    def test_game3d_is_a_builtin(self):
        interp = make_interpreter()
        found, value = interp.globals.get("game3d")
        self.assertTrue(found)
        self.assertTrue(callable(value.func))

    def test_game3d_rejects_non_map_settings(self):
        interp = make_interpreter()
        found, game_fn = interp.globals.get("game3d")
        self.assertTrue(found)
        with self.assertRaises(VoltzError):
            interp.call_value(game_fn, ["nope"], None)


class CameraTests(unittest.TestCase):
    def test_defaults(self):
        game, _, _, _ = make_world()
        self.assertEqual(game.cam_x, 0.0)
        self.assertEqual(game.cam_y, 1.6)
        self.assertEqual(game.cam_z, -6.0)
        self.assertEqual(game.yaw, 0.0)

    def test_camera_updates_position_and_angles(self):
        game, world, interp, _ = make_world()
        interp.call_value(world["camera"], [2, 3, -4, 90, -10, 75], None)
        self.assertEqual(game.cam_x, 2)
        self.assertEqual(game.cam_y, 3)
        self.assertEqual(game.cam_z, -4)
        self.assertAlmostEqual(game.yaw, math.radians(90))
        self.assertAlmostEqual(game.pitch, math.radians(-10))
        self.assertEqual(game.fov_degrees, 75)

    def test_camera_rejects_bad_fov(self):
        _, world, interp, _ = make_world()
        with self.assertRaises(VoltzError):
            interp.call_value(world["camera"], [0, 0, 0, 0, 0, 200], None)

    def test_point_ahead_projects_to_centre(self):
        game, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, 0, 0, 0, 60], None)
        interp.call_value(world["point"], [0, 0, 5, "red"], None)
        oval = next(call for call in canvas.calls if call[0] == "oval")
        _kind, args, options = oval
        self.assertAlmostEqual((args[0] + args[2]) / 2, 320, places=5)
        self.assertAlmostEqual((args[1] + args[3]) / 2, 240, places=5)
        self.assertEqual(options["fill"], "red")

    def test_point_behind_camera_is_not_drawn(self):
        _, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, 0, 0, 0, 60], None)
        interp.call_value(world["point"], [0, 0, -5, "red"], None)
        self.assertFalse(any(call[0] == "oval" for call in canvas.calls))

    def test_yaw_turns_the_camera(self):
        game, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, 0, 90, 0, 60], None)
        self.assertAlmostEqual(game.yaw, math.radians(90))
        # A point along +X is now straight ahead.
        interp.call_value(world["point"], [5, 0, 0, "red"], None)
        oval = next(call for call in canvas.calls if call[0] == "oval")
        _kind, args, _options = oval
        self.assertAlmostEqual((args[0] + args[2]) / 2, 320, places=5)
        self.assertAlmostEqual((args[1] + args[3]) / 2, 240, places=5)


class DrawingTests(unittest.TestCase):
    def test_line_draws(self):
        _, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, 0, 0, 0, 60], None)
        interp.call_value(world["line"], [0, 0, 2, 1, 1, 2, "green", 3], None)
        line = next(call for call in canvas.calls if call[0] == "line")
        self.assertEqual(line[2]["fill"], "green")
        self.assertEqual(line[2]["width"], 3)

    def test_line_behind_camera_is_clipped(self):
        _, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, 0, 0, 0, 60], None)
        interp.call_value(world["line"], [0, 0, -5, 0, 0, 5, "green"], None)
        self.assertTrue(any(call[0] == "line" for call in canvas.calls))

    def test_cube_draws_six_faces(self):
        _, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, 0, 0, 0, 60], None)
        interp.call_value(world["cube"], [0, 0, 5, 1, "#00e5ff"], None)
        faces = [call for call in canvas.calls if call[0] == "poly"]
        self.assertEqual(len(faces), 6)

    def test_cube_rejects_bad_size(self):
        _, world, interp, _ = make_world()
        with self.assertRaises(VoltzError):
            interp.call_value(world["cube"], [0, 0, 5, 0, "red"], None)

    def test_poly_draws(self):
        _, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, 0, 0, 0, 60], None)
        points = [[-1, -1, 5], [1, -1, 5], [0, 1, 5]]
        interp.call_value(world["poly"], [points, "red"], None)
        self.assertTrue(any(call[0] == "poly" for call in canvas.calls))

    def test_poly_needs_three_points(self):
        _, world, interp, _ = make_world()
        with self.assertRaises(VoltzError):
            interp.call_value(world["poly"], [[[0, 0, 5]], "red"], None)

    def test_poly_rejects_bad_points(self):
        _, world, interp, _ = make_world()
        with self.assertRaises(VoltzError):
            interp.call_value(
                world["poly"], [[[0, 0, 5], [1, "x", 5], [0, 1, 5]], "red"], None
            )

    def test_grid_draws_lines(self):
        _, world, interp, canvas = make_world()
        interp.call_value(world["camera"], [0, 0, -6, 0, 0, 60], None)
        interp.call_value(world["grid"], [6, 2, "#333333"], None)
        self.assertTrue(any(call[0] == "line" for call in canvas.calls))

    def test_grid_rejects_bad_spacing(self):
        _, world, interp, _ = make_world()
        with self.assertRaises(VoltzError):
            interp.call_value(world["grid"], [6, 0, "#333333"], None)

    def test_grid_rejects_too_many_lines(self):
        _, world, interp, _ = make_world()
        with self.assertRaises(VoltzError):
            interp.call_value(world["grid"], [1000, 1, "#333333"], None)

    def test_rect_and_text_draw(self):
        _, world, interp, canvas = make_world()
        interp.call_value(world["rect"], [10, 20, 30, 40, "red"], None)
        interp.call_value(world["text"], ["hi", 5, 6, "white", 18], None)
        self.assertIn(
            ("rect", (10, 20, 40, 60), {"fill": "red", "outline": ""}),
            canvas.calls,
        )
        self.assertTrue(any(call[0] == "text" for call in canvas.calls))


if __name__ == "__main__":
    unittest.main()
