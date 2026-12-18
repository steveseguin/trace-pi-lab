"""Paired connected reviews of generated Java inventories, with and without evidence.

Freeze with python -m scripts.obligation_study --freeze. No model is contacted
until --live-nemotron reproduces the frozen plan and all prompt digests.
"""

import argparse
import fcntl
import random
import tempfile
from contextlib import closing
from pathlib import Path

import pi_harness as pi
from lab.enterprise import sweep
from lab.enterprise.catalog import pin, refresh
from lab.v2.index import digest, require
from scripts.expand_basic import review
from scripts.expand_cases import index
from scripts.obligation_fixtures import cases
from scripts.pass_report import load, write
from scripts.pass_study import run

PLAN = Path("results/obligations/plan.json")
RUN = Path("private/obligations/nemotron")


def region(db, gen, entry, line):
    plan = sweep.setup(db, gen, False, "connected")
    jobs = db.execute(
        """select * from sweep_jobs
           where plan=? and path=? and ? between first and last""",
        (plan, entry, line),
    ).fetchall()
    require(len(jobs) == 1, "entry must be in exactly one source region")
    job = jobs[0]
    meta = {k: job[k] for k in ("job", "path", "first", "last")}
    return meta, sweep.render(db, gen, job)


def build():
    items, prompts = [], {}
    for i, case in enumerate(cases(), 1):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            conn, baseline = index(case["files"], folder)
            with closing(conn) as db:
                _, config = pin(db, baseline)
                require("contractEvidence" not in config, "baseline already enabled")
                entry, line = case["entry"], case["line"]
                meta, prompts[1, i] = region(db, baseline, entry, line)
                assisted = refresh(db, folder, {**config, "contractEvidence": 1})[
                    "generation"
                ]
                other, prompts[2, i] = region(db, assisted, entry, line)
                require(meta == other and baseline != assisted, "unpaired region")
                require(prompts[1, i] != prompts[2, i], "contract evidence absent")
                items.append(
                    {
                        "project": case["name"],
                        "state": "buggy" if case["broken"] else "fixed",
                        "links": False,
                        "generation": baseline,
                        "assistedGeneration": assisted,
                        **meta,
                    }
                )
    order = list(prompts)
    random.Random(38217).shuffle(order)
    plan = {
        "model": pi.DEFAULT,
        "cap": 2_000_000,
        "cells": [
            {"id": 1, "name": "connected"},
            {"id": 2, "name": "connected-contracts"},
        ],
        "items": items,
        "jobs": [[p, i, digest(prompts[p, i])] for p, i in order],
    }
    return plan, prompts


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--live-nemotron", action="store_true")
    parser.add_argument("--attempt", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    with (RUN / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan, prompts = build()
        if args.freeze and not PLAN.exists():
            PLAN.parent.mkdir(parents=True, exist_ok=True)
            write(PLAN, plan)
        require(PLAN.exists() and load(PLAN) == plan, "missing or changed frozen plan")
        print(len(plan["items"]), "inventories,", len(prompts), "prompts", flush=True)
        if args.live_nemotron:
            run(
                plan,
                prompts,
                6,
                len(prompts),
                args.attempt,
                RUN,
                reviewer=review,
                interval=1.7,
            )


if __name__ == "__main__":
    main()
