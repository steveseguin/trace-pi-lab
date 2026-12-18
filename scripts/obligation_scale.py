"""Recheck the 113-project public export under a lab-only source visibility assumption."""

import sqlite3
import time
from pathlib import Path

from lab.enterprise import contracts
from lab.enterprise.catalog import connect, pin, refresh
from lab.v2.index import require
from scripts.pass_report import load, write

root = Path("private/obligations")
out = Path("results/obligations")


def main():
    db = connect(root / "scale.sqlite")
    with sqlite3.connect(
        "file:private/sweep/large/base.sqlite?mode=ro", uri=True
    ) as base:
        base.backup(db)
    previous, cfg = pin(db)
    require(
        previous == load(Path("results/whole/large-audit.json"))["generation"],
        "different scale inventory",
    )
    cfg["deployment"] = (
        "Lab source visibility for static replay only. No deployment or compatibility assumed."
    )
    for repo in cfg["repos"].values():
        repo["active"] = True
    cfg.pop("profile")
    cfg["contractEvidence"] = 1
    index = refresh(db, Path("private/transfer/sources").resolve(), cfg)
    print("indexed", index["files"], index["lines"], flush=True)
    started = time.perf_counter()
    result = contracts.apply(db, count=10000)
    seconds = time.perf_counter() - started
    require(not result["more"], "page remaining")
    write(
        out / "scale.json",
        {
            "base": previous,
            "repositories": len(cfg["repos"]),
            "files": index["files"],
            "lines": index["lines"],
            "contractSeconds": round(seconds, 3),
            **result,
        },
    )
    print(result["states"], seconds)


if __name__ == "__main__":
    main()
