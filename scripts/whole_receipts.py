"""Summarize the public development sweep without redistributing the source or prompts."""

import csv
import json
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from lab.v2.index import require
from scripts.probe_validation import jvm
from scripts.transfer_cases import export
from scripts.whole_comparison import SPEC, sources

BASE = Path("private/sweep")
DEST = Path("results/whole")


def load(path):
    return json.loads(path.read_text())


def save(name, value):
    (DEST / name).write_text(json.dumps(value, indent=2) + "\n")


def score(row):
    name, broken, linked = row["case"]
    reply = row["response"]
    verdict = reply.get("verdict")
    if verdict != "bug":
        if verdict == "clean":
            return {"grade": "miss" if broken else "correctControl"}
        return {"grade": "uncertain" if verdict == "uncertain" else "incomplete"}
    x = reply.get("x")
    _, domain, *_, oracle = SPEC[name]
    if type(x) is not int or x not in domain:
        return {"grade": "invalidInput"}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = sources(name, broken)
        export(root, src, "unused")
        observed = jvm(
            root,
            "class Witness {public static void main(String[] args) {System.out.println(origin.Begin.apply("
            + str(x)
            + "));}}",
            list(src),
        )[0]
    expected = oracle(x)
    exact = (
        expected != observed
        and reply.get("actual") == observed
        and reply.get("expected") == expected
    )
    return {
        "grade": "exact"
        if exact and linked
        else "falseAlarm"
        if not broken
        else "unconfirmed",
        "java": observed,
        "oracle": expected,
    }


def export_findings():
    """CSV for triage. A countercheck alone never verifies a functional failure."""
    rows = []
    for label in ("exec", "second"):
        checks = {}
        path = DEST / (label + "-sweep_checks.json")
        if path.exists():
            checks = {row["job"]: row["result"].get("checks", []) for row in load(path)}
        for row in load(DEST / (label + "-sweep_results.json")):
            if row["result"]["verdict"] != "bug":
                continue
            for i, f in enumerate(row["result"]["findings"]):
                check = checks.get(row["job"], [])
                assessment = check[i] if check else {}
                reference = ""
                if label == "exec" and row["job"] in (45, 56, 57):
                    reference = "See StreamChecks.java"
                    if row["job"] in (56, 57):
                        reference += " (same close failure in both regions)"
                if label == "second" and row["job"] in (63, 64):
                    reference = "See ListenerChecks.java"
                    if row["job"] == 64:
                        reference += " (documentation mismatch only)"
                fields = [
                    label,
                    row["job"],
                    i + 1,
                    row["path"],
                    f["line"],
                    f["priority"],
                    f["title"],
                    f["trigger"],
                    f["expected"],
                    f["actual"],
                    f["impact"],
                    assessment.get("verdict", ""),
                    assessment.get("reason", ""),
                    reference,
                ]
                rows.append(
                    [
                        (
                            "'" + v
                            if isinstance(v, str)
                            and v.lstrip().startswith(("=", "+", "-", "@"))
                            else v
                        )
                        for v in fields
                    ]
                )
    with (DEST / "candidates.csv").open("w", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(
            [
                "project",
                "region",
                "number",
                "path",
                "line",
                "priority",
                "title",
                "trigger",
                "expected",
                "actual",
                "impact",
                "same model recheck",
                "reason",
                "execution evidence",
            ]
        )
        w.writerows(rows)


def main():
    usage = {}

    def record(key, metrics):
        usage[key] = {
            "requests": len(metrics),
            **{
                name: sum(r[name] for r in metrics)
                for name in (
                    "tokens",
                    "inputTokens",
                    "outputTokens",
                    "cached",
                    "cacheWriteTokens",
                    "reasoningTokens",
                )
            },
        }

    for label in ("comparison", "measured"):
        plan = load(DEST / "plan.json")
        require(load(BASE / label / "plan.json") == plan, "plan changed")
        rows = [load(f) for f in sorted((BASE / label).glob("[0-9]*.json"))]
        if label == "measured":
            require(len(rows) == len(plan["order"]), "incomplete paired study")
        for i, r in enumerate(rows):
            require(
                r["case"] == plan["order"][i] and r["prompt"] == plan["hashes"][i],
                "order mismatch",
            )
            if label == "measured":
                r.update(score(r))
        record(label, [a["metrics"] for a in rows])
        save(label + ".json", rows)
        print(label, Counter((a["case"][-1], a.get("grade")) for a in rows))
    for label in ("exec", "links", "second"):
        db = sqlite3.connect(
            (BASE / (label + ".sqlite")).resolve().as_uri() + "?mode=ro", uri=True
        )
        db.row_factory = sqlite3.Row
        for table in ("sweep_results", "sweep_checks"):
            rows = []
            for row in db.execute(
                f"select j.path,j.first,j.last,r.job,r.attempt,r.prompt,r.result,l.edge from {table} r join sweep_jobs j using(plan,job) left join sweep_links l using(plan,job) order by r.job,r.attempt"
            ):
                item = dict(row)
                item["result"] = json.loads(row["result"])
                if item["edge"]:
                    item["edge"] = json.loads(item["edge"])
                rows.append(item)
            if rows:
                record(
                    label + "-" + table,
                    [r["result"]["metrics"] for r in rows if "metrics" in r["result"]],
                )
                save(label + "-" + table + ".json", rows)
        db.close()
    usage["total"] = {
        k: sum(v[k] for v in usage.values()) for k in next(iter(usage.values()))
    }
    for batch in usage.values():
        require(
            batch["tokens"]
            == sum(
                batch[k]
                for k in ("inputTokens", "outputTokens", "cached", "cacheWriteTokens")
            ),
            "inconsistent token accounting",
        )
    save("usage.json", usage)
    export_findings()
    print(usage["total"])


if __name__ == "__main__":
    main()
