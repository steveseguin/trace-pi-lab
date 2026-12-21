"""Recompute the published comparison offline from de-identified observations."""

import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import median

from lab.enterprise.pricing import estimate
from lab.v2.index import require

FOLDER = Path(__file__).resolve().parents[1] / "results/harness-study"
MODELS = {"luna": "gpt-6-luna", "mini": "gpt-4o-mini-2024-07-18"}


def read():
    with (FOLDER / "measurements.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    blocks = defaultdict(dict)
    for r in rows:
        for key in (
            "confirmed",
            "dismissed",
            "open",
            "invalid",
            "tokens",
            "fresh",
            "cached",
            "write",
            "output",
            "nanoUsd",
            "maxNanoUsd",
        ):
            r[key] = int(r[key])
        r["seconds"] = float(r["seconds"])
        cost = estimate(
            MODELS[r["model"]],
            {
                "inputTokens": r["fresh"],
                "cached": r["cached"],
                "cacheWriteTokens": r["write"],
                "outputTokens": r["output"],
                "tokens": r["tokens"],
            },
        )
        require(
            cost == r["nanoUsd"] and cost <= r["maxNanoUsd"],
            "Invalid token split or price",
        )
        block = blocks[(r["study"], r["model"], r["job"], r["repeat"])]
        require(r["worker"] not in block, "Duplicate review")
        block[r["worker"]] = r
    for (study, *_), block in blocks.items():
        workers = (
            {"direct", "modules"}
            if study.endswith("evidence")
            else {"pi", "fixed", "direct"}
        )
        require(
            set(block) == workers and len({r["expected"] for r in block.values()}) == 1,
            "Incomplete comparison",
        )
    return rows


def aggregate(group):
    def total(key):
        return sum(r[key] for r in group)

    return {
        "calls": len(group),
        "causes": len({c for r in group for c in r["causes"].split("|") if c}),
        "confirmed": total("confirmed"),
        "dismissed": total("dismissed"),
        "open": total("open"),
        "detected": sum(r["expected"] == "bug" and r["confirmed"] > 0 for r in group),
        "faults": sum(r["expected"] == "bug" for r in group),
        "flags": sum(r["expected"] == "clean" and r["verdict"] == "bug" for r in group),
        "working": sum(r["expected"] == "clean" for r in group),
        "cleared": sum(
            r["expected"] == "clean" and r["verdict"] == "clean" for r in group
        ),
        "uncertain": sum(r["verdict"] == "uncertain" for r in group),
        "incomplete": sum(r["verdict"] == "incomplete" for r in group),
        "median": round(median(r["seconds"] for r in group), 4),
        "seconds": round(total("seconds"), 3),
        "tokens": total("tokens"),
        "cost": total("nanoUsd") / 1e9,
        "upper": total("maxNanoUsd") / 1e9,
    }


def compare(rows, reference):
    # Resample regions, retaining all repeats and both models for the same task.
    # Split application and arithmetic samples so their composition stays fixed.
    samples = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    pairs = defaultdict(dict)
    for r in rows:
        if r["study"].endswith("evidence") or r["worker"] not in (reference, "direct"):
            continue
        samples[r["study"].removeprefix("repeat-")][r["job"]][r["worker"]] += r[
            "seconds"
        ]
        pairs[(r["study"], r["job"], r["model"], r["repeat"])][r["worker"]] = r[
            "seconds"
        ]
    strata = [list(s.values()) for s in samples.values()]
    rng = random.Random(731)

    def saving(cases):
        return 1 - sum(x["direct"] for x in cases) / sum(x[reference] for x in cases)

    draws = sorted(
        saving([x for s in strata for x in rng.choices(s, k=len(s))])
        for _ in range(10000)
    )
    return {
        "pairs": len(pairs),
        "directFaster": sum(v["direct"] < v[reference] for v in pairs.values()),
        "savings": saving(list(pairs.values())),
        "interval": [draws[249], draws[9749]],
    }


def report(rows):
    groups = defaultdict(list)
    for r in rows:
        suite = r["study"].removeprefix("repeat-")
        groups[suite, r["model"], r["worker"]].append(r)
        if not suite.endswith("evidence"):
            groups["workers", "all", r["worker"]].append(r)
            groups["workers", r["model"], r["worker"]].append(r)
    return {
        "groups": [
            dict(study=s, model=m, worker=w, **aggregate(group))
            for (s, m, w), group in sorted(groups.items())
        ],
        "timing": {ref: compare(rows, ref) for ref in ("pi", "fixed")},
    }


if __name__ == "__main__":
    print(json.dumps(report(read()), indent=2))
