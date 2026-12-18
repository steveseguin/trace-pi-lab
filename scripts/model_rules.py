"""Development ablation. Predict a public rule without showing either implementation."""

import argparse
import json
import random
import subprocess
import tempfile
import time
from pathlib import Path

from lab.engine import Budget, trial
from lab.enterprise.calculation import calculate
from lab.v2.index import digest, require
from scripts.model_cases import CALIBRATE, COMPARE
from scripts.model_study import MODELS, OUT, SETTINGS
from scripts.transfer_cases import SPEC

FRESH = sorted(set(SPEC) - {x[0] for x in CALIBRATE + COMPARE})


def inputs(domain):
    n = len(domain)
    return [
        domain[i] for i in sorted({0, 1, 2, n // 4, n // 2, 3 * n // 4, n - 2, n - 1})
    ]


def prompt(name, style):
    statement, domain, *_ = SPEC[name]
    instruction = [
        "Compute the required final numeric result for each input using only this written contract.",
        "Translate the contract into a mathematical function. Distinguish quantities per event from per item. Check caps, rounding and units before evaluating each input.",
    ][style]
    return (
        instruction
        + "\nContract: "
        + statement
        + "\nInputs in order: "
        + json.dumps(inputs(domain))
        + '\nOutput only JSON {"verdict":"uncertain","values":[numbers in input order]}. No prose. The verdict is a placeholder. You do not know the implementation.'
    )


def observations(name, bad):
    _, domain, first, second, last, _ = SPEC[name]
    return calculate(
        [
            {
                "expression": expr,
                "language": "java-int" if i == 0 else "js",
                "variable": "xvy"[i],
            }
            for i, expr in enumerate([first, second[int(bad)], last])
        ],
        inputs(domain),
    )


def compare(name, values):
    _, domain, *_, rule = SPEC[name]
    xs = inputs(domain)
    if (
        not isinstance(values, list)
        or len(values) != len(xs)
        or not all(type(x) in (float, int) and abs(x) < 1e12 for x in values)
    ):
        return {"outcome": "incomplete"}
    correct = [rule(x) == v for x, v in zip(xs, values, strict=True)]
    results = []
    for bad in (False, True):
        observed = observations(name, bad)
        delta = next(
            (
                [row[0], v, row[-1]]
                for v, row in zip(values, observed, strict=True)
                if v != row[-1]
            ),
            None,
        )
        results.append(delta)
    return {
        "outcome": "exact" if all(correct) else "wrongRule",
        "correct": sum(correct),
        "values": values,
        "cleanAlarm": bool(results[0]),
        "firstDifference": results[1],
        "witness": bool(results[1] and rule(results[1][0]) == results[1][1]),
    }


def run(family, delay, locked=False):
    folder = OUT / ("rules-" + family + ("-fixed" if locked else ""))
    folder.mkdir(exist_ok=False)

    def save(name, row):
        with (folder / (name + ".json")).open("x") as f:
            json.dump(row, f, indent=2)
            f.write("\n")

    def call(name, effort, style, key):
        kw = (
            {"luna_effort": effort}
            if family == "luna"
            else {"sampling": SETTINGS[family][effort]}
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "src").mkdir()
            budget = Budget(
                turns=1,
                tools=0,
                seconds=90,
                idle=70,
                interval_ms=1,
                output=6144,
                reasoning=kw.get("sampling", {}).get("reasoning_budget", -1),
                thinking=family not in ("glm", "qwen") or effort != 1,
            )
            m, r = trial(
                path,
                prompt(name, style),
                time.time() + 90,
                budget,
                model=MODELS[family],
                packet_only=True,
                **kw,
            )
        record = {
            "name": name,
            "effort": effort,
            "style": style,
            "metrics": m,
            **compare(name, r.get("values") if r else None),
        }
        save(key, record)
        print(key, name, record["outcome"], m["status"], m["tokens"], flush=True)
        require(
            m["tokens"] and m["httpResponses"] == m["turns"] == 1, "unmetered block"
        )
        time.sleep(delay)
        return record

    if locked:
        choice = json.loads((OUT / family / "selection.json").read_text())["profile"]
        require(
            choice in (0, 1) and family in ("nemotron", "qwen"),
            "direct selection required",
        )
        save(
            "plan",
            {
                "revision": subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
                "model": MODELS[family],
                "lockedEffort": choice,
                "style": 0,
                "delay": delay,
                "diagnostic": ["returns"],
                "comparison": FRESH,
            },
        )
        for name in ["returns", *FRESH]:
            call(
                name,
                choice,
                0,
                ("diagnostic-" if name == "returns" else "test-") + name,
            )
        return
    # Fully cross prompt and effort during tuning. Reserve six other arithmetic rules for comparison.
    profiles = [
        (e, s)
        for e in (["low", "medium", "high"] if family == "luna" else [0, 1])
        for s in (0, 1)
    ]
    order = [(n, i) for n, _ in CALIBRATE for i in range(len(profiles))]
    random.Random(134).shuffle(order)
    save(
        "plan",
        {
            "revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            "profiles": profiles,
            "model": MODELS[family],
            "order": order,
            "comparison": FRESH,
            "criterion": "most exact tables then least tokens",
        },
    )
    scores = [[0, 0, i] for i in range(len(profiles))]
    for n, i in order:
        r = call(n, *profiles[i], f"tune-{i}-{n}")
        scores[i][0] -= int(r["outcome"] == "exact")
        scores[i][1] += r["metrics"]["tokens"]
    best = min(scores)[2]
    save("selection", {"profile": best, "scores": scores, "commitment": digest(scores)})
    for name in FRESH:
        call(name, *profiles[best], "test-" + name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("family", choices=MODELS)
    p.add_argument("--delay", type=int, default=1)
    p.add_argument("--live", action="store_true", required=True)
    p.add_argument("--locked", action="store_true")
    a = p.parse_args()
    run(a.family, a.delay, a.locked)
