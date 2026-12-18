"""Repeat complete functional sweeps of the fixed public development snapshots through Pi."""

import argparse
import hashlib
import json
import random
import sqlite3
import tempfile
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import replace
from pathlib import Path

from lab import engine
from lab.enterprise import sweep
from lab.enterprise.catalog import connect, refresh
from lab.v2.index import digest, require
from scripts.real_pair import FRACTION_PINS, PINS
from scripts.transfer_cases import SPEC, export
from scripts.whole_comparison import assignment

OUT = Path("results/passes")
RUN = Path("private/passes")
MODEL = "gpt-6-luna"
ORIGINS = {
    "exec": "exec-final",
    "second": "second-final",
    "links": "links-final",
    "large/base": "large-audit",
}
EXPORTS = ("JodaOrg--joda-money", "apache--commons-csv")
CHECK = (
    "Trace a concrete legal example all the way to the observable result. "
    "Before reporting it, try to disprove the failure with a compensating conversion, "
    "guard, alternate caller, platform rule or documented precondition. "
    "Omit style, spelling and documentation-only issues. No security review. "
)
CAP = 32000000


def nearby(db, gen, j):
    # Deterministic, label-free expansion. No old answers, reports or handpicked lines.
    ranges = [(j["path"], j["first"], j["last"])]
    if not j["hi"]:
        edge = json.loads(
            db.execute(
                "select edge from sweep_links where plan=? and job=?",
                (j["plan"], j["job"]),
            ).fetchone()[0]
        )
        ranges.append(tuple(edge[-3:]))
    extra = ""
    for path, first, last in ranges:
        lines = sweep.source(db, gen, path)["source"].splitlines()
        before = "\n".join(lines[max(0, first - 81) : first - 1])[-3500:]
        after = "\n".join(lines[last : last + 80])[:3500]
        extra += f"\nContext only for {path} before {first}:\n{before}\nAfter {last}:\n{after}\n"
    return extra


def regions(db, gen, plan, label):
    for row in db.execute(
        "select * from sweep_jobs where plan=? order by job", (plan,)
    ):
        j = dict(row)
        if label == "large/base":
            repo = j["path"].split("/")[0]
            if repo not in EXPORTS:
                continue
        else:
            repo = label
        # Explicit empty refs prevent importing follow-ups from earlier experiments.
        plain = sweep.render(db, gen, dict(j, refs=[]), attempt=3)
        meta = {k: j[k] for k in ("job", "path", "first", "last")}
        yield dict(meta, project=repo), plain, nearby(db, gen, j)


def inventory():
    for label, receipt in ORIGINS.items():
        pin = json.loads(Path(f"results/whole/{receipt}.json").read_text())
        db = sqlite3.connect(f"file:private/sweep/{label}.sqlite?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        try:
            yield from regions(db, pin["generation"], pin["plan"], label)
        finally:
            db.close()
    for family, pins, name in [
        ("time", PINS, "DateUtils.java"),
        ("fraction", FRACTION_PINS, "Fraction.java"),
    ]:
        for state, (_, sha) in pins.items():
            path = "lang/" + name
            data = Path(f"private/probes/{family}/{state}/{path}").read_bytes()
            require(
                hashlib.sha256(data).hexdigest() == sha, "changed historical source"
            )
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                db = connect(":memory:")
                try:
                    cfg = export(root, {path: data.decode()}, "unused")
                    gen = refresh(db, root, cfg)["generation"]
                    yield from regions(
                        db, gen, sweep.setup(db, gen), family + "-" + state
                    )
                finally:
                    db.close()
    for name in SPEC:
        for broken in (False, True):
            # Both contexts contain the real contract. Add no implementation labels.
            yield (
                {"project": "generated", "case": [name, broken, True]},
                assignment(name, broken, True),
                "",
            )


def build():
    items = list(inventory())
    prompts = {}
    cells = []
    for effort in ("low", "medium", "high"):
        for wide in (False, True):
            for check in (False, True):
                pid = len(cells) + 1
                cells.append(
                    {"id": pid, "effort": effort, "wide": wide, "check": check}
                )
                for idx, (_, prompt, more) in enumerate(items, 1):
                    prompts[pid, idx] = (
                        (CHECK if check else "") + prompt + (more if wide else "")
                    )
    order = list(prompts)
    random.Random(731002).shuffle(order)
    plan = {
        "model": MODEL,
        "cap": CAP,
        "cells": cells,
        "items": [i[0] for i in items],
        "jobs": [[p, i, digest(prompts[p, i])] for p, i in order],
    }
    return plan, prompts


def run_one(meta, prompt, cell, attempt=1):
    profile = {"provider": "openai", "model": MODEL, "effort": cell["effort"]}

    def numeric(reply, _):
        if not isinstance(reply, dict) or reply.get("verdict") not in (
            "bug",
            "clean",
            "uncertain",
        ):
            return {"verdict": "incomplete"}
        return {
            "verdict": reply["verdict"],
            **{
                k: reply[k]
                for k in ("x", "actual", "expected")
                if type(reply.get(k)) is int
            },
        }

    def trial(work, text, until, budget, **options):
        if attempt > 1:
            budget = replace(budget, output=12288)
        return engine.trial(work, text, until, budget, **options)

    return sweep.call(
        trial,
        profile,
        prompt,
        meta,
        time.time() + 185,
        numeric if "case" in meta else sweep.validate,
    )


def compact(result):
    metrics = result.get("metrics", {})
    metrics["outputLimit"] = metrics.pop("budget", {}).get("output")
    return result


def run(
    plan, prompts, workers, limit, attempt, folder=RUN, *, reviewer=None, interval=0.055
):
    require(1 <= workers <= 96 and 1 <= attempt <= 3, "invalid settings")
    path = folder / "attempts.jsonl"
    old = (
        [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
    )
    latest = {(r["pass"], r["item"]): r for r in old}
    frozen = {(p, i): h for p, i, h in plan["jobs"]}
    for r in old:
        require(frozen.get((r["pass"], r["item"])) == r["prompt"], "stale ledger")
    spent = sum(r["result"].get("metrics", {}).get("tokens", 0) for r in old)
    reserved = sum(sweep.RESERVE for r in old if not r["result"].get("metered"))
    jobs = []
    for p, i, h in plan["jobs"]:
        prev = latest.get((p, i))
        if (
            not prev
            and attempt == 1
            or (
                prev
                and attempt == prev["attempt"] + 1
                and prev["result"]["verdict"] == "incomplete"
            )
        ):
            jobs.append((p, i, h))
    require(
        attempt == 1 or len(latest) == len(plan["jobs"]), "finish first pass matrix"
    )
    pending = {}
    todo = iter(jobs[:limit])
    stop = False
    start = time.time()
    counts = Counter()
    pause = 0
    consecutive = 0
    with (
        path.open("a", buffering=1) as log,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        while not stop or pending:
            while not stop and len(pending) < workers and time.time() >= pause:
                if spent + reserved + (len(pending) + 1) * sweep.RESERVE > plan["cap"]:
                    stop = True
                    break
                job = next(todo, None)
                if job is None:
                    stop = True
                    break
                p, i, h = job
                fut = pool.submit(
                    reviewer or run_one,
                    plan["items"][i - 1],
                    prompts[p, i],
                    plan["cells"][p - 1],
                    attempt,
                )
                pending[fut] = dict(
                    item=i,
                    attempt=attempt,
                    prompt=h,
                    started=time.time(),
                    **{"pass": p},
                )
                time.sleep(interval)
            if not pending:
                if not stop:
                    time.sleep(0.5)
                continue
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for f in done:
                record = pending.pop(f)
                try:
                    result = compact(f.result())
                except (OSError, ValueError, RuntimeError, TimeoutError) as exc:
                    result = {"verdict": "incomplete", "error": type(exc).__name__}
                log.write(
                    json.dumps(
                        dict(record, result=result, ended=time.time()),
                        separators=(",", ":"),
                    )
                    + "\n"
                )
                m = result.get("metrics", {})
                spent += m.get("tokens", 0)
                counts[result["verdict"]] += 1
                if not result.get("metered"):
                    reserved += sweep.RESERVE
                consecutive = 0 if result.get("metered") else consecutive + 1
                if m.get("lastStatus") == 429:
                    pause = time.time() + max(10, m.get("retryAfter", 0))
                    workers = max(2, workers // 2)
                    counts["limited"] += 1
                    if counts["limited"] >= 10:
                        stop = True
                elif not result.get("metered"):
                    counts["unmetered"] += 1
                    if (
                        consecutive >= 3
                        or counts["unmetered"] >= 20
                        or m.get("lastStatus") in (401, 403)
                        or m.get("status") == "quota"
                    ):
                        stop = True
                if (
                    len(latest)
                    + sum(
                        counts[v] for v in ("bug", "clean", "uncertain", "incomplete")
                    )
                ) % 50 == 0:
                    print(round(time.time() - start), counts, spent, flush=True)
    print("ended", round(time.time() - start), counts, spent, flush=True)


def main():
    import fcntl

    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=48)
    parser.add_argument("--limit", type=int, default=10000)
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--live-luna", action="store_true")
    args = parser.parse_args()
    RUN.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with (RUN / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan, prompts = build()
        print(Counter(i["project"] for i in plan["items"]), len(prompts), flush=True)
        path = OUT / "plan.json"
        if args.live_luna:
            require(json.loads(path.read_text()) == plan, "frozen plan changed")
            run(plan, prompts, args.workers, args.limit, args.attempt)
        else:
            with path.open("x") as f:
                json.dump(plan, f, indent=1)
                f.write("\n")


if __name__ == "__main__":
    main()
