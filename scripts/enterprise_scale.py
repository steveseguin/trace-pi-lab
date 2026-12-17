"""Synthetic static workload for engineering measurements only. No inference or grading."""

import argparse
import hashlib
import json
import math
import resource
import sqlite3
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.search import packet

TIERS = {5: 50000, 25: 500000, 100: 2000000, 250: 5000000, 500: 20000000}


def make(root, n):
    m = {"repos": {}}
    per = TIERS[n] // n // 1000
    for i in range(n):
        name = f"service{i}"
        (root / name).mkdir()
        r = m["repos"][name] = {"active": True, "paths": [], "hashes": {}}
        for j in range(per):
            lines = [f"class Records{i}_{j} {{"]
            for k in range(99):
                # Pair neighboring services over a unique wire path.
                lines += [
                    f" int update{i}_{j}_{k}(int current) {{",
                    f'  String route = "/v2/{i // 2}/{j}/{k}";',
                    "  int delta = 1;",
                    "  int next = current + delta;",
                    "  if (next < 0) {",
                    "   return current;",
                    "  }",
                    "  return next;",
                    " }",
                    "",
                ]
            lines += [""] * 8 + ["}"]
            assert len(lines) == 1000
            p = f"Records{j}.java"
            data = ("\n".join(lines) + "\n").encode()
            (root / name / p).write_bytes(data)
            r["paths"].append(p)
            r["hashes"][p] = hashlib.sha256(data).hexdigest()
        r["revision"] = hashlib.sha1(json.dumps(r["hashes"]).encode()).hexdigest()
    return m


def percentiles(times):
    t = sorted(times)
    return {
        **{f"p{i}": t[math.ceil(len(t) * i / 100) - 1] for i in [50, 95, 99]},
        "worst": max(t),
    }


def run(n, queries, updates):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        m = make(root, n)
        file = root / "db.sqlite"
        conn = connect(file)
        cold = refresh(conn, root, m)
        local = threading.local()

        def ask(i):
            if not hasattr(local, "conn"):
                local.conn = sqlite3.connect(file)
                local.conn.row_factory = sqlite3.Row
            start = time.monotonic()
            a = i % (n // 2 * 2)
            p = packet(
                local.conn, f"service{a}/Records0.java", 2 + 10 * ((i // n) % 99)
            )
            return time.monotonic() - start, any(
                e["path"] == f"service{a ^ 1}/Records0.java"
                and e["start"] == 2 + 10 * ((i // n) % 99)
                for e in p["excerpts"]
            )

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(ask, range(4)))
            warm = list(pool.map(ask, range(queries)))
        timings = []
        for i in range(updates):
            r = m["repos"]["service0"]
            target = root / "service0/Records0.java"
            body = target.read_text().replace(
                f"delta = {i + 1};", f"delta = {i + 2};", 1
            )
            target.write_text(body)
            r["hashes"]["Records0.java"] = hashlib.sha256(body.encode()).hexdigest()
            r["revision"] = hashlib.sha1(body.encode()).hexdigest()
            started = time.monotonic()
            update = refresh(conn, root, m)
            timings.append(time.monotonic() - started)
            assert update["parsedBlobs"] == 1
        conn.close()
        return {
            "corpus": "generated repeated Java template, zero independent qualification credit",
            "repos": n,
            "productionLines": 0,
            "cold": {k: v for k, v in cold.items() if k != "excluded"},
            "queries": queries,
            "concurrency": 4,
            "retrieved": sum(ok for _, ok in warm),
            "seconds": percentiles([x for x, _ in warm]),
            "updates": updates,
            "refreshSeconds": percentiles(timings) if timings else None,
            "peakRSSKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "storageBytes": file.stat().st_size,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=int, choices=TIERS, required=True)
    parser.add_argument("--queries", type=int, default=1000)
    parser.add_argument("--updates", type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(run(args.repos, args.queries, args.updates), indent=2))
