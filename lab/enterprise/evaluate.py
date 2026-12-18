"""Evaluator-only planning and statistics. Never import this module into Pi."""

import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

from lab.v2.index import digest, require

ARMS = ("vanilla", "v1", "uniform", "targeted", "on-demand")
FAMILIES = ("nemotron", "glm", "deepseek", "qwen")
STEPS = (100000, 500000, 1000000, 5000000)


def schedule(tasks, systems, profiles, seeds):
    require(
        len(tasks) == len(set(tasks)) == 280 and len(set(systems)) == len(systems) >= 5,
        "incomplete inventory",
    )
    require(
        set(profiles) == set(FAMILIES)
        and len(set(profiles.values())) == 4
        and all(profiles.values()),
        "four pinned models required",
    )
    require(len(seeds) == len(set(seeds)) == 3, "three unique seeds required")
    rng = random.Random(40721)
    fixed = [
        (t, profiles[model], a)
        for t in sorted(tasks)
        for model in FAMILIES
        for a in (
            ("pr", "vanilla", "v1", "v2") if model == "nemotron" else ("vanilla", "v2")
        )
    ]
    transfer = [
        (s, profiles["nemotron"], a, seed)
        for s in sorted(systems)
        for seed in seeds
        for a in ARMS
    ]
    rng.shuffle(fixed)
    rng.shuffle(transfer)
    return {
        "fixed": fixed,
        "transfer": transfer,
        "fixedCeiling": len(fixed) * 64000,
        "transferCeiling": len(transfer) * 5000000,
        "commitment": digest([fixed, transfer]),
    }


def diagnostic(plan, profiles, cases, labels, rows, grades, audit):
    """Keep the original four-arm score intact. Apply the transfer gates separately."""
    from lab.v2.score import score, tally

    require(
        plan["commitment"] == digest([plan["fixed"], plan["transfer"]]),
        "changed design",
    )
    require(
        len(set(profiles.values())) == 4 and set(profiles) == set(FAMILIES),
        "model profiles",
    )
    expected = {
        (i, profiles[m], arm)
        for i in cases
        for m in FAMILIES
        for arm in (
            ("pr", "vanilla", "v1", "v2") if m == "nemotron" else ("vanilla", "v2")
        )
    }
    require(
        len(rows) == len(grades) == len(expected) == 2800
        and [(r["id"], r["model"], r["arm"]) for r in rows]
        == [tuple(entry) for entry in plan["fixed"]]
        and expected == {tuple(entry) for entry in plan["fixed"]},
        "missing, duplicate or reordered work",
    )
    primary = [r for r in rows if r["model"] == profiles["nemotron"]]
    base = score(
        cases, labels, primary, {digest(r): grades[digest(r)] for r in primary}, audit
    )
    fam = base["families"]
    wins = sum(
        x["v2"]["behavior"] > max(x[b]["behavior"] for b in ("vanilla", "v1"))
        for x in fam.values()
    )
    floor = min(x["v2"]["cross"] for x in fam.values())
    qualified = {"nemotron": base["outcome"] == "PASS" and wins >= 7 and floor >= 2}
    others = {}
    for family in FAMILIES[1:]:
        totals = {"v2": Counter(), "vanilla": Counter()}
        for r in rows:
            if r["model"] != profiles[family]:
                continue
            label = labels[r["id"]]
            require(
                r["caseHash"] == label["caseHash"]
                and r["metered"] is True
                and 0 < r["tokens"] <= 64000
                and sum(s["tokens"] for s in r["stages"]) == r["tokens"]
                and sum(s.get("turns", 0) for s in r["stages"]) <= 14
                and sum(sum(s.get("tools", {}).values()) for s in r["stages"]) <= 20,
                "unmatched evidence or accounting",
            )
            totals[r["arm"]].update(tally(r, label, grades[digest(r)]))
        v, b = totals["v2"], totals["vanilla"]
        precision = v["behavior"] / max(1, v["surfaced"])
        rate = 1e6 * v["high"] / v["tokens"]
        baseline = 1e6 * b["high"] / b["tokens"]
        checks = {
            k: v[k] >= floor_value
            for k, floor_value in {
                "actionable": 56,
                "cross": 32,
                "other": 24,
                "http": 14,
                "event": 14,
                "high": 32,
                "clean": 190,
                "decisive": 266,
                "retrieved": 36,
            }.items()
        }
        checks.update(
            parsed=min(v["parsed"], b["parsed"]) >= 275,
            precision=precision >= 0.95,
            falseP1=v["falseP1"] == 0,
            controls=v["flagged"] <= 2,
            crossLift=v["crossBehavior"] - b["crossBehavior"] >= 4,
            yieldGain=rate > 0 and rate >= 1.5 * baseline,
        )
        qualified[family] = all(checks.values()) and base["outcome"] != "INCONCLUSIVE"
        others[family] = {
            "checks": checks,
            "totals": totals,
            "precision": precision,
            "yield": rate,
            "baseline": baseline,
            "absoluteGain": rate - baseline,
        }
    return {
        "primary": base,
        "familyWins": wins,
        "minimumFamilyCross": floor,
        "additional": others,
        "profileChecks": qualified,
        "portabilityChecks": qualified["nemotron"] and sum(qualified.values()) >= 3,
        "labDecision": "INCONCLUSIVE",
    }


def site(rows):
    """One independent clean start per cluster. Refuse clustered or unfinished observations."""
    require(
        len({r["cluster"] for r in rows}) == len(rows)
        and all(r["cluster"] not in (None, "") and r["graded"] is True for r in rows),
        "independent graded units required",
    )
    n = len(rows)
    require(
        n and all(r["outcome"] in ("correct", "false", "quiet") for r in rows),
        "invalid site data",
    )
    alarms = sum(r["outcome"] != "quiet" for r in rows)
    false = sum(r["outcome"] == "false" for r in rows)

    # Clopper-Pearson one-sided upper confidence limit for the failure probability.
    def upper(k, n):
        if k == n:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(60):
            p = (lo + hi) / 2
            cdf = sum(
                math.exp(
                    math.lgamma(n + 1)
                    - math.lgamma(i + 1)
                    - math.lgamma(n - i + 1)
                    + i * math.log(p)
                    + (n - i) * math.log1p(-p)
                )
                for i in range(k + 1)
            )
            if cdf < 0.05:
                hi = p
            else:
                lo = p
        return hi

    return {
        "starts": n,
        "alerts": alarms,
        "falseAlerts": false,
        "precision": 1 - false / alarms if alarms else None,
        "precisionLower95": 1 - upper(false, alarms) if alarms else None,
        "perThousandUpper95": 1000 * upper(false, n),
        "siteDecision": "INCONCLUSIVE",
    }


def paired(values):
    """System-level paired differences. Ties are excluded from the sign test."""
    n = len(values)
    require(n >= 2, "need independent systems")
    rng = random.Random(40721)
    boot = sorted(sum(rng.choices(values, k=n)) / n for _ in range(10000))
    wins = sum(v > 0 for v in values)
    m = sum(v != 0 for v in values)
    return {
        "mean": mean(values),
        "lower95": boot[499],
        "leaveOneOut": [(sum(values) - x) / (n - 1) for x in values],
        "signP": sum(math.comb(m, j) for j in range(wins, m + 1)) / 2**m,
    }


def measure(row, labels):
    require(
        row["metered"] is True
        and row["complete"] is True
        and 0 < row["seconds"] <= 86400,
        "unfinished or unmetered",
    )
    charges = row["charges"]
    require(
        set(charges) == {"setup", "review", "verification", "failed"}
        and all(type(x) is int and x >= 0 for x in charges.values()),
        "missing charges",
    )
    total = sum(charges.values())
    require(0 < total <= 5000000 and charges["setup"] <= 2000000, "out of budget")
    high = {k for k, l in labels.items() if l["priority"] in ("P1", "P2")}
    cross = {k for k in high if labels[k]["cross"]}
    historical = {k for k in high if labels[k]["historical"]}
    require(high and cross and historical, "undefined recall")
    found = {}
    alerts = row["alerts"]
    seen = set()
    false = dups = p1 = 0
    minutes = []
    for a in alerts:
        require(
            a["grader"]
            and a["minutes"] >= 0
            and type(a["confirmed"]) is bool
            and a["priority"] in ("P1", "P2", "P3", "P4")
            and charges["setup"] <= a["at"] <= total,
            "invalid adjudication",
        )
        minutes.append(a["minutes"])
        if not a["confirmed"]:
            false += 1
            p1 += a["priority"] == "P1"
            continue
        key = a["cause"]
        require(key and a["witness"] and a["witness"] != a["grader"], "missing witness")
        truth = labels[key]["priority"] if key in labels else a["novelPriority"]
        require(truth in ("P1", "P2", "P3", "P4"), "missing priority")
        p1 += a["priority"] == "P1" and truth != "P1"
        dups += key in seen
        seen.add(key)
        if a["actionable"] is True and a["priority"] == truth and truth in ("P1", "P2"):
            found[key] = min(found.get(key, total), a["at"])
    return {
        "yield": len(found) * 1e6 / total,
        "high": len(high & found.keys()) / len(high),
        "cross": len(cross & found.keys()) / len(cross),
        "historical": len(historical & found.keys()) / len(historical),
        "precision": 1 - false / len(alerts) if alerts else None,
        "falseP1": p1,
        "duplicates": dups / max(1, len(alerts)),
        "minutes": median(minutes) if minutes else None,
        **{str(k): sum(x <= k for x in found.values()) for k in STEPS},
    }


def transfer(plan, labels, rows):
    require(
        plan["commitment"] == digest([plan["fixed"], plan["transfer"]]),
        "modified schedule",
    )
    expected = {tuple(x) for x in plan["transfer"]}
    require(
        len(expected) == len(rows) == len(plan["transfer"])
        and expected == {tuple(r["assignment"]) for r in rows},
        "missing or duplicated assignments",
    )
    systems = sorted(labels)
    require(
        len(systems) >= 5 and {x[0] for x in expected} == set(systems), "system split"
    )
    primary = {model for _, model, arm in plan["fixed"] if arm == "pr"}
    seeds = {x[3] for x in expected}
    require(
        len(primary) == 1
        and len(seeds) == 3
        and expected
        == {
            (s, m, a, seed)
            for s in systems
            for m in primary
            for a in ARMS
            for seed in seeds
        },
        "unmatched transfer arms, model or seeds",
    )
    pool = [(k, l) for family in labels.values() for k, l in family.items()]
    require(
        len(pool) == len({k for k, _ in pool}) >= 100
        and sum(l["historical"] for _, l in pool) * 2 >= len(pool),
        "independent historical roots required",
    )
    require(
        sum(l["cross"] for _, l in pool) >= 50
        and sum(l["priority"] in ("P1", "P2") for _, l in pool) >= 50
        and sum(l["cross"] and l["priority"] in ("P1", "P2") for _, l in pool) >= 30,
        "insufficient fault mix",
    )
    reps = defaultdict(list)
    for r in rows:
        system, _model, arm, seed = r["assignment"]
        reps[system, arm].append({"seed": seed, **measure(r, labels[system])})
    stats = {}
    for s in systems:
        stats[s] = {}
        for a in ARMS:
            samples = reps[s, a]
            require(
                len(samples) == 3 and all(x["precision"] is not None for x in samples),
                "undefined replicate precision",
            )
            stats[s][a] = {
                k: median(r[k] for r in samples) for k in samples[0] if k != "seed"
            }
    means = {
        a: {k: mean(stats[s][a][k] for s in systems) for k in stats[systems[0]][a]}
        for a in ARMS
    }
    v = means["targeted"]
    comparisons = {
        a: paired(
            [stats[s]["targeted"]["yield"] - stats[s][a]["yield"] for s in systems]
        )
        for a in ("vanilla", "v1")
    }
    wins = sum(
        d["targeted"]["yield"] > max(d["vanilla"]["yield"], d["v1"]["yield"])
        for d in stats.values()
    )
    setup = sum(
        d["targeted"]["5000000"] > d["on-demand"]["5000000"]
        and d["targeted"]["precision"] >= d["on-demand"]["precision"]
        for d in stats.values()
    )
    checks = {
        "high": v["high"] >= 0.4,
        "cross": v["cross"] >= 0.5,
        "historical": v["historical"] >= 0.3,
        "yield": v["yield"] > 0
        and v["yield"] >= 1.5 * max(means[a]["yield"] for a in comparisons),
        "uniform": v["yield"] > 0 and v["yield"] >= 1.2 * means["uniform"]["yield"],
        "precision": v["precision"] >= 0.95,
        "duplicates": v["duplicates"] <= 0.05,
        "minutes": v["minutes"] <= 15,
        "falseP1": not any(r["falseP1"] for s in systems for r in reps[s, "targeted"]),
        "setup": setup / len(systems) >= 0.8,
        "wins": wins / len(systems) >= 0.8,
        "paired": all(x["lower95"] > 0 for x in comparisons.values()),
    }
    return {
        "checks": checks,
        "means": means,
        "systems": stats,
        "samples": {s: {a: reps[s, a] for a in ARMS} for s in systems},
        "paired": comparisons,
        "labDecision": "INCONCLUSIVE",
        "scope": "autonomous numerical checks only",
    }


if __name__ == "__main__":
    import sys

    op, data = sys.argv[1:]
    print(
        json.dumps(
            {
                "schedule": schedule,
                "site": site,
                "transfer": transfer,
                "diagnostic": diagnostic,
            }[op](**json.loads(Path(data).read_text())),
            indent=2,
        )
    )
