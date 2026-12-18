"""Construct fresh, paired Java sweep inputs. Only source text is visible to Pi."""

import hashlib
import random
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lab.enterprise import sweep
from lab.enterprise.catalog import connect, refresh
from lab.v2.index import digest, require
from scripts.expand_public import OUT, ROOT
from scripts.pass_history import BASE, SOURCES, materialize
from scripts.pass_report import load, write

PASSES = ("general", "connected", "behavior")


def choose():
    old = load(Path("results/passes/history-plan.json"))["sources"]["pairs"]
    previous = {(x["project"], x["path"].split("/")[-1]) for x in old}
    pool = load(Path("results/transfer/history.json"))["records"]

    def pick(name):
        seen = set()
        exclusions = {}
        rows = [r for r in pool if r["project"] == name]
        random.Random(name + "-trace-expand-1").shuffle(rows)
        result = []
        for row in rows:
            found = materialize(row)
            if isinstance(found, str):
                exclusions[row["case"]] = found
                continue
            file = found["path"].split("/")[-1]
            if (name, file) in previous or file in seen:
                exclusions[row["case"]] = "previously covered filename"
                continue
            seen.add(file)
            result.append(found)
            if len(result) == 3:
                break
        return result, exclusions

    with ThreadPoolExecutor(5) as pool_workers:
        groups = list(pool_workers.map(pick, SOURCES))
    return {
        "pairs": [x for rows, _ in groups for x in rows],
        "exclusions": {name: row[1] for name, row in zip(SOURCES, groups, strict=True)},
    }


def histories():
    for r in load(OUT / "sample.json")["pairs"]:
        for state in ("buggy", "fixed"):
            data = (BASE / r["project"] / r["number"] / state).read_bytes()
            require(
                hashlib.sha256(data).hexdigest() == r[state], "historical file mismatch"
            )
            yield (
                {"project": r["project"], "number": r["number"], "state": state},
                {"source/" + r["path"].split("/")[-1]: data.decode()},
            )


def contracts():
    from scripts.contract_holdout import cases

    for r in cases():
        yield (
            {
                "project": r["name"],
                "number": "",
                "state": "buggy" if r["broken"] else "fixed",
            },
            r["files"],
        )


def index(files, folder):
    repos = {}
    for path, text in sorted(files.items()):
        repo, relative = path.split("/", 1)
        root = folder / path
        root.parent.mkdir(parents=True, exist_ok=True)
        root.write_bytes(text.encode())
        info = repos.setdefault(repo, {"active": True, "paths": [], "hashes": {}})
        info["paths"].append(relative)
        info["hashes"][relative] = hashlib.sha256(text.encode()).hexdigest()
    for record in repos.values():
        record["revision"] = digest(record["hashes"])[:40]
    cfg = {
        "repos": repos,
        "deployment": "All listed sources active for functional testing.",
    }
    db = connect(":memory:")
    gen = refresh(db, folder, cfg)["generation"]
    return db, gen


def build(kind):
    data = histories() if kind == "history" else contracts()
    items = []
    prompts = {}
    for case, files in data:
        with tempfile.TemporaryDirectory() as work:
            db, gen = index(files, Path(work))
            for links in [False, True] if kind == "contracts" else [False]:
                plans = [sweep.setup(db, gen, links, p) for p in PASSES]
                for job in db.execute(
                    "select * from sweep_jobs where plan=? order by job", (plans[0],)
                ):
                    meta = {
                        **case,
                        "links": links,
                        "generation": gen,
                        **{k: job[k] for k in ("job", "path", "first", "last")},
                    }
                    items.append(meta)
                    for p, plan in enumerate(plans, 1):
                        prompt = sweep.render(db, gen, dict(job, plan=plan))
                        prompts[p, len(items)] = prompt
            db.close()
    order = list(prompts)
    random.Random(67322).shuffle(order)
    plan = {
        "model": "gpt-6-luna",
        "cap": 12000000,
        "cells": [
            {"id": i, "effort": "medium", "name": name}
            for i, name in enumerate(PASSES, 1)
        ],
        "items": items,
        "jobs": [[p, i, digest(prompts[p, i])] for p, i in order],
    }
    return plan, prompts


def main():
    import argparse
    import fcntl

    from scripts.pass_study import run

    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["select", "history", "contracts"])
    p.add_argument("--live-luna", action="store_true")
    p.add_argument("--workers", type=int, default=28)
    p.add_argument("--attempt", type=int, default=1)
    args = p.parse_args()
    if args.kind == "select":
        path = OUT / "sample.json"
        data = choose()
        if path.exists():
            require(load(path) == data, "sample changed")
        else:
            write(path, data)
        print(Counter(x["project"] for x in data["pairs"]))
        return
    path = OUT / (args.kind + "-plan.json")
    folder = ROOT / args.kind
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan, prompts = build(args.kind)
        print(
            args.kind,
            len(prompts),
            Counter(x["links"] for x in plan["items"]),
            flush=True,
        )
        if args.live_luna or path.exists():
            require(plan == load(path), "frozen prompt drift")
        else:
            write(path, plan)
        if args.live_luna:
            run(plan, prompts, args.workers, len(prompts), args.attempt, folder)


if __name__ == "__main__":
    main()
