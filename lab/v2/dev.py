"""Reuse all earlier Java families for development only. Do not score them as new data."""

import difflib
from pathlib import Path

from lab import cases, journeys

from .index import Graph, digest, require, sample, snapshot
from .slice import commit, matrix, reference


def pairs(root):
    for module, flows in (
        (cases, cases.DEV + cases.HOLDOUT),
        (journeys, journeys.JOURNEYS),
    ):
        for flow in flows:
            clean = module.files(flow, False)
            fault = module.files(flow, True)
            (key,) = [p for p in clean if clean[p] != fault[p]]
            filename = Path(key).name
            line = next(
                i
                for i, (a, b) in enumerate(
                    zip(clean[key].splitlines(), fault[key].splitlines()), 1
                )
                if a != b
            )
            for broken, files in enumerate((clean, fault)):
                source = {Path(p).name: s for p, s in files.items()}
                source["build.gradle"] = (
                    "plugins { id 'java' }\nsourceSets.main.java.srcDirs = ['.']\n"
                )
                rev = commit(root, "store", source)
                diff = "".join(
                    difflib.unified_diff(
                        [],
                        source[filename].splitlines(True),
                        "/dev/null",
                        "store/" + filename,
                    )
                )
                case = {
                    "repos": {
                        "store": {
                            "revision": rev,
                            "paths": sorted(source),
                            "active": True,
                        }
                    },
                    "target": "store/" + filename,
                    "line": line,
                    "diff": diff,
                    "deployment": "Single active service.",
                }
                yield (
                    case,
                    {
                        "pair": flow.name,
                        "expected": "bug" if broken else "clean",
                        "module": module.__name__,
                    },
                )


def build(root):
    tasks = {}
    keys = {}
    for case, label in pairs(root):
        cid = digest(case)[:24]
        require(cid not in tasks, "duplicate example")
        tasks[cid] = case
        keys[cid] = label
    require(len(tasks) >= 48, "need 24 pairs")
    for case, f in matrix(root):
        cid = digest(case)[:24]
        tasks[cid] = case
        keys[cid] = {"expected": reference(f), "fixture": f}
    return tasks, keys


def benchmark(root, db, tasks):
    result = []
    for cid, c in tasks.items():
        files = snapshot(root, c)
        graph = Graph(db, c, files)
        try:
            import time

            before = time.perf_counter()
            packet = graph.packet()
            packet_ms = (time.perf_counter() - before) * 1000
            seed = int(digest([40721, cid])[:15], 16)
            row = dict(
                id=cid,
                **graph.stats,
                seed=seed,
                packetMs=round(packet_ms, 3),
                methods=sum(
                    x["symbol"] not in ("declaration", "contract") for x in graph.items
                ),
                paths=[x["path"] for x in packet],
                chars=sum(len(x["text"]) for x in packet),
                selection={},
            )
            for weighted in (False, True):
                starts = sample(graph.items, 5, seed, weighted, [c["target"]])
                row["selection"]["targeted" if weighted else "uniform"] = [
                    (
                        why,
                        x["id"],
                        x["path"] == c["target"]
                        and x["start"] <= c["line"] <= x["end"],
                    )
                    for why, x in starts
                ]
            result.append(row)
        finally:
            graph.close()
    return result
