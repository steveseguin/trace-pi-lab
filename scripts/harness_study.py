"""Blind, counterbalanced comparison of stock Pi, fixed-prompt Pi and direct packets."""

import argparse
import hashlib
import json
import os
import random
from functools import partial
from pathlib import Path

from lab import engine
from lab.enterprise import catalog, direct, replay, sweep
from lab.v2.index import digest, require
from scripts.guide_study import claims, snapshot

WORKERS = {
    "pi": engine.trial,
    "fixed": partial(engine.trial, fixed_system=True),
    "direct": direct.trial,
}


def prepare(db, profiles, limit, repeats, seed, output_tokens, targets=None):
    require(1 <= limit <= 1000 and 1 <= repeats <= 20, "Invalid sample size")
    gen = catalog.pin(db)[0]
    plan = sweep.setup(db, gen, review_pass="connected")
    rng = random.Random(seed)
    regions = [
        dict(row)
        for row in db.execute(
            """select j.* from sweep_jobs j join files f on j.path=f.path
          where f.gen=? and f.active=1 and j.plan=? order by j.job""",
            (gen, plan),
        )
    ]
    if targets:
        require(
            catalog.pin(db)[1].get("moduleEvidence") == 1, "Enable moduleEvidence first"
        )
        regions = [r for r in regions if r["path"] in targets]
        require(
            {r["path"] for r in regions} == set(targets), "Unknown or inactive target"
        )
    require(regions, "No active source regions")
    rng.shuffle(regions)
    packets = {}
    entries = {}
    for job in regions[:limit]:
        prompt = sweep.render(db, gen, job, fresh=True)
        plain = (
            sweep.render(db, gen, job, fresh=True, include_modules=False)
            if targets
            else prompt
        )
        packets[job["job"]] = (job, prompt, plain)
        entries[str(job["job"])] = {
            "path": job["path"],
            "first": job["first"],
            "last": job["last"],
            "prompt": digest(prompt),
        }
        if targets:
            require(plain != prompt, "Target has no additional module evidence")
            entries[str(job["job"])]["without"] = digest(plain)
    names = ("direct", "modules") if targets else tuple(WORKERS)
    width = len(names)
    arms = [dict(p, worker=name) for p in profiles for name in names]
    jobs = []
    # Rotate each worker through each order position. Reverse half the blocks.
    for repeat in range(repeats):
        blocks = []
        for i in range(len(profiles)):
            order = list(packets)
            rng.shuffle(order)
            for j, number in enumerate(order):
                first = (i + j + repeat) % width
                step = (-1) ** (j // width + i + repeat)
                blocks.append(
                    (
                        number,
                        [width * i + (first + k * step) % width for k in range(width)],
                    )
                )
        rng.shuffle(blocks)
        for number, block in blocks:
            for arm in block:
                jobs.append(
                    dict(
                        packets[number][0],
                        arm=arm,
                        repeat=repeat + 1,
                        sequence=len(jobs) + 1,
                    )
                )
    info = {
        "generation": gen,
        "profiles": arms,
        "packets": entries,
        "repeats": repeats,
        "outputTokens": output_tokens,
        "seed": seed,
        "calls": len(jobs),
    }
    if targets:
        info["targets"] = targets
    return info, packets, jobs


class Study:
    validate = staticmethod(sweep.validate)

    def __init__(self, folder, profiles, packets):
        self.folder, self.profiles, self.packets = folder, profiles, packets

    def render(self, db, gen, job):
        return self.packets[job["job"]][
            2 if self.profiles[job["arm"]]["worker"] == "direct" else 1
        ]

    def save(self, db, job, prompt, result, begin=False):
        path = self.folder / f"{job['sequence']:06}.json"
        receipt = {key: job[key] for key in ("sequence", "arm", "job", "repeat")}
        receipt.update(prompt=digest(prompt), result=result)
        if begin:
            with path.open("x") as stream:
                json.dump(receipt, stream)
        else:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(receipt))
            tmp.replace(path)


def run(args):
    with snapshot(args.db) as db:
        gen, manifest = catalog.pin(db)
        profiles = replay.profiles_for(
            manifest, [json.loads(p.read_text()) for p in args.config]
        )
        require(
            all(p.get("provider") == "openai" for p in profiles), "OpenAI profiles only"
        )
        info, packets, jobs = prepare(
            db,
            profiles,
            args.limit,
            args.repeats,
            args.seed,
            args.output_tokens,
            args.module_target,
        )
        if not args.live:
            return info
        require(
            args.allow_hosted and args.output,
            "Specify --allow-hosted and a new --output folder",
        )
        require(len(jobs) <= args.max_calls, "Study exceeds --max-calls")
        require(
            args.tokens >= args.workers * sweep.RESERVE,
            "Reserve 64000 tokens per worker",
        )
        args.output.mkdir(parents=True, mode=0o700, exist_ok=False)
        (args.output / "plan.json").write_text(json.dumps(info, indent=2))
        batch = sweep.dispatch(
            db,
            live=True,
            gen=gen,
            plan=None,
            workers=args.workers,
            count=len(jobs),
            seconds=args.seconds,
            tokens=args.tokens,
            retry=False,
            hosted=args.allow_hosted,
            trial=tuple(
                direct.trial if p["worker"] == "modules" else WORKERS[p["worker"]]
                for p in info["profiles"]
            ),
            schedule=jobs,
            output_tokens=args.output_tokens,
            replay=Study(args.output, info["profiles"], packets),
            guard=sweep.RunGuard(args.starts_per_minute, args.max_failures),
        )
        (args.output / "batch.json").write_text(json.dumps(batch, indent=2))
        return batch


def audit(folder, path):
    plan = json.loads((folder / "plan.json").read_text())
    width = 2 if "targets" in plan else 3
    profiles = [
        {k: v for k, v in p.items() if k != "worker"} for p in plan["profiles"][::width]
    ]
    with snapshot(path) as db:
        info, packets, jobs = prepare(
            db,
            profiles,
            len(plan["packets"]),
            plan["repeats"],
            plan["seed"],
            plan["outputTokens"],
            plan.get("targets"),
        )
    require(plan == info, "Changed study or source")
    rows = [json.loads(p.read_text()) for p in sorted(folder.glob("[0-9]*.json"))]
    require(len(rows) == len(jobs), "Unfinished comparison")
    for row, job in zip(rows, jobs, strict=True):
        require(
            all(row[k] == job[k] for k in ("sequence", "arm", "repeat", "job")),
            "Changed order",
        )
        arm = plan["profiles"][row["arm"]]
        prompt = Study(folder, plan["profiles"], packets).render(None, None, row)
        m = row["result"].get("metrics", {})
        require(
            row["result"].get("metered")
            and m.get("tokens", 0) > 0
            and m.get("httpResponses")
            == m.get("turns")
            == 1 + m.get("rejectedRequests", 0)
            and m.get("budget", {}).get("output") == plan["outputTokens"],
            "Incomplete accounting or changed limit",
        )
        require(
            row["prompt"] == digest(prompt)
            and m.get("promptHash") == hashlib.sha256(prompt.encode()).hexdigest(),
            "Changed user input",
        )
        if arm["worker"] != "pi":
            body = direct.request_body(
                arm["model"], arm["effort"], prompt, plan["outputTokens"]
            )
            require(
                m.get("requestHash") == hashlib.sha256(body).hexdigest(),
                "Different request body",
            )
    return plan, rows


def observations(plan, rows, labels, truth=None):
    """Remove code, paths, model text and operator notes before aggregation."""
    decisions = {r["id"]: r for r in labels}
    require(len(decisions) == len(labels), "Repeated label")
    observations = []
    for row in rows:
        profile = plan["profiles"][row["arm"]]
        entry = plan["packets"][str(row["job"])]
        result = row["result"]
        m = result["metrics"]
        states = {"confirmed": 0, "dismissed": 0, "open": 0, "invalid": 0}
        causes = set()
        for claim in claims(plan, row):
            label = decisions.pop(claim["id"], None)
            require(
                label and all(label.get(k) == v for k, v in claim.items()),
                "Missing or altered claim",
            )
            state = label["state"]
            require(
                state in states and (state == "open" or label["evidence"].strip()),
                "Missing evidence",
            )
            states[state] += 1
            if state == "confirmed":
                require(label["cause"].strip(), "Missing cause")
                causes.add(digest(label["cause"])[:12])
        expected = truth[entry["path"]]["expected"] if truth else None
        require(
            expected in (None, "clean", "bug") and not (expected == "clean" and causes),
            "Invalid control or contradictory grade",
        )
        observations.append(
            {
                "model": profile["model"],
                "worker": profile["worker"],
                "effort": profile["effort"],
                "job": row["job"],
                "repeat": row["repeat"],
                "sequence": row["sequence"],
                "verdict": result["verdict"],
                "metered": result["metered"],
                "expected": expected,
                "claims": states,
                "causes": sorted(causes),
                "seconds": m["seconds"],
                "tokens": m["tokens"],
                "nanoUsd": m.get("estimatedNanoUsd"),
                "cached": m.get("cached"),
                "status": m["status"],
                "fresh": m.get("inputTokens"),
                "write": m.get("cacheWriteTokens"),
                "output": m.get("outputTokens"),
            }
        )
    require(not decisions, "Extra labels")
    return observations


def summarize(rows):
    from statistics import median

    results = []
    groups = {}
    for row in rows:
        key = row["model"], row["effort"], row["worker"]
        groups.setdefault(key, []).append(row)
    for (model, effort, worker), group in sorted(groups.items()):
        unique = len({c for r in group for c in r["causes"]})
        amount = (
            sum(r["nanoUsd"] for r in group) / 1e9
            if all(r["metered"] and r["nanoUsd"] is not None for r in group)
            else None
        )
        times = [r["seconds"] for r in group]
        counts = {
            s: sum(r["claims"][s] for r in group)
            for s in ("confirmed", "dismissed", "open", "invalid")
        }
        decided = counts["confirmed"] + counts["dismissed"]
        results.append(
            {
                "model": model,
                "effort": effort,
                "worker": worker,
                "attempts": len(group),
                "claims": counts,
                "dismissedShare": counts["dismissed"] / decided if decided else None,
                "unique": unique,
                "uniquePerDollar": unique / amount if amount else None,
                "uniquePerWorkerHour": 3600 * unique / sum(times)
                if sum(times)
                else None,
                "estimatedUsd": amount,
                "tokens": sum(r["tokens"] for r in group),
                "unmetered": sum(not r["metered"] for r in group),
                "medianSeconds": median(times),
                "workerSeconds": round(sum(times), 3),
                "incomplete": sum(
                    r["verdict"] in ("incomplete", "interrupted") for r in group
                ),
                "uncertain": sum(r["verdict"] == "uncertain" for r in group),
                "faulty": sum(r["expected"] == "bug" for r in group),
                "detected": sum(
                    r["expected"] == "bug" and bool(r["causes"]) for r in group
                ),
                "working": sum(r["expected"] == "clean" for r in group),
                "cleared": sum(
                    r["expected"] == "clean" and r["verdict"] == "clean" for r in group
                ),
                "falseFlags": sum(
                    r["expected"] == "clean" and r["verdict"] == "bug" for r in group
                ),
            }
        )
    return results


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "audit", "blind", "score"))
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--config", action="append", type=Path, default=[])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--grades", type=Path)
    parser.add_argument(
        "--truth", type=Path, help="optional reference for the generated controls"
    )
    parser.add_argument(
        "--observations", type=Path, help="new file for anonymized review measurements"
    )
    parser.add_argument("--max-failures", type=int, default=3)
    parser.add_argument(
        "--module-target",
        action="append",
        help="compare direct packets with and without module evidence on these active paths",
    )
    parser.add_argument(
        "--module-targets",
        type=Path,
        help="JSON array of exact target paths for a context comparison",
    )
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed", type=int, default=9127)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--max-calls", type=int, default=36)
    parser.add_argument("--output-tokens", type=int, default=1700)
    parser.add_argument("--tokens", type=int, default=256000)
    parser.add_argument("--seconds", type=int, default=900)
    parser.add_argument("--starts-per-minute", type=int, default=90)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--allow-hosted", action="store_true")
    args = parser.parse_args()
    if args.module_targets:
        paths = json.loads(args.module_targets.read_text())
        if (
            args.module_target
            or not isinstance(paths, list)
            or not paths
            or not all(isinstance(p, str) and p for p in paths)
        ):
            parser.error("Supply one nonempty JSON array of target paths")
        args.module_target = paths
    if args.action != "run" and not args.output:
        parser.error("--output is required for this action")
    if args.action in ("score", "blind") and not args.grades:
        parser.error("--grades is required for this action")
    if args.action == "run":
        print(json.dumps(run(args), indent=2))
    else:
        plan, rows = audit(args.output, args.db)
        if args.action == "score":
            labels = json.loads(args.grades.read_text())
            truth = json.loads(args.truth.read_text()) if args.truth else None
            data = observations(plan, rows, labels, truth)
            if args.observations:
                with args.observations.open("x") as stream:
                    json.dump(data, stream)
            print(json.dumps(summarize(data), indent=2))
            return
        if args.action == "blind":
            items = [
                dict(c, state="open", cause="", evidence="")
                for r in rows
                for c in claims(plan, r)
            ]
            with args.grades.open("x") as stream:
                json.dump(sorted(items, key=lambda c: c["id"]), stream, indent=2)
        print(
            json.dumps(
                {
                    "receipts": len(rows),
                    "matchedBodies": 0 if "targets" in plan else len(rows) // 3,
                    "providerCalls": 0,
                }
            )
        )


if __name__ == "__main__":
    main()
