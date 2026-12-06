"""The Voltz test suite.  Run with: python -m unittest discover -s tests"""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voltz import Interpreter, Parser  # noqa: E402
from voltz import ast_nodes as ast  # noqa: E402
from voltz.errors import VoltzError  # noqa: E402
from voltz.values import VoltzFunction, is_number  # noqa: E402


def run(source: str) -> str:
    out = io.StringIO()
    interpreter = Interpreter(filename="<test>", source=source, stdout=out)
    interpreter.run(Parser(source, "<test>").parse())
    return out.getvalue()


def eval_expression(source: str):
    interpreter = Interpreter(filename="<test>", source=source)
    program = Parser(source, "<test>").parse()
    statement = program.statements[0]
    assert isinstance(statement, ast.ExprStmt)
    return interpreter.evaluate(statement.expr)


class VoltzTestCase(unittest.TestCase):
    def output(self, source: str) -> list[str]:
        return run(source).strip().splitlines()

    def assert_output(self, source: str, *expected: str) -> None:
        self.assertEqual(run(source).strip().splitlines(), list(expected))

    def assert_error(self, source: str, *fragments: str, kind="RuntimeError"):
        with self.assertRaises(VoltzError) as context:
            run(source)
        error = context.exception
        self.assertEqual(error.kind, kind)
        for fragment in fragments:
            self.assertIn(fragment, error.message)
        return error


# ---------------------------------------------------------------------------
# Lexing and literals
# ---------------------------------------------------------------------------
class TestLiterals(VoltzTestCase):
    def test_numbers(self):
        self.assert_output("print(42);", "42")
        self.assert_output("print(4.5);", "4.5")
        self.assert_output("print(1_000_000);", "1000000")
        self.assert_output("print(1.5e3);", "1500")

    def test_number_formatting(self):
        self.assert_output("print(4 / 2);", "2")
        self.assert_output("print(0.1 + 0.2);", "0.3")
        self.assert_output("print(1 / 3);", "0.333333333333333")

    def test_booleans_and_nil(self):
        self.assert_output("print(true, false, nil);", "true false nil")

    def test_string_escapes(self):
        self.assert_output(r'print("a\nb");', "a", "b")
        self.assert_output(r'print("tab\tend");', "tab\tend")
        self.assert_output(r'print("quote: \" end");', 'quote: " end')
        self.assert_output(r'print("lambda \u03bb");', "lambda \u03bb")

    def test_multiline_string(self):
        self.assert_output('print("one\ntwo");', "one", "two")

    def test_comments(self):
        source = """
        // line comment
        # hash comment
        let x = 1; /* block
        comment */ print(x);
        """
        self.assert_output(source, "1")

    def test_unicode_identifier(self):
        self.assert_output("let café = 3; print(café);", "3")


class TestStrings(VoltzTestCase):
    def test_interpolation(self):
        self.assert_output('let n = 2; print("n=${n}, twice=${n * 2}");', "n=2, twice=4")

    def test_nested_interpolation(self):
        self.assert_output(
            'let who = "world"; print("hello ${who.upper()}");', "hello WORLD"
        )

    def test_escaped_dollar(self):
        self.assert_output(r'print("cost: \$5");', "cost: $5")

    def test_interpolation_with_quotes_and_braces(self):
        self.assert_output(
            'print("value: ${ {"a": 1}["a"] }");', "value: 1"
        )

    def test_unclosed_interpolation(self):
        self.assert_error('print("${1 + 2");', "interpolation", kind="SyntaxError")

    def test_unknown_escape(self):
        self.assert_error(r'print("\q");', "Unknown escape", kind="SyntaxError")


# ---------------------------------------------------------------------------
# Expression semantics
# ---------------------------------------------------------------------------
class TestExpressions(VoltzTestCase):
    def test_precedence(self):
        self.assert_output("print(2 + 3 * 4);", "14")
        self.assert_output("print((2 + 3) * 4);", "20")
        self.assert_output("print(2 ** 3 ** 2);", "512")
        self.assert_output("print(-2 ** 2);", "-4")

    def test_division_and_modulo(self):
        self.assert_output("print(7 / 2, 7 % 3, -7 % 3);", "3.5 1 2")
        self.assert_output("print(2 ** -1);", "0.5")

    def test_comparison(self):
        self.assert_output(
            "print(1 < 2, 2 <= 2, 'b' > 'a', 1 == 1.0, 1 != '1');",
            "true true true true true",
        )

    def test_equality_is_deep(self):
        self.assert_output(
            'print([1, [2]] == [1, [2]], {"a": 1} == {"a": 1}, [1] == [1, 2]);',
            "true true false",
        )

    def test_truthiness(self):
        self.assert_output(
            'print(!nil, !false, !0, !"", !!nil);', "true true false false false"
        )

    def test_logical_returns_values(self):
        self.assert_output(
            'print(nil || "fallback", "value" && 42);', "fallback 42"
        )
        self.assert_output("print(nil || 5);", "5")

    def test_ternary(self):
        self.assert_output('print(1 < 2 ? "yes" : "no");', "yes")

    def test_string_and_array_concatenation(self):
        self.assert_output('print("a" + "b", [1] + [2, 3]);', "ab [1, 2, 3]")

    def test_string_repeat(self):
        self.assert_output('print("ab" * 3, 2 * "xy");', "ababab xyxy")

    def test_map_merge(self):
        self.assert_output(
            'print({"a": 1} + {"b": 2});', '{"a": 1, "b": 2}'
        )

    def test_type_errors(self):
        self.assert_error('print(1 + "2");', "Cannot add number and string")
        self.assert_error("print(-'x');", "Unary '-' expects a number")
        self.assert_error("print(1 < 'x');", "Cannot compare")

    def test_division_by_zero(self):
        self.assert_error("print(1 / 0);", "Division by zero")
        self.assert_error("print(1 % 0);", "Division by zero")


# ---------------------------------------------------------------------------
# Statements and control flow
# ---------------------------------------------------------------------------
class TestControlFlow(VoltzTestCase):
    def test_variables_and_assignment(self):
        self.assert_output(
            "let x = 1; x = x + 2; x += 3; print(x);", "6"
        )

    def test_compound_operators(self):
        self.assert_output(
            "let x = 10; x -= 3; x *= 2; x /= 2; x %= 5; print(x);", "2"
        )

    def test_const(self):
        self.assert_error("const x = 1; x = 2;", "constant 'x'")

    def test_block_scoping(self):
        source = """
        let x = 1;
        { let x = 99; print(x); }
        print(x);
        """
        self.assert_output(source, "99", "1")

    def test_const_can_be_shadowed(self):
        source = """
        const x = 1;
        { let x = 2; print(x); }
        print(x);
        """
        self.assert_output(source, "2", "1")

    def test_if_else_chain(self):
        source = """
        fn label(n) {
          if n < 0 { return "negative"; }
          else if n == 0 { return "zero"; }
          else { return "positive"; }
        }
        print(label(-1), label(0), label(1));
        """
        self.assert_output(source, "negative zero positive")

    def test_while_and_break_continue(self):
        source = """
        let i = 0;
        let total = 0;
        while i < 10 {
          i += 1;
          if i % 2 == 0 { continue; }
          if i > 7 { break; }
          total += i;
        }
        print(total);
        """
        self.assert_output(source, "16")

    def test_for_over_array_string_and_map(self):
        source = """
        let out = "";
        for x in [1, 2] { out += str(x); }
        for ch in "ab" { out += ch; }
        for key in {"z": 1} { out += key; }
        print(out);
        """
        self.assert_output(source, "12abz")

    def test_for_closure_captures_each_iteration(self):
        source = """
        let fns = [];
        for i in [1, 2, 3] { fns.push(fn() => i); }
        print(fns.map(fn(f) => f()));
        """
        self.assert_output(source, "[1, 2, 3]")

    def test_break_and_continue_are_keywords(self):
        self.assert_error("break;", "inside a loop", kind="SyntaxError")
        self.assert_error("return 1;", "inside a function", kind="SyntaxError")


# ---------------------------------------------------------------------------
# Functions and closures
# ---------------------------------------------------------------------------
class TestFunctions(VoltzTestCase):
    def test_declaration_and_return(self):
        self.assert_output("fn add(a, b) { return a + b; } print(add(2, 3));", "5")

    def test_implicit_return_is_not_a_thing(self):
        self.assert_output("fn f() { 1 + 1; } print(f());", "nil")

    def test_arrow_function(self):
        self.assert_output("let double = fn(x) => x * 2; print(double(21));", "42")

    def test_closure(self):
        source = """
        fn counter() {
          let n = 0;
          return fn() { n += 1; return n; };
        }
        let a = counter();
        let b = counter();
        print(a(), a(), b());
        """
        self.assert_output(source, "1 2 1")

    def test_recursion(self):
        source = """
        fn fact(n) { if n <= 1 { return 1; } return n * fact(n - 1); }
        print(fact(10));
        """
        self.assert_output(source, "3628800")

    def test_functions_are_values(self):
        source = """
        let op = fn(a, b) => a + b;
        print(op(1, 2), type(op));
        """
        self.assert_output(source, "3 function")

    def test_arity_error(self):
        self.assert_error("fn f(a) { return a; } f();", "expects 1 argument")
        self.assert_error("fn f(a) { return a; } f(1, 2);", "expects 1 argument")

    def test_anonymous_label(self):
        self.assert_error("let f = fn() { return 1; }; f(1);", "expects 0 arguments")

    def test_calling_non_function(self):
        self.assert_error("let x = 1; x();", "Cannot call a number")

    def test_stack_trace(self):
        source = """
        fn inner() { return missing + 1; }
        fn outer() { return inner(); }
        outer();
        """
        error = self.assert_error(source, "Undefined variable 'missing'")
        names = [frame.name for frame in error.stack]
        self.assertEqual(names, ["outer", "inner"])


# ---------------------------------------------------------------------------
# Arrays, maps and indexing
# ---------------------------------------------------------------------------
class TestData(VoltzTestCase):
    def test_arrays(self):
        self.assert_output(
            "let a = [1, true, 'x', nil, [2]]; print(a); print(a.length);",
            '[1, true, "x", nil, [2]]',
            "5",
        )

    def test_negative_index(self):
        self.assert_output("let a = [1, 2, 3]; print(a[-1], a[-3]);", "3 1")

    def test_index_assignment(self):
        self.assert_output("let a = [1, 2]; a[0] = 9; a[1] += 1; print(a);", "[9, 3]")

    def test_index_out_of_range(self):
        self.assert_error("print([1][5]);", "out of range")
        self.assert_error("print('a'[2]);", "out of range")
        self.assert_error("print([1]['x']);", "whole numbers")

    def test_strings_are_immutable(self):
        self.assert_error("let s = 'abc'; s[0] = 'x';", "immutable")

    def test_maps(self):
        source = """
        let m = {name: "Ada", "age": 36};
        print(m.name, m["age"], m.missing);
        m.city = "London";
        m["age"] += 1;
        print(m);
        """
        self.assert_output(
            source,
            "Ada 36 nil",
            '{"name": "Ada", "age": 37, "city": "London"}',
        )

    def test_map_keys_must_be_strings(self):
        self.assert_error("print({1: 2});", "Map keys must be strings")

    def test_map_literal_expression_keys(self):
        self.assert_output('let k = "x"; print({(k): 1});', '{"x": 1}')
        self.assert_output('print({k: 1});', '{"k": 1}')

    def test_map_methods(self):
        source = """
        let m = {a: 1, b: 2};
        print(m.keys(), m.values(), m.has("a"), m.has("z"));
        print(m.get("z", 0), m.get("a"), m.delete("a"), m.length);
        """
        self.assert_output(
            source,
            '["a", "b"] [1, 2] true false',
            "0 1 true 1",
        )

    def test_iterating_map_yields_keys(self):
        self.assert_output(
            'for k in {"a": 1, "b": 2} { print(k); }', "a", "b"
        )


# ---------------------------------------------------------------------------
# Built-in methods
# ---------------------------------------------------------------------------
class TestMethods(VoltzTestCase):
    def test_string_methods(self):
        source = """
        let s = "  Hello, World  ";
        print(s.trim());
        print(s.trim().upper());
        print(s.trim().lower());
        print(s.trim().split(", "));
        print(s.trim().replace("World", "Voltz"));
        print(s.contains("Hello"), s.startsWith("  He"), s.endsWith("  "));
        print(s.indexOf("World"));
        print(s.trim().slice(0, 5), s.trim().slice(-5));
        print("ab".repeat(3), "abc".chars());
        print("7".padStart(3, "0"), "x".padEnd(4, "."));
        """
        self.assert_output(
            source,
            "Hello, World",
            "HELLO, WORLD",
            "hello, world",
            '["Hello", "World"]',
            "Hello, Voltz",
            "true true true",
            "9",
            "Hello World",
            "ababab [\"a\", \"b\", \"c\"]",
            "007 x...",
        )

    def test_array_methods(self):
        source = """
        let a = [3, 1, 2];
        print(a.push(4));
        print(a.pop());
        print(a.join("-"));
        print(a.slice(0, 2));
        print(a.contains(2), a.indexOf(2), a.indexOf(99));
        print(a.reverse());
        print(a.sort());
        print(a);
        """
        self.assert_output(
            source,
            "[3, 1, 2, 4]",
            "4",
            "3-1-2",
            "[3, 1]",
            "true 2 -1",
            "[2, 1, 3]",
            "[1, 2, 3]",
            "[3, 1, 2]",
        )

    def test_higher_order_methods(self):
        source = """
        let a = [1, 2, 3, 4];
        print(a.map(fn(x) => x * 10));
        print(a.filter(fn(x) => x % 2 == 0));
        print(a.reduce(fn(acc, x) => acc + x, 0));
        print(a.reduce(fn(acc, x) => acc + x));
        print(a.find(fn(x) => x > 2));
        print(a.some(fn(x) => x > 3), a.every(fn(x) => x > 0));
        let seen = [];
        a.forEach(fn(x) => seen.push(x * 2));
        print(seen);
        """
        self.assert_output(
            source,
            "[10, 20, 30, 40]",
            "[2, 4]",
            "10",
            "10",
            "3",
            "true true",
            "[2, 4, 6, 8]",
        )

    def test_callback_can_take_index(self):
        self.assert_output(
            "print([10, 20].map(fn(x, i) => x + i));", "[10, 21]"
        )

    def test_sort_with_comparator(self):
        self.assert_output(
            "print([3, 1, 2].sort(fn(a, b) => b - a));", "[3, 2, 1]"
        )
        self.assert_error("print([1].sort(1));", "comparator")

    def test_map_rejects_extra_arguments(self):
        self.assert_error("print([1].map(fn(x) => x, 2));", "map() expects 1")

    def test_sort_mixed_types(self):
        self.assert_error("print([1, 'a'].sort());", "sort() needs all numbers")

    def test_unknown_property(self):
        self.assert_error("print('x'.nope);", "String has no property")
        self.assert_error("print([1].nope);", "Array has no property")

    def test_method_arity(self):
        self.assert_error("print('x'.upper(1));", "upper() expects 0")

    def test_pop_empty_array(self):
        self.assert_error("print([].pop());", "empty array")


# ---------------------------------------------------------------------------
# Built-in functions
# ---------------------------------------------------------------------------
class TestBuiltins(VoltzTestCase):
    def test_type_and_len(self):
        self.assert_output(
            'print(type(1), type("x"), type(nil), type([]), type({}), type(print));',
            "number string nil array map function",
        )
        self.assert_output(
            'print(len("abc"), len([1, 2]), len({"a": 1}));', "3 2 1"
        )

    def test_conversions(self):
        self.assert_output(
            'print(int("42"), int(3.9), int(true), float("2.5"), float(3));',
            "42 3 1 2.5 3",
        )
        self.assert_error('int("nope");', "Cannot convert")

    def test_range(self):
        self.assert_output("print(range(4));", "[0, 1, 2, 3]")
        self.assert_output("print(range(2, 5));", "[2, 3, 4]")
        self.assert_output("print(range(5, 0, -2));", "[5, 3, 1]")
        self.assert_error("print(range(0, 1, 0));", "step cannot be zero")

    def test_math(self):
        self.assert_output(
            "print(Math.sqrt(81), Math.floor(2.9), Math.ceil(2.1), Math.pow(2, 8));",
            "9 2 3 256",
        )
        self.assert_output("print(Math.round(2.6), Math.abs(-3));", "3 3")

    def test_min_max_sum(self):
        self.assert_output(
            "print(min(3, 1, 2), max([4, 9]), sum([1, 2, 3]), abs(-5));",
            "1 9 6 5",
        )
        self.assert_error("print(sum([1, 'x']));", "found a string")

    def test_assert(self):
        self.assert_output("assert(1 < 2); print('ok');", "ok")
        self.assert_error("assert(false, 'boom');", "boom")

    def test_assert_uses_voltz_truthiness(self):
        self.assert_output("assert(0); print('zero is truthy');", "zero is truthy")

    def test_args_global(self):
        self.assert_output("print(type(args), len(args));", "array 0")


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------
class TestDiagnostics(VoltzTestCase):
    def test_undefined_variable_with_suggestion(self):
        error = self.assert_error("let count = 1; print(cuont);", "Undefined variable")
        self.assertEqual(error.hint, "Did you mean 'count'?")

    def test_syntax_error_position(self):
        error = self.assert_error("let x = ;", "Unexpected token", kind="SyntaxError")
        self.assertEqual(error.line, 1)
        self.assertIsNotNone(error.col)

    def test_missing_semicolon(self):
        self.assert_error(
            "let x = 1\nlet y = 2", "Expected ';'", kind="SyntaxError"
        )

    def test_unterminated_string(self):
        error = self.assert_error('print("oops);', "Unterminated string", kind="SyntaxError")
        self.assertEqual(error.line, 1)

    def test_unclosed_block(self):
        self.assert_error("if true { print(1);", "Unclosed block", kind="SyntaxError")

    def test_invalid_assignment_target(self):
        self.assert_error("1 = 2;", "Invalid assignment target", kind="SyntaxError")

    def test_duplicate_parameters(self):
        self.assert_error("fn f(a, a) { return a; }", "Duplicate parameter", kind="SyntaxError")

    def test_reserved_words_are_not_names(self):
        self.assert_error("let if = 1;", "Expected a variable name", kind="SyntaxError")

    def test_semicolon_optional_at_end_of_file(self):
        self.assert_output("print(1)", "1")

    def test_semicolon_optional_before_brace(self):
        self.assert_output("if true { print(1) }", "1")

    def test_empty_program(self):
        self.assertEqual(run(""), "")

    def test_eof_error(self):
        self.assert_error("let x =", "Unexpected end of input", kind="SyntaxError")

    def test_error_source_snippet_rendering(self):
        from voltz.errors import format_error

        error = self.assert_error(
            "let x = ;", "Unexpected token", kind="SyntaxError"
        )
        rendered = format_error(error)
        self.assertIn("--> <test>:1:", rendered)
        self.assertIn("^", rendered)


class TestValuesModule(unittest.TestCase):
    def test_number_predicate(self):
        self.assertTrue(is_number(1))
        self.assertTrue(is_number(1.5))
        self.assertFalse(is_number(True))
        self.assertFalse(is_number("1"))

    def test_function_value_type(self):
        value = eval_expression("fn(a) => a")
        self.assertIsInstance(value, VoltzFunction)


if __name__ == "__main__":
    unittest.main(verbosity=2)
