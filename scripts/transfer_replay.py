"""Offline evaluator. Compare unhinted starts to four pre-existing historical reference spans."""

import argparse
import json
import re
from contextlib import closing
from pathlib import Path

from lab.enterprise.catalog import connect, pin
from lab.enterprise.search import packet, starts
from lab.v2.index import digest, require


def exposure(root, refs, policies=("uniform", "targeted", "imports"), seed=40721):
    with closing(connect(root / "catalog.sqlite")) as c:
        gen, config = pin(c)
        # The reviewer makes every selection before the evaluator reads reference IDs.
        plans = {
            policy: list(starts(c, gen, seed, 1000, policy)) for policy in policies
        }
        packets = {
            policy: [
                packet(c, j["target"], j["line"], gen)["excerpts"] for j in jobs[:100]
            ]
            for policy, jobs in plans.items()
        }
        labels = json.loads(refs.read_text())
        if isinstance(labels, dict):
            labels = labels["cases"]
            for row in labels:
                match = re.fullmatch(
                    r"https://github\.com/apache/flink/blob/([0-9a-f]{40})/(.+)#L([0-9]+)-L([0-9]+)",
                    row["source"],
                )
                require(match is not None, "expected a pinned source span")
                row.update(
                    revision=match[1],
                    path=match[2],
                    lines=[int(match[3]), int(match[4])],
                )
        metrics = []
        for r in labels:
            issue = r["issue"]
            path = "apache--flink/" + r["path"]
            require(
                config["repos"]["apache--flink"]["revision"] == r["revision"],
                "snapshot mismatch",
            )
            lo, hi = r["lines"]
            spans = c.execute(
                """select start,end,name from spans join files using(blob)
                where gen=? and path=? and start<=? and end>=? order by start""",
                (gen, path, hi, lo),
            ).fetchall()
            starts_in_reference = {row["start"] for row in spans}
            m = {
                "issue": issue,
                "source": r["source"],
                "fix": r["fix"],
                "methods": [list(x) for x in spans],
            }
            for policy, jobs in plans.items():
                m[policy] = {
                    "firstStartWithin1000": next(
                        (
                            i
                            for i, j in enumerate(jobs, 1)
                            if j["target"] == path and j["line"] in starts_in_reference
                        ),
                        None,
                    ),
                    "firstPacketWithin100": next(
                        (
                            i
                            for i, excerpts in enumerate(packets[policy], 1)
                            if any(
                                e["path"] == path
                                and e["start"] <= hi
                                and e["start"] + len(e["text"].splitlines()) - 1 >= lo
                                for e in excerpts
                            )
                        ),
                        None,
                    ),
                }
            metrics.append(m)
        return {
            "scope": "Historical location exposure only. No model calls or verified discoveries.",
            "generation": gen,
            "seed": seed,
            "plans": {k: digest(v) for k, v in plans.items()},
            "cases": metrics,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("refs", type=Path)
    args = p.parse_args()
    print(json.dumps(exposure(args.root, args.refs), indent=2))
