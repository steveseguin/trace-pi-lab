"""Offline scoring. No model or reviewer can mark its own findings verified."""

from collections import Counter, defaultdict
from random import Random

from .index import digest, require
from .review import ARMS

BASE = ("vanilla", "v1")
CROSS = ("http", "event")
HIGH = ("P1", "P2")


def validate(cases, labels):
    require(
        len(labels) == 280 and set(cases) == set(labels),
        "need exactly 280 matched assignments",
    )
    groups = defaultdict(list)
    seen = set()
    owners = {}
    for cid, l in labels.items():
        family = l["family"]
        groups[family].append(l)
        require(
            l["caseHash"] == digest(cases[cid]) and l["witness"] and l["labeler"],
            "missing independent witness",
        )
        require(len(cases[cid]["repos"]) >= 3, "too few repositories")
        for name in cases[cid]["repos"]:
            require(
                owners.setdefault(name, family) == family, "repository spans families"
            )
        if l["kind"] != "clean":
            require(
                l["priority"] in (*HIGH, "P3", "P4")
                and l["cause"]
                and l["cause"] not in seen,
                "severity or duplicate cause",
            )
            seen.add(l["cause"])
            if l["kind"] in CROSS:
                require(
                    len({e["path"].split("/")[0] for e in l["endpoints"]}) >= 2,
                    "both repositories required",
                )
    require(len(groups) == 10, "need ten families")
    for rows in groups.values():
        require(
            Counter(x["kind"] for x in rows)
            == {"http": 2, "event": 2, "other": 4, "clean": 20},
            "family composition",
        )
        require(
            Counter(x["control"] for x in rows if x["kind"] == "clean")
            == {"twin": 8, "cross": 6, "local": 6},
            "controls",
        )
        require(
            {x["twinOf"] for x in rows if x.get("control") == "twin"}
            == {x["cause"] for x in rows if x["kind"] != "clean"},
            "twins",
        )
        require(
            Counter(
                x["kind"] in CROSS
                for x in rows
                if x["kind"] != "clean" and x["priority"] in HIGH
            )
            == {True: 2, False: 2},
            "impact balance",
        )
    cross = [x for x in labels.values() if x["kind"] in CROSS]
    require(
        Counter(x["origin"] for x in cross) == {"sender": 20, "receiver": 20},
        "change direction",
    )
    require(
        sum(x["intermediate"] is True for x in cross) >= 10, "intermediate coverage"
    )
    require(
        len({x["family"] for x in cross if x["mixed"] is True}) >= 2,
        "language coverage",
    )


def bootstrap(families):
    # Each family has eight faults and four cross-repository faults.
    rng = Random(40721)
    deltas = [
        [row["v2"][k] - row[b][k] for b in BASE for k in ("behavior", "crossBehavior")]
        for _, row in sorted(families.items())
    ]
    draws = []
    for _ in range(10000):
        sample = rng.choices(deltas, k=10)
        draws.append(
            min(
                sum(col) / den
                for col, den in zip(zip(*sample), (80, 40, 80, 40), strict=True)
            )
        )
    return sorted(draws)[499]


def covers(required, spans):
    return all(
        any(
            s["path"] == e["path"]
            and s.get("start", s.get("line"))
            <= e["line"]
            <= s.get("end", s.get("line"))
            for s in spans
        )
        for e in required
    )


def tally(row, label, g):
    verdict = row["verdict"]
    kind = label["kind"]
    fault = kind != "clean"
    cross = kind in CROSS
    high = fault and label["priority"] in HIGH
    require(
        verdict in ("bug", "clean", "uncertain", "incomplete")
        and bool(row["findings"]) == (verdict == "bug"),
        "verdict",
    )
    require(
        g["hash"] == digest(row) and g["adjudicator"] and not g.get("quarantine"),
        "unresolved adjudication",
    )
    c = Counter(
        tokens=row["tokens"],
        parsed=int(verdict != "incomplete"),
        decisive=int(verdict in ("bug", "clean")),
        clean=int(not fault and verdict == "clean"),
        flagged=int(not fault and verdict == "bug"),
        assigned=1,
    )
    if cross:
        c["retrieved"] = int(covers(label["endpoints"], row["excerpts"][:10]))
    require(
        set(g["claims"]) == {f["id"] for f in row["findings"]}, "missing claim grades"
    )
    causes = set()
    for f in row["findings"]:
        outcome = g["claims"][f["id"]]
        matched = (
            fault
            and outcome["cause"] == label["cause"]
            and outcome["reproduced"] is True
        )
        root = ("unsupported", outcome.get("group") or f["id"])
        if matched:
            root = label["cause"]
        if f["priority"] == "P1" and (not matched or label["priority"] != "P1"):
            c["falseP1"] += 1
        if root not in causes:
            c["surfaced"] += 1
            causes.add(root)
        else:
            c["duplicates"] += 1
        if not matched:
            continue
        c["behavior"] = 1
        c["crossBehavior"] = int(cross)
        c["highBehavior"] = int(high)
        if (
            outcome["actionable"] is not True
            or not f["evidence"]
            or (cross and not covers(label["endpoints"], f["evidence"]))
        ):
            continue
        if not all(f.get(k) for k in ("trigger", "behavior", "test", "impact")):
            continue
        c["actionable"] = c[kind] = 1
        c["cross"] = int(cross)
        if high and f["priority"] in HIGH:
            c["high"] = 1
    return c


def score(cases, labels, rows, grades, audit):
    validate(cases, labels)
    require(len(rows) == 1120 and len(grades) == 1120, "incomplete schedule")
    totals = {a: Counter() for a in ARMS}
    families = defaultdict(lambda: {a: Counter() for a in ARMS})
    by_case = defaultdict(dict)
    failures = Counter()
    for row in rows:
        a, i = row["arm"], row["id"]
        require(
            a in ARMS and i in cases and a not in by_case[i], "unmatched or duplicate"
        )
        require(
            row["caseHash"] == labels[i]["caseHash"]
            and row["metered"] is True
            and 0 < row["tokens"] <= 64000
            and sum(s["tokens"] for s in row["stages"]) == row["tokens"]
            and sum(s.get("turns", 0) for s in row["stages"]) <= 14
            and sum(sum(s.get("tools", {}).values()) for s in row["stages"]) <= 20,
            "inputs or metering",
        )
        for m in row["stages"]:
            if m["status"] != "ok":
                failures[m["status"]] += 1
        t = tally(row, labels[i], grades[digest(row)])
        by_case[i][a] = t
        if labels[i]["kind"] != "clean" and not t["actionable"]:
            if a == "v2" and labels[i]["kind"] in CROSS and not t["retrieved"]:
                stage = "retrieval"
            elif row["verdict"] == "incomplete":
                stage = "delivery"
            elif t["behavior"]:
                stage = "localization"
            elif row["verdict"] == "bug":
                stage = "validation"
            else:
                stage = "reasoning"
            t["miss_" + stage] += 1
        totals[a].update(t)
        families[labels[i]["family"]][a].update(t)
    v = totals["v2"]
    p5 = bootstrap(families)
    lift = [
        i
        for i, x in by_case.items()
        if x["v2"]["cross"] and x["pr"]["decisive"] and not x["pr"]["behavior"]
    ]
    discordant = {
        b: {
            i: x["v2"]["behavior"] - x[b]["behavior"]
            for i, x in by_case.items()
            if x["v2"]["behavior"] != x[b]["behavior"]
        }
        for b in BASE
    }
    rates = {a: 1e6 * x["high"] / x["tokens"] for a, x in totals.items()}
    precision = v["behavior"] / max(1, v["surfaced"])
    valid = all(
        audit[k] is True
        for k in (
            "sealed",
            "independent",
            "noLeakage",
            "replayed",
            "usageComplete",
            "orderVerified",
            "missesAudited",
            "testsPassed",
        )
    ) and all(t["parsed"] >= 275 for t in totals.values())
    checks = {
        k: v[k] >= n
        for k, n in {
            "retrieved": 36,
            "actionable": 56,
            "cross": 32,
            "other": 24,
            "http": 14,
            "event": 14,
            "high": 32,
            "clean": 190,
            "decisive": 266,
        }.items()
    }
    checks.update(
        lift=len(lift) >= 8,
        paired=p5 > 0,
        precision=precision >= 0.95,
        falseP1=v["falseP1"] == 0,
        controls=v["flagged"] <= 2,
        tokens=v["tokens"] * 4 <= 3 * min(totals[b]["tokens"] for b in BASE),
        yieldGain=rates["v2"] > 0 and rates["v2"] >= 1.5 * max(rates[b] for b in BASE),
    )
    for b in BASE:
        ref = totals[b]
        checks[b] = all(
            (
                v["behavior"] >= ref["behavior"] + 8,
                v["crossBehavior"] >= ref["crossBehavior"] + 4,
                v["highBehavior"] >= ref["highBehavior"],
                v["clean"] >= ref["clean"],
                v["flagged"] < ref["flagged"] or v["flagged"] == ref["flagged"] == 0,
            )
        )
    return {
        "outcome": "INCONCLUSIVE"
        if not valid
        else "PASS"
        if all(checks.values())
        else "FAIL",
        "checks": checks,
        "totals": totals,
        "families": families,
        "discordant": discordant,
        "parity": [b for b in BASE if v["flagged"] == totals[b]["flagged"] == 0],
        "precision": precision,
        "pairedP05": p5,
        "lift": lift,
        "yieldPerMillion": rates,
        "failures": failures,
    }


def evaluate(*args):
    try:
        return score(*args)
    except (ValueError, TypeError, KeyError, IndexError, ZeroDivisionError) as exc:
        return {"outcome": "INCONCLUSIVE", "reason": str(exc)}
