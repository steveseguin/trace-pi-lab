"""Replay the model and throughput evidence with no hosted calls."""

import hashlib
import json
import math
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import median

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.search import packet, starts
from lab.v2.index import digest, require
from scripts.model_cases import COMPARE, grade
from scripts.swarm_challenge import NAMES, challenge
from scripts.swarm_challenge import ORDER as HARD
from scripts.swarm_challenge import plan as hard_plan
from scripts.swarm_models import (
    CALIBRATE,
    CASES,
    MODELS,
    OUT,
    case_data,
    plan,
    request,
    select,
    settings,
)
from scripts.swarm_scale import ORDER, inventory


def load(file):
    return json.loads(file.read_text())


def totals(ms):
    return {
        "calls": len(ms),
        "cacheWritesRecorded": sum(m.get("cacheWriteTokens", 0) for m in ms),
        "unclassifiedTokens": sum(
            m["tokens"]
            - m["inputTokens"]
            - m["outputTokens"]
            - m["cached"]
            - m.get("cacheWriteTokens", 0)
            for m in ms
        ),
        "missing": sum(m["tokens"] <= 0 for m in ms),
        **{
            k: sum(m[k] for m in ms)
            for k in (
                "tokens",
                "inputTokens",
                "outputTokens",
                "cached",
                "reasoningTokens",
            )
        },
        "medianSeconds": round(median(m["seconds"] for m in ms), 3),
    }


def grades(rows):
    counts = Counter(r["outcome"] for r in rows)
    bad = sum(r["fault"] for r in rows)
    clean = len(rows) - bad
    return {
        "defects": bad,
        "controls": clean,
        "correct": counts["witness"] + counts["correctClean"],
        "witnesses": counts["witness"],
        "falseAlarms": counts["falseAlarm"],
        "cleared": counts["correctClean"],
        "outcomes": dict(counts),
        "falsePositiveRate": counts["falseAlarm"] / clean if clean else None,
        "tokens": sum(r["metrics"]["tokens"] for r in rows),
    }


def check_prompt(metrics, c, p, fn=case_data):
    require(
        metrics["promptHash"] == hashlib.sha256(request(c, p, fn).encode()).hexdigest(),
        "prompt mismatch",
    )


def read_case(folder, key, c, p, name, fn=case_data):
    row = load(folder / f"{key}.json")
    if fn == case_data:
        require(
            load(folder / f"start-{key}.json")
            == {"case": digest(case_data(c)), "profile": p},
            "different reservation",
        )
    _, _, truth, category = fn(c)
    require(
        row["profile"] == p
        and row["effort"] == settings(name, p)
        and (row["name"], row["fault"]) == c
        and row["category"] == category
        and row["outcome"] == grade(row["answer"], truth),
        "grade drift",
    )
    m = row["metrics"]
    require(
        row["accounted"] == (m["tokens"] > 0 and m["httpResponses"] == m["turns"] == 1),
        "meter disagreement",
    )
    check_prompt(m, c, p, fn)
    return row


def model(name):
    folder = OUT / name
    info = load(folder / "run.json")
    require(
        info["model"] == MODELS[name] and info["design"] == digest(plan()),
        "wrong model or design",
    )
    blocks = [
        [
            read_case(folder, f"tune-{p}-{i:02}", c, p, name)
            for i, c in enumerate(CALIBRATE)
        ]
        for p in range(2)
    ]
    chosen = select(blocks)
    require(
        chosen is not None
        and load(folder / "selection.json")
        == {"chosen": chosen, "calibration": digest(blocks)},
        "selection drift",
    )
    rows = [
        read_case(folder, f"test-{i:02}", c, chosen, name) for i, c in enumerate(CASES)
    ]
    extension = []
    if name in NAMES:
        extension = [
            read_case(OUT / "extension" / name, str(i), c, chosen, name, challenge)
            for i, c in enumerate(HARD)
        ]
    metrics = [r["metrics"] for r in blocks[0] + blocks[1] + rows + extension]
    evaluation = [r["metrics"] for r in rows]
    return {
        "model": MODELS[name],
        "profile": chosen,
        "effort": settings(name, chosen),
        "calibration": [grades(b) for b in blocks],
        "main": {**grades(rows), **totals(evaluation)},
        "byCategory": {
            k: grades([r for r in rows if r["category"] == k])
            for k in sorted({x["category"] for x in rows})
        },
        "extension": grades(extension) if extension else None,
        "cases": [
            {k: v for k, v in r.items() if k != "metrics"} for r in rows + extension
        ],
    }, metrics


def scaling(kind):
    folder = OUT / kind
    require(load(folder / "plan.json")["order"] == list(ORDER), "concurrency order")
    groups = {}
    all_calls = []
    targets = None
    for i, n in enumerate(ORDER):
        r = load(folder / f"{i}.json")
        calls = r["calls"]
        require(
            r["workers"] == n
            and r["peakChildren"] <= n
            and (
                kind == "hosted"
                or all(m["status"] == "ok" and m["tokens"] > 0 for m in calls)
            ),
            "incomplete run",
        )
        if kind == "hosted":
            p = load(OUT / "6-luna" / "selection.json")["chosen"]
            require(r["profile"] == p, "unlocked hosted trial")
            for c, m, a, g in zip(
                COMPARE, calls, r["answers"], r["grades"], strict=True
            ):
                check_prompt(m, c, p)
                require(
                    g == grade(a, case_data(c)[2])
                    and (
                        (m["status"] == "ok" and m["tokens"] > 0)
                        or (g == "incomplete" and m["status"] != "ok")
                    ),
                    "hosted grade mismatch",
                )
        else:
            targets = targets or r["starts"]
            require(
                targets == r["starts"]
                and len(set(targets)) == len(calls) == r["replayed"] == 16,
                "different loopback inputs",
            )
        groups.setdefault(n, []).append(r)
        all_calls += calls
    result = []
    for n, blocks in groups.items():
        metrics = [m for block in blocks for m in block["calls"]]
        wall = sum(b["wallSeconds"] for b in blocks)
        cpu = sum(m["resources"]["cpuSeconds"] for m in metrics)
        host = sum(b["hostCpuSeconds"] for b in blocks)
        peaks = sorted(m["resources"]["peakPssMiB"] for m in metrics)
        rate = len(metrics) * 60 / wall
        result.append(
            {
                "workers": n,
                "transport": dict(Counter(m["status"] for m in metrics)),
                "completedPerMinute": round(
                    60 * sum(m["status"] == "ok" for m in metrics) / wall, 2
                ),
                "runs": len(blocks),
                "wallSeconds": round(wall, 3),
                "startsPerMinute": round(rate, 2),
                "speedup": round(rate / result[0]["startsPerMinute"], 2)
                if result
                else 1,
                "peakPoolPssMiB": max(b["peakWorkerPssMiB"] for b in blocks),
                "workerPssMedianMiB": round(median(peaks), 2),
                "workerPssP95MiB": peaks[math.ceil(len(peaks) * 0.95) - 1],
                "cpuPerWorkerSeconds": round(cpu / len(metrics), 3),
                "meanCoresIncludingCoordinator": round((cpu + host) / wall, 2),
                "grades": dict(Counter(g for b in blocks for g in b.get("grades", []))),
                **totals(metrics),
            }
        )
    return result, all_calls


def coverage():
    with tempfile.TemporaryDirectory() as tmp, closing(connect(":memory:")) as conn:
        root = Path(tmp)
        gen = refresh(conn, root, inventory(root, 8000))["generation"]
        data = {}
        for enabled in (False, True):
            ranks = []
            for j in starts(conn, gen, 40721, 100, "linked"):
                owner = j["target"].split("/")[0]
                peer = ("s" if owner[0] == "p" else "p") + owner[1:]
                excerpts = packet(
                    conn, j["target"], j["line"], gen, directional=enabled
                )["excerpts"]
                ranks.append(
                    next(
                        (
                            i
                            for i, e in enumerate(excerpts)
                            if e["path"].startswith(peer + "/")
                        ),
                        0,
                    )
                )
            data["after" if enabled else "before"] = {
                "matched": sum(x > 0 for x in ranks),
                "firstNeighbor": ranks.count(1),
                "starts": len(ranks),
            }
        return data


def report():
    require(
        load(OUT / "plan.json") == plan()
        and load(OUT / "extension/plan.json") == hard_plan(),
        "design drift",
    )
    models = {}
    usage = {r["model"]: [r["metrics"]] for r in load(OUT / "preflight.json")}
    for name, key in MODELS.items():
        record, metrics = model(name)
        models[name] = record
        usage[key] += metrics
    local, _ = scaling("loopback")
    hosted, additional = scaling("hosted")
    usage[MODELS["6-luna"]] += additional
    smoke = load(OUT / "smoke.json")
    require(
        smoke["verify"]["accounted"]
        and smoke["verify"]["replayed"] == len(smoke["calls"]) == 4
        and smoke["status"]["reportedTokens"]
        == sum(m["tokens"] for m in smoke["calls"]),
        "incomplete integration replay",
    )
    usage[smoke["model"]["model"]] += smoke["calls"]
    return {
        "assessment": "INCONCLUSIVE",
        "models": models,
        "coverage": coverage(),
        "loopback": local,
        "hosted": hosted,
        "usage": {k: totals(v) for k, v in usage.items()},
        "allHosted": totals([m for ms in usage.values() for m in ms]),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
