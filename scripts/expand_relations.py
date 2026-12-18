"""Matched-budget replay of historical files from the previous study. No patch input."""

import argparse
import fcntl
import random
import time

from lab import engine
from lab.enterprise import sweep
from lab.v2.index import digest, require
from scripts import pass_history
from scripts.expand_public import OUT, ROOT
from scripts.pass_report import load, write
from scripts.pass_study import run

RELATIONS = """Independently derive behavioral relations from the visible API and its implementation.
For each public operation, look for equivalent ways to do it or a natural inverse. Compare overloads, alternate representations, repeated calls and bulk versus single operations where applicable.
For stateful code, compare two legal call sequences that should converge. For branching code, check that every exit preserves the same promised postconditions, including on empty, partial and exceptional paths.
Construct small concrete inputs for each comparison. Work through both paths, one state transition at a time. Look for a first divergence and trace its effect all the way to a public observation.
Check for asymmetric preconditions or deliberate differences before reporting a defect. If two representations should differ, also check for accidental collapse.
Do this reasoning privately and only return the requested report. Do not force a finding.
"""


def build():
    prior = load(pass_history.OUT / "history-plan.json")
    old, prompts = pass_history.build(prior["sources"])
    require(prior == old, "historical prompt drift")
    selected = {}
    for (p, i), prompt in prompts.items():
        if p == 2:
            selected[1, i] = prompt
            selected[2, i] = RELATIONS + prompt
    order = list(selected)
    random.Random(72211).shuffle(order)
    return {
        "model": prior["model"],
        "cap": 6000000,
        "items": prior["items"],
        "cells": [
            {"id": 1, "name": "repeat", "effort": "medium"},
            {"id": 2, "name": "relations", "effort": "medium"},
        ],
        "jobs": [[p, i, digest(selected[p, i])] for p, i in order],
    }, selected


def review(meta, prompt, cell, attempt):
    return sweep.call(
        engine.trial,
        {"provider": "openai", "model": pass_history.MODEL, "effort": cell["effort"]},
        prompt,
        meta,
        time.time() + 185,
        output_tokens=12288,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live-luna", action="store_true")
    args = p.parse_args()
    folder = ROOT / "relations"
    folder.mkdir(exist_ok=True)
    with (folder / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan, prompts = build()
        path = OUT / "relations-plan.json"
        if args.live_luna or path.exists():
            require(load(path) == plan, "changed matrix")
        else:
            write(path, plan)
        if args.live_luna:
            for attempt in (1, 2):
                run(plan, prompts, 18, len(prompts), attempt, folder, reviewer=review)
