"""Freeze one development winner before any confirmation results exist."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from .cases import DEV
from .report import rank, score, validate
from .run import PRIVATE, PROFILES, schedule


def choose(rows, config):
    if config["stage"] != "dev" or config["profiles"] != list(PROFILES) or config["reps"] != 1:
        raise ValueError("Expected the full four-arm development design.")
    expected = [
        f"{rep}-{flow.name}-{int(broken)}-{arm}"
        for rep, flow, broken, order in schedule(DEV, PROFILES, config["seed"], 1)
        for arm in order
    ]
    if [r["id"] for r in rows] != expected:
        raise ValueError("Incomplete, duplicated or reordered trials")
    hashes = {}
    for row in rows:
        validate(row)
        key = row["flow"], row["broken"]
        if hashes.setdefault(key, row["digest"]) != row["digest"] or row["budget"] != config["budget"]:
            raise ValueError("Inputs or budgets differ within a pair")
    return min((score(rows, a) for a in PROFILES if a != "vanilla"), key=rank)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("run")
    args = p.parse_args()
    if not re.fullmatch("[a-z0-9-]+", args.run):
        p.error("Bad ID")
    base = PRIVATE / args.run
    config = json.loads((base / "settings.json").read_text())
    rows = [json.loads(line) for line in (base / "trials.jsonl").read_text().splitlines()]
    winner = choose(rows, config)
    record = {
        "source": args.run,
        "selected": winner,
        "build": config["build"],
        "confirmSeed": 17041,
        "measures": hashlib.sha256((Path("results") / args.run / "trials.csv").read_bytes()).hexdigest(),
    }
    target = Path("results") / args.run / "selection.json"
    if target.exists() and json.loads(target.read_text()) != record:
        raise ValueError("Selection already frozen")
    target.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(winner["arm"])


if __name__ == "__main__":
    main()
