"""Reproducible matched trials. Run only when the caller explicitly passes --live."""

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

import pi_harness as pi

from . import cases
from .engine import Budget, JavaMap, instruction, trial

PRIVATE = pi.ROOT / "private" / "lab"
PROFILES = ("vanilla", "guide", "map", "guided")
FATAL = ("auth", "denied", "model", "invalid", "quota")
TRANSIENT = ("rate", "network", "server", "provider", "process", "retry_blocked")


def evaluate(answer, flow, broken, oracle, prod):
    verdict = answer["verdict"] if answer else "incomplete"
    result = {
        "verdict": verdict,
        "witness": False,
        "localized": False,
        "verified": False,
        "falseAlarm": not broken and verdict == "bug",
        "cleanControl": not broken and verdict == "clean",
    }
    if verdict != "bug":
        return result
    where = answer.get("where")
    loc = (
        re.fullmatch(r"(?:.*/)?([A-Za-z0-9]+\.java):(\d{1,5})", where)
        if isinstance(where, str)
        else None
    )
    correct = cases.files(flow, False)
    changed = {
        (Path(k).name, i)
        for k, v in prod.items()
        for i, (a, b) in enumerate(zip(v.splitlines(), correct[k].splitlines(), strict=True), 1)
        if a != b
    }
    result["localized"] = bool(loc and (loc[1], int(loc[2])) in changed)
    xs = answer.get("input")
    if not flow.valid(xs):
        return result
    observed = cases.observe(oracle, [xs])[0]
    expected = flow.expected(*xs)
    result["input"] = xs
    result["witness"] = bool(
        broken
        and observed != expected
        and type(answer.get("expected")) is int
        and type(answer.get("actual")) is int
        and answer["expected"] == expected
        and answer["actual"] == observed
    )
    result["verified"] = bool(
        result["witness"]
        and result["localized"]
        and isinstance(answer.get("reason"), str)
        and answer["reason"].strip()
        and answer.get("priority") in ("P1", "P2", "P3", "P4")
    )
    return result


def schedule(flows, profiles, seed, reps):
    for rep in range(reps):
        rnd = random.Random(seed + rep)
        blocks = [(f, broken) for f in flows for broken in (False, True)]
        rnd.shuffle(blocks)
        for flow, broken in blocks:
            order = list(profiles)
            rnd.shuffle(order)
            yield rep, flow, broken, order


def write(path, data):
    with path.open("a") as output:
        output.write(json.dumps(data, sort_keys=True) + "\n")
        output.flush()
        os.fsync(output.fileno())


def stamp():
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def run(args, until):
    folder = PRIVATE / args.run
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    log = folder / "trials.jsonl"
    config = folder / "settings.json"
    budget = Budget(
        seconds=args.seconds,
        turns=args.turns,
        tokens=args.tokens,
        reasoning=args.reasoning,
        thinking=not args.no_thinking,
    )
    config_data = {
        "stage": args.stage,
        "profiles": args.profiles,
        "seed": args.seed,
        "reps": args.reps,
        "model": pi.DEFAULT,
        "budget": asdict(budget),
        "backgroundFiles": args.background,
        "pi": subprocess.check_output(["pi", "--version"], text=True).strip(),
        "build": hashlib.sha256(
            b"".join(
                p.read_bytes()
                for p in [
                    Path(__file__),
                    Path(__file__).with_name("engine.py"),
                    Path(__file__).with_name("output.py"),
                    Path(__file__).with_name("cases.py"),
                    pi.ROOT / "pi_harness.py",
                ]
            )
        ).hexdigest(),
    }
    if config.exists() and json.loads(config.read_text()) != config_data:
        raise ValueError("Run settings or code changed. Use a different run name.")
    config.write_text(json.dumps(config_data, indent=2) + "\n")
    past = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    done = {r["id"] for r in past}
    if any(r["status"] in FATAL for r in past):
        return "blocked"
    transient = rates = 0
    flows = {"dev": cases.DEV, "confirm": cases.HOLDOUT}[args.stage]
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        src = work / "src"
        cases.distractors(src, args.background)
        for rep, flow, broken, order in schedule(flows, args.profiles, args.seed, args.reps):
            block = f"{rep}-{flow.name}-{int(broken)}"
            if all(block + "-" + profile in done for profile in order):
                continue
            if until - time.time() < 25:
                return "deadline"
            prod = cases.build(src, flow, broken)
            oracle = cases.compile_case(work, flow, prod)
            cases.verify(oracle, flow, broken)
            target = next(p for p in prod if p.endswith("Workflow.java"))
            packet = JavaMap(src).packet(target)
            for profile in order:
                ident = block + "-" + profile
                if ident in done:
                    continue
                if until - time.time() < 25:
                    return "deadline"
                if (PRIVATE / "STOP").exists():
                    return "operator"
                prompt = instruction(target, profile, packet)
                started = stamp()
                metrics, answer = trial(work, prompt, until, budget)
                result = evaluate(answer, flow, broken, oracle, prod)
                row = dict(
                    id=ident,
                    at=started,
                    profile=profile,
                    rep=rep,
                    flow=flow.name,
                    broken=broken,
                    digest=cases.fingerprint(prod),
                    **metrics,
                    **result,
                )
                # Only sanitized metrics can be exported. Private records omit chain-of-thought.
                write(log, row)
                if answer:
                    write(folder / "answers.jsonl", {"id": ident, "answer": answer})
                status = metrics["status"]
                print(
                    stamp(),
                    ident,
                    status,
                    result["verdict"],
                    result["verified"],
                    metrics["turns"],
                    metrics["seconds"],
                    flush=True,
                )
                if status in FATAL:
                    return status
                rates = rates + 1 if status == "rate" else 0
                transient = transient + 1 if status in TRANSIENT else 0
                if rates >= 3:
                    return "rate_limit"
                if transient >= 4:
                    return "provider_unavailable"
                delay = 65 * rates if rates else (15 * transient if transient else 2)
                time.sleep(min(delay, max(0, until - time.time())))
            # The selected task is the only active target in every isolated project.
            for p in prod:
                (src / p).unlink()
            shutil.rmtree(oracle)
    return "complete"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--stage", choices=("dev", "confirm"), default="dev")
    p.add_argument("--profiles", nargs="+", choices=PROFILES, default=list(PROFILES))
    p.add_argument("--seed", type=int, default=9601)
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--background", type=int, default=1800)
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--turns", type=int, default=10)
    p.add_argument(
        "--no-thinking", action="store_true", help="Request non-reasoning mode and temperature 0.2"
    )
    p.add_argument("--reasoning", type=int, default=1024)
    p.add_argument("--tokens", type=int, default=64000)
    p.add_argument("--until", required=True, help="Absolute deadline with timezone")
    args = p.parse_args()
    until = dt.datetime.fromisoformat(args.until)
    if not until.tzinfo or not re.fullmatch(r"[a-z0-9-]{1,60}", args.run):
        p.error("Use a timezone and a simple run ID")
    os.umask(0o077)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with (PRIVATE / "active.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status = run(args, until.timestamp())
        print(stamp(), status)
        write(PRIVATE / args.run / "stops.jsonl", {"at": stamp(), "status": status})


if __name__ == "__main__":
    main()
