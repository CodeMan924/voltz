"""Every shipped example must parse and run without errors."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import Interpreter, Parser  # noqa: E402

EXAMPLES = ROOT / "examples"


class TestExamples(unittest.TestCase):
    def test_every_example_runs(self):
        paths = sorted(EXAMPLES.glob("*.voltz"))
        self.assertTrue(paths, "no example programs found")
        for path in paths:
            with self.subTest(example=path.name):
                source = path.read_text(encoding="utf-8")
                out = io.StringIO()
                interpreter = Interpreter(
                    filename=str(path), source=source, stdout=out
                )
                interpreter.run(Parser(source, str(path)).parse())
                self.assertTrue(
                    out.getvalue().strip(), f"{path.name} produced no output"
                )

    def test_hello_uses_arguments(self):
        source = 'print("hi, " + args[0]);'
        out = io.StringIO()
        interpreter = Interpreter(source=source, stdout=out)
        interpreter.globals.define("args", ["Ada"])
        interpreter.run(Parser(source).parse())
        self.assertEqual(out.getvalue().strip(), "hi, Ada")

    def test_gui_examples_parse(self):
        paths = sorted((EXAMPLES / "gui").glob("*.voltz"))
        self.assertTrue(paths, "no GUI examples found")
        for path in paths:
            with self.subTest(example=path.name):
                source = path.read_text(encoding="utf-8")
                Parser(source, str(path)).parse()


if __name__ == "__main__":
    unittest.main()
