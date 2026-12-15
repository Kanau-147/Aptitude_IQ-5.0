"""Unit tests for core/calculator.py (arithmetic, aptitude helpers, SymPy, safety)."""
from __future__ import annotations

import importlib.util
import unittest

import tests.mocks  # noqa: F401
from core.calculator import CalculationLogger, aptitude_calculate, calculate, symbolic_math

HAS_SYMPY = importlib.util.find_spec("sympy") is not None


class TestCalculator(unittest.TestCase):
    def test_basic_arithmetic_and_fractions(self):
        logger = CalculationLogger()
        r1 = calculate("(240 / 12) * (18 / 5)", logger=logger)
        self.assertTrue(r1.ok)
        self.assertEqual(r1.result, "72")

        r2 = calculate("1/15 + 1/10", logger=logger)
        self.assertTrue(r2.ok)
        self.assertEqual(r2.exact_value, "1/6")
        self.assertEqual(len(logger.entries), 2)

    def test_percentages_and_combinatorics(self):
        r1 = calculate("8000 * (1 + 10/100)^2 - 8000")
        self.assertTrue(r1.ok)
        self.assertEqual(r1.result, "1680")

        r2 = calculate("nCr(10, 3)")
        self.assertTrue(r2.ok)
        self.assertEqual(r2.result, "120")

        r3 = calculate("lcm(12, 18)")
        self.assertTrue(r3.ok)
        self.assertEqual(r3.result, "36")

    def test_aptitude_helpers(self):
        self.assertEqual(aptitude_calculate("percentage", {"value": 200, "percent": 15}).result, "30")
        self.assertEqual(aptitude_calculate("average", {"values": [10, 20, 30]}).result, "20")
        self.assertEqual(aptitude_calculate("ratio_split", {"total": 2500, "parts": [2, 3]}).result, "1000, 1500")
        self.assertEqual(aptitude_calculate("time_and_work", {"days": [15, 10]}).result, "6")
        self.assertEqual(aptitude_calculate("speed_distance_time", {"distance": 240, "time": 12}).result, "20")
        self.assertIn("Loss", aptitude_calculate("profit_and_loss", {"cp": 500, "sp": 440}).result)
        self.assertEqual(aptitude_calculate("simple_interest", {"principal": 5000, "rate": 8, "time": 3}).result, "1200")
        self.assertEqual(aptitude_calculate("compound_interest", {"principal": 8000, "rate": 10, "time": 2}).result, "1680")

    def test_unsafe_expressions_rejected(self):
        unsafe_inputs = [
            "__import__('os').system('id')",
            "eval('2+2')",
            "exec('import os')",
            "open('/etc/passwd').read()",
            "(lambda x: x)(5)",
            "10 ** 999999",
            "factorial(9999)",
            "().__class__.__mro__",
            "1 / 0",
        ]
        for expr in unsafe_inputs:
            res = calculate(expr)
            self.assertFalse(res.ok, f"Expected unsafe/invalid expression to fail: {expr}")

    @unittest.skipUnless(HAS_SYMPY, "SymPy not installed in current test environment")
    def test_symbolic_math_sympy(self):
        logger = CalculationLogger()
        s_solve = symbolic_math("solve", "x^2 - 9*x + 20 = 0", "x", logger=logger)
        self.assertTrue(s_solve.ok)
        self.assertIn("4", s_solve.result)
        self.assertIn("5", s_solve.result)

        s_diff = symbolic_math("diff", "3*x^2 + 2*x", "x", logger=logger)
        self.assertTrue(s_diff.ok)
        self.assertEqual(s_diff.result, "6*x + 2")

        s_int = symbolic_math("integrate", "3*x^2 + 2*x", "x", lower="1", upper="3", logger=logger)
        self.assertTrue(s_int.ok)
        self.assertEqual(s_int.result, "34")

        s_lim = symbolic_math("limit", "(x^2 - 9)/(x - 3)", "x", point="3", logger=logger)
        self.assertTrue(s_lim.ok)
        self.assertEqual(s_lim.result, "6")

    def test_symbolic_unsafe_rejection(self):
        res = symbolic_math("solve", "__import__('os').system('ls')", "x")
        self.assertFalse(res.ok)

    def test_symbolic_math_dispatch_mocked(self):
        import sys
        from types import ModuleType
        from unittest.mock import patch

        fake_sympy = ModuleType("sympy")
        fake_sympy.pi = "pi"  # type: ignore[attr-defined]
        fake_sympy.E = "E"  # type: ignore[attr-defined]
        fake_sympy.oo = "oo"  # type: ignore[attr-defined]
        fake_sympy.sqrt = lambda x: f"sqrt({x})"  # type: ignore[attr-defined]
        fake_sympy.sin = lambda x: f"sin({x})"  # type: ignore[attr-defined]
        fake_sympy.cos = lambda x: f"cos({x})"  # type: ignore[attr-defined]
        fake_sympy.tan = lambda x: f"tan({x})"  # type: ignore[attr-defined]
        fake_sympy.log = lambda x: f"log({x})"  # type: ignore[attr-defined]
        fake_sympy.exp = lambda x: f"exp({x})"  # type: ignore[attr-defined]
        fake_sympy.Abs = lambda x: f"Abs({x})"  # type: ignore[attr-defined]
        fake_sympy.Symbol = lambda name: name  # type: ignore[attr-defined]
        fake_sympy.diff = lambda expr, var: f"d/d{var}({expr})"  # type: ignore[attr-defined]
        fake_sympy.integrate = lambda expr, spec: f"int({expr},{spec})"  # type: ignore[attr-defined]
        fake_sympy.simplify = lambda x: x  # type: ignore[attr-defined]
        fake_sympy.solve = lambda expr, var: ["4", "5"]  # type: ignore[attr-defined]
        fake_sympy.limit = lambda expr, var, pt: "6"  # type: ignore[attr-defined]

        fake_parser = ModuleType("sympy.parsing.sympy_parser")
        fake_parser.convert_xor = "xor"  # type: ignore[attr-defined]
        fake_parser.implicit_multiplication_application = "imp"  # type: ignore[attr-defined]
        fake_parser.standard_transformations = ()  # type: ignore[attr-defined]
        fake_parser.parse_expr = lambda s, **kw: s  # type: ignore[attr-defined]

        fake_parsing = ModuleType("sympy.parsing")
        fake_parsing.sympy_parser = fake_parser  # type: ignore[attr-defined]
        fake_sympy.parsing = fake_parsing  # type: ignore[attr-defined]

        with patch.dict(sys.modules, {"sympy": fake_sympy, "sympy.parsing": fake_parsing, "sympy.parsing.sympy_parser": fake_parser}):
            logger = CalculationLogger()
            r_diff = symbolic_math("diff", "3*x^2 + 2*x", "x", logger=logger)
            r_int = symbolic_math("integrate", "3*x^2", "x", lower="1", upper="3", logger=logger)
            r_lim = symbolic_math("limit", "(x^2-9)/(x-3)", "x", point="3", logger=logger)
            self.assertTrue(r_diff.ok)
            self.assertTrue(r_int.ok)
            self.assertTrue(r_lim.ok)
            self.assertEqual(len(logger.entries), 3)


if __name__ == "__main__":
    unittest.main()
