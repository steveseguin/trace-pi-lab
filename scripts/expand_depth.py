"""Compare repetition and bounded downstream evidence on every uncertain connected link."""

import argparse
import json
import random
import time

from lab import engine
from lab.enterprise import neighbors, sweep
from lab.enterprise.catalog import connect, pin
from lab.v2.index import digest, require
from scripts.expand_public import OUT, ROOT
from scripts.pass_report import load, write
from scripts.pass_study import run


def evidence(db, gen, edge):
    """Breadth-first walk starting with the callee, then the caller. No model feedback."""
    path, first, last, at, _, _, target, a, b = edge
    roots = neighbors._roots(db, gen, target, a, b)
    seeds = [r[0] for r in roots]
    known = set(seeds)
    queue = []
    for depth in range(4):
        if not seeds:
            break
        found = neighbors._adjacent(db, gen, seeds, False)
        seeds = []
        for node, span in found:
            if node in known:
                continue
            known.add(node)
            seeds.append(node)
            queue.append((depth, span.path, span.first, span.last))
    ordered = [(path, max(first, at - 50), min(last, at + 60)), (target, a, b)] + [
        (p, lo, hi) for _, p, lo, hi in sorted(queue, key=lambda x: (x[0] == 0, x[0]))
    ]
    refs = []
    for p, lo, hi in ordered:
        if len(refs) >= 6:
            break
        for cap in (100, 50, 24, 12):
            r = {"path": p, "first": max(1, lo - 4), "last": min(lo + cap, hi)}
            if r in refs:
                break
            try:
                sweep.supplemental(db, gen, refs + [r])
            except ValueError:
                continue
            refs.append(r)
            break
    return refs


def build():
    db = connect(ROOT / "connected.sqlite")
    gen = pin(db)[0]
    pid = sweep.plan_id(gen, True, "connected")
    items = []
    prompts = {}
    for job in db.execute(
        """select j.*,l.edge,r.prompt from sweep_jobs j join sweep_links l using(plan,job)
        join sweep_results r using(plan,job) where j.plan=? and j.state='uncertain' and r.attempt=j.tries order by j.job""",
        (pid,),
    ):
        refs = evidence(db, gen, json.loads(job["edge"]))
        require(refs, "no extra evidence")
        items.append(
            {**{k: job[k] for k in ("path", "job", "first", "last")}, "refs": refs}
        )
        prompts[1, len(items)] = sweep.render(db, gen, job)
        require(
            digest(prompts[1, len(items)]) == job["prompt"], "repeat prompt changed"
        )
        prompts[2, len(items)] = sweep.render(db, gen, dict(job, refs=refs))
    db.close()
    require(
        len(items) == load(OUT / "connected-links.json")["states"]["uncertain"],
        "scope drift",
    )
    order = list(prompts)
    random.Random(291).shuffle(order)
    return {
        "jobs": [[p, i, digest(prompts[p, i])] for p, i in order],
        "model": "gpt-6-luna",
        "cap": 4000000,
        "items": items,
        "cells": [
            {"id": i, "effort": "medium", "name": n}
            for i, n in enumerate(["repeat", "downstream"], 1)
        ],
    }, prompts


def review(meta, prompt, cell, attempt):
    return sweep.call(
        engine.trial,
        {"provider": "openai", "model": "gpt-6-luna", "effort": "medium"},
        prompt,
        meta,
        time.time() + 185,
        output_tokens=4096 if attempt == 1 else 12288,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live-luna", action="store_true")
    args = p.parse_args()
    plan, prompts = build()
    lock = OUT / "depth-plan.json"
    if args.live_luna or lock.exists():
        require(plan == load(lock), "changed plan")
    else:
        write(lock, plan)
    if args.live_luna:
        folder = ROOT / "depth"
        folder.mkdir(exist_ok=True)
        for attempt in (1, 2):
            run(plan, prompts, 32, len(prompts), attempt, folder, reviewer=review)
