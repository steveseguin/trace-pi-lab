"""Lab-only functional contracts. Scoring references never enter the model packet."""

import random
import re

from lab.enterprise.calculation import calculate, samples
from lab.v2.index import require
from scripts.transfer_cases import DEPLOYMENT, SPEC, scalar, scenario

# Two non-numeric state machines exercise code translation, including compensating mappings.
STATES = {
    "shipment": (
        "Parcel status 0 means created, 1 shipped, 2 delivered, 3 returned. Display 0 while in transit or created, 1 on delivery, and 2 on return.",
        [2, 0, 3, 1],
        [3, 2, 0, 1],
        [1, 0, 2, 3],
        [0, 1, 2, 0],
        [0, 0, 1, 2],
    ),
    "booking": (
        "Booking event 0 is request, 1 confirmation, 2 waitlist, 3 cancellation. Display 0 pending for requests and waitlist, 1 confirmed, 2 cancelled.",
        [1, 2, 0, 3],
        [2, 1, 3, 0],
        [2, 1, 0, 3],
        [2, 0, 0, 1],
        [0, 1, 0, 2],
    ),
}
CALIBRATE = [
    ("settlement", False),
    ("returns", True),
    ("rebate", False),
    ("tariff", True),
]
COMPARE = [
    (name, bad)
    for name in ("billing", "inventory", "shipment", "booking")
    for bad in (True, False)
]
random.Random(82419).shuffle(COMPARE)


def materialize(name, bad):
    if name in STATES:
        rule, a, b, alt, c, expected = STATES[name]
        bridge = alt if bad else b
        src = {
            "edge/Event.java": f"class Event {{\n // {rule}\n int code(int x) {{ return new int[]{str(a).replace('[', '{').replace(']', '}')}[x]; }}\n}}",
            "bus/map.js": f"function translate(v) {{ return {bridge}[v]; }}",
            "ui/status.js": f"function render(y) {{ return {c}[y]; }}",
        }
        truth = {x: (expected[x], c[bridge[a[x]]]) for x in range(4)}
        rows = []
    else:
        src = scenario(name, bad)
        _, inputs, *_, rule = SPEC[name]
        steps = []
        for i, (path, body) in enumerate(src.items()):
            expr = re.findall(r"^\s*return ([^;]+);", body, re.MULTILINE)
            require(len(expr) == 1, "ambiguous step")
            steps.append(
                {
                    "language": "java-int" if i == 0 else "js",
                    "expression": expr[0],
                    "variable": "xvy"[i],
                }
            )
        rows = calculate(steps, list(inputs))
        truth = {}
        for x in inputs:
            v = x
            for s in steps:
                v = scalar(s["expression"], s["variable"], v)
            truth[x] = (rule(x), v)
        require(all(r[-1] == truth[r[0]][1] for r in rows), "calculation disagreement")
    require(any(a != b for a, b in truth.values()) == bad, "mislabelled fixture")
    packet = (
        DEPLOYMENT
        + "\nThe three files below are in execution order. Interpret the comments as the public contract.\n"
    )
    packet += "\n".join(path + "\n" + body for path, body in src.items())
    return packet, samples(rows) if rows else [], truth


def grade(answer, truth):
    bad = any(expected != actual for expected, actual in truth.values())
    if not answer:
        return "incomplete"
    if answer["verdict"] == "uncertain":
        return "abstain"
    if answer["verdict"] == "clean":
        return "miss" if bad else "correctClean"
    if not bad:
        return "falseAlarm"
    x = answer.get("x")
    if (
        type(x) is int
        and x in truth
        and truth[x][0] != truth[x][1]
        and all(type(answer.get(k)) in (float, int) for k in ("expected", "actual"))
        and (answer["expected"], answer["actual"]) == truth[x]
    ):
        return "witness"
    return "wrongWitness"
