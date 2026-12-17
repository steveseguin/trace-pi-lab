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
from review_packet import JavaSnapshot
from studies import routes

from . import cases, journeys, skill, variants
from .engine import Budget, JavaMap, instruction, trial

PRIVATE = pi.ROOT / "private" / "lab"
PROFILES = ("vanilla", "guide", "map", "guided")
STAGES = {
    "dev": cases.DEV,
    "confirm": cases.HOLDOUT,
    "skills": cases.DEV,
    "journey": journeys.JOURNEYS,
    "single": journeys.JOURNEYS,
    "routes": routes.ROUTES,
    "paced": routes.PACED,
    "remainder": routes.PACED,
}
ARMS = {
    "dev": PROFILES,
    "confirm": PROFILES,
    "skills": variants.SKILLS,
    "journey": variants.CHECKOUT,
    "single": ("packet", "observed"),
    "routes": ("vanilla", "route"),
    "paced": ("vanilla", "route", "packet"),
    "remainder": ("packet",),
}
FATAL = ("auth", "denied", "model", "invalid", "quota")
TRANSIENT = ("rate", "network", "server", "provider", "process", "retry_blocked")


def evaluate(answer, flow, broken, oracle, prod, *, correct=None):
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
    if correct is None:
        correct = cases.files(flow, False)
    changed = {
        (Path(k).name, i)
        for k, v in prod.items()
        for i, (a, b) in enumerate(zip(v.splitlines(), correct[k].splitlines(), strict=True), 1)
        if a != b
    }
    result["localized"] = bool(broken and loc and (loc[1], int(loc[2])) in changed)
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


def planned(stage, profiles, seed, reps):
    for rep, flow, broken, order in schedule(STAGES[stage], profiles, seed, reps):
        if stage == "remainder" and (flow.name, broken) in routes.PRIOR_PACKETS:
            continue
        yield rep, flow, broken, order


def write(path, data):
    with path.open("a") as output:
        output.write(json.dumps(data, sort_keys=True) + "\n")
        output.flush()
        os.fsync(output.fileno())


def stamp():
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def fingerprint():
    files = [
        *sorted(Path(__file__).parent.glob("*.py")),
        pi.ROOT / "pi_harness.py",
        pi.ROOT / "dashboard/reviewer.py",
        skill.SKILL,
        pi.ROOT / "pi/extensions/pace.ts",
        pi.ROOT / "review_packet.py",
        pi.ROOT / "dashboard/indexer.py",
        Path(routes.__file__),
        *sorted(journeys.SOURCE.glob("*/*.java")),
    ]
    h = hashlib.sha256()
    for f in files:
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def extra_scores(answer, flow, broken, oracle, prod, correct, result, observations):
    citation = variants.quoted_line(answer, prod)
    resolved = (
        evaluate(answer | {"where": citation}, flow, broken, oracle, prod, correct=correct)
        if citation
        else result
    )
    exposed = observations is not None and any(
        y != flow.expected(*x) for x, y in zip(variants.PROBES, observations, strict=True)
    )
    return {
        "quoteFound": bool(citation),
        "quoteVerified": resolved["verified"],
        "probeExposes": exposed,
        "usedProbe": observations is not None and tuple(result.get("input", [])) in variants.PROBES,
    }


def assignment(stage, profile, target, packet, observations=None):
    if profile not in ARMS[stage]:
        raise ValueError("This profile is not part of the study")
    if stage == "single":
        prompt = variants.prompt(
            target, "observations" if profile == "observed" else "map", packet, observations
        )
    elif profile in ("route", "packet"):
        prompt = instruction(target, "map", packet).replace(
            "static class references.", "static class references and route strings."
        )
    elif stage in ("dev", "confirm", "routes", "paced"):
        prompt = instruction(target, profile, packet)
    else:
        prompt = variants.prompt(target, profile, packet, observations)
    if profile in ("packet", "observed"):
        return prompt.replace(
            "Work only in /review with read-only tools.",
            "Work only from the supplied production packet.",
        ).replace(
            "Verify by reading more if necessary.",
            "If essential evidence is missing, report uncertain.",
        )
    return prompt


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
        interval_ms=getattr(args, "interval_ms", 0),
    )
    spacing = getattr(args, "spacing", 0)
    config_data = {
        "stage": args.stage,
        "spacing": spacing,
        "profiles": args.profiles,
        "seed": args.seed,
        "reps": args.reps,
        "model": pi.DEFAULT,
        "budget": asdict(budget),
        "backgroundFiles": args.background,
        "pi": subprocess.check_output(["pi", "--version"], text=True).strip(),
        "build": fingerprint(),
    }
    if config.exists() and json.loads(config.read_text()) != config_data:
        raise ValueError("Run settings or code changed. Use a different run name.")
    config.write_text(json.dumps(config_data, indent=2) + "\n")
    past = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    done = {r["id"] for r in past}
    if any(r["status"] in FATAL for r in past):
        return "blocked"
    transient = rates = 0
    lifecycle = args.stage in ("journey", "single")
    routed = args.stage in ("routes", "paced", "remainder")
    ready_at = 0
    if past:
        prev = past[-1]
        ready_at = dt.datetime.fromisoformat(prev["at"]).timestamp() + max(
            spacing, prev["seconds"] + prev.get("retryAfter", 0) + 2
        )
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        src = work / "src"
        cases.distractors(src, args.background)
        for rep, flow, broken, order in planned(args.stage, args.profiles, args.seed, args.reps):
            block = f"{rep}-{flow.name}-{int(broken)}"
            if all(block + "-" + profile in done for profile in order):
                continue
            if until - time.time() < 25:
                return "deadline"
            if routed:
                prod = routes.build(src, flow, broken)
                correct = routes.files(flow, False)
                oracle = routes.compile_case(work, flow, prod)
            elif lifecycle:
                prod = journeys.build(src, flow, broken)
                correct = journeys.files(flow, False)
                oracle = journeys.compile_case(work, prod)
            else:
                prod = cases.build(src, flow, broken)
                correct = cases.files(flow, False)
                oracle = cases.compile_case(work, flow, prod)
            cases.verify(oracle, flow, broken)
            target = next(p for p in prod if p.endswith("Workflow.java"))
            if routed:
                snapshot = JavaSnapshot(src)
                entry = next(m for m in snapshot.methods[target] if m.name == "process")
                packet = snapshot.packet(entry, 7000)
            else:
                packet = JavaMap(src).packet(target, limit=10000 if lifecycle else 7000)
            if args.stage == "single" and ("[truncated" in packet or not all(k in packet for k in prod)):
                raise ValueError("Missing packet evidence")
            probes = (
                cases.observe(oracle, variants.PROBES)
                if {"observations", "observed"}.intersection(order)
                else None
            )
            for profile in order:
                ident = block + "-" + profile
                if ident in done:
                    continue
                delay = max(0, ready_at - time.time())
                if until - time.time() < 25 + delay:
                    return "deadline"
                if delay:
                    time.sleep(delay)
                if until - time.time() < 25:
                    return "deadline"
                if (PRIVATE / "STOP").exists():
                    return "operator"
                observations = probes if profile in ("observations", "observed") else None
                packet_only = profile in ("packet", "observed")
                prompt = assignment(args.stage, profile, target, packet, observations)
                started = stamp()
                ready_at = time.time() + spacing
                metrics, answer = trial(
                    work,
                    prompt,
                    until,
                    budget,
                    mount_skill=profile in variants.MOUNT_SKILL,
                    packet_only=packet_only,
                )
                result = evaluate(answer, flow, broken, oracle, prod, correct=correct)
                result.update(
                    extra_scores(answer, flow, broken, oracle, prod, correct, result, observations)
                )
                if routed:
                    result["callerInPacket"] = (
                        profile in ("route", "packet") and "Endpoint.java" in packet
                    )
                    result["handlerInPacket"] = (
                        profile in ("route", "packet") and "/EstimateController.java" in packet
                    )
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
                if metrics.get("retryAfter", 0) >= until - time.time() and status == "rate":
                    return "rate_until_deadline"
                if rates >= 3:
                    return "rate_limit"
                if transient >= 4:
                    return "provider_unavailable"
                delay = 65 * rates if rates else (15 * transient if transient else 2)
                if status == "rate":
                    delay = max(delay, metrics.get("retryAfter", 0) + 1)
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
    p.add_argument("--stage", choices=STAGES, default="dev")
    p.add_argument("--profiles", nargs="+")
    p.add_argument("--seed", type=int, default=9601)
    p.add_argument(
        "--interval-ms",
        type=int,
        default=0,
        help="Pace Pi requests within each process by this many milliseconds",
    )
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--background", type=int)
    p.add_argument(
        "--spacing",
        type=int,
        default=0,
        help="Minimum seconds between the starts of adjacent assignments",
    )
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--turns", type=int, default=14)
    p.add_argument(
        "--no-thinking", action="store_true", help="Request non-reasoning mode and temperature 0.2"
    )
    p.add_argument("--reasoning", type=int, default=1024)
    p.add_argument("--tokens", type=int, default=64000)
    p.add_argument("--until", required=True, help="Absolute deadline with timezone")
    args = p.parse_args()
    if not 0 <= args.interval_ms <= 60000:
        p.error("Interval must be from 0 to 60000 milliseconds")
    allowed = ARMS[args.stage]
    args.profiles = args.profiles or list(allowed)
    if len(set(args.profiles)) != len(args.profiles) or not set(args.profiles) <= set(allowed):
        p.error("Use distinct arms from " + ", ".join(allowed))
    if args.stage == "single":
        args.turns = 1
    if args.background is None:
        args.background = (
            5000 if args.stage in ("journey", "routes", "paced", "remainder", "single") else 1800
        )
    if (
        min(args.reps, args.seconds, args.turns, args.tokens) < 1
        or min(args.spacing, args.background) < 0
    ):
        p.error("Use positive trial limits")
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
