"""Offline scoring and replay. No provider or repo checkout needed for archived results."""

import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import statistics
from collections import Counter, defaultdict

from lab.enterprise.sweep import validate
from lab.v2.index import require
from scripts.pass_history import BASE, LOCAL
from scripts.pass_study import OUT, RUN

KEYS = ["inputTokens", "outputTokens", "cacheWriteTokens", "cached"]


def load(path):
    return json.loads(path.read_text())


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def changes(diff):
    """Source patch runs fixed -> benchmark variant. Mark both sides and deletion anchors."""
    found = {"fixed": set(), "buggy": set()}
    a = b = None
    starts = None

    def flush():
        if starts is not None:
            for state, first, end in zip(
                ("fixed", "buggy"), starts, (a, b), strict=True
            ):
                found[state].update(range(first, max(first + 1, end)))

    for line in diff.splitlines():
        if line.startswith("@@ "):
            flush()
            starts = None
            match = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            require(match, "bad patch")
            a, b = map(int, match.groups())
        elif a is None or line.startswith("\\"):
            continue
        elif line.startswith(" "):
            flush()
            starts = None
            a += 1
            b += 1
        elif line.startswith(("+", "-")):
            starts = starts or (a, b)
            a += int(line.startswith("-"))
            b += int(line.startswith("+"))
    flush()
    require(all(found.values()), "empty patch")
    return {k: sorted(v) for k, v in found.items()}


def derive_lines(plan):
    result = {}
    for pair in plan["sources"]["pairs"]:
        family, num = pair["project"], pair["number"]
        patch = (LOCAL / family / "patches" / (num + ".src.patch")).read_bytes()
        require(
            hashlib.sha256(patch).hexdigest() == pair["sourcePatch"], "patch changed"
        )
        result[family + num] = changes(patch.decode("utf-8", errors="replace"))
    return result


def grade_case(reply, case, oracles):
    name, broken, _ = case
    verdict = reply["verdict"]
    if verdict == "clean":
        return "miss" if broken else "cleared"
    if verdict != "bug":
        return verdict
    if not broken:
        return "falseAlarm"
    observed = oracles[name, broken].get(str(reply.get("x")))
    if (
        observed
        and type(reply.get("x")) is int
        and observed[0] != observed[1]
        and all(
            type(reply.get(k)) is int and reply[k] == n
            for k, n in zip(("expected", "actual"), observed, strict=True)
        )
    ):
        return "exact"
    return "wrongExample"


def read_rows(plan, data, complete=True):
    expected = {(p, i): h for p, i, h in plan["jobs"]}
    require(
        len(expected) == len(plan["jobs"]) == len(plan["cells"]) * len(plan["items"]),
        "non-rectangular plan",
    )
    seen = {}
    rows = []
    for line in data.splitlines():
        row = json.loads(line)
        p, i = row["pass"], row["item"]
        result = row["result"]
        previous = seen.get((p, i))
        require(expected.get((p, i)) == row["prompt"], "unexpected job")
        require(
            row["attempt"] == (previous["attempt"] + 1 if previous else 1),
            "attempt out of sequence",
        )
        if previous:
            require(
                previous["result"]["verdict"] == "incomplete"
                and len(seen) == len(expected),
                "invalid retry",
            )
        m = result.get("metrics", {})
        require(sum(m.get(k, 0) for k in KEYS) == m.get("tokens", 0), "bad accounting")
        if result["verdict"] != "incomplete":
            require(
                result.get("metered")
                and m["tokens"] > 0
                and m["httpResponses"] == m["turns"] == 1
                and m["status"] == "ok",
                "missing receipt",
            )
            if "case" not in plan["items"][i - 1]:
                require(
                    validate(result, plan["items"][i - 1])["verdict"]
                    == result["verdict"],
                    "bad citation",
                )
        seen[p, i] = row
        rows.append(row)
    require(not complete or seen.keys() == expected.keys(), "unfinished study")
    return rows


def counts(rows):
    return dict(Counter(x["result"]["verdict"] for x in rows))


def usage(rows):
    metrics = [x["result"].get("metrics", {}) for x in rows]
    result = {
        k: sum(m.get(k, 0) for m in metrics)
        for k in [*KEYS, "tokens", "reasoningTokens", "httpResponses"]
    }
    result["attempts"] = len(rows)
    result["metered"] = sum(bool(r["result"].get("metered")) for r in rows)
    result["statuses"] = dict(Counter(m.get("status", "missing") for m in metrics))
    result["verdicts"] = counts(rows)
    for field in ("seconds", "cpuSeconds", "peakPssMiB", "peakRssMiB"):
        vals = sorted(
            v for m in metrics if (v := m.get("resources", {}).get(field)) is not None
        )
        if vals:
            result[field] = {
                "median": round(statistics.median(vals), 3),
                "p95": vals[math.ceil(0.95 * len(vals)) - 1],
                "max": max(vals),
            }
    if rows:
        result["elapsed"] = round(
            max(r["ended"] for r in rows) - min(r["started"] for r in rows), 2
        )
    return result


def select(rows, primary):
    return list(
        {
            (r["pass"], r["item"]): r for r in rows if not primary or r["attempt"] == 1
        }.values()
    )


def main_scores(plan, rows, oracles):
    generated = {(r["name"], r["broken"]): r["values"] for r in oracles["generated"]}
    results = []
    by_item = defaultdict(dict)
    for cell in plan["cells"]:
        batch = [r for r in rows if r["pass"] == cell["id"]]
        scores = Counter()
        code = []
        for row in batch:
            item = plan["items"][row["item"] - 1]
            if "case" in item:
                scores[grade_case(row["result"], item["case"], generated)] += 1
            else:
                code.append(row)
                if item["project"] in (
                    "exec",
                    "second",
                    "JodaOrg--joda-money",
                    "apache--commons-csv",
                ):
                    by_item[row["item"]][row["pass"]] = row["result"]["verdict"]
        results.append(
            {
                **cell,
                "usage": usage(batch),
                "sourceAndLinks": counts(code),
                "generated": dict(scores),
            }
        )
    stable = Counter()
    for group in by_item.values():
        stable[str(list(group.values()).count("bug"))] += 1
    # Expected number of distinct regions flagged in k passes chosen without replacement.
    # No cherry-picking a favorable order and no extrapolation to unseen models.
    n = len(plan["cells"])
    yields = []
    for k in range(1, n + 1):
        expected = sum(
            1 - math.comb(n - list(group.values()).count("bug"), k) / math.comb(n, k)
            for group in by_item.values()
            if len(group) == n
        )
        yields.append(round(expected, 2))
    return {
        "cells": results,
        "flaggedPassesPerRegion": dict(sorted(stable.items(), key=lambda p: int(p[0]))),
        "anyBugAndAnyClean": sum(
            "clean" in d.values() and "bug" in d.values() for d in by_item.values()
        ),
        "alwaysClean": sum(
            len(d) == n and set(d.values()) == {"clean"} for d in by_item.values()
        ),
        "expectedDistinctFlaggedRegions": yields,
    }


def candidates(plan, rows, lines):
    for row in rows:
        meta = plan["items"][row["item"] - 1]
        result = row["result"]
        for number, f in enumerate(result.get("findings", []), 1):
            case = meta["project"] + meta.get("number", "")
            state = meta.get("state", "")
            distance = (
                min(abs(f["line"] - n) for n in lines[case][state]) if state else ""
            )
            yield {
                "id": f"{row['item']}.{row['pass']}.{number}",
                "case": case,
                "state": state,
                "pass": row["pass"],
                "attempt": row["attempt"],
                "path": meta.get("path", ""),
                "distance": distance,
                **{k: v for k, v in f.items() if k != "state"},
            }


def write_csv(path, items):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(items[0]), lineterminator="\n")
        writer.writeheader()
        for row in items:
            writer.writerow(
                {
                    k: "'" + v
                    if isinstance(v, str)
                    and v.lstrip().startswith(("=", "-", "+", "@"))
                    else v
                    for k, v in row.items()
                }
            )


def history_scores(plan, rows, lines, labels):
    found = list(candidates(plan, rows, lines))
    out = []
    for cell in plan["cells"]:
        batch = [r for r in rows if r["pass"] == cell["id"]]
        relevant = [f for f in found if f["pass"] == cell["id"]]
        stats = {}
        for state in ("buggy", "fixed"):
            scoped = [f for f in relevant if f["state"] == state]
            localized = {f["case"] for f in scoped if f["distance"] <= 3}
            target = {f["case"] for f in scoped if f["id"] in labels}
            stats[state] = {
                "localized": sorted(localized),
                "target": sorted(target),
                "verdicts": counts(
                    [r for r in batch if plan["items"][r["item"] - 1]["state"] == state]
                ),
            }
        out.append({**cell, "usage": usage(batch), **stats})
    return out


def analyze(preview=False, replay=False):
    oracles = load(OUT / "oracles.json")
    dest = RUN if preview else OUT
    summary = {}
    for name, folder in (("", RUN), ("history-", BASE)):
        plan = load(OUT / (name + "plan.json"))
        archive = OUT / (name + "receipts.jsonl.gz")
        data = (
            gzip.decompress(archive.read_bytes())
            if replay
            else (folder / "attempts.jsonl").read_bytes()
        )
        rows = read_rows(plan, data, not preview)
        if not preview and not replay:
            archive.write_bytes(gzip.compress(data, mtime=0))
        final = select(rows, False)
        first = select(rows, True)
        info = {
            "all": usage(rows),
            "initial": usage(first),
            "retries": usage([r for r in rows if r["attempt"] > 1]),
            "final": counts(final),
        }
        info["displacedTokens"] = [
            sum(
                r["result"].get("metrics", {}).get("tokens", 0)
                for r in rows
                if r["pass"] == cell["id"]
            )
            - sum(
                r["result"].get("metrics", {}).get("tokens", 0)
                for r in final
                if r["pass"] == cell["id"]
            )
            for cell in plan["cells"]
        ]
        lines = {}
        if name:
            lines = load(OUT / "changed-lines.json") if replay else derive_lines(plan)
            write(dest / "changed-lines.json", lines)
            labels = (
                load(OUT / "review.json")["matches"]
                if (OUT / "review.json").exists()
                else {}
            )
            for phase, batch in (("primary", first), ("recovered", final)):
                info[phase] = history_scores(plan, batch, lines, labels)
        else:
            for phase, batch in (("primary", first), ("recovered", final)):
                info[phase] = main_scores(plan, batch, oracles)
        reports = list(candidates(plan, final, lines))
        if name and not preview:
            adjudicated = {f["id"] for f in reports if f["distance"] <= 3}
            require(
                set(labels) <= adjudicated and len(labels) == len(set(labels)),
                "invalid target credit",
            )
            require(
                load(OUT / "review.json").get("reviewed") == sorted(adjudicated),
                "unreviewed historical candidates",
            )
            with (OUT / "targets.tsv").open() as stream:
                require(
                    {r["case"] for r in csv.DictReader(stream, delimiter="\t")}
                    == set(lines),
                    "missing target",
                )
        if reports:
            write_csv(dest / (name + "candidates.csv"), reports)
        summary[name.rstrip("-") or "matrix"] = info
    write(dest / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    for name, section in analyze(args.preview, args.replay).items():
        print(
            name, section["all"]["attempts"], section["all"]["tokens"], section["final"]
        )
