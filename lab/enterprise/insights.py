"""Read-only, generation-bound projections of the six review queues for operators.

No calls to setup, indexing or inference. A read transaction pins all counts to
one SQLite snapshot. The ledger has no attempt timestamps, so page by stable job
number and never present those rows as a chronological activity feed.
"""

import json
import sqlite3
from collections import Counter
from contextlib import contextmanager

from lab.v2.index import require

from . import decisions, sweep

# Small enough for the offline kit. test_insights checks each published number
# against the lab's full experiment receipt. Never merge with an operator's data.
REFERENCE = {
    "title": "Generated Java contracts · 17 December 2026",
    "source": "results/model-study/summary.json",
    "note": (
        "Four faulty contracts and four working controls per model. Reviewers "
        "received the relevant code and execution order. Hits required exact "
        "inputs and outputs. Timing and tokens exclude interrupted calls. "
        "Nemotron used follow-ups after rate limits. GLM timed out and DeepSeek "
        "was unavailable. This small study cannot rank autonomous discovery."
    ),
    "rows": [
        {
            "model": "gpt-6-luna",
            "setting": "Medium effort",
            "hits": 4,
            "controls": 4,
            "tokens": 6910,
            "medianSeconds": 2.075,
        },
        {
            "model": "qwen/qwen4-35b-a3b",
            "setting": "Thinking off · temperature 0.2",
            "hits": 1,
            "controls": 4,
            "tokens": 6222,
            "medianSeconds": 1.041,
        },
        {
            "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
            "setting": "2,048 reasoning tokens",
            "hits": 2,
            "controls": 2,
            "tokens": 18836,
            "medianSeconds": 15.974,
        },
    ],
}


@contextmanager
def _reading(conn):
    # Leave the caller's transaction untouched, including pending writes.
    own = not conn.in_transaction
    if own:
        conn.execute("begin")
    try:
        yield
    finally:
        if own:
            conn.rollback()


def _context(conn, generation):
    tables = {
        r[0] for r in conn.execute("select name from sqlite_master where type='table'")
    }
    row = conn.execute("select gen from live").fetchone() if "live" in tables else None
    current = row[0] if row else None
    if generation is not None:
        require(
            isinstance(generation, str)
            and "builds" in tables
            and conn.execute(
                "select 1 from builds where id=?", (generation,)
            ).fetchone(),
            "unknown generation",
        )
    return generation or current, current, tables


def _queues(conn, gen, tables):
    ids = set()
    if "sweep_plans" in tables:
        ids = {
            r[0] for r in conn.execute("select id from sweep_plans where gen=?", (gen,))
        }
    for name in sweep.PASSES:
        for links in (False, True):
            plan = sweep.plan_id(gen, links, name)
            yield {
                "plan": plan,
                "pass": name,
                "scope": "links" if links else "source",
                "prepared": plan in ids,
            }


def _inventory(config, metrics):
    repos = config["repos"]
    return {
        "repositories": len(repos),
        "files": metrics["files"],
        "lines": metrics["lines"],
        "excluded": sum(len(items) for items in metrics.get("excluded", {}).values()),
        "parseErrors": len(metrics.get("failures", [])),
        "seconds": round(metrics.get("seconds", 0), 3),
        "unknownDeployments": sum(r.get("active") is None for r in repos.values()),
        "contracts": bool(config.get("contractEvidence")),
    }


def _identity(profile, manual):
    if manual:
        return {"model": "Manual submission", "provider": "manual", "effort": None}
    return {
        "model": profile.get("model") or "Unknown model",
        "provider": profile.get("provider", "local"),
        "effort": profile.get("effort"),
    }


def _usage(conn, plans, tables, profile):
    """One pass over recorded attempts. Separate operator imports from Pi."""
    buckets = {}
    if not plans:
        return []
    marks = ",".join("?" for _ in plans)
    for table in ("sweep_results", "sweep_checks"):
        if table not in tables:
            continue
        checking = table == "sweep_checks"
        cur = conn.cursor()
        cur.row_factory = sqlite3.Row
        for row in cur.execute(
            f"""select json_extract(result,'$.manual') is 1 as manual,
                count(*) as attempts,
                coalesce(sum(json_extract(result,'$.metrics.tokens')),0) as tokens,
                sum(json_extract(result,'$.metrics.inputTokens')) as inputTokens,
                sum(json_extract(result,'$.metrics.outputTokens')) as outputTokens,
                sum(json_extract(result,'$.metrics.cached')) as cached,
                sum(json_extract(result,'$.metrics.cacheWriteTokens')) as cacheWriteTokens,
                sum(json_extract(result,'$.metrics.reasoningTokens')) as reasoningTokens,
                sum(json_extract(result,'$.metered') is not 1) as unmetered,
                coalesce(sum(json_array_length(result,'$.findings')),0) as candidates,
                sum(json_extract(result,'$.verdict')='bug') as flagged,
                sum(json_extract(result,'$.verdict') in ('clean','bug')) as answered,
                coalesce(sum(json_extract(result,'$.metrics.seconds')),0) as seconds,
                count(json_extract(result,'$.metrics.seconds')) as timed,
                sum(json_extract(result,'$.metrics.resources.cpuSeconds')) as cpu,
                max(json_extract(result,'$.metrics.resources.peakPssMiB')) as peakPssMiB,
                max(json_extract(result,'$.metrics.resources.peakRssMiB')) as peakRssMiB
                from {table} where plan in ({marks}) group by 1""",
            plans,
        ):
            bucket = buckets.setdefault(row["manual"], Counter())
            bucket.update(
                attempts=row["attempts"],
                tokens=row["tokens"],
                unmetered=row["unmetered"],
                candidates=0 if checking else row["candidates"],
                flagged=0 if checking else row["flagged"],
                answered=0 if checking else row["answered"],
                checks=row["attempts"] if checking else 0,
                seconds=row["seconds"],
                timed=row["timed"],
            )
            for field in (
                "cpu",
                "inputTokens",
                "outputTokens",
                "cached",
                "cacheWriteTokens",
                "reasoningTokens",
            ):
                if row[field] is not None:
                    bucket[field] += row[field]
            for metric in ("peakPssMiB", "peakRssMiB"):
                if row[metric] is not None:
                    bucket[metric] = max(bucket[metric], row[metric])
    if "finding_decisions" in tables:
        for manual, status, count, locations in conn.execute(
            f"""select json_extract(r.result,'$.manual') is 1, d.status, count(*),
                count(distinct json_array(j.path,
                  json_extract(r.result,'$.findings[' || d.claim || '].line')))
                from finding_decisions d join sweep_results r using(plan,job,attempt)
                join sweep_jobs j using(plan,job)
                where d.plan in ({marks}) and j.tries=d.attempt and d.version=(
                    select max(version) from finding_decisions v
                    where v.plan=d.plan and v.job=d.job and v.attempt=d.attempt
                      and v.claim=d.claim)
                group by 1,2""",
            plans,
        ):
            if manual in buckets and status in ("confirmed", "dismissed"):
                buckets[manual][status] += count
                if status == "confirmed":
                    buckets[manual]["confirmedLocations"] = locations
    rows = []
    for manual, stats in sorted(buckets.items()):
        timed = stats.pop("timed")
        seconds = stats.pop("seconds")
        cpu = stats.pop("cpu", None)
        rows.append(
            {
                "cpuSeconds": round(cpu, 3) if cpu is not None else None,
                "peakPssMiB": stats.pop("peakPssMiB", None),
                "peakRssMiB": stats.pop("peakRssMiB", None),
                "manual": bool(manual),
                **_identity(profile, manual),
                "confirmed": stats["confirmed"],
                "confirmedLocations": stats["confirmedLocations"],
                "dismissed": stats["dismissed"],
                "meanSeconds": round(seconds / timed, 3) if timed else None,
                **stats,
            }
        )
    return rows


def snapshot(conn, generation=None):
    """Selected inventory and recent builds. Attempts include counters and retries."""
    with _reading(conn):
        gen, current, tables = _context(conn, generation)
        result = {
            "generation": gen,
            "inventory": _inventory({"repos": {}}, {"files": 0, "lines": 0}),
            "queues": [],
            "history": [],
            "models": [],
            "reference": REFERENCE,
            "totals": dict.fromkeys(
                (
                    "assignments",
                    "answered",
                    "outstanding",
                    "attempts",
                    "tokens",
                    "unmetered",
                    "candidates",
                    "checks",
                    "manual",
                ),
                0,
            ),
        }
        if not gen:
            return result
        builds = conn.execute(
            """select id,manifest,metrics from builds where id in (?,?)
            or id in (select id from builds order by rowid desc limit 10)
            order by rowid desc""",
            (gen, current),
        )
        for key, manifest, metrics in builds:
            config = json.loads(manifest)
            inventory = _inventory(config, json.loads(metrics))
            profile = config.get("profile", {})
            queues = list(_queues(conn, key, tables))
            models = _usage(
                conn, [q["plan"] for q in queues if q["prepared"]], tables, profile
            )
            totals = {
                k: sum(row[k] for row in models)
                for k in ("attempts", "tokens", "unmetered", "candidates", "checks")
            }
            totals["manual"] = sum(row["attempts"] for row in models if row["manual"])
            result["history"].append(
                {
                    "generation": key,
                    "current": key == current,
                    **inventory,
                    **totals,
                    "models": models,
                    "queues": queues,
                    "answered": sum(row["answered"] for row in models),
                    "model": profile.get("model") or "Unconfigured",
                    "provider": profile.get("provider", "local"),
                    "effort": profile.get("effort"),
                }
            )
            if key != gen:
                continue
            result.update(inventory=inventory, queues=queues, models=models)
            result["totals"].update(totals)
            for q in queues:
                states = (
                    dict(
                        conn.execute(
                            "select state,count(*) from sweep_jobs where plan=? group by state",
                            (q["plan"],),
                        )
                    )
                    if q["prepared"]
                    else {}
                )
                total = sum(states.values())
                answered = sum(states.get(k, 0) for k in sweep.DONE)
                q.update(states=states, total=total, answered=answered)
                if q["prepared"] and q["scope"] == "source":
                    missing = (
                        sweep.gaps(conn, q["plan"])[0]
                        if answered
                        else inventory["lines"]
                    )
                    q["linesReviewed"] = inventory["lines"] - missing
                result["totals"]["assignments"] += total
                result["totals"]["answered"] += answered
                result["totals"]["outstanding"] += total - answered
        return result


def _attempt(number, value, profile):
    metrics = value.get("metrics", {})
    manual = bool(value.get("manual"))
    return {
        "attempt": number,
        "verdict": value["verdict"],
        "manual": manual,
        **_identity(profile, manual),
        "metered": bool(value.get("metered")),
        "tokens": metrics.get("tokens"),
        **{
            k: metrics.get(k)
            for k in (
                "inputTokens",
                "outputTokens",
                "cached",
                "cacheWriteTokens",
                "reasoningTokens",
            )
        },
        "seconds": metrics.get("seconds"),
        "cpuSeconds": metrics.get("resources", {}).get("cpuSeconds"),
        "peakPssMiB": metrics.get("resources", {}).get("peakPssMiB"),
        "peakRssMiB": metrics.get("resources", {}).get("peakRssMiB"),
        "status": (
            "manual"
            if manual
            else value.get("error")
            or value.get("validation")
            or metrics.get("status")
            or value["verdict"]
        ),
    }


def _record(conn, tables, config, queue, job):
    repos = config["repos"]
    profile = config.get("profile", {})
    row = dict(zip(("job", "path", "first", "last", "state", "tries"), job))
    key = (queue["plan"], row["job"])
    latest = {}
    attempts, checks = [], []
    edge = None
    if row["tries"]:
        for number, encoded in conn.execute(
            "select attempt,result from sweep_results where plan=? and job=? order by attempt",
            key,
        ):
            latest = json.loads(encoded)
            attempts.append(_attempt(number, latest, profile))
    if row["state"] == "bug" and "sweep_checks" in tables:
        for number, encoded in conn.execute(
            "select attempt,result from sweep_checks where plan=? and job=? order by attempt",
            key,
        ):
            value = json.loads(encoded)
            checks.append(
                {**_attempt(number, value, profile), "checks": value.get("checks", [])}
            )
    if queue["scope"] == "links":
        edge = json.loads(
            conn.execute(
                "select edge from sweep_links where plan=? and job=?", key
            ).fetchone()[0]
        )
    verdicts = {}
    if row["state"] == "bug" and "finding_decisions" in tables:
        verdicts = decisions.latest(conn, *key, row["tries"])
    return {
        **queue,
        **row,
        "attempts": attempts,
        "checks": checks,
        "edge": edge,
        "revision": repos[row["path"].split("/", 1)[0]]["revision"],
        "partnerRevision": (
            repos[edge[-3].split("/", 1)[0]]["revision"] if edge else None
        ),
        "summary": latest.get("summary", ""),
        "findings": latest.get("findings", []),
        "decisions": verdicts,
    }


def records(
    conn,
    kind="findings",
    plan=None,
    after=0,
    count=25,
    generation=None,
    search="",
    by="",
):
    """Bounded keyset page. Pass next back as after with the same filters."""
    filters = {
        "findings": "state='bug'",
        "gaps": "state not in ('clean','bug')",
        "ledger": "1",
        "activity": "state!='pending'",
    }
    decision = kind in ("open", "confirmed", "dismissed")
    require(
        isinstance(kind, str) and (decision or kind in filters), "unknown ledger filter"
    )
    require(isinstance(search, str) and len(search) <= 512, "Invalid path search.")
    require(by in ("", "manual", "model"), "Invalid reviewer.")
    require(type(count) is int and 1 <= count <= 100, "page size must be 1 to 100")
    require(type(after) is int and 0 <= after < 2**53, "invalid cursor")
    with _reading(conn):
        gen, _, tables = _context(conn, generation)
        queues = list(_queues(conn, gen, tables)) if gen else []
        require(plan is None or any(plan == q["plan"] for q in queues), "unknown queue")
        conditions = [filters["findings" if decision else kind]]
        params = []
        if search:
            conditions.append("instr(lower(j.path),lower(?))>0")
            params.append(search)
        if by:
            conditions.append("""exists(select 1 from sweep_results r
                where r.plan=j.plan and r.job=j.job and r.attempt=j.tries
                and (json_extract(r.result,'$.manual') is 1)=?)""")
            params.append(by == "manual")
        if decision and "finding_decisions" in tables:
            # Keep the full assignment, including claims with other decisions.
            conditions.append("""exists(select 1 from sweep_results r,
                json_each(r.result,'$.findings') f
                where r.plan=j.plan and r.job=j.job and r.attempt=j.tries
                and coalesce((select d.status from finding_decisions d
                    where d.plan=j.plan and d.job=j.job and d.attempt=j.tries and d.claim=f.key
                    order by d.version desc limit 1),'open')=?)""")
            params.append(kind)
        elif decision and kind != "open":
            conditions.append("0")
        candidates = []
        # Interleave the same job across passes and scopes. Even with a single
        # queue selected, keep the cursor independent of prepared queue count.
        width = len(queues)
        for offset, queue in enumerate(queues, 1):
            if not queue["prepared"] or plan is not None and plan != queue["plan"]:
                continue
            start = 2 + (after - offset) // width
            for job in conn.execute(
                f"""select job,path,first,last,state,tries from sweep_jobs j
                    where plan=? and job>=? and {' and '.join(conditions)} order by job limit ?""",
                (queue["plan"], start, *params, count + 1),
            ):
                cursor = (job[0] - 1) * width + offset
                candidates.append((cursor, queue, job))
        candidates.sort(key=lambda item: item[0])
        items = []
        if candidates:
            manifest = conn.execute(
                "select manifest from builds where id=?", (gen,)
            ).fetchone()[0]
            config = json.loads(manifest)
            items = [
                _record(conn, tables, config, q, j) for _, q, j in candidates[:count]
            ]
        return {
            "generation": gen,
            "items": items,
            "next": candidates[count - 1][0] if len(candidates) > count else None,
        }
