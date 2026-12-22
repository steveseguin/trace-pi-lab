"""Build and audit a local Findings Lab benchmark from historical functional fixes."""

import argparse
import csv
import hashlib
import json
import random
import subprocess
from contextlib import closing
from pathlib import Path

from lab.enterprise import catalog, lead_report, leads, nvidia, pricing, replay, sweep
from lab.v2.index import digest, require

PROFILES = {
    "luna": ("openai", "gpt-6-luna", "low"),
    "mini": ("openai", "gpt-4o-mini-2024-07-18", "default"),
    "mini41": ("openai", "gpt-4.1-mini-2025-04-14", "default"),
    "terra": ("openai", "gpt-6.1-terra", "low"),
    "inkling": ("nvidia", nvidia.INKLING[0], "low"),
}

# Written after the unassisted trial. Reuse the same description on both
# revisions, with neither the reproducer inputs nor the expected outputs.
# Leave TSV unchanged to check repeatability on the same request.
FACTS = {
    "jitter": "Native audio frame timestamps use microseconds. Ordinary clock jitter of up to 50 ms is tolerated. Larger capture discontinuities must be preserved.",
    "pending": "Import replaces the persisted socialStreamState. Until reload the outgoing renderer still has its old in-memory source list and can receive deferred save callbacks.",
    "choice": "The restream picker offers manual input and asynchronous live discovery in one modal. An actively edited manual choice has priority over automatic selection.",
    "callback": "For app commands a relay may send a delivery acknowledgement and a structured command result under the same request ID. Only a structured result completes the command.",
    "viewers": "The visible Facebook viewer badge uses localized digits and may abbreviate thousands or millions as K or M. The overlay consumes whole viewer counts.",
    "identity": "Leaderboard users are platform accounts. The type field names the platform. Names are unique only within a platform. The excerpt ends at row lookup.",
    "destination": "Each distinct stream destination should receive one publisher. RTMP uses port 1935 by default and RTMPS uses 443. The path identifies the stream.",
    "schedule": "Public discovery receives English schedule labels in UTC. The desktop runs on the user's machine in its local time zone.",
    "pause": "The stopwatch displays accumulated running time. Left click controls pause and resume. Right click controls reset and restart.",
    "scale": "The mixer uses a single video label. The input font size comes from video dimensions. The labelsize preference is a percentage of that base size.",
    "channels": "The same open media channel can deliver successive Opus configurations. The decoder and recording metadata must follow the current stream format.",
    "position": "The relay route is session/action/target/value. Commands can have a value without a target. The protocol uses a literal null placeholder for skipped slots.",
    "relay": "The relay reports command delivery separately from HTTP transport. Legacy text statuses failed, timeout and special indicate unsuccessful delivery.",
    "dial": "A dial click toggles playback. Turning adjusts time, with a larger step while held. A held turn is a single gesture comprising down, rotation and release.",
}


def write(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
        file.write("\n")


def assigned_region(body, row):
    """Keep only the production partition containing the historical citation."""
    # The Node probes use LF-delimited Git line numbers. Refuse ambiguous
    # long lines or a different newline interpretation in the sweep.
    lines = body.removesuffix("\n").split("\n")
    require(body.splitlines() == lines, "Ambiguous source line endings")
    excerpt = "\n\n".join("\n".join(lines[a - 1 : b]) for a, b in row["ranges"]) + "\n"
    require(excerpt == row["source"], "Historical excerpt drift")
    windows = [r for r in sweep.ranges(body) if r[2] <= row["line"] <= r[3]]
    require(len(windows) == 1, "Ambiguous or missing target region")
    lo, hi, first, last = windows[0]
    region = body[lo:hi]
    require(
        region.splitlines() == lines[first - 1 : last], "Region cuts through a line"
    )
    return region, [first, last]


def prepare(root, output, prior=None, facts=False, holdout=False, regions=False):
    root = root.resolve()
    output = output.resolve()
    require(
        not (regions and prior), "Region comparisons only support the historical probes"
    )
    runner = Path(__file__).with_name("ninja_history.mjs")
    rows = json.loads(
        subprocess.check_output(
            ["node", runner, root] + (["--holdout"] if holdout else [])
        )
    )
    require(len(rows) == (8 if holdout else 24), "Unexpected pair count")
    output.mkdir(parents=True, mode=0o700)
    repos = {}
    truth = {}
    statements = []
    findings = []

    def save(repo, path, revision, body):
        meta = repos.setdefault(
            repo, {"paths": [], "hashes": {}, "revision": revision, "active": True}
        )
        require(meta["revision"] == revision, "Mixed revisions")
        target = output / repo / path
        sha = hashlib.sha256(body).hexdigest()
        if path in meta["hashes"]:
            require(meta["hashes"][path] == sha, "Source collision")
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        meta["hashes"][path] = sha
        meta["paths"].append(path)

    for r in rows:
        # Opaque paths mask both time order and defect names. Keep original
        # locations and outcomes in the offline key, outside indexed sources.
        alias = "case-" + digest([r["path"], r["revision"]])[:10]
        ext = ".ts" if r["path"].endswith(".ts") else ".js"
        path = "unit" + ext
        start = r["ranges"][0][0]
        if regions:
            body = (
                subprocess.check_output(
                    [
                        "git",
                        "--no-replace-objects",
                        "-C",
                        root / r["repo"],
                        "show",
                        r["revision"] + ":" + r["path"],
                    ]
                )
                .decode()
                .replace("\r\n", "\n")
            )
            r["source"], r["region"] = assigned_region(body, r)
            start = r["region"][0]
        save(alias, path, r["revision"], r.pop("source").encode())
        ref = digest([alias, r["cause"]])[:12]
        truth[ref] = r
        if facts and r["cause"] in FACTS:
            fact = FACTS[r["cause"]]
            if regions:
                fact = fact.removesuffix(" The excerpt ends at row lookup.")
            statements.append(
                {
                    "kind": "journey",
                    "path": alias + "/" + path,
                    "line": 1,
                    "minutes": 1,
                    "statement": fact,
                }
            )
        findings.append(
            {
                "id": ref,
                "path": alias + "/" + path,
                "revision": r["revision"],
                "line": r["line"] - start + 1,
                "description": r["claim"],
            }
        )
    if prior:
        # Optional original scanner rows. Preserve row IDs, source and claims.
        # Only copy exact, fully pinned Git blobs, never the working tree.
        existing = json.loads(prior.read_text())
        require(isinstance(existing, list), "Supply a JSON array of prior reports")
        external = set()
        for pos, row in enumerate(existing, 1):
            item = leads.normalize(row, pos)
            require(
                item["reference"] not in truth and item["reference"] not in external,
                "Use unique external IDs for benchmark comparisons",
            )
            external.add(item["reference"])
            require("/" in item["path"], "Prior report needs a repo-qualified file")
            repo, path = item["path"].split("/", 1)
            rev = item["revision"]
            meta = {"paths": [path], "revision": rev, "active": True}
            catalog.validate({"repos": {repo: meta}})
            require(
                (root / repo).resolve() == root / repo, "Invalid repository location"
            )
            body = subprocess.check_output(
                [
                    "git",
                    "--no-replace-objects",
                    "-C",
                    root / repo,
                    "show",
                    rev + ":" + path,
                ]
            )
            save(repo, path, rev, body)
            findings.append(row)
    random.Random(4139).shuffle(findings)
    write(output / "oracle.json", truth)
    write(output / "findings.json", findings)
    configs = {}
    for label, (provider, model, effort) in PROFILES.items():
        config = {
            "root": str(output),
            "repos": repos,
            "deployment": "Isolated historical excerpts",
            "profile": {"provider": provider, "model": model, "effort": effort},
        }
        if facts:
            config.update(factEvidence=1, facts=statements)
        configs[label] = config
        write(output / (label + ".json"), config)
    with closing(catalog.connect(output / "study.sqlite")) as db:
        catalog.refresh(db, output, configs["luna"])
        info = leads.ingest(db, name="findings.json", text=json.dumps(findings))
        require(
            info["mapping"] == {"pinned": len(findings)},
            "Expected every finding to match a unique pinned case",
        )
        batch = info["batch"]
        for item in leads.load(db, batch)["items"]:
            key = item["occurrences"][0]["reference"]
            if key not in truth:
                continue
            r = truth[key]
            note = f"Node probe on {r['repo']}/{r['path']} at {r['revision'][:10]} line {r['line']}. "
            note += (
                "Expected "
                + json.dumps(r["expected"])
                + ", observed "
                + json.dumps(r["observed"])
                + "."
            )
            lead_report.grade(
                db,
                batch=batch,
                issue=item["id"],
                version=0,
                status=r["status"],
                cause=r["cause"],
                note=note,
            )
        sweep.setup(db, catalog.pin(db)[0], False, "behavior")
        return audit(db)


def audit(db):
    """Make sure a source packet never sees its partner, reports or grades."""
    cohort = leads.load(db)
    gen = cohort["generation"]
    plan = sweep.plan_id(gen, False, "behavior")
    paths = {i["path"] for i in cohort["items"]}
    expected = {}
    for item in cohort["items"]:
        for mode in ("blind", "verify"):
            job = replay.assignment(item, mode, plan, 1, 0, "", 0)
            prompt = replay.Replay(cohort["scope"], [], mode).render(db, gen, job)
            require(
                not any(other in prompt for other in paths - {item["path"]}),
                "Cross-case evidence on " + item["path"],
            )
            if mode == "blind":
                require(
                    item["claim"] not in prompt and "Report data " not in prompt,
                    "Claim leaked into blind review",
                )
            expected[job["task"]] = (mode, digest(prompt))
    count = tokens = nano = priced = unmetered = 0
    for row in db.execute("select * from lead_calls where scope=?", (cohort["scope"],)):
        require(expected[row["task"]] == (row["mode"], row["prompt"]), "Prompt drift")
        result = json.loads(row["result"])
        require(not row["reused"] and row["attempt"] == 1, "Unexpected retry or reuse")
        require(
            result.get("metered") is True
            or (result.get("metered") is False and result["verdict"] == "incomplete"),
            "Unmetered answers cannot be scored",
        )
        metrics = result["metrics"]
        profile = json.loads(row["profile"])
        require(
            metrics.get("worker", "pi") == profile.get("worker", "pi"),
            "Worker mismatch",
        )
        count += 1
        if not result["metered"]:
            unmetered += 1
            continue
        tokens += metrics["tokens"]
        price = pricing.recorded(profile, metrics)
        if price is not None:
            nano += price
            priced += 1
    return {
        "reports": len(cohort["items"]),
        "packets": len(expected),
        "audited": count,
        "tokens": None if unmetered else tokens,
        "measuredTokens": tokens,
        "unmetered": unmetered,
        "priced": priced,
        "nanoUsd": nano if priced == count else None,
    }


def masked(db):
    """One independent comparison per claim and blind flag, without reviewer identity."""
    cohort = leads.load(db)
    entries = {}
    for item in cohort["items"]:
        task = item["blind"]
        for receipt, prompt, raw in db.execute(
            "select id,prompt,result from lead_calls where task=? and mode='blind'",
            (task,),
        ):
            result = json.loads(raw)
            if result["verdict"] != "bug":
                continue
            token = digest([item["id"], receipt, prompt, raw])
            entries[token] = (
                item["id"],
                str(receipt),
                {
                    "key": token,
                    "claim": item["claim"],
                    "findings": result["findings"],
                    "match": "",
                },
            )
    return entries


def bind(db, decisions):
    """Only accept the exact set exported from these calls, with no model votes as labels."""
    rows = masked(db)
    require(
        len(decisions) == len(rows) and {r["key"] for r in decisions} == set(rows),
        "Missing, duplicate or stale match keys",
    )
    by_issue = {}
    for row in decisions:
        issue, receipt, original = rows[row["key"]]
        match = row["match"]
        require(
            match in ("same", "different", "") and row == dict(original, match=match),
            "Only change match to same, different or empty",
        )
        if match:
            by_issue.setdefault(issue, {})[receipt] = match
    batch = leads.load(db)["batch"]
    for issue, votes in by_issue.items():
        grade = lead_report.detail(db, batch, issue)["grade"]
        previous = grade.get("matches", {})
        require(
            all(previous.get(k, v) == v for k, v in votes.items()),
            "An existing match differs. Inspect the case first.",
        )
        if previous != previous | votes:
            lead_report.grade(
                db,
                batch=batch,
                issue=issue,
                version=grade["version"],
                status=grade["status"],
                cause=grade.get("cause", ""),
                severity=grade.get("severity", ""),
                note=grade.get("note", ""),
                matches=previous | votes,
            )
    return {"matches": sum(len(v) for v in by_issue.values()), "flags": len(rows)}


def measurements(db, truth, arm, *, usage=False):
    """Only opaque identifiers, decisions and meters leave the workspace."""
    audit(db)
    panel = leads.load(db)
    source = {i["id"]: i for i in panel["items"]}
    report = lead_report.report(db, full=True)
    calls = {
        (r["task"], r["profile"]): r
        for r in db.execute("select * from lead_calls where scope=?", (panel["scope"],))
    }
    # Never export a raw external identifier, path, claim or piece of code.
    extra = {
        item["reference"] for item in report["items"] if item["reference"] not in truth
    }
    aliases = {ref: "archive" + str(i) for i, ref in enumerate(sorted(extra), 1)}
    recorded = {}
    rows = []
    for i in report["items"]:
        target = truth.get(i["reference"])
        case = target["cause"] if target else aliases[i["reference"]]
        require(case in {*FACTS, "zero", "return", *aliases.values()}, "Unknown case")
        require(i["status"] in ("confirmed", "rejected"), "Unresolved ground truth")
        if target:
            require(target["status"] == i["status"], "Historical decision changed")
        for score, outcome in zip(report["scores"], i["labels"], strict=True):
            require(outcome and outcome != "check match", "Missing answer or match")
            profile = score["profile"]
            # Findings Lab normalizes implicit Pi profiles for display. Use the
            # original serialized label to look up their immutable receipt.
            label = dict(profile)
            if label["worker"] == "pi":
                label.pop("worker")
            else:
                require(label["worker"] == "direct", "Unknown review worker")
            key = profile["provider"], profile["model"], profile.get("effort")
            name = next((k for k, v in PROFILES.items() if v == key), None)
            require(name is not None, "Unknown historical review profile")
            model = name + ("-pi" if profile["worker"] == "pi" else "")
            task = leads.task(source[i["id"]], score["mode"])
            row = calls[task, json.dumps(label, sort_keys=True)]
            result = json.loads(row["result"])
            metrics = result["metrics"]
            metered = result["metered"]
            number = recorded.setdefault(row["id"], len(recorded) + 1)
            rows.append(
                {
                    "arm": arm,
                    "model": model,
                    "mode": score["mode"],
                    "case": case,
                    "status": i["status"],
                    "answer": outcome,
                    "call": number,
                    "tokens": metrics["tokens"] if metered else None,
                    "nanoUsd": pricing.recorded(profile, metrics) if metered else None,
                    "seconds": metrics["seconds"],
                    **(
                        {
                            "worker": profile["worker"],
                            "provider": profile["provider"],
                            "transport": metrics["status"],
                            "emptyAnswer": int(metrics.get("format") == "empty"),
                            "metered": int(metered),
                            "outputCap": metrics.get("budget", {}).get("output"),
                            "contextLimitHits": metrics.get("contextLimitHits"),
                            "compactions": metrics.get("compactions"),
                            **{
                                k: metrics.get(k) if metered else None
                                for k in (
                                    "inputTokens",
                                    "cached",
                                    "cacheWriteTokens",
                                    "outputTokens",
                                    "reasoningTokens",
                                )
                            },
                        }
                        if usage
                        else {}
                    ),
                }
            )
    require(
        len(recorded) == len(calls) and len(recorded) > 0, "Unexpected calls in ledger"
    )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["prepare", "audit", "blind", "score", "export"]
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("--repos", type=Path)
    parser.add_argument(
        "--holdout", action="store_true", help="use the four later pairs"
    )
    parser.add_argument("--prior", type=Path)
    parser.add_argument(
        "--regions",
        action="store_true",
        help="index the normal sweep region at each citation instead of a selected excerpt",
    )
    parser.add_argument(
        "--facts",
        action="store_true",
        help="include retrospective descriptions on ten pairs",
    )
    parser.add_argument("--grades", type=Path)
    parser.add_argument("--csv", type=Path)
    parser.add_argument(
        "--usage",
        action="store_true",
        help="include worker and detailed token meters in the CSV",
    )
    args = parser.parse_args()
    if args.action == "prepare":
        require(args.repos, "Pass --repos with the directory of Ninja checkouts")
        print(
            prepare(
                args.repos,
                args.output,
                args.prior,
                args.facts,
                args.holdout,
                args.regions,
            )
        )
    else:
        path = args.output / "study.sqlite"
        require(path.is_file(), "Study not found")
        with closing(catalog.connect(path)) as db:
            print(audit(db))
            if args.action == "export":
                require(args.csv, "Choose a new --csv filename")
                truth = json.loads((args.output / "oracle.json").read_text())
                arm = "facts" if catalog.pin(db)[1].get("factEvidence") else "source"
                if any("region" in r for r in truth.values()):
                    arm = "regions-" + arm
                rows = measurements(db, truth, arm, usage=args.usage)
                with args.csv.open("x", newline="") as file:
                    writer = csv.DictWriter(
                        file, fieldnames=rows[0].keys(), lineterminator="\n"
                    )
                    writer.writeheader()
                    writer.writerows(rows)
            if args.action == "blind":
                require(args.grades, "Choose a new private --grades file")
                write(args.grades, [r for _, (_, _, r) in sorted(masked(db).items())])
            if args.action == "score":
                require(args.grades, "Supply the annotated --grades file")
                print(bind(db, json.loads(args.grades.read_text())))
                print(json.dumps(lead_report.report(db)["scores"], indent=2))


if __name__ == "__main__":
    main()
