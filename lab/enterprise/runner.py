"""One persisted reservation per attempt. A crash or missing meter stops the run."""

import json
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import replace
from functools import partial, wraps

import pi_harness as pi
from lab import engine
from lab.v2.index import digest, require
from lab.v2.review import LIMIT, review

from . import pricing
from .catalog import pin, validate_local_model
from .graph import VERSION as GRAPH_VERSION
from .graph import cutoff
from .runtime import require_worker
from .search import packet, starts
from .shared import remember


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


def source_map(conn, p):
    return {
        e["path"]: conn.execute(
            "select source from files join blobs using(blob) where gen=? and path=?",
            (p["generation"], e["path"]),
        ).fetchone()[0]
        for e in p["excerpts"]
    }


def review_case(files, c, selection, p):
    return {
        **({"mapped": True} if "map" in p["knowledge"] else {}),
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
                "unverifiedHints": p["knowledge"].get(
                    "map", p["knowledge"]["possibleCalls"]
                ),
                **(
                    {"conditionalCalculations": p["knowledge"]["calculations"]}
                    if p["knowledge"].get("calculations")
                    else {}
                ),
            }
        ),
    }


def investigate(files, c, selection, p, trial, seconds, challenge=False, compact=False):
    case = review_case(files, c, selection, p)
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
                **({"focused": True} if p.get("focused") else {}),
                "omitted": p["omitted"],
                "challenge": challenge,
                "compact": compact,
                "investigator": p["investigator"],
                "check": p["check"],
            },
        ),
    )
    return screen(result, p)


def screen(result, p):
    result["knowledge"] = p["knowledge"]
    check = p["knowledge"].get("map", {}).get("behaviorCheck")
    if check:
        result["modelVerdict"] = result["verdict"]
        if check["status"] == "counterexample" and result["verdict"] == "clean":
            result["verdict"] = "uncertain"
            result["reviewReason"] = (
                "Model cleared a conditional counterexample. Check the contract and reproduce independently."
            )
    # Model hypotheses are never promoted by a citation check alone.
    participants = contract_participants(p["excerpts"])
    for f in result["findings"]:
        primary = p["excerpts"][0]
        if p.get("focused") and not any(
            e["path"] == primary["path"]
            and primary["start"] <= e["line"] <= primary["end"]
            for e in f["evidence"]
        ):
            f["state"] = "unsupported"
            f["reason"] = "Missing citation for the selected operation"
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


def status(conn, run):
    """Report admission and resource usage without returning application source."""
    row = conn.execute("select * from runs where run=?", (run,)).fetchone()
    require(row, "unknown run")
    params = json.loads(row["parameters"])
    profile = pin(conn, row["gen"])[1].get("profile", {})
    outcomes = {}
    total = 0
    cpu = []
    peaks = []
    resident = []
    costs = []
    durations = []
    measured = hits = compacted = failures = calls = 0
    for verdict, tokens, stages in conn.execute(
        """select json_extract(result,'$.verdict'),json_extract(result,'$.tokens'),
           json_extract(result,'$.stages') from attempts where run=?""",
        (run,),
    ):
        outcomes[verdict] = outcomes.get(verdict, 0) + 1
        total += tokens or 0
        for stage in json.loads(stages or "[]"):
            calls += 1
            cost = pricing.recorded(profile, stage)
            if cost is not None:
                costs.append(cost)
            if stage.get("seconds") is not None:
                durations.append(stage["seconds"])
            if "contextLimitHits" in stage:
                measured += 1
                hits += stage["contextLimitHits"]
                compacted += stage.get("compactions", 0)
                failures += stage.get("compactionFailures", 0)
            usage = stage.get("resources", {})
            if usage.get("cpuSeconds") is not None:
                cpu.append(usage["cpuSeconds"])
            if usage.get("peakPssMiB"):
                peaks.append(usage["peakPssMiB"])
            if usage.get("peakRssMiB"):
                resident.append(usage["peakRssMiB"])
    unresolved = outcomes.get("interrupted", 0)
    return {
        "run": run,
        "current": pin(conn)[0] == row["gen"],
        "paused": bool(row["paused"]),
        "requested": params["count"],
        "finished": sum(outcomes.values()) - unresolved,
        "pendingOrInterrupted": unresolved,
        "outcomes": outcomes,
        "reportedTokens": total,
        "model": params.get("model"),
        "provider": profile.get("provider", "local"),
        "effort": profile.get("effort"),
        "stages": calls,
        "pricedStages": len(costs),
        "estimatedUsd": sum(costs) / 1e9 if costs else None,
        "meanStageSeconds": (
            round(sum(durations) / len(durations), 3) if durations else None
        ),
        "contextMeasured": measured,
        "contextLimitHits": hits if measured else None,
        "compactions": compacted if measured else None,
        "compactionFailures": failures if measured else None,
        "reservedTokens": LIMIT.tokens * unresolved,
        "tokenLimit": params["tokens"],
        "workerCap": min(params.get("workers", 1), params.get("poolMiB", 2048) // 256),
        "startsPerMinute": params.get("startsPerMinute", 0),
        "sampledCpuSeconds": round(sum(cpu), 3) if cpu else None,
        "maxWorkerPssMiB": max(peaks, default=None),
        "maxWorkerRssMiB": max(resident, default=None),
    }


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


def coordinator(fn):
    """Serialize live admission across processes without blocking status and pause."""

    @wraps(fn)
    def wrapped(conn, *args, **kwargs):
        db = conn.execute("pragma database_list").fetchone()[2]
        if not db or not kwargs.get("live"):
            return fn(conn, *args, **kwargs)
        import fcntl

        with open(db + ".coordinator", "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("another live coordinator owns this database") from exc
            return fn(conn, *args, **kwargs)

    return wrapped


@coordinator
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
    workers=1,
    starts_per_minute=0,
    pool_mib=2048,
    expected_generation=None,
    focused=False,
    mapped=False,
    notes_through=None,
):
    gen, c = pin(conn)
    if expected_generation is not None:
        require(gen == expected_generation, "site inventory changed")
    profile = c.get("profile", {})
    provider = profile.get("provider", "local")
    allowed = (
        {"model", "provider", "effort"}
        if provider in ("openai", "nvidia")
        else {"model", "provider", "port"}
    )
    if provider == "local":
        allowed.add("contextWindow")
    require(set(profile) <= allowed, "unsupported model configuration")
    remote = provider != "local"
    require(
        provider in ("local", "nvidia", "openai")
        and (not live or not remote or hosted),
        "hosted source transmission requires explicit approval",
    )
    model = profile.get("model", pi.DEFAULT if remote else None)
    if live and not remote:
        validate_local_model(model)
    options = {}
    if provider == "nvidia" and live:
        from . import nvidia

        options.update(nvidia.options(model, profile.get("effort")))
    if not remote and "contextWindow" in profile:
        options["context_window"] = profile["contextWindow"]
    if provider == "openai":
        require(
            profile.get("effort") in engine.PACKET_MODELS.get(model, ()),
            "unsupported OpenAI model or effort",
        )
        options["luna_effort"] = profile["effort"]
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
    require(
        type(workers) is int
        and 1 <= workers <= 32
        and type(pool_mib) is int
        and pool_mib >= 256
        and type(starts_per_minute) is int
        and 0 <= starts_per_minute <= 60000,
        "invalid worker limits",
    )
    if mapped or policy == "mapped":
        current = cutoff(conn, gen)
        if notes_through is None:
            notes_through = current
        require(
            type(notes_through) is int and 0 <= notes_through <= current,
            "invalid note snapshot",
        )
        compact = focused = True
    else:
        require(notes_through is None, "note snapshot requires mapped review")
    params = {
        **(
            {"notesThrough": notes_through, "graphVersion": GRAPH_VERSION}
            if notes_through is not None
            else {}
        ),
        **({"focused": True} if focused else {}),
        "policyVersion": 7 if notes_through is not None else 5,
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
    if "effort" in profile:
        params["effort"] = profile["effort"]
    if workers != 1 or starts_per_minute or pool_mib != 2048:
        params.update(
            workers=workers, startsPerMinute=starts_per_minute, poolMiB=pool_mib
        )
    if live:
        require_worker(provider, trial)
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
    jobs = iter(
        [change] if change else starts(conn, gen, seed, count, policy, notes_through)
    )
    index = len(previous["attempts"])
    for _ in range(index):
        next(jobs)
    stop = None
    pending = {}
    failure = None
    admit_at = 0
    slots = min(workers, pool_mib // 256) if live else 1

    def persist(i, selection, key, result):
        result["start"] = selection
        with conn:
            conn.execute(
                "replace into attempts values(?,?,?,?)",
                (run, gen, i, json.dumps(result)),
            )
            if (
                notes_through is not None
                and result.get("metered")
                and result["verdict"] in ("clean", "uncertain", "bug")
            ):
                remember(
                    conn,
                    gen,
                    selection,
                    result.get("note"),
                    result["excerpts"],
                    model,
                    f"{run}/{i}",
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

    # One coordinator owns the connection, sampler, reservations and ledger. Workers
    # receive only the pinned file map and packet for their particular assignment.
    with ThreadPoolExecutor(max_workers=slots) as pool:
        while pending or stop is None:
            for future in list(pending):
                if not future.done():
                    continue
                i, selection, key = pending.pop(future)
                if (exc := future.exception()) is not None:
                    failure = failure or exc
                    stop = "worker failed"
                    continue
                result = future.result()
                spent += result["tokens"]
                persist(i, selection, key, result)
                if not result["metered"]:
                    stop = "incomplete accounting"
                elif spent > tokens:
                    stop = "budget"
            if stop is None:
                if pin(conn)[0] != gen:
                    stop = "generation changed"
                elif conn.execute(
                    "select paused from runs where run=?", (run,)
                ).fetchone()[0]:
                    stop = "paused"
                elif deadline <= time.time():
                    stop = "budget"
                elif index >= count:
                    stop = "exhausted"
            if stop:
                if pending:
                    wait(pending, return_when=FIRST_COMPLETED)
                continue
            if len(pending) >= slots or (
                live and pending and spent + (len(pending) + 1) * LIMIT.tokens > tokens
            ):
                wait(pending, return_when=FIRST_COMPLETED)
                continue
            delay = admit_at - time.monotonic()
            if delay > 0:
                if pending:
                    wait(pending, timeout=min(delay, 0.25), return_when=FIRST_COMPLETED)
                else:
                    time.sleep(min(delay, 0.25))
                continue
            selection = next(jobs, None)
            if selection is None:
                stop = "exhausted"
                continue
            p = packet(
                conn,
                selection["target"],
                selection["line"],
                gen,
                directional=True,
                focused=focused,
                notes_through=notes_through,
            )
            key = digest(
                [
                    gen,
                    params["policyVersion"],
                    challenge,
                    compact,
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
                persist(
                    index,
                    selection,
                    key,
                    {
                        "memory": cached,
                        "verdict": "duplicate",
                        "tokens": 0,
                        "metered": True,
                        "findings": [],
                        "excerpts": p["excerpts"],
                        "summary": "See prior investigation. No new model decision.",
                    },
                )
            elif not live:
                persist(index, selection, key, {"verdict": "unreviewed", "packet": p})
            else:
                if spent + LIMIT.tokens > tokens or deadline <= time.time():
                    stop = "budget"
                    continue
                files = source_map(conn, p)
                with conn:
                    conn.execute("begin immediate")
                    if pin(conn)[0] != gen:
                        stop = "generation changed"
                        continue
                    if conn.execute(
                        "select paused from runs where run=?", (run,)
                    ).fetchone()[0]:
                        stop = "paused"
                        continue
                    conn.execute(
                        "insert into attempts values(?,?,?,?)",
                        (
                            run,
                            gen,
                            index,
                            json.dumps(
                                {
                                    "start": selection,
                                    "verdict": "interrupted",
                                    "metered": False,
                                }
                            ),
                        ),
                    )
                future = pool.submit(
                    investigate,
                    files,
                    c,
                    selection,
                    p,
                    partial(trial, model=model, local_port=port, **options),
                    max(1, int(deadline - time.time())),
                    challenge,
                    compact,
                )
                pending[future] = (index, selection, key)
                if starts_per_minute:
                    admit_at = time.monotonic() + 60 / starts_per_minute
            index += 1
    if failure is not None:
        raise failure
    return {**report(conn, run), "stop": stop}


def verify(conn, bundle):
    gen, c = pin(conn)
    require(gen == bundle["generation"], "stale generation")
    run = bundle["run"]
    original = report(conn, run)
    require(
        original["parameters"].get("graphVersion", GRAPH_VERSION) == GRAPH_VERSION,
        "different graph version",
    )
    require(
        all(bundle.get(k) == v for k, v in original.items() if k != "paused"),
        "bundle differs from local ledger",
    )
    for a in original["attempts"]:
        s = a["start"]
        p = packet(
            conn,
            s["target"],
            s["line"],
            gen,
            directional=original["parameters"]["policyVersion"] >= 5,
            focused=original["parameters"].get("focused", False),
            notes_through=original["parameters"].get("notesThrough"),
            behavior=original["parameters"]["policyVersion"] >= 7,
        )
        require(
            a.get("excerpts", a.get("packet", {}).get("excerpts")) == p["excerpts"],
            "packet mismatch",
        )
        if "notesThrough" in original["parameters"] and "memory" not in a:
            require(
                a.get("knowledge", a.get("packet", {}).get("knowledge"))
                == p["knowledge"],
                "knowledge snapshot mismatch",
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
