"""Curator-side candidate inventory. No tests, fixes or labels are sent to a reviewer."""

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

from lab.v2.index import digest, require

PIN = "8c16da8230843cdc918eaf4ddb449637f02b83c6"


def fingerprint(path):
    return (
        hashlib.sha256(path.read_bytes()).hexdigest()
        if path.is_file() and path.stat().st_size
        else None
    )


def catalog(root):
    require(
        subprocess.check_output(
            ["git", "-C", root, "rev-parse", "HEAD"], text=True
        ).strip()
        == PIN,
        "unexpected upstream commit",
    )
    require(
        not subprocess.check_output(
            ["git", "-C", root, "status", "--porcelain", "--", "framework/projects"]
        ),
        "modified reference material",
    )
    rows = []
    for file in sorted((root / "framework/projects").glob("*/active-bugs.csv")):
        folder = file.parent
        family = folder.name
        with file.open() as stream:
            for record in csv.DictReader(stream):
                num = record["bug.id"]
                require(num.isdigit(), "unexpected case id")
                witness = fingerprint(folder / "trigger_tests" / num)
                change = fingerprint(folder / "patches" / (num + ".src.patch"))
                tests = fingerprint(folder / "patches" / (num + ".test.patch"))
                classes = fingerprint(folder / "modified_classes" / (num + ".src"))
                rows.append(
                    {
                        "project": family,
                        "case": num,
                        "buggy": record["revision.id.buggy"],
                        "fixed": record["revision.id.fixed"],
                        "trigger": witness,
                        "sourcePatch": change,
                        "testPatch": tests,
                        "affectedClasses": classes,
                        "origin": "Defects4J",
                        "status": "candidate",
                    }
                )
    require(
        len({(r["project"], r["case"]) for r in rows}) == len(rows),
        "duplicate reference id",
    )
    return {
        "repository": "https://github.com/rjust/defects4j",
        "revision": PIN,
        "projects": dict(Counter(x["project"] for x in rows)),
        "withTriggerAndChange": sum(
            bool(r["sourcePatch"] and r["trigger"]) for r in rows
        ),
        "reviewed": 0,
        "independentlyGraded": 0,
        "commitment": digest(rows),
        "records": rows,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = catalog(args.root)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print({k: v for k, v in result.items() if k != "records"})
