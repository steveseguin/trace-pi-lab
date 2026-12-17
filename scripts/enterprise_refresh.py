"""Compare every live start against an empty catalog after each controlled mutation."""

import hashlib
import json
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from lab.enterprise.catalog import connect, pin, refresh
from lab.enterprise.runner import execute, verify
from lab.enterprise.search import packet, starts


def inspect(conn):
    gen, _ = pin(conn)
    return [
        packet(conn, s["target"], s["line"], gen)
        for s in starts(conn, gen, 40721, 30, "uniform")
    ]


def run(count=1000):
    mutations = Counter()
    checks = blocked = 0
    with tempfile.TemporaryDirectory() as t, closing(connect(":memory:")) as conn:
        root = Path(t)
        m = {"repos": {}}

        def put(name, path, body):
            (root / name).mkdir(exist_ok=True)
            (root / name / path).write_text(body)
            m["repos"][name] = {
                "paths": [path],
                "revision": hashlib.sha1(body.encode()).hexdigest(),
                "active": True,
                "hashes": {path: hashlib.sha256(body.encode()).hexdigest()},
            }

        put(
            "gateway", "g.js", 'function fetchItem(http){return http.get("/v0/items");}'
        )
        put(
            "catalog",
            "Item.java",
            'class Item { @GetMapping("/v0/items") int getItem(){return 1;} }',
        )
        put("common", "item.proto", "message Item {int32 quantity = 1;}")
        refresh(conn, root, m)
        for i in range(count):
            kind = [
                "consumer",
                "provider",
                "deployment",
                "schema",
                "environment",
                "profile",
                "operator",
                "retired",
            ][i % 8]
            mutations[kind] += 1
            previous = execute(conn, seed=i)
            if kind == "consumer":
                put(
                    "gateway",
                    "g.js",
                    f'function fetchItem(http){{return http.get("/v{i + 1}/items");}}',
                )
            elif kind == "provider":
                put(
                    "catalog",
                    "Item.java",
                    f'class Item {{ @GetMapping("/v{i}/items") int getItem(){{return {i};}} }}',
                )
            elif kind == "deployment":
                m["repos"]["catalog"]["active"] = None
            elif kind == "schema":
                put("common", "item.proto", f"message Item {{int32 quantity = {i};}}")
            elif kind == "environment":
                m["environment"] = f"region-{i}"
            elif kind == "profile":
                m["profile"] = {"model": f"local-{i}"}
            elif kind == "operator":
                m["facts"] = [
                    {
                        "kind": "deployment",
                        "minutes": 1,
                        "path": "catalog/Item.java",
                        "line": 1,
                        "statement": f"deployment {i}",
                    }
                ]
            else:
                m["repos"]["catalog"]["active"] = False
            refresh(conn, root, m)
            try:
                verify(conn, previous)
            except ValueError as exc:
                if str(exc) != "stale generation":
                    raise
                blocked += 1
            else:
                raise AssertionError("stale evidence accepted")
            with closing(connect(":memory:")) as clean:
                refresh(clean, root, m)
                expected = inspect(clean)
                if inspect(conn) != expected:
                    raise AssertionError(f"packet mismatch at {i}")
                checks += len(expected)
    return {
        "corpus": "generated development fixtures",
        "mutations": mutations,
        "rebuilds": count,
        "packetsCompared": checks,
        "staleDryRunsRejected": blocked,
        "packetDifferences": 0,
        "gradedFindings": 0,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
