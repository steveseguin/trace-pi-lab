"""One pass of the same frozen, source-only integration prompts on Nemotron."""

import argparse
import fcntl
import time

import pi_harness as pi
from lab import engine
from lab.enterprise import sweep
from lab.v2.index import require
from scripts.expand_cases import build
from scripts.expand_public import OUT, ROOT
from scripts.pass_report import load, write
from scripts.pass_study import run


def review(meta, prompt, cell, attempt):
    return sweep.call(
        engine.trial,
        {"provider": "nvidia", "model": pi.DEFAULT},
        prompt,
        meta,
        time.time() + 185,
        output_tokens=4096 if attempt == 1 else 8192,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--live-nemotron", action="store_true")
    p.add_argument("--attempt", type=int, default=1)
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()
    original, prompts = build("contracts")
    require(original == load(OUT / "contracts-plan.json"), "changed integration inputs")
    subset = {
        "items": original["items"],
        "model": pi.DEFAULT,
        "cap": 2000000,
        "cells": [{"id": 1, "name": "connected"}],
        "jobs": [[1, i, h] for p, i, h in original["jobs"] if p == 2],
    }
    path = OUT / "nemotron-plan.json"
    folder = ROOT / "nemotron"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.live_nemotron or path.exists():
            require(load(path) == subset, "changed plan")
        else:
            write(path, subset)
        if args.live_nemotron:
            run(
                subset,
                {(1, i): s for (p, i), s in prompts.items() if p == 2},
                args.workers,
                len(subset["jobs"]),
                args.attempt,
                folder,
                reviewer=review,
                interval=1.7,
            )


if __name__ == "__main__":
    main()
