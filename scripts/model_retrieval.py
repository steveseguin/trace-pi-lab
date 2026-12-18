"""Repeated historical location exposure with frozen starts, independent of model tuning."""

import json
from pathlib import Path

from lab.enterprise.catalog import connect, pin
from lab.enterprise.search import linked_starts, starts
from scripts.transfer_replay import exposure

POLICIES = ("uniform", "targeted", "imports", "linked")
SEEDS = (40721, 40722, 40723, 40724, 40725)

if __name__ == "__main__":
    root = Path("private/transfer/history")
    refs = Path("results/transfer/exposure.json")
    db = connect(root / "catalog.sqlite")
    gen, _ = pin(db)
    n = len(linked_starts(db, gen))
    db.close()
    records = []
    for seed in SEEDS:
        report = exposure(root, refs, POLICIES, seed)
        with connect(root / "catalog.sqlite") as db:
            report["linkedStarts"] = sum(
                x["intent"] == "linked" and not x["fallback"]
                for x in starts(db, gen, seed, 1000, "linked")
            )
        records.append(report)
        print(
            seed,
            n,
            report["linkedStarts"],
            {
                p: sum(
                    row[p]["firstPacketWithin100"] is not None
                    for row in report["cases"]
                )
                for p in POLICIES
            },
            flush=True,
        )
    Path("results/model-study/retrieval.json").write_text(
        json.dumps({"candidates": n, "runs": records}, indent=2) + "\n"
    )
