"""Compare outcomes on matched uncertain links. There are no correctness labels."""

import argparse
import json
from collections import Counter

from lab.v2.index import require
from scripts.expand_public import OUT
from scripts.expand_report import ledger
from scripts.expand_verify import verify
from scripts.pass_report import counts, load, read_rows, select, usage, write, write_csv


def report(collect):
    plan = load(OUT / "depth-plan.json")
    rows = read_rows(plan, ledger("depth", collect))
    if collect:
        from scripts.expand_depth import build

        lock, prompts = build()
        require(plan == lock, "changed downstream study")
        confirmed = sum(verify(r, prompts[r["pass"], r["item"]]) for r in rows)
        write(
            OUT / "depth-verification.json",
            {"attempts": len(rows), "verified": confirmed},
        )
    source = [json.loads(r) for r in ledger("public", False).splitlines()]
    previous = {r["job"]: r for r in source if r["queue"] == "connected-links"}
    require(
        {r["job"] for r in plan["items"]}
        == {k for k, v in previous.items() if v["result"]["verdict"] == "uncertain"},
        "wrong sample",
    )
    paired = {(r["item"], r["pass"]): r for r in select(rows, False)}
    export = []
    for i, item in enumerate(plan["items"], 1):
        a, b = paired[i, 1], paired[i, 2]
        require(previous[item["job"]]["prompt"] == a["prompt"], "repeat drift")
        export.append(
            {
                "job": item["job"],
                "path": item["path"],
                "first": item["first"],
                "last": item["last"],
                "excerpts": len(item["refs"]),
                "repeat": a["result"]["verdict"],
                "downstream": b["result"]["verdict"],
                "repeatSummary": a["result"].get("summary", ""),
                "downstreamSummary": b["result"].get("summary", ""),
            }
        )
    write_csv(OUT / "depth.csv", export)
    result = {
        "usage": usage(rows),
        "transitions": dict(
            Counter((r["repeat"] + " to " + r["downstream"]) for r in export)
        ),
    }
    for c in plan["cells"]:
        sub = [r for r in rows if r["pass"] == c["id"]]
        result[c["name"]] = {
            "usage": usage(sub),
            "primary": counts(select(sub, True)),
            "final": counts(select(sub, False)),
        }
    write(OUT / "depth.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--collect", action="store_true")
    d = report(p.parse_args().collect)
    print(d["transitions"])
    for s in ("repeat", "downstream"):
        print(s, d[s]["final"], d[s]["usage"]["tokens"])
