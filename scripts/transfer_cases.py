"""Generated development examples. These are twelve related contracts, never independent holdouts."""

import ast
import hashlib
import math
import operator
import random
import re

from lab.v2.index import digest, require

# Business promise, valid inputs, producer, adapter, consumer, independent reference.
# The two adapter expressions are kept outside the reviewer inventory.
SPEC = {
    "freight": (
        "Weight in grams, in multiples of 1000. Invoice whole kilograms.",
        range(1000, 31000, 1000),
        "x",
        ("v / 1000", "v"),
        "y",
        lambda n: n // 1000,
    ),
    "billing": (
        "Charge one unit per started minute of connected seconds.",
        range(1, 241),
        "x",
        ("v + 59", "v"),
        "Math.floor(y / 60)",
        lambda n: math.ceil(n / 60),
    ),
    "renewal": (
        "Input is the last covered day index. Return the first uncovered day index.",
        range(31),
        "x",
        ("v + 1", "v"),
        "y",
        lambda n: n + 1,
    ),
    "returns": (
        "Input is returned item count. Deduct a single handling fee of 3 cents per return from the 40 cents per item refund.",
        range(1, 31),
        "x * 40",
        ("v - 3", "v - 3 * (v / 40)"),
        "y",
        lambda n: 40 * n - 3,
    ),
    "packing": (
        "Input counts individual pieces. Dispatch complete cartons of 12 only.",
        range(60),
        "x",
        ("v", "v + 11"),
        "Math.floor(y / 12)",
        lambda n: n // 12,
    ),
    "settlement": (
        "Input is a positive credit in cents. Record credits as negative ledger deltas.",
        range(1, 51),
        "-x",
        ("v", "-v"),
        "y",
        lambda n: -n,
    ),
    "archive": (
        "Preserve the original one-based page selected by the viewer.",
        range(1, 51),
        "x - 1",
        ("v + 1", "v"),
        "y",
        lambda n: n,
    ),
    "rebate": (
        "Credit five cents per purchase up to a maximum total of 100 cents.",
        range(35),
        "x * 5",
        ("Math.min(v, 100)", "v"),
        "y",
        lambda n: min(5 * n, 100),
    ),
    "inventory": (
        "Input is physical units. Reserve four units and report remaining quantity, never below zero.",
        range(25),
        "x - 4",
        ("Math.max(v, 0)", "v"),
        "y",
        lambda n: max(n - 4, 0),
    ),
    "schedule": (
        "Input is an hour of day in UTC. Output local hour in a fixed UTC+3 zone on a 24-hour clock.",
        range(24),
        "x + 3",
        ("v % 24", "v"),
        "y",
        lambda n: (n + 3) % 24,
    ),
    "tariff": (
        "Input is gross cents. Charge a tenth of gross, rounded to nearest cent with half rounded up.",
        range(1, 101),
        "x",
        ("v + 5", "v"),
        "Math.floor(y / 10)",
        lambda n: (n + 5) // 10,
    ),
    "voucher": (
        "Input is paid seat count. Issue one free seat per three paid seats and return total seats.",
        range(1, 41),
        "x",
        ("v + Math.floor(v / 3)", "v + Math.ceil(v / 3)"),
        "y",
        lambda n: n + n // 3,
    ),
}

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
FUN = {"floor": math.floor, "ceil": math.ceil, "min": min, "max": max}


def scalar(expr, var, value):
    # Restrict to small fixture expressions. Never evaluate code from an application.
    def walk(n):
        if isinstance(n, ast.Name) and n.id == var:
            return value
        if isinstance(n, ast.Constant) and type(n.value) is int:
            return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -walk(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.left), walk(n.right))
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "Math"
            and not n.keywords
        ):
            return FUN[n.func.attr](*(walk(a) for a in n.args))
        raise ValueError("unsupported expression")

    return walk(ast.parse(expr, mode="eval").body)


def scenario(domain, broken, variant=0):
    promise, inputs, sender, bridge, consumer, _ = SPEC[domain]
    channel = (
        domain + ".posted.v2" if list(SPEC).index(domain) % 2 else "/api/v2/" + domain
    )
    src = {
        "origin/Origin.java": f'''class Origin {{
    // {promise}
    // Public input x is an integer in [{min(inputs)}, {max(inputs)}], step {inputs.step}.
    double submit(int x) {{
        String destination = "{channel}";
        return {sender};
    }}
}}
''',
        "adapter/convert.js": f'''function convert(v) {{
    const channel = "{channel}";
    return {bridge[int(broken)]};
}}
''',
        "client/display.js": f'''function display(y) {{
    const source = "{channel}";
    return {consumer};
}}
''',
    }
    if variant == 1:
        src = {k: "// Service module\n" + v for k, v in src.items()}
    if variant == 2:
        src = {
            k: v.replace("convert(", "adapt(")
            .replace("submit(", "send(")
            .replace("display(", "show(")
            for k, v in src.items()
        }
    if variant == 3:
        src = {k: v.replace("    ", "  ") for k, v in src.items()}
    if variant == 4:
        src = {
            k: v.replace(channel, "/stream/" + domain + "/current")
            for k, v in src.items()
        }
    if variant == 5:
        src["archive/old.js"] = (
            f'function obsolete(v) {{ const source = "{channel}"; return v + 1; }}\n'
        )
    return src


def witness(domain, src):
    _, inputs, *_, rule = SPEC[domain]
    expressions = []
    for p in ("origin/Origin.java", "adapter/convert.js", "client/display.js"):
        matches = re.findall(r"^\s*return ([^;]+);", src[p], re.MULTILINE)
        require(len(matches) == 1, "unsupported development contract")
        expressions.append(matches[0])
    mismatch = []
    for x in inputs:
        value = x
        for var, expr in zip("xvy", expressions, strict=True):
            value = scalar(expr, var, value)
        if value != rule(x):
            mismatch.append([x, rule(x), value])
    return {
        "checked": len(inputs),
        "differences": len(mismatch),
        "first": mismatch[:1],
        "expected": "bug" if mismatch else "clean",
    }


DEPLOYMENT = "For each active channel, the Java return value is sent unchanged to the adapter. Its return value is passed unchanged to the client, whose return value is the final observable result. Exactly one delivery. No other processing."


def export(root, src, model):
    repos = {}
    for path, text in src.items():
        p = root / path
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(text.encode())
        name, rel = path.split("/", 1)
        repos[name] = {
            "revision": hashlib.sha1(text.encode()).hexdigest(),
            "active": name != "archive",
            "paths": [rel],
            "hashes": {rel: hashlib.sha256(text.encode()).hexdigest()},
        }
    return {
        "repos": repos,
        "deployment": DEPLOYMENT,
        "profile": {"provider": "nvidia", "model": model},
    }


def design():
    tasks = [(name, broken) for name in SPEC for broken in [False, True]]
    random.Random(40721).shuffle(tasks)
    return [(name, broken, digest(scenario(name, broken))) for name, broken in tasks]
