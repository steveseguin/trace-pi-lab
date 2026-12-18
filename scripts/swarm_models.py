"""Small, pinned Pi comparison on generated functional contracts only."""

import argparse
import json
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lab.engine import PACKET_MODELS, Budget, trial
from lab.v2.index import digest, require
from scripts.model_cases import CALIBRATE, grade
from scripts.model_study import LEAD, PROMPTS, SCHEMA, select
from scripts.swarm_cases import CASES, case_data

OUT = Path("results/swarm")
MODELS = dict(
    zip(
        ("4o-mini", "4.1-mini", "5.4-nano", "5.6-luna", "6-luna", "6.1-terra"),
        PACKET_MODELS,
        strict=True,
    )
)
LIMIT = 4096


def settings(name, p):
    efforts = PACKET_MODELS[MODELS[name]]
    return efforts[-1 if p else 0]


def plan():
    return {
        "profiles": {
            k: {"model": m, "efforts": [settings(k, p) for p in range(2)]}
            for k, m in MODELS.items()
        },
        "outputLimit": LIMIT,
        "prompts": PROMPTS,
        "schema": SCHEMA,
        "lead": LEAD,
        "calibration": [digest(case_data(c)) for c in CALIBRATE],
        "evaluation": [digest(case_data(c)) for c in CASES],
        "selection": "Most exact witnesses plus correct controls on four complete metered tuning cases. Ties favor fewer false alarms then fewer tokens.",
        "scope": "Generated functional examples. No autonomous-discovery or acceptance credit.",
    }


def request(case, p, materialize=case_data):
    packet, rows, *_ = materialize(case)
    if rows:
        packet += (
            "\nCalculated observations [x, after first, after second, final]. These are implementation values only.\n"
            + json.dumps(rows, separators=(",", ":"))
        )
    return LEAD + PROMPTS[p] + "\n" + packet + "\n" + SCHEMA


def evaluate(name, case, p, materialize=case_data):
    model = MODELS[name]
    effort = settings(name, p)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path / "src").mkdir()
        budget = Budget(
            seconds=95,
            idle=75,
            turns=1,
            tools=0,
            interval_ms=1,
            output=LIMIT,
            thinking=effort != "default",
            reasoning=-1,
        )
        m, r = trial(
            path,
            request(case, p, materialize),
            time.time() + 95,
            budget,
            model=model,
            packet_only=True,
            luna_effort=effort,
        )
    safe = {
        k: r[k]
        for k in ("x", "expected", "actual")
        if r and type(r.get(k)) in (float, int) and abs(r[k]) < 1e12
    }
    if r:
        safe["verdict"] = r["verdict"]
    _, _, truth, kind = materialize(case)
    return {
        "name": case[0],
        "fault": case[1],
        "category": kind,
        "effort": effort,
        "profile": p,
        "answer": safe,
        "outcome": grade(safe, truth),
        "metrics": m,
        "accounted": m["tokens"] > 0 and m["turns"] == m["httpResponses"] == 1,
    }


def block(name):
    folder = OUT / name
    folder.mkdir(exist_ok=False)

    def save(key, row):
        with (folder / (key + ".json")).open("x") as f:
            json.dump(row, f, indent=2)
            f.write("\n")

    def submit(stage, index, p, case):
        key = f"{stage}-{index:02}"
        save("start-" + key, {"case": digest(case_data(case)), "profile": p})
        r = evaluate(name, case, p)
        save(key, r)
        print(
            name,
            key,
            r["outcome"],
            r["metrics"]["status"],
            r["metrics"]["tokens"],
            flush=True,
        )
        return r

    save(
        "run",
        {
            "revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            "model": MODELS[name],
            "design": digest(plan()),
        },
    )
    rows = [[], []]
    for i, c in enumerate(CALIBRATE):
        for p in (i % 2, 1 - i % 2):
            r = submit(f"tune-{p}", i, p, c)
            rows[p].append(r)
            if not r["accounted"]:
                return
    best = select(rows)
    save("selection", {"chosen": best, "calibration": digest(rows)})
    for i, c in enumerate(CASES):
        if not submit("test", i, best, c)["accounted"]:
            return


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--live", action="store_true")
    a.add_argument("--workers", type=int, choices=range(1, 7), default=4)
    args = a.parse_args()
    if not args.live:
        print(json.dumps(plan(), indent=2))
    else:
        require(
            json.loads((OUT / "plan.json").read_text()) == plan(), "freeze design first"
        )
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(block, MODELS))
