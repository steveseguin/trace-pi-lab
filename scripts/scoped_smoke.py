"""Small transfer check of the standalone reviewer on known, reused, authored fixtures."""

import argparse
import csv
import datetime as dt
import os
import tempfile
import time
from pathlib import Path

import scoped_review
from lab import cases, journeys, run
from studies import routes

TASKS = {
    "Loyalty": (cases, cases.DEV[2]),
    "Waiver": (journeys, next(f for f in journeys.JOURNEYS if f.name == "Waiver")),
    "FirstMonth": (routes, next(f for f in routes.ROUTES if f.name == "FirstMonth")),
}
ORDER = [
    ("Loyalty", False),
    ("Waiver", True),
    ("FirstMonth", True),
    ("FirstMonth", False),
    ("Loyalty", True),
    ("Waiver", False),
]
COLUMNS = [
    "task",
    "broken",
    "started",
    "outcome",
    "status",
    "seconds",
    "tokens",
    "turns",
    "responseCode",
    "sourceMatched",
    "causalLine",
]


def probe(work, name, broken, until):
    module, flow = TASKS[name]
    prod = module.build(work, flow, broken)
    index = scoped_review.JavaSnapshot(work)
    key = next(p for p in prod if p.endswith("Workflow.java"))
    method = next(m for m in index.methods[key] if m.name == "process")
    started = run.stamp()
    result = scoped_review.review(index, method, "packet", until)
    metrics = result.get("metrics", {})
    finding = result.get("finding", {})
    correct = module.files(flow, False)
    changed = {
        f"{p}:{n}"
        for p in prod
        for n, (a, b) in enumerate(zip(prod[p].splitlines(), correct[p].splitlines(), strict=True), 1)
        if a != b
    }
    citation = finding.get("where", "").removeprefix("/review/").removeprefix("./")
    # Do not publish prose, prompts, reasoning, stdout or provider errors.
    row = dict(
        zip(
            COLUMNS,
            (
                name,
                broken,
                started,
                result["outcome"],
                metrics.get("status", "stopped"),
                metrics.get("seconds", 0),
                metrics.get("tokens", 0),
                metrics.get("turns", 0),
                metrics.get("lastStatus", 0),
                result.get("sourceMatched", False),
                citation in changed,
            ),
            strict=True,
        )
    )
    return row, metrics.get("retryAfter", 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--until", required=True)
    args = parser.parse_args()
    until = dt.datetime.fromisoformat(args.until)
    if not until.tzinfo:
        parser.error("Use a timezone")
    deadline = until.timestamp()
    os.umask(0o077)
    run.PRIVATE.mkdir(exist_ok=True, parents=True)
    delay = 0
    rates = 0
    with (run.PRIVATE / "scoped-smoke.csv").open("x") as fp:
        output = csv.DictWriter(fp, COLUMNS, lineterminator="\n")
        output.writeheader()
        for name, broken in ORDER:
            if delay + 30 > deadline - time.time():
                break
            time.sleep(delay)
            if (run.PRIVATE / "STOP").exists() or deadline - time.time() < 30:
                break
            start = time.monotonic()
            with tempfile.TemporaryDirectory() as d:
                row, retry = probe(Path(d), name, broken, deadline)
            output.writerow(row)
            fp.flush()
            os.fsync(fp.fileno())
            rates = rates + 1 if row["status"] == "rate" else 0
            if row["status"] in run.FATAL or rates >= 3 or row["status"] == "stopped":
                break
            delay = max(90 - (time.monotonic() - start), retry + 1, rates * 65, 2)


if __name__ == "__main__":
    main()
