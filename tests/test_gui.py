"""Tests for window() and the Tkinter window helpers."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import Interpreter, Parser  # noqa: E402
from voltz.errors import VoltzError  # noqa: E402
from voltz.gui import GuiError  # noqa: E402


class TestWindowBuiltin(unittest.TestCase):
    def run_source(self, source: str) -> str:
        out = io.StringIO()
        interpreter = Interpreter(source=source, stdout=out)
        interpreter.run(Parser(source).parse())
        return out.getvalue()

    def test_opens_a_window_with_default_title(self):
        with mock.patch("voltz.gui.open_window") as open_window:
            self.run_source('window("hello, world!");')
        open_window.assert_called_once_with("hello, world!", "Voltz")

    def test_passes_a_custom_title(self):
        with mock.patch("voltz.gui.open_window") as open_window:
            self.run_source('window("hello", "My title");')
        open_window.assert_called_once_with("hello", "My title")

    def test_rejects_non_string_text(self):
        with self.assertRaises(VoltzError) as caught:
            self.run_source("window(42);")
        self.assertIn("window() text must be a string", caught.exception.message)

    def test_rejects_non_string_title(self):
        with self.assertRaises(VoltzError) as caught:
            self.run_source('window("hello", 42);')
        self.assertIn("window() title must be a string", caught.exception.message)

    def test_missing_tkinter_becomes_a_runtime_error(self):
        with mock.patch(
            "voltz.gui.open_window",
            side_effect=GuiError("Tkinter is not available in this Python build"),
        ):
            with self.assertRaises(VoltzError) as caught:
                self.run_source('window("hello");')
        self.assertIn("Could not open a window", caught.exception.message)
        self.assertIn("Tkinter", caught.exception.hint or "")

    def test_window_is_a_global(self):
        with mock.patch("voltz.gui.open_window"):
            self.run_source('assert(type(window) == "function");')


class TestRealWindow(unittest.TestCase):
    def test_create_window_shows_the_text(self):
        try:
            import tkinter as tk

            probe = tk.Tk()
            probe.destroy()
        except Exception as error:  # pragma: no cover - headless machines
            self.skipTest(f"Tkinter is unavailable: {error}")

        from voltz.gui import create_window

        root = create_window("hello, world!", "Test title")
        root.withdraw()
        try:
            self.assertEqual(root.title(), "Test title")

            widgets = []

            def walk(widget) -> None:
                for child in widget.winfo_children():
                    widgets.append(child)
                    walk(child)

            walk(root)
            texts = [
                widget.cget("text")
                for widget in widgets
                if "text" in widget.keys()
            ]
            self.assertIn("hello, world!", texts)
            self.assertIn("Close", texts)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
