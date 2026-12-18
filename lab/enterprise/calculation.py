"""Bounded value tracing for declared pure numeric steps. No application code runs."""

import ast
import math
import operator
import re

from lab.v2.index import require

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}
MATH = {"floor": math.floor, "ceil": math.ceil, "min": min, "max": max}


def compile_step(step):
    """Interpret only an explicit subset of integer Java or numeric JS expressions."""
    lang, var, expr = step["language"], step["variable"], step["expression"]
    require(
        lang in ("java-int", "js")
        and re.fullmatch(r"[A-Za-z]\w*", var)
        and var != "Math",
        "unsupported binding",
    )
    require(
        0 < len(expr) <= 240
        and re.fullmatch(r"[A-Za-z0-9 +*/%,().-]+", expr)
        and not re.search(r"\+\+|--|//|/\*|\*\*|\b0[0-9]", expr),
        "unsupported syntax",
    )
    try:
        tree = ast.parse(expr.strip(), mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("invalid arithmetic") from exc
    require(sum(1 for _ in ast.walk(tree)) <= 60, "oversized calculation")
    java = lang == "java-int"

    def walk(n, value):
        if isinstance(n, ast.Name) and n.id == var:
            v = value
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            require(
                ast.get_source_segment(expr.strip(), n).isdigit(),
                "use decimal integers",
            )
            v = n.value
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            v = -walk(n.operand, value)
        elif isinstance(n, ast.BinOp) and type(n.op) in (*OPS, ast.Div, ast.Mod):
            a, b = walk(n.left, value), walk(n.right, value)
            if type(n.op) in OPS:
                v = OPS[type(n.op)](a, b)
            else:
                require(b != 0, "undefined division")
                if isinstance(n.op, ast.Mod):
                    v = a - math.trunc(a / b) * b if java else math.fmod(a, b)
                else:
                    v = math.trunc(a / b) if java else a / b
        elif (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "Math"
            and not n.keywords
            and n.func.attr in MATH
            and len(n.args) == (2 if n.func.attr in ("min", "max") else 1)
        ):
            require(
                not java or n.func.attr in ("min", "max"), "floating point Java step"
            )
            v = MATH[n.func.attr](*(walk(a, value) for a in n.args))
        else:
            raise ValueError("unsupported expression")
        if java:
            require(
                type(v) is int and -(2**31) <= v < 2**31, "non-integer or Java overflow"
            )
        else:
            require(math.isfinite(v) and abs(v) < 2**53, "unsafe JS range")
            v = float(v)
        return v

    return lambda value: walk(tree, value)


def calculate(steps, values):
    require(
        1 <= len(steps) <= 12
        and 1 <= len(values) <= 512
        and all(type(x) is int and abs(x) < 2**31 for x in values),
        "unbounded calculation",
    )
    funcs = [compile_step(s) for s in steps]
    traces = []
    for x in values:
        row = [x]
        for f in funcs:
            row.append(f(row[-1]))
        traces.append(row)
    return traces


def samples(rows):
    """Select input extremes and interior slope changes without a reference result."""
    n = len(rows)
    chosen = {0, min(n - 1, 1), n // 2, max(n - 2, 0), n - 1}
    for i in range(1, n - 1):
        if any(
            b - a != c - b
            for a, b, c in zip(
                rows[i - 1][1:], rows[i][1:], rows[i + 1][1:], strict=True
            )
        ):
            chosen.update([i - 1, i, i + 1])
            if len(chosen) >= 10:
                break
    return [rows[i] for i in sorted(chosen)]


def validate_flows(config):
    flows = config.get("numericFlows", [])
    require(isinstance(flows, list) and len(flows) <= 16, "invalid numeric flows")
    for flow in flows:
        require(
            set(flow) == {"steps", "inputs"}
            and isinstance(flow["inputs"], list)
            and 0 < len(flow["inputs"]) <= 512
            and all(type(x) is int and abs(x) < 2**31 for x in flow["inputs"])
            and isinstance(flow["steps"], list)
            and 1 <= len(flow["steps"]) <= 12,
            "invalid numeric flow",
        )
        for step in flow["steps"]:
            require(
                set(step) == {"path", "line", "variable"}
                and type(step["line"]) is int
                and step["line"] > 0
                and re.fullmatch(r"[A-Za-z]\w*", step["variable"])
                and step["path"].endswith((".java", ".js")),
                "invalid numeric step",
            )
            name, _, rel = step["path"].partition("/")
            require(
                name in config["repos"] and rel in config["repos"][name]["paths"],
                "unapproved numeric source",
            )


def numeric_evidence(excerpts, flows):
    """Use only active, fully visible return statements, under operator-supplied assumptions."""
    results = []
    for flow in flows:
        steps = []
        for step in flow["steps"]:
            match = next(
                (
                    e
                    for e in excerpts
                    if e["path"] == step["path"]
                    and e["active"] is True
                    and e["status"] == "parsed"
                    and not e["clipped"]
                    and e["start"] <= step["line"] <= e["end"]
                ),
                None,
            )
            if match is None:
                break
            line = match["text"].splitlines()[step["line"] - match["start"]]
            ret = re.fullmatch(r"\s*return\s+([^;]+);\s*", line)
            if not ret:
                break
            steps.append(
                {
                    **step,
                    "revision": match["revision"],
                    "expression": ret[1],
                    "language": "java-int" if step["path"].endswith(".java") else "js",
                }
            )
        if len(steps) != len(flow["steps"]):
            continue
        try:
            values = samples(calculate(steps, flow["inputs"]))
        except (ValueError, ArithmeticError):
            continue
        results.append(
            {
                "assumption": "Operator supplied order and inputs. Java expressions assume int operands. Conditional arithmetic only. Check reachability, types and the public requirement independently.",
                "steps": steps,
                "inputThenStepValues": values,
            }
        )
        if len(results) >= 2:
            break
    return results
