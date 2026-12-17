"""Regenerate the development audit from sanitized rows and pinned lab sources."""

import argparse
import json
import tempfile
from pathlib import Path

from lab.v2 import campaign as cp
from lab.v2.index import digest, require, snapshot
from lab.v2.slice import matrix, replay

DEST = cp.pi.ROOT / "results/v2-pilot/measurements.json"


def export():
    root = cp.pi.ROOT / "private/v2-dev"
    records = []
    groups = [
        (
            "initial",
            "ac11720",
            sorted(root.glob("pilot-*.json"), key=lambda p: p.stat().st_mtime),
        ),
        (
            "format",
            "ea9c861",
            sorted(root.glob("format-*.json"), key=lambda p: p.stat().st_mtime),
        ),
        (
            "campaign",
            "128c9d8",
            sorted((cp.ROOT / "contract-pilot").glob("row-*.json")),
        ),
    ]
    for stage, commit, paths in groups:
        for path in paths:
            r = cp.read(path)
            claims = [
                {
                    "priority": f["priority"],
                    "claim": f["id"],
                    "citations": [
                        {k: e[k] for k in ("path", "line", "revision")}
                        for e in f["evidence"]
                    ],
                }
                for f in r["findings"]
            ]
            records.append(
                dict(
                    stage=stage,
                    code=commit,
                    claims=claims,
                    recordHash=digest(r),
                    **{
                        k: r[k]
                        for k in (
                            "arm",
                            "caseHash",
                            "tokens",
                            "seconds",
                            "metered",
                            "verdict",
                            "variant",
                            "stages",
                        )
                    },
                )
            )
    require(len(records) == 11, "missing trial artifacts")
    cp.write(DEST, records)


def audit():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repos"
        proof = replay(root, ":memory:")
        task = {digest(c): c for c, _ in matrix(root)}
        expected = {r["case"]: r["expected"] for r in proof}
        rows = cp.read(DEST)
        require(
            len(rows) == 11 and len({x["recordHash"] for x in rows}) == 11,
            "missing or duplicate trial",
        )
        for r in rows:
            c = task[r["caseHash"]]
            files = snapshot(root, c, r["arm"] == "pr")
            require(
                sum(s["tokens"] for s in r["stages"]) == r["tokens"],
                "metering mismatch",
            )
            for claim in r["claims"]:
                for e in claim["citations"]:
                    require(
                        e["revision"] == c["repos"][e["path"].split("/")[0]]["revision"]
                        and 1 <= e["line"] <= len(files[e["path"]].splitlines()),
                        "missing citation",
                    )
            print(
                r["stage"],
                r["arm"],
                r["caseHash"][:8],
                expected[r["caseHash"]],
                r["verdict"],
                r["tokens"],
                r["stages"][-1]["status"],
            )
        return {
            "status": "INCONCLUSIVE",
            "developmentAssignments": len(rows),
            "reportedTokens": sum(r["tokens"] for r in rows),
            "unreconciled": sum(not r["metered"] for r in rows),
            "referenceChecks": len(proof),
            "lockedAssignments": 0,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--export", action="store_true")
    if p.parse_args().export:
        export()
    print(json.dumps(audit()))
