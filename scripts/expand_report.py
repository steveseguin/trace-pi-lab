"""Audit the sealed result ledgers and recompute scores, including failed attempts."""

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path

from lab.enterprise import challenge, sweep
from lab.enterprise.catalog import connect, pin
from lab.v2.index import require
from scripts.expand_public import OUT, ROOT
from scripts.pass_report import KEYS, load, read_rows, select, usage, write, write_csv

OLD = Path("results/passes")


def ledger(name, collect):
    path = OUT / f"{name}-receipts.jsonl.gz"
    if collect:
        data = (ROOT / name / "attempts.jsonl").read_bytes()
        path.write_bytes(gzip.compress(data, mtime=0))
    return gzip.decompress(path.read_bytes())


def counterchecks(name, collect):
    plan = load(OUT / f"{name}-plan.json")
    # Challenge packets have one ordered response per claim instead of source citations.
    tagged = dict(plan, items=[dict(x, case=True) for x in plan["items"]])
    rows = read_rows(tagged, ledger(name, collect))
    decisions = {}
    num = 2 if name == "check" else 1
    for r in select(rows, False):
        meta = plan["items"][r["item"] - 1]
        reply = r["result"]
        valid = challenge.validate(reply, meta)
        require(valid["verdict"] == reply["verdict"], "bad countercheck")
        claims = json.loads(meta["claims"])["findings"]
        for i, claim in enumerate(claims, 1):
            vote = (
                valid["checks"][i - 1]["verdict"] if "checks" in valid else "incomplete"
            )
            decisions[f"{meta['source']}.{num}.{i}"] = (claim, vote)
    return decisions, usage(rows)


def measure(kind, collect, with_check=True):
    plan = load(OUT / f"{kind}-plan.json")
    rows = read_rows(plan, ledger(kind, collect))
    grades = load(OUT / f"{kind}-review.json")
    targets = set(grades["matches"])
    exact = set(grades.get("exact", []))
    historical = kind in ("history", "relations")
    changes = (
        load((OUT if kind == "history" else OLD) / "changed-lines.json")
        if historical
        else {}
    )
    require(exact <= targets <= set(grades["reviewed"]), "missing grades")
    checks = {}
    result = {"usage": usage(rows), "model": plan["model"]}
    if not historical and with_check:
        checks, result["countercheckUsage"] = counterchecks(
            "check" if kind == "contracts" else "nemotron-check", collect
        )
    final = select(rows, False)
    names = {c["id"]: c["name"] for c in plan["cells"]}
    cases = {m["project"] + m["number"] for m in plan["items"]}
    require(len(cases) == (len(changes) if historical else 16), "case count")
    old_hits = set()
    if kind == "relations":
        with (OLD / "historical-scores.csv").open() as f:
            old_hits = {
                r["case"]
                for r in csv.DictReader(f)
                if any(r["recovered-" + k] == "1" for k in ("low", "medium", "high"))
            }

    def meta(r):
        return plan["items"][r["item"] - 1]

    def case(r):
        m = meta(r)
        return m["project"] + m["number"]

    def claims(r):
        for j, f in enumerate(r["result"].get("findings", []), 1):
            yield f"{r['item']}.{r['pass']}.{j}", f

    def aggregate(batch, filtered=False):
        hits = set()
        exact_cases = set()
        controls = set()
        wrong = set()
        flagged = set()
        open_controls = set()
        for r in batch:
            k = case(r)
            faulty = meta(r)["state"] == "buggy"
            if not faulty and r["result"]["verdict"] not in sweep.DONE:
                open_controls.add(k)
            for fid, _ in claims(r):
                if filtered and checks[fid][1] != "bug":
                    if not faulty and checks[fid][1] != "clean":
                        open_controls.add(k)
                    continue
                if faulty:
                    flagged.add(k)
                    if fid in targets:
                        hits.add(k)
                    if fid in exact:
                        exact_cases.add(k)
                else:
                    controls.add(k)
                    if fid in targets:
                        wrong.add(k)
        scores = {
            "states": dict(Counter(r["result"]["verdict"] for r in batch)),
            "hits": sorted(hits),
            "n": len(hits),
            "missed": sorted(cases - hits),
            "flaggedFaulty": len(flagged),
            "alertedControls": sorted(controls),
            "allClearControls": len(cases - controls - open_controls),
            "openControlsWithoutAlert": sorted(open_controls - controls),
            "sameTargetOnControl": sorted(wrong),
        }
        if not historical:
            scores["exact"] = sorted(exact_cases)
        if old_hits:
            scores["new"] = sorted(hits - old_hits)
        return scores

    audited = set()
    tested = set()
    export = []
    for r in final:
        m = meta(r)
        for fid, f in claims(r):
            distance = (
                min(abs(f["line"] - x) for x in changes[case(r)][m["state"]])
                if historical
                else None
            )
            if not historical or distance <= 3:
                audited.add(fid)
            if checks and names[r["pass"]] == "connected":
                tested.add(fid)
                require(checks[fid][0] == f, "claim changed")
            export.append(
                {
                    "id": fid,
                    "case": case(r),
                    "state": m["state"],
                    "pass": names[r["pass"]],
                    "scope": "link" if m.get("links") else "source",
                    "attempt": r["attempt"],
                    "path": m.get("path", ""),
                    "distance": distance,
                    "grade": (
                        "exact"
                        if fid in exact
                        else "match"
                        if fid in targets
                        else "other"
                        if fid in audited
                        else "outside"
                    ),
                    "challenge": checks.get(fid, (None, ""))[1],
                    **{k: v for k, v in f.items() if k != "state"},
                }
            )
    require(audited == set(grades["reviewed"]), "grading inventory changed")
    require(tested == checks.keys(), "challenge inventory changed")
    write_csv(OUT / f"{kind}-findings.csv", export)
    result["claims"] = len(export)
    result["counterchecks"] = dict(Counter(v for _, v in checks.values()))
    for title, subset in [("primary", select(rows, True)), ("recovered", final)]:
        out = {"union": aggregate(subset)}
        for p, name in names.items():
            batch = [r for r in subset if r["pass"] == p]
            out[name] = aggregate(batch)
            out[name]["tokens"] = sum(
                r["result"].get("metrics", {}).get("tokens", 0)
                for r in rows
                if r["pass"] == p and (title == "recovered" or r["attempt"] == 1)
            )
            if not historical:
                for edge in [False, True]:
                    out[name]["links" if edge else "source"] = aggregate(
                        [r for r in batch if meta(r)["links"] == edge]
                    )
            if checks and name == "connected" and title == "recovered":
                out["supported"] = aggregate(batch, True)
        result[title] = out
    return result


def merge():
    """Combine independent worker ledgers only after matching the source and every job."""
    db = connect(ROOT / "merged.sqlite")
    base = connect(ROOT / "study.sqlite")
    base.backup(db)
    base.close()
    gen = pin(db)[0]
    require(gen == load(OUT / "source.json")["generation"], "wrong source")
    for name in ["connected", "behavior"]:
        db.execute("attach database ? as imported", (str(ROOT / f"{name}.sqlite"),))
        for links in (False, True):
            plan = sweep.setup(db, gen, links, name)
            with db:
                originals = (
                    "select job,path,lo,hi,first,last from {}sweep_jobs where plan=?"
                )
                a = originals.format("")
                b = originals.format("imported.")
                for other in (a + " except " + b, b + " except " + a):
                    require(
                        not db.execute(other, (plan, plan)).fetchone(),
                        "partition changed",
                    )
                for table in ["sweep_jobs", "sweep_results"]:
                    db.execute(
                        f"insert or replace into {table} select * from imported.{table} where plan=?",
                        (plan,),
                    )
        db.execute("detach database imported")
    records = []
    checks = []
    for links in (False, True):
        for name in sweep.PASSES:
            label = name + ("-links" if links else "")
            report = sweep.apply(db, "audit", None, 1, False, 0, links, name)
            file = label + "-checked" if name == "general" else label
            require(report == load(OUT / f"{file}.json"), "different audit " + label)
            for job, attempt, prompt, body in db.execute(
                "select job,attempt,prompt,result from sweep_checks where plan=? order by job,attempt",
                (report["plan"],),
            ):
                checks.append(
                    {
                        "queue": label,
                        "job": job,
                        "attempt": attempt,
                        "prompt": prompt,
                        "result": json.loads(body),
                    }
                )
            require(
                not ({"pending", "interrupted"} & report["states"].keys()),
                "unstarted work",
            )
            for job, path, first, last, attempt, prompt, body in db.execute(
                """select job,path,first,last,attempt,prompt,result
            from sweep_results join sweep_jobs using(plan,job) where plan=? order by job,attempt""",
                (report["plan"],),
            ):
                records.append(
                    {
                        "queue": label,
                        "job": job,
                        "path": path,
                        "first": first,
                        "last": last,
                        "attempt": attempt,
                        "prompt": prompt,
                        "result": json.loads(body),
                    }
                )
        write(
            OUT / ("compare-links.json" if links else "compare-source.json"),
            sweep.compare(db, gen, links, 0, 5000),
        )
    db.close()
    (OUT / "public-checks-receipts.jsonl.gz").write_bytes(
        gzip.compress(b"".join(json.dumps(r).encode() + b"\n" for r in checks), mtime=0)
    )
    (OUT / "public-receipts.jsonl.gz").write_bytes(
        gzip.compress(
            b"".join(json.dumps(r).encode() + b"\n" for r in records), mtime=0
        )
    )


def public():
    data = [json.loads(r) for r in ledger("public", False).splitlines()]
    attempts = {}
    for r in data:
        key = (r["queue"], r["job"])
        require(r["attempt"] == attempts.get(key, 0) + 1, "attempt sequence")
        attempts[key] = r["attempt"]
        m = r["result"].get("metrics", {})
        require(
            sum(m.get(k, 0) for k in KEYS) == m.get("tokens", 0), "token accounting"
        )
        if r["result"]["verdict"] in (*sweep.DONE, "uncertain"):
            require(
                sweep.validate(r["result"], r)["verdict"] == r["result"]["verdict"],
                "response changed",
            )
    queues = {name + suffix for name in sweep.PASSES for suffix in ("", "-links")}
    require({a for a, b in attempts} == queues, "missing queue")
    latest = {(r["queue"], r["job"]): r["result"]["verdict"] for r in data}
    for label in sorted(queues):
        audit = load(OUT / f"{label}.json")
        batch = [r for r in data if r["queue"] == label]
        size = audit["proposedLinks" if label.endswith("-links") else "regions"]
        require(
            {job for queue, job in latest if queue == label} == set(range(1, size + 1)),
            "missing assignment",
        )
        require(
            Counter(v for (queue, _), v in latest.items() if queue == label)
            == audit["states"],
            "states changed",
        )
        require(
            len(batch) == audit["audit"]["promptHashesChecked"]
            and audit["totalTokens"]
            == sum(r["result"].get("metrics", {}).get("tokens", 0) for r in batch),
            "audit mismatch",
        )
    # SQLite logs worker metrics but no start/end clock. Omit elapsed wall time.
    stats = usage([dict(r, started=0, ended=0) for r in data])
    del stats["elapsed"]
    checks = [json.loads(r) for r in ledger("public-checks", False).splitlines()]
    originals = {
        (r["queue"], r["job"]): r["result"]
        for r in data
        if r["queue"].startswith("general") and r["result"]["verdict"] == "bug"
    }
    votes = {}
    for c in checks:
        key = (c["queue"], c["job"])
        require(
            c["attempt"] == votes.get(key, {}).get("attempt", 0) + 1, "challenge gap"
        )
        votes[key] = c
        a = c["result"]
        if a["verdict"] in (*sweep.DONE, "uncertain"):
            require(
                a["metered"]
                and challenge.validate(a, {"claims": json.dumps(originals[key])})[
                    "verdict"
                ]
                == a["verdict"],
                "invalid challenge",
            )
    require(votes.keys() == originals.keys(), "missing countercheck")
    counter = usage([dict(r, started=0, ended=0) for r in checks])
    del counter["elapsed"]
    audits = [
        load(OUT / (label + "-checked.json")) for label in ("general", "general-links")
    ]
    require(
        sum(a["challengeTokens"] for a in audits) == counter["tokens"]
        and sum(a["audit"]["challengeHashesChecked"] for a in audits) == len(checks),
        "bad challenge audit",
    )
    return {
        "usage": stats,
        "jobs": len(attempts),
        "countercheckUsage": counter,
        "countercheckStates": dict(
            Counter(c["result"]["verdict"] for c in votes.values())
        ),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--collect",
        action="store_true",
        help="archive live results and independently replay all public prompt hashes",
    )
    args = p.parse_args()
    result = {
        kind: measure(kind, args.collect)
        for kind in ("contracts", "history", "nemotron", "relations")
    }
    if args.collect:
        merge()
    result["public"] = public()
    write(OUT / "summary.json", result)
    for k, v in result.items():
        print(
            k,
            v["usage"]["attempts"],
            v["usage"]["tokens"],
            {
                name: (d["n"], len(d["alertedControls"]))
                for name, d in v.get("recovered", {}).items()
            },
        )
