"""Tests for colour detection and rendering helpers."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz.style import paint, supports_color  # noqa: E402


class TestStyle(unittest.TestCase):
    def test_paint_can_be_disabled(self):
        self.assertEqual(paint("hello", "31", False), "hello")
        self.assertEqual(paint("hello", "31", True), "\033[31mhello\033[0m")

    def test_non_tty_streams_get_no_color(self):
        self.assertFalse(supports_color(io.StringIO()))

    def test_no_color_environment_variable(self):
        import os

        previous = os.environ.get("NO_COLOR")
        os.environ["NO_COLOR"] = "1"
        try:
            self.assertFalse(supports_color(io.StringIO()))
        finally:
            if previous is None:
                del os.environ["NO_COLOR"]
            else:
                os.environ["NO_COLOR"] = previous


if __name__ == "__main__":
    unittest.main()
