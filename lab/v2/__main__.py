"""Operator entry point. Network access requires explicit run --live."""

import argparse
import json
from pathlib import Path

from . import campaign as cp
from .dev import benchmark, build
from .index import Graph, digest, require, sample, snapshot
from .review import ARMS
from .slice import replay


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=cp.ROOT / "development")
    sub = p.add_subparsers(dest="op", required=True)
    for name in ("build", "index", "slice"):
        sub.add_parser(name)
    x = sub.add_parser("prepare")
    x.add_argument("--labels", type=Path, required=True)
    x.add_argument("--development", type=Path, required=True)
    x = sub.add_parser("explore")
    x.add_argument("id")
    x.add_argument("--seed", type=int, default=40721)
    x.add_argument("--count", type=int, default=10)
    x.add_argument("--weighted", action="store_true")
    for name in (
        "freeze",
        "run",
        "show",
        "blind",
        "pause",
        "resume",
        "cancel",
        "score",
    ):
        x = sub.add_parser(name)
        x.add_argument("name")
        if name == "freeze":
            x.add_argument(
                "--seal",
                help="SHA-256 of canonical independent labels. Enables locked confirmation.",
            )
            x.add_argument("--cases", type=Path)
            x.add_argument(
                "--variant",
                choices=["full", "generic", "target", "single"],
                default="full",
            )
            x.add_argument("--arms", choices=ARMS, nargs="+", default=ARMS)
        if name == "run":
            x.add_argument("--live", action="store_true", required=True)
            x.add_argument("--tokens", type=int, required=True)
            x.add_argument("--seconds", type=int, required=True)
        if name == "score":
            x.add_argument("--evaluator", type=Path, required=True)
    a = p.parse_args()
    root = a.data / "repos"
    root.mkdir(parents=True, exist_ok=True)
    tasks = a.data / "tasks.json"
    db = a.data / "index.sqlite"
    op = a.op
    path = cp.folder(a.name) if hasattr(a, "name") else None
    if op == "build":
        cases, labels = build(root)
        cp.write(tasks, cases)
        cp.write(a.data / "labels.json", labels)
        return {"development": len(cases)}
    if op == "prepare":
        from .audit import prepare

        return prepare(root, cp.read(tasks), cp.read(a.labels), cp.read(a.development))
    if op == "slice":
        return replay(root, db)
    if op == "index":
        return benchmark(root, db, cp.read(tasks))
    if op == "explore":
        case = cp.read(tasks)[a.id]
        graph = Graph(db, case, snapshot(root, case))
        try:
            choices = sample(graph.items, a.count, a.seed, a.weighted, [case["target"]])
            selected = {}
            log = []
            for reason, item in choices:
                cid = digest([case, item["id"]])[:24]
                selected[cid] = {
                    **case,
                    "target": item["path"],
                    "line": item["methodStart"],
                    "diff": "",
                }
                log.append(
                    {
                        "id": cid,
                        "seed": a.seed,
                        "reason": reason,
                        "statement": item["id"],
                    }
                )
            cp.write(a.data / "starts.json", selected)
            cp.write(a.data / "selection.json", log)
            return log
        finally:
            graph.close()
    if op == "freeze":
        m = cp.freeze(
            root,
            cp.read(a.cases or tasks),
            confirmation=a.seal is not None,
            seal=a.seal,
            variant=a.variant,
            arms=a.arms,
        )
        cp.initialize(path, m)
    if op == "run":
        return cp.execute(root, path, a.tokens, a.seconds)
    if op in ("pause", "resume", "cancel"):
        cp.control(path, "run" if op == "resume" else op)
    if op == "blind":
        require(
            len(cp.rows(path)) == len(cp.read(path / "manifest.json")["order"]),
            "finish all assignments first",
        )
        cp.write(path / "blind.json", cp.blind(path))
    if op == "score":
        result = cp.grade(
            path,
            *(
                cp.read(a.evaluator / (name + ".json"))
                for name in ("labels", "grades", "audit")
            ),
            root=root,
        )
        cp.write(path / "score.json", result)
        return result
    return cp.summary(path)


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
