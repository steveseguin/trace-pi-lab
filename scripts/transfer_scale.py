"""Local-only indexing and retrieval measurements for approved offline inventories."""

import argparse
import json
import math
import resource
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.search import packet, starts
from lab.v2.index import digest, require


def measure(root, count):
    start = time.monotonic()
    c = json.loads((root / "inventory.json").read_text())
    db = root / "catalog.sqlite"
    require(not db.exists(), "cold measurement requires a fresh database")
    with closing(connect(db)) as conn:
        build = refresh(conn, root, c)
        cold = time.monotonic() - start
        print("Published", build["files"], cold, flush=True)
        gen = build["generation"]
        java = conn.execute(
            "select count(*),sum(lines),sum(status='parse-error') from files join blobs using(blob) where gen=? and path like '%.java'",
            (gen,),
        ).fetchone()
        jobs = list(starts(conn, gen, 40721, count, "targeted"))
        local = threading.local()

        def retrieve(j):
            if not hasattr(local, "conn"):
                local.conn = connect(db)
                packet(local.conn, j["target"], j["line"], gen)
            now = time.monotonic()
            p = packet(local.conn, j["target"], j["line"], gen)
            repositories = {e["path"].split("/")[0] for e in p["excerpts"]}
            return (
                time.monotonic() - now,
                len(repositories) > 1,
                bool(p["unknown"]),
                bool(p["knowledge"]["possibleCalls"]),
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            out = list(pool.map(retrieve, jobs))
        t = sorted(x[0] for x in out)
        return {
            "kind": "development, unknown deployments, no hosted inference",
            "repos": len(c["repos"]),
            "javaFiles": java[0],
            "javaLinesIncludingComments": java[1],
            "parseErrors": java[2],
            "refresh": build,
            "coldSeconds": cold,
            "queries": len(t),
            "seed": 40721,
            "selectionDigest": digest(jobs),
            "workers": 4,
            "warmSeconds": {
                str(q): t[math.ceil(q * len(t) / 100) - 1] for q in (50, 95, 99, 100)
            },
            "packetsSpanningRepos": sum(r[1] for r in out),
            "explicitUnknown": sum(r[2] for r in out),
            "packetsWithCallCandidates": sum(r[3] for r in out),
            "peakRSSKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("--count", type=int, default=1000)
    a = p.parse_args()
    result = measure(a.root, a.count)
    result["databaseBytes"] = (a.root / "catalog.sqlite").stat().st_size
    a.report.write_text(json.dumps(result, indent=2) + "\n")
    print({k: v for k, v in result.items() if k != "refresh"})
