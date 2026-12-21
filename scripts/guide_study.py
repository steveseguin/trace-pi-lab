"""Compare paired connected reviews with and without approved application notes."""

import argparse
import hashlib
import json
import os
import random
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from lab import engine
from lab.enterprise import catalog, doc_notes, replay, sweep
from lab.v2.index import digest, require


def prepare(db, gen, profiles, limit, repeats, seed, output_tokens):
    require(
        1 <= limit <= 1000 and 1 <= repeats <= 20,
        "Choose 1–1000 regions and 1–20 repetitions.",
    )
    plan = sweep.setup(db, gen, review_pass="connected")
    # Historical follow-ups and note decisions must never leak into the baseline.
    rng = random.Random(seed)
    regions = []
    for row in db.execute(
        """select j.* from sweep_jobs j join files f on j.path=f.path
          where f.gen=? and f.active is not 0 and j.plan=? order by j.job""",
        (gen, plan),
    ):
        job = dict(row)
        suffix = doc_notes.supplement(db, gen, job, False, True, output_tokens)
        if suffix:
            regions.append((job, suffix))
    rng.shuffle(regions)
    require(regions, "Approve at least one note on an active source region first.")
    packets = {}
    for job, suffix in sorted(regions[:limit], key=lambda pair: pair[0]["job"]):
        prompt = sweep.render(db, gen, job, fresh=True)
        packets[job["job"]] = (job, prompt, prompt + suffix)
    jobs = []
    for repeat in range(1, repeats + 1):
        # Counterbalance which condition starts first within each model.
        pairs = []
        for arm in range(len(profiles)):
            order = list(packets)
            rng.shuffle(order)
            for i, number in enumerate(order):
                pairs.append((arm, number, (i + arm + repeat) % 2))
        rng.shuffle(pairs)
        for arm, number, first in pairs:
            for condition in (first, 1 - first):
                job = packets[number][0]
                jobs.append(
                    dict(
                        job,
                        arm=arm,
                        repeat=repeat,
                        guide=bool(condition),
                        sequence=len(jobs) + 1,
                    )
                )
    return packets, jobs, len(regions)


class Study:
    validate = staticmethod(sweep.validate)

    def __init__(self, folder, profiles, packets):
        self.folder = folder
        self.profiles = profiles
        self.packets = packets

    def render(self, db, gen, job):
        return self.packets[job["job"]][1 + int(job["guide"])]

    def save(self, db, job, prompt, result, begin=False):
        # Keep the reservation on disk even if a worker exits without a meter.
        path = self.folder / f'{job["sequence"]:06}.json'
        receipt = {
            key: job[key] for key in ("sequence", "arm", "job", "guide", "repeat")
        }
        receipt.update(prompt=digest(prompt), result=result)
        if begin:
            with path.open("x") as stream:
                json.dump(receipt, stream)
        else:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(receipt))
            tmp.replace(path)


@contextmanager
def snapshot(path):
    # Pi admissions and queue preparation must stay out of the scored workspace.
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as original, closing(catalog.connect(":memory:")) as db:
        original.backup(db)
        yield db


def run(args, trial=engine.trial):
    with snapshot(args.db) as db:
        gen, manifest = catalog.pin(db)
        profiles = replay.profiles_for(
            manifest, [json.loads(path.read_text()) for path in args.config]
        )
        packets, jobs, eligible = prepare(
            db, gen, profiles, args.limit, args.repeats, args.seed, args.output_tokens
        )
        info = dict(
            generation=gen,
            profiles=profiles,
            seed=args.seed,
            repeats=args.repeats,
            outputTokens=args.output_tokens,
            eligible=eligible,
            regions=len(packets),
            calls=len(jobs),
        )
        if not args.live:
            return info
        require(
            len(jobs) <= args.max_calls,
            "Study exceeds --max-calls. Reduce the sample or repetitions.",
        )
        require(
            args.output is not None,
            "Supply a new private --output directory for the study.",
        )
        require(
            1 <= args.workers <= 32 and args.tokens >= args.workers * sweep.RESERVE,
            "Reserve 64,000 tokens per worker.",
        )
        args.output.mkdir(parents=True, mode=0o700, exist_ok=False)
        entries = {
            str(k): dict(
                path=j["path"],
                first=j["first"],
                last=j["last"],
                lo=j["lo"],
                hi=j["hi"],
                plain=digest(base),
                guide=digest(extended),
            )
            for k, (j, base, extended) in packets.items()
        }
        (args.output / "plan.json").write_text(
            json.dumps(dict(info, packets=entries), indent=2)
        )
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
            trial=trial,
            schedule=jobs,
            output_tokens=args.output_tokens,
            replay=Study(args.output, profiles, packets),
            guard=sweep.RunGuard(args.starts_per_minute, 3),
        )
        (args.output / "batch.json").write_text(json.dumps(batch, indent=2))
        return dict(info, batch=batch)


def read_study(folder):
    plan = json.loads((folder / "plan.json").read_text())
    require(
        plan["calls"]
        == 2 * len(plan["profiles"]) * len(plan["packets"]) * plan["repeats"],
        "Invalid study size.",
    )
    rows = []
    seen = set()
    for path in sorted(folder.glob("[0-9]*.json")):
        row = json.loads(path.read_text())
        region = plan["packets"][str(row["job"])]
        key = (row["arm"], row["repeat"], row["job"], row["guide"])
        require(
            key not in seen
            and 0 <= row["arm"] < len(plan["profiles"])
            and 1 <= row["repeat"] <= plan["repeats"]
            and type(row["guide"]) is bool,
            "Unexpected or duplicate review.",
        )
        require(
            row["sequence"] == len(rows) + 1
            and row["prompt"] == region["guide" if row["guide"] else "plain"]
            and region["plain"] != region["guide"],
            "Receipt or paired prompt mismatch.",
        )
        seen.add(key)
        rows.append(row)
    return plan, rows


def audit(folder, path):
    """Verify selection, order and both the stored and transport-level hashes."""
    plan, rows = read_study(folder)
    with snapshot(path) as db:
        gen, _ = catalog.pin(db)
        require(gen == plan["generation"], "Select the original inventory.")
        packets, jobs, eligible = prepare(
            db,
            gen,
            plan["profiles"],
            plan["regions"],
            plan["repeats"],
            plan["seed"],
            plan["outputTokens"],
        )
        require(
            eligible == plan["eligible"] and len(jobs) == plan["calls"],
            "Approved region selection changed.",
        )
        for number, (job, base, extended) in packets.items():
            region = plan["packets"][str(number)]
            require(
                all(region[k] == job[k] for k in ("path", "first", "last", "lo", "hi"))
                and region["plain"] == digest(base)
                and region["guide"] == digest(extended),
                "Paired prompt changed.",
            )
        sent = 0
        for r, j in zip(rows, jobs):
            require(
                all(
                    r[k] == j[k] for k in ("sequence", "arm", "repeat", "job", "guide")
                ),
                "Changed assignment.",
            )
            metrics = r["result"].get("metrics", {})
            if "promptHash" in metrics:
                prompt = packets[j["job"]][1 + int(j["guide"])]
                require(
                    hashlib.sha256(prompt.encode()).hexdigest()
                    == metrics["promptHash"],
                    "Worker received a different prompt.",
                )
                sent += 1
    return dict(
        planned=plan["calls"], receipts=len(rows), workerHashes=sent, providerCalls=0
    )


def claims(plan, row):
    for i, finding in enumerate(row["result"].get("findings", [])):
        identity = digest([row["sequence"], row["prompt"], i, finding])[:12]
        item = dict(finding)
        item.pop("state", None)
        yield dict(id=identity, path=plan["packets"][str(row["job"])]["path"], **item)


def blind(folder, output):
    plan, rows = read_study(folder)
    if len(rows) != plan["calls"]:
        require(
            (folder / "batch.json").exists()
            and json.loads((folder / "batch.json").read_text())["attempted"]
            == len(rows),
            "Wait for all calls before exporting claims.",
        )
    items = [
        dict(c, state="open", cause="", evidence="")
        for r in rows
        for c in claims(plan, r)
    ]
    with output.open("x") as stream:
        json.dump(sorted(items, key=lambda c: c["id"]), stream, indent=2)
    return dict(claims=len(items), file=str(output))


def score(folder, grades):
    from statistics import median
    from lab.enterprise import pricing

    plan, rows = read_study(folder)
    labels = json.loads(grades.read_text())
    decisions = {d["id"]: d for d in labels}
    require(len(labels) == len(decisions), "Repeated claim label.")
    paired = {(r["arm"], r["repeat"], r["job"], r["guide"]) for r in rows}
    results = []
    for arm, profile in enumerate(plan["profiles"]):
        for guided in (False, True):
            selected = [r for r in rows if r["arm"] == arm and r["guide"] == guided]
            counts = dict(confirmed=0, dismissed=0, open=0, invalid=0)
            causes = set()
            times = []
            tokens = amount = priced = unmetered = 0
            clean = flagged = uncertain = matched = 0
            for r in selected:
                matched += int((arm, r["repeat"], r["job"], not guided) in paired)
                result = r["result"]
                metrics = result.get("metrics", {})
                if "seconds" in metrics:
                    times.append(metrics["seconds"])
                unmetered += int(not result.get("metered"))
                tokens += metrics.get("tokens", 0)
                cost = (
                    pricing.recorded(profile, metrics)
                    if result.get("metered")
                    else None
                )
                if cost is not None:
                    amount += cost
                    priced += 1
                clean += int(result["verdict"] == "clean")
                flagged += int(result["verdict"] == "bug")
                uncertain += int(result["verdict"] == "uncertain")
                for item in claims(plan, r):
                    decision = decisions.pop(item["id"], None)
                    require(
                        decision and all(decision.get(k) == v for k, v in item.items()),
                        "Missing or altered claim.",
                    )
                    state = decision["state"]
                    require(
                        state in counts,
                        "Expected confirmed, dismissed, invalid or open.",
                    )
                    if state != "open":
                        require(
                            decision["evidence"].strip(), "Record independent evidence."
                        )
                    counts[state] += 1
                    if state == "confirmed":
                        cause = decision["cause"].strip()
                        require(cause, "Group confirmed claims by a stable cause ID.")
                        causes.add(cause)
            reviewed = counts["confirmed"] + counts["dismissed"]
            full_cost = priced == len(selected) and amount > 0
            results.append(
                dict(
                    profile=profile,
                    guide=guided,
                    attempts=len(selected),
                    paired=matched,
                    clean=clean,
                    flagged=flagged,
                    uncertain=uncertain,
                    incomplete=len(selected) - clean - flagged - uncertain,
                    claims=counts,
                    uniqueCauses=sorted(causes),
                    dismissedShare=counts["dismissed"] / reviewed if reviewed else None,
                    meteredTokens=tokens,
                    unmetered=unmetered,
                    priced=priced,
                    estimatedUsd=amount / 1e9 if priced else None,
                    uniquePerDollar=(
                        len(causes) * 1e9 / amount
                        if full_cost
                        and len(selected) == matched
                        and len(rows) == plan["calls"]
                        else None
                    ),
                    medianSeconds=median(times) if times else None,
                )
            )
    require(not decisions, "Labels include unknown claims.")
    return dict(planned=plan["calls"], attempts=len(rows), rows=results)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    launch = sub.add_parser("run")
    launch.add_argument("--db", required=True, type=Path)
    launch.add_argument("--config", type=Path, action="append", default=[])
    launch.add_argument("--output", type=Path)
    launch.add_argument("--live", action="store_true")
    launch.add_argument("--allow-hosted", action="store_true")
    for name, default in [
        ("limit", 6),
        ("repeats", 1),
        ("seed", 40721),
        ("max-calls", 12),
        ("workers", 1),
        ("tokens", 256000),
        ("output-tokens", 1700),
        ("seconds", 300),
        ("starts-per-minute", 0),
    ]:
        launch.add_argument("--" + name, type=int, default=default)
    verify = sub.add_parser("audit")
    verify.add_argument("--db", type=Path, required=True)
    verify.add_argument("--folder", type=Path, required=True)
    for name in ("blind", "score"):
        command = sub.add_parser(name)
        command.add_argument("--folder", type=Path, required=True)
        command.add_argument(
            "--output" if name == "blind" else "--grades", type=Path, required=True
        )
    args = parser.parse_args()
    try:
        if args.command == "run":
            result = run(args)
        elif args.command == "audit":
            result = audit(args.folder, args.db)
        elif args.command == "blind":
            result = blind(args.folder, args.output)
        else:
            result = score(args.folder, args.grades)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
