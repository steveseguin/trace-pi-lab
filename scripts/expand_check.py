"""Reconstruct and challenge the generated study's connected claims without oracle data."""

import argparse
import json
import tempfile
import time
from pathlib import Path

from lab import engine
from lab.enterprise import challenge, sweep
from lab.v2.index import digest, require
from scripts.expand_cases import contracts, index
from scripts.expand_public import OUT, ROOT
from scripts.pass_report import load, read_rows, select, write
from scripts.pass_study import run


def build():
    plan = load(OUT / "contracts-plan.json")
    data = (ROOT / "contracts" / "attempts.jsonl").read_bytes()
    claims = {}
    for r in select(read_rows(plan, data), False):
        if r["pass"] == 2 and r["result"]["verdict"] == "bug":
            meta = plan["items"][r["item"] - 1]
            claims[meta["generation"], meta["links"], meta["job"]] = r
    items = []
    prompts = {}
    for _, files in contracts():
        with tempfile.TemporaryDirectory() as tmp:
            db, gen = index(files, Path(tmp))
            for links in (False, True):
                pid = sweep.setup(db, gen, links, "connected")
                for job in db.execute(
                    "select * from sweep_jobs where plan=? order by job", (pid,)
                ):
                    r = claims.pop((gen, links, job["job"]), None)
                    if not r:
                        continue
                    require(
                        digest(sweep.render(db, gen, job)) == r["prompt"],
                        "original prompt changed",
                    )
                    args = dict(
                        job, claims=json.dumps({"findings": r["result"]["findings"]})
                    )
                    items.append({"source": r["item"], "claims": args["claims"]})
                    prompts[1, len(items)] = challenge.render(db, gen, args)
            db.close()
    require(not claims, "missing challenges")
    return {
        "model": "gpt-6-luna",
        "cells": [{"id": 1, "effort": "medium"}],
        "items": items,
        "jobs": [[1, i, digest(p)] for (_, i), p in prompts.items()],
        "cap": 3000000,
    }, prompts


def review(meta, prompt, cell, attempt):
    return sweep.call(
        engine.trial,
        {"provider": "openai", "model": "gpt-6-luna", "effort": cell["effort"]},
        prompt,
        meta,
        time.time() + 185,
        validator=challenge.validate,
        output_tokens=4096 if attempt == 1 else 12288,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-luna", action="store_true")
    args = parser.parse_args()
    plan, prompts = build()
    path = OUT / "check-plan.json"
    print(len(prompts), flush=True)
    if args.live_luna:
        require(plan == load(path), "challenge plan changed")
        folder = ROOT / "check"
        folder.mkdir(exist_ok=True)
        for attempt in [1, 2]:
            run(plan, prompts, 10, len(prompts), attempt, folder, reviewer=review)
    elif path.exists():
        require(plan == load(path), "challenge plan changed")
    else:
        write(path, plan)
