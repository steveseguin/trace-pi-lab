"""One persisted reservation per attempt. A crash or missing meter stops the run."""

import json
import time
from dataclasses import replace
from functools import partial

import pi_harness as pi
from lab import engine
from lab.v2.index import digest, require
from lab.v2.review import LIMIT, review

from .catalog import pin
from .search import packet, starts


def contract_participants(excerpts):
    # Only require independent spans when the starting route or event links services.
    first = excerpts[0]["details"]
    keys = set(first.get("routes", [])) | set(first.get("topics", []))
    for e in excerpts:
        keys.update(set(first.get("fields", [])) & set(e["details"].get("topics", [])))
    return {
        e["path"].split("/")[0]
        for e in excerpts
        if e["active"] is True
        and any(
            keys.intersection(e["details"].get(kind, []))
            for kind in ("routes", "topics", "fields")
        )
    }


def investigate(conn, c, selection, p, trial, seconds, challenge=False, compact=False):
    files = {
        e["path"]: conn.execute(
            "select source from files join blobs using(blob) where gen=? and path=?",
            (p["generation"], e["path"]),
        ).fetchone()[0]
        for e in p["excerpts"]
    }
    case = {
        "target": selection["target"],
        "line": selection["line"],
        "diff": selection.get("diff", ""),
        "repos": {
            repo: m
            for repo, m in c["repos"].items()
            if repo in {f.split("/")[0] for f in files}
        },
        "deployment": json.dumps(
            {
                "description": c.get("deployment"),
                "environment": c.get("environment"),
                "operatorAssertions": p["assertions"],
                "unverifiedHints": p["knowledge"]["possibleCalls"],
                **(
                    {"conditionalCalculations": p["knowledge"]["calculations"]}
                    if p["knowledge"].get("calculations")
                    else {}
                ),
            }
        ),
    }
    result = review(
        None,
        case,
        "v2",
        variant="single",
        trial=trial,
        limit=replace(
            LIMIT,
            seconds=min(seconds, LIMIT.seconds),
            idle=135
            if c.get("profile", {}).get("model") == pi.GLM_FLASH
            else LIMIT.idle,
            turns=2 if challenge else 1,
        ),
        prepared=(
            files,
            p["excerpts"],
            {
                "omitted": p["omitted"],
                "challenge": challenge,
                "compact": compact,
                "investigator": p["investigator"],
                "check": p["check"],
            },
        ),
    )
    result["knowledge"] = p["knowledge"]
    # Model hypotheses are never promoted by a citation check alone.
    participants = contract_participants(p["excerpts"])
    for f in result["findings"]:
        cited = {e["path"].split("/")[0] for e in f["evidence"]}
        if len(participants) > 1 and len(participants & cited) < 2:
            f["state"] = "unsupported"
            f["reason"] = "Missing cross-service evidence of a reachable trigger"
        if (
            not f["evidence"]
            or f["priority"] not in ("P1", "P2", "P3", "P4")
            or any(
                not f[k].strip()
                for k in ("trigger", "behavior", "impact", "test", "title")
            )
            or any(
                not any(
                    e["path"] == cite["path"]
                    and e["active"] is True
                    and e["status"] != "parse-error"
                    and e["start"]
                    <= cite["line"]
                    < e["start"] + len(e["text"].splitlines())
                    and cite["quote"].strip()
                    and cite["quote"] in e["text"].splitlines()
                    for e in p["excerpts"]
                )
                for cite in f["evidence"]
            )
        ):
            f["state"] = "unsupported"
    if (
        p["unknown"]
        or any(e["clipped"] or e["status"] == "parse-error" for e in p["excerpts"])
        or any(f["state"] == "unsupported" for f in result["findings"])
    ):
        result["verdict"] = "uncertain"
        for f in result["findings"]:
            f["state"] = "withheld"
    return result


def report(conn, run):
    row = conn.execute("select * from runs where run=?", (run,)).fetchone()
    require(row, "unknown run")
    current = pin(conn)[0] == row["gen"]
    params = json.loads(row["parameters"])
    entries = [
        json.loads(r[0])
        for r in conn.execute(
            "select result from attempts where run=? order by position", (run,)
        )
    ]
    return {
        "run": run,
        "generation": row["gen"],
        "current": current,
        "paused": bool(row["paused"]),
        "parameters": params,
        "attempts": entries,
        "tokens": sum(x.get("tokens", 0) for x in entries),
        "accounted": all(x.get("metered") is True for x in entries)
        and bool(entries)
        and params["live"],
        "duplicatesAvoided": sum("memory" in x for x in entries),
        "priorTokens": sum(
            x.get("memory", {}).get("originalTokens", 0) for x in entries
        ),
        "assessment": "INCONCLUSIVE",
        "verified": 0,
    }


def recall(conn, key, gen):
    row = conn.execute(
        """select m.run,m.position,m.proof,a.result from memory m
        join attempts a on a.run=m.run and a.position=m.position and a.gen=m.gen
        where m.key=? and m.gen=?""",
        (key, gen),
    ).fetchone()
    if row is None:
        return None
    prior = json.loads(row["result"])
    require(
        digest(prior) == row["proof"]
        and prior["metered"]
        and prior["verdict"] in ("clean", "bug"),
        "invalid memory origin",
    )
    return {
        "key": key,
        "run": row["run"],
        "position": row["position"],
        "proof": row["proof"],
        "originalTokens": prior["tokens"],
    }


def execute(
    conn,
    *,
    seed=40721,
    count=1,
    policy="targeted",
    tokens=64000,
    seconds=180,
    live=False,
    hosted=False,
    memory=False,
    challenge=False,
    compact=False,
    change=None,
    trial=engine.trial,
):
    gen, c = pin(conn)
    profile = c.get("profile", {})
    require(
        set(profile) <= {"model", "provider", "port"}, "unsupported model configuration"
    )
    remote = profile.get("provider", "local") == "nvidia"
    require(
        profile.get("provider", "local") in ("local", "nvidia")
        and (not live or not remote or hosted),
        "hosted source transmission requires explicit approval",
    )
    model = profile.get("model", pi.DEFAULT)
    port = None if remote else profile.get("port", 8000)
    require(remote or type(port) is int and 1 <= port <= 65535, "invalid local port")
    require(
        0 < seconds <= 86400 and 0 < tokens <= 5000000 and 1 <= count <= 100000,
        "invalid run budget",
    )
    if change is not None:
        require(
            set(change) == {"target", "line", "diff"}
            and count == 1
            and isinstance(change["diff"], str)
            and len(change["diff"]) <= 20000,
            "invalid review change",
        )
    require(
        type(memory) is bool and (not memory or live),
        "memory requires a live operator run",
    )
    params = {
        "policyVersion": 4,
        "memory": memory,
        "challenge": challenge,
        "compact": compact,
        "seed": seed,
        "count": count,
        "policy": policy,
        "tokens": tokens,
        "seconds": seconds,
        "live": live,
        "change": change,
        "model": model,
        "port": port,
    }
    run = digest([gen, params])
    with conn:
        conn.execute(
            "insert or ignore into runs values(?,?,?,?,0)",
            (run, gen, json.dumps(params), time.time()),
        )
    previous = report(conn, run)
    deadline = (
        conn.execute("select started from runs where run=?", (run,)).fetchone()[0]
        + seconds
    )
    spent = previous["tokens"]
    require(
        not live or not previous["attempts"] or previous["accounted"],
        "interrupted or unmetered run, no automatic retry",
    )
    jobs = [change] if change else starts(conn, gen, seed, count, policy)
    stop = "exhausted"
    for i, selection in enumerate(jobs):
        if i < len(previous["attempts"]):
            continue
        require(pin(conn)[0] == gen, "index changed during investigation")
        if conn.execute("select paused from runs where run=?", (run,)).fetchone()[0]:
            stop = "paused"
            break
        if deadline <= time.time():
            stop = "budget"
            break
        p = packet(conn, selection["target"], selection["line"], gen)
        key = digest(
            [
                gen,
                params["policyVersion"],
                params["challenge"],
                params["compact"],
                policy,
                model,
                port,
                p,
                selection["line"],
                selection.get("diff"),
            ]
        )
        cached = recall(conn, key, gen) if memory else None
        if cached:
            result = {
                "memory": cached,
                "verdict": "duplicate",
                "tokens": 0,
                "metered": True,
                "findings": [],
                "excerpts": p["excerpts"],
                "summary": "See prior investigation. No new model decision.",
            }
        elif live:
            if spent + LIMIT.tokens > tokens or deadline <= time.time():
                stop = "budget"
                break
            with conn:
                conn.execute(
                    "insert into attempts values(?,?,?,?)",
                    (
                        run,
                        gen,
                        i,
                        json.dumps(
                            {
                                "start": selection,
                                "verdict": "interrupted",
                                "metered": False,
                            }
                        ),
                    ),
                )
            result = investigate(
                conn,
                c,
                selection,
                p,
                partial(trial, model=model, local_port=port),
                max(1, int(deadline - time.time())),
                challenge,
                compact,
            )
            spent += result["tokens"]
        else:
            result = {"verdict": "unreviewed", "packet": p}
        result["start"] = selection
        with conn:
            conn.execute(
                "replace into attempts values(?,?,?,?)",
                (run, gen, i, json.dumps(result)),
            )
            if (
                memory
                and result.get("metered")
                and result["verdict"] in ("clean", "bug")
            ):
                conn.execute(
                    "insert or ignore into memory values(?,?,?,?,?)",
                    (key, gen, run, i, digest(result)),
                )
        if live and not result["metered"]:
            stop = "incomplete accounting"
            break
    return {**report(conn, run), "stop": stop}


def verify(conn, bundle):
    gen, c = pin(conn)
    require(gen == bundle["generation"], "stale generation")
    run = bundle["run"]
    original = report(conn, run)
    require(
        all(bundle.get(k) == v for k, v in original.items() if k != "paused"),
        "bundle differs from local ledger",
    )
    for a in original["attempts"]:
        s = a["start"]
        p = packet(conn, s["target"], s["line"], gen)
        require(
            a.get("excerpts", a.get("packet", {}).get("excerpts")) == p["excerpts"],
            "packet mismatch",
        )
        if "memory" in a:
            params = original["parameters"]
            key = digest(
                [
                    gen,
                    params["policyVersion"],
                    params["challenge"],
                    params["compact"],
                    params["policy"],
                    params["model"],
                    params["port"],
                    p,
                    s["line"],
                    s.get("diff"),
                ]
            )
            require(recall(conn, key, gen) == a["memory"], "memory mismatch")
        for f in a.get("findings", []):
            for e in f["evidence"]:
                text = conn.execute(
                    "select source from files join blobs using(blob) where gen=? and path=?",
                    (gen, e["path"]),
                ).fetchone()[0]
                require(
                    e["revision"] == c["repos"][e["path"].split("/")[0]]["revision"]
                    and text.splitlines()[e["line"] - 1] == e["quote"],
                    "citation mismatch",
                )
    return {
        "run": run,
        "replayed": len(original["attempts"]),
        "verifiedCauses": 0,
        "accounted": original["accounted"],
    }
