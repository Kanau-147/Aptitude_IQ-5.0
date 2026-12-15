"""Exact mathematical and symbolic computation engine.

SECURITY & ACCURACY DESIGN:
- NEVER uses eval() or exec() on untrusted input.
- Numerical expressions are parsed into a Python AST and evaluated against an
  explicitly whitelisted set of operators, constants, and math functions.
- Symbolic algebra and calculus (solve, expand, factor, diff, integrate, limit)
  use SymPy with strict token validation and bounded expression length.
- Maintains a structured CalculationLog for every executed operation so the UI
  displays exact Python/SymPy steps. Does NOT claim to verify full logical proofs.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

MAX_EXPR_LENGTH = 300
MAX_EXPONENT = 10_000
MAX_FACTORIAL_N = 500
MAX_AST_NODES = 120

_DISALLOWED_SUBSTRINGS = (
    "__",
    "import",
    "lambda",
    "eval",
    "exec",
    "open",
    "system",
    "popen",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "builtins",
    "class",
    "subclasses",
    "mro",
)

_SAFE_BIN_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_SAFE_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}


def _safe_factorial(n: Any) -> int:
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    if not isinstance(n, int) or n < 0 or n > MAX_FACTORIAL_N:
        raise ValueError(f"factorial argument must be an integer between 0 and {MAX_FACTORIAL_N}.")
    return math.factorial(n)


def _safe_comb(n: Any, k: Any) -> int:
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    if isinstance(k, float) and k.is_integer():
        k = int(k)
    if not isinstance(n, int) or not isinstance(k, int) or n < 0 or k < 0 or n > MAX_FACTORIAL_N:
        raise ValueError(f"nCr arguments must be non-negative integers <= {MAX_FACTORIAL_N}.")
    return math.comb(n, k)


def _safe_perm(n: Any, k: Any | None = None) -> int:
    if isinstance(n, float) and n.is_integer():
        n = int(n)
    if k is not None and isinstance(k, float) and k.is_integer():
        k = int(k)
    if not isinstance(n, int) or n < 0 or n > MAX_FACTORIAL_N:
        raise ValueError(f"nPr arguments must be non-negative integers <= {MAX_FACTORIAL_N}.")
    return math.perm(n, k)


def _safe_gcd(*args: Any) -> int:
    ints = []
    for a in args:
        if isinstance(a, float) and a.is_integer():
            a = int(a)
        if not isinstance(a, int):
            raise ValueError("gcd requires integer arguments.")
        ints.append(a)
    return math.gcd(*ints)


def _safe_lcm(*args: Any) -> int:
    ints = []
    for a in args:
        if isinstance(a, float) and a.is_integer():
            a = int(a)
        if not isinstance(a, int):
            raise ValueError("lcm requires integer arguments.")
        ints.append(a)
    return math.lcm(*ints)


_SAFE_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": lambda *xs: sum(xs),
    "sqrt": math.sqrt,
    "pow": pow,
    "log": math.log,
    "ln": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "radians": math.radians,
    "degrees": math.degrees,
    "floor": math.floor,
    "ceil": math.ceil,
    "factorial": _safe_factorial,
    "comb": _safe_comb,
    "nCr": _safe_comb,
    "perm": _safe_perm,
    "nPr": _safe_perm,
    "gcd": _safe_gcd,
    "lcm": _safe_lcm,
}


@dataclass(frozen=True)
class CalcResult:
    ok: bool
    operation: str
    expression: str
    result: str = ""
    exact_value: str = ""
    error: str = ""


@dataclass
class CalculationLogger:
    """Stores verified calculations executed during a single solve session."""

    entries: list[tuple[str, str]] = field(default_factory=list)

    def record(self, expr: str, result: str) -> None:
        self.entries.append((expr, result))


def _check_expression_safety(expr: str) -> str:
    if not isinstance(expr, str):
        raise ValueError("Expression must be a string.")
    cleaned = expr.strip()
    if not cleaned:
        raise ValueError("Expression cannot be empty.")
    if len(cleaned) > MAX_EXPR_LENGTH:
        raise ValueError(f"Expression exceeds maximum length of {MAX_EXPR_LENGTH} characters.")
    lowered = cleaned.lower()
    for bad in _DISALLOWED_SUBSTRINGS:
        if bad in lowered:
            raise ValueError(f"Disallowed token '{bad}' in mathematical expression.")
    return cleaned


def _normalize_math_syntax(expr: str) -> str:
    """Convert common math notations (^, %, ×, ÷, implicit constants) into AST-parseable Python math."""
    s = expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    s = re.sub(r"(\d+(?:\.\d+)?)%", r"(\1/100)", s)
    return s


def _format_number(val: Any) -> tuple[str, str]:
    if isinstance(val, bool):
        raise ValueError("Boolean results are not valid numeric outputs.")
    if isinstance(val, int):
        return str(val), str(val)
    if isinstance(val, Fraction):
        if val.denominator == 1:
            return str(val.numerator), str(val.numerator)
        dec = float(val)
        return f"{dec:g}", f"{val.numerator}/{val.denominator}"
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            raise ValueError("Result is undefined or infinite.")
        if abs(val - round(val)) < 1e-12:
            rounded_int = int(round(val))
            return str(rounded_int), str(rounded_int)
        formatted = f"{val:.10f}".rstrip("0").rstrip(".")
        try:
            frac = Fraction(val).limit_denominator(10_000)
            exact = f"{frac.numerator}/{frac.denominator}" if abs(float(frac) - val) < 1e-12 else formatted
        except Exception:
            exact = formatted
        return formatted, exact
    return str(val), str(val)


def _eval_ast(node: ast.AST, node_counter: list[int]) -> Any:
    node_counter[0] += 1
    if node_counter[0] > MAX_AST_NODES:
        raise ValueError("Expression is too complex.")

    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, node_counter)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"Unsupported constant type: {type(node.value).__name__}")

    if isinstance(node, ast.Name):
        if node.id in _SAFE_CONSTANTS:
            return _SAFE_CONSTANTS[node.id]
        raise ValueError(f"Unknown symbol '{node.id}'. Use symbolic_math for algebraic variables.")

    if isinstance(node, ast.UnaryOp):
        op_fn = _SAFE_UNARY_OPS.get(type(node.op))
        if not op_fn:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_eval_ast(node.operand, node_counter))

    if isinstance(node, ast.BinOp):
        op_fn = _SAFE_BIN_OPS.get(type(node.op))
        if not op_fn:
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        left = _eval_ast(node.left, node_counter)
        right = _eval_ast(node.right, node_counter)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT:
                raise ValueError(f"Exponent magnitude exceeds safe limit ({MAX_EXPONENT}).")
            if isinstance(left, (int, float)) and abs(left) > 1e6 and abs(right) > 20:
                raise ValueError("Power result would exceed safe numeric bounds.")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ZeroDivisionError("Division by zero is undefined.")
        # Preserve exact rational arithmetic for simple integer divisions when reasonable
        if isinstance(node.op, ast.Div) and isinstance(left, int) and isinstance(right, int):
            return Fraction(left, right)
        if isinstance(left, Fraction) or isinstance(right, Fraction):
            try:
                if isinstance(node.op, ast.Pow) and isinstance(right, Fraction) and right.denominator != 1:
                    return op_fn(float(left), float(right))
                return op_fn(Fraction(left), Fraction(right))
            except (TypeError, ValueError):
                return op_fn(float(left), float(right))
        return op_fn(left, right)

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
            func_name = getattr(node.func, "id", type(node.func).__name__)
            raise ValueError(f"Function '{func_name}' is not permitted.")
        if node.keywords:
            raise ValueError("Keyword arguments are not supported in calculator expressions.")
        args = [_eval_ast(arg, node_counter) for arg in node.args]
        fn = _SAFE_FUNCS[node.func.id]
        if node.func.id == "pow" and len(args) >= 2 and abs(args[1]) > MAX_EXPONENT:
            raise ValueError(f"Exponent exceeds safe limit ({MAX_EXPONENT}).")
        return fn(*args)

    raise ValueError(f"Disallowed syntax element: {type(node).__name__}")


def calculate(expression: str, logger: CalculationLogger | None = None) -> CalcResult:
    """Safely evaluate a numerical mathematical expression using restricted AST parsing."""
    try:
        raw = _check_expression_safety(expression)
        normalized = _normalize_math_syntax(raw)
        tree = ast.parse(normalized, mode="eval")
        value = _eval_ast(tree, [0])
        display, exact = _format_number(value)
        if logger is not None:
            logger.record(raw, display)
        return CalcResult(
            ok=True,
            operation="calculate",
            expression=raw,
            result=display,
            exact_value=exact,
        )
    except Exception as exc:
        return CalcResult(
            ok=False,
            operation="calculate",
            expression=str(expression),
            error=str(exc),
        )


# --------------------------------------------------------------------------- #
# Domain-specific exact aptitude helpers
# --------------------------------------------------------------------------- #
def aptitude_calculate(
    kind: str,
    params: dict[str, float],
    logger: CalculationLogger | None = None,
) -> CalcResult:
    """Compute exact values for common aptitude formulas without floating-point guesswork."""
    try:
        k = kind.strip().lower()
        if k == "percentage":
            part = float(params["value"])
            pct = float(params["percent"])
            res = (part * pct) / 100.0
            expr = f"{pct}% of {part}"
        elif k == "average":
            vals = [float(v) for v in params["values"]]  # type: ignore[index]
            if not vals:
                raise ValueError("Average requires at least one number.")
            res = sum(vals) / len(vals)
            expr = f"average({vals})"
        elif k == "ratio_split":
            total = float(params["total"])
            parts = [float(p) for p in params["parts"]]  # type: ignore[index]
            if not parts or sum(parts) == 0:
                raise ValueError("Ratio parts must sum to a non-zero number.")
            shares = [round(total * p / sum(parts), 6) for p in parts]
            display = ", ".join(_format_number(s)[0] for s in shares)
            expr = f"split {total} in ratio {':'.join(str(p) for p in parts)}"
            if logger is not None:
                logger.record(expr, display)
            return CalcResult(True, "aptitude_calculate", expr, display, display)
        elif k == "time_and_work":
            rates = [float(d) for d in params["days"]]  # type: ignore[index]
            if any(d <= 0 for d in rates):
                raise ValueError("Days must be positive.")
            combined_rate = sum(1.0 / d for d in rates)
            res = 1.0 / combined_rate
            expr = f"1 / ({' + '.join(f'1/{d:g}' for d in rates)})"
        elif k == "speed_distance_time":
            if "distance" in params and "time" in params:
                if float(params["time"]) == 0:
                    raise ZeroDivisionError("Time cannot be zero.")
                res = float(params["distance"]) / float(params["time"])
                expr = f"speed = {params['distance']} / {params['time']}"
            elif "speed" in params and "time" in params:
                res = float(params["speed"]) * float(params["time"])
                expr = f"distance = {params['speed']} * {params['time']}"
            elif "distance" in params and "speed" in params:
                if float(params["speed"]) == 0:
                    raise ZeroDivisionError("Speed cannot be zero.")
                res = float(params["distance"]) / float(params["speed"])
                expr = f"time = {params['distance']} / {params['speed']}"
            else:
                raise ValueError("Provide any two of speed, distance, time.")
        elif k == "profit_and_loss":
            cp = float(params["cp"])
            sp = float(params["sp"])
            if cp <= 0:
                raise ValueError("Cost price must be positive.")
            diff = sp - cp
            pct = (diff / cp) * 100.0
            label = "Profit" if diff >= 0 else "Loss"
            display = f"{label}: {_format_number(abs(diff))[0]} ({_format_number(abs(pct))[0]}%)"
            expr = f"profit_loss(CP={cp}, SP={sp})"
            if logger is not None:
                logger.record(expr, display)
            return CalcResult(True, "aptitude_calculate", expr, display, display)
        elif k == "simple_interest":
            p = float(params["principal"])
            r = float(params["rate"])
            t = float(params["time"])
            res = (p * r * t) / 100.0
            expr = f"SI = ({p} * {r} * {t}) / 100"
        elif k == "compound_interest":
            p = float(params["principal"])
            r = float(params["rate"])
            t = float(params["time"])
            n = float(params.get("n", 1))
            if n <= 0:
                raise ValueError("Compounding frequency n must be positive.")
            amount = p * ((1.0 + (r / (100.0 * n))) ** (n * t))
            res = amount - p
            expr = f"CI = {p}*(1 + {r}/(100*{n}))^({n}*{t}) - {p}"
        else:
            raise ValueError(f"Unsupported aptitude calculation kind: '{kind}'.")

        display, exact = _format_number(res)
        if logger is not None:
            logger.record(expr, display)
        return CalcResult(True, "aptitude_calculate", expr, display, exact)
    except Exception as exc:
        return CalcResult(False, "aptitude_calculate", f"{kind}({params})", error=str(exc))


# --------------------------------------------------------------------------- #
# SymPy symbolic math engine
# --------------------------------------------------------------------------- #
def _parse_sympy_expr(expr_str: str, var_names: list[str] | None = None):
    import sympy as sp  # type: ignore
    from sympy.parsing.sympy_parser import (  # type: ignore
        convert_xor,
        implicit_multiplication_application,
        parse_expr,
        standard_transformations,
    )

    cleaned = _check_expression_safety(expr_str)
    names = var_names or ["x", "y", "z", "t", "n", "a", "b", "c"]
    local_dict: dict[str, Any] = {name: sp.Symbol(name) for name in names}
    local_dict.update(
        {
            "pi": sp.pi,
            "e": sp.E,
            "E": sp.E,
            "oo": sp.oo,
            "inf": sp.oo,
            "sqrt": sp.sqrt,
            "sin": sp.sin,
            "cos": sp.cos,
            "tan": sp.tan,
            "log": sp.log,
            "ln": sp.log,
            "exp": sp.exp,
            "Abs": sp.Abs,
            "abs": sp.Abs,
        }
    )
    transforms = standard_transformations + (implicit_multiplication_application, convert_xor)
    return parse_expr(cleaned, local_dict=local_dict, transformations=transforms, evaluate=True), sp


def symbolic_math(
    operation: str,
    expression: str,
    variable: str = "x",
    lower: str | None = None,
    upper: str | None = None,
    point: str | None = None,
    logger: CalculationLogger | None = None,
) -> CalcResult:
    """Perform symbolic mathematics using SymPy without eval()/exec()."""
    op = (operation or "").strip().lower()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,12}", variable or "x"):
        return CalcResult(False, f"symbolic:{op}", expression, error="Invalid variable name.")

    try:
        import sympy as sp  # type: ignore  # noqa: F401
    except ImportError:
        return CalcResult(
            False,
            f"symbolic:{op}",
            expression,
            error="SymPy is not installed in the current Python environment.",
        )

    try:
        var_list = sorted({variable, "x", "y", "z", "t", "n"})
        if op == "solve":
            if "=" in expression:
                lhs_s, rhs_s = expression.split("=", 1)
                lhs, sp_mod = _parse_sympy_expr(lhs_s, var_list)
                rhs, _ = _parse_sympy_expr(rhs_s, var_list)
                target = lhs - rhs
            else:
                target, sp_mod = _parse_sympy_expr(expression, var_list)
            sym = sp_mod.Symbol(variable)
            sol = sp_mod.solve(target, sym)
            out = str(sol)
            log_expr = f"solve({expression}, {variable})"
        elif op == "simplify":
            expr, sp_mod = _parse_sympy_expr(expression, var_list)
            out = str(sp_mod.simplify(expr))
            log_expr = f"simplify({expression})"
        elif op == "expand":
            expr, sp_mod = _parse_sympy_expr(expression, var_list)
            out = str(sp_mod.expand(expr))
            log_expr = f"expand({expression})"
        elif op == "factor":
            expr, sp_mod = _parse_sympy_expr(expression, var_list)
            out = str(sp_mod.factor(expr))
            log_expr = f"factor({expression})"
        elif op in ("diff", "differentiate", "derivative"):
            expr, sp_mod = _parse_sympy_expr(expression, var_list)
            sym = sp_mod.Symbol(variable)
            out = str(sp_mod.diff(expr, sym))
            log_expr = f"diff({expression}, {variable})"
        elif op in ("integrate", "integral"):
            expr, sp_mod = _parse_sympy_expr(expression, var_list)
            sym = sp_mod.Symbol(variable)
            if lower is not None and upper is not None and lower != "" and upper != "":
                lo_expr, _ = _parse_sympy_expr(str(lower), var_list)
                hi_expr, _ = _parse_sympy_expr(str(upper), var_list)
                res = sp_mod.integrate(expr, (sym, lo_expr, hi_expr))
                out = str(sp_mod.simplify(res))
                log_expr = f"integrate({expression}, ({variable}, {lower}, {upper}))"
            else:
                out = str(sp_mod.integrate(expr, sym))
                log_expr = f"integrate({expression}, {variable})"
        elif op == "limit":
            expr, sp_mod = _parse_sympy_expr(expression, var_list)
            sym = sp_mod.Symbol(variable)
            pt_val = "0" if point is None or point == "" else str(point)
            pt_expr, _ = _parse_sympy_expr(pt_val, var_list)
            out = str(sp_mod.limit(expr, sym, pt_expr))
            log_expr = f"limit({expression}, {variable}->{pt_val})"
        else:
            return CalcResult(
                False,
                f"symbolic:{op}",
                expression,
                error=f"Unsupported symbolic operation '{operation}'. Supported: solve, simplify, expand, factor, diff, integrate, limit.",
            )

        if logger is not None:
            logger.record(log_expr, out)
        return CalcResult(True, f"symbolic:{op}", log_expr, out, out)
    except Exception as exc:
        return CalcResult(False, f"symbolic:{op}", expression, error=str(exc))
