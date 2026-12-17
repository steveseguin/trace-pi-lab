"""Reconcile the published campaign ledger locally. This command never uses the provider."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from lab import report, run

RUNS = (
    "dev01",
    "dev02",
    "confirm01",
    "skills01",
    "routes01",
    "journey01",
    "single01",
    "paced01",
    "budget01",
    "packet01",
)


def records(name):
    base = Path("results") / name
    config = json.loads((base / "settings.json").read_text())
    with (base / "trials.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    ids = [
        f"{rep}-{flow.name}-{int(broken)}-{profile}"
        for rep, flow, broken, profiles in run.planned(
            config["stage"], config["profiles"], config["seed"], config["reps"]
        )
        for profile in profiles
    ]
    if [r["id"] for r in rows] != ids[: len(rows)]:
        raise ValueError("Missing, duplicated or reordered assignment in " + name)
    digests = {}
    for row in rows:
        key = row["rep"], row["flow"], row["broken"]
        if digests.setdefault(key, row["digest"]) != row["digest"]:
            raise ValueError("Input mismatch in " + name)
        if row["verified"] == "True" and any(
            row[k] != "True" for k in ["broken", "witness", "localized"]
        ):
            raise ValueError("Invalid grade")
    return rows


def main():
    runs = {n: records(n) for n in RUNS}
    all_rows = [r for rows in runs.values() for r in rows]
    print(f"{len(all_rows)} attempts, {sum(int(r['tokens']) for r in all_rows):,} reported tokens")
    print("End states", dict(Counter(r["status"] for r in all_rows)))
    print("Numeric witnesses", sum(r["witness"] == "True" for r in all_rows))
    print("Strict hits", sum(r["verified"] == "True" for r in all_rows))
    frozen = json.loads(Path("results/dev02/selection.json").read_text())
    if frozen["measures"] != hashlib.sha256(Path("results/dev02/trials.csv").read_bytes()).hexdigest():
        raise ValueError("Development scores differ from selection")
    selected = frozen["selected"]["arm"]
    confirm = json.loads(Path("results/confirm01/settings.json").read_text())
    if (
        confirm["build"] != frozen["build"]
        or confirm["profiles"] != ["vanilla", selected]
        or confirm["seed"] != frozen["confirmSeed"]
    ):
        raise ValueError("Confirmation differs from frozen choice")
    rows = [
        {**r, "broken": r["broken"] == "True", "verified": r["verified"] == "True"}
        for r in runs["confirm01"]
    ]
    print("Confirmation wins, losses, ties, unmatched, p", report.compare(rows, selected))
    for arm in ("vanilla", selected):
        g = [r for r in rows if r["profile"] == arm]
        print(
            arm,
            "hits",
            sum(r["verified"] for r in g),
            "correct controls",
            sum(r["cleanControl"] == "True" for r in g),
            "alarms",
            sum(r["falseAlarm"] == "True" for r in g),
        )
    sample = lambda rows: {
        r["id"]: (r["digest"], r["promptHash"]) for r in rows if r["profile"] == "observed"
    }
    if sample(runs["single01"]) != sample(runs["budget01"]):
        raise ValueError("Budget study prompt mismatch")
    print("Development selection, study order and matched budget inputs checked.")


if __name__ == "__main__":
    main()
