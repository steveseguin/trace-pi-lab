"""Read-only, generation-bound projections of the six review queues for operators.

No calls to setup, indexing or inference. A read transaction pins all counts to
one SQLite snapshot. Older rows have no attempt timestamps, so page by stable job
number and never present those rows as a chronological activity feed.
"""

import json
import sqlite3
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from lab.v2.index import require

from . import decisions, pricing, sweep

# Small enough for the offline kit. test_insights checks each published number
# against the lab's full experiment receipt. Never merge with an operator's data.
REFERENCE = {
    # Separate cohorts with incompatible denominators. Keep these small for
    # offline installs. The receipt tests compare them to the checked-in runs.
    "interruptions": [
        {
            "model": "z-ai/glm-5.3-flash",
            "study": "Java contract tuning",
            "idleSeconds": [70, 70],
            "source": "results/model-study/glm",
        },
        {
            "model": "z-ai/glm-5.3-flash",
            "study": "Transfer",
            "idleSeconds": [75, 135],
            "source": "results/transfer",
        },
    ],
    "connected": [
        {
            "model": "gpt-6-luna",
            "targets": 16,
            "exact": 16,
            "alerts": 2,
            "checkedTargets": 16,
            "checkedExact": 16,
            "checkedAlerts": 1,
            "tokens": 260014,
            "checkTokens": 128058,
        },
        {
            "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
            "targets": 16,
            "exact": 12,
            "alerts": 15,
            "checkedTargets": 15,
            "checkedExact": 11,
            "checkedAlerts": 7,
            "tokens": 497176,
            "checkTokens": 295601,
        },
    ],
    "connectedSource": "results/expand/summary.json",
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

# Historical controls stay separate from operator decisions and shared scores.
NVIDIA_STUDY = Path(__file__).resolve().parents[2] / "results/nvidia-study/summary.json"
if NVIDIA_STUDY.is_file():
    REFERENCE["nvidia"] = json.loads(NVIDIA_STUDY.read_text())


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


def _ratio(value, count):
    return round(value / count, 6) if count else None


def _rates(row):
    decided = row["confirmed"] + row["dismissed"]
    reviews = row["attempts"] - row["checks"]
    return {
        "reviewAttempts": reviews,
        "unfinished": reviews - row["answered"] - row["uncertain"],
        "answerRate": _ratio(row["answered"], reviews),
        "decided": decided,
        "open": row["candidates"] - decided,
        "decisionRate": _ratio(decided, row["candidates"]),
        "confirmationRate": _ratio(row["confirmed"], decided),
        "dismissalRate": _ratio(row["dismissed"], decided),
        "falsePositiveRate": _ratio(row["falsePositives"], row["controls"]),
        "faultFlagRate": _ratio(row["flaggedFaults"], row["faults"]),
        "meanSeconds": (
            round(row["seconds"] / row["timed"], 3) if row["timed"] else None
        ),
        "outputTokensPerSecond": _ratio(row["timedOutput"], row["outputSeconds"]),
        "estimatedUsd": row["estimatedNanoUsd"] / 1e9 if row["priced"] else None,
        "tokensPerAnswer": (
            _ratio(row["tokens"], row["answered"]) if not row["unmetered"] else None
        ),
    }


SCORE_FIELDS = (
    "attempts",
    "tokens",
    "inputTokens",
    "outputTokens",
    "cached",
    "cacheWriteTokens",
    "reasoningTokens",
    "unmetered",
    "candidates",
    "flagged",
    "answered",
    "checks",
    "confirmed",
    "dismissed",
    "controls",
    "falsePositives",
    "faults",
    "flaggedFaults",
    "abstentions",
    "seconds",
    "timed",
    "timedOutput",
    "outputSeconds",
    "priced",
    "estimatedNanoUsd",
    "contextLimitHits",
    "compactions",
    "compactionFailures",
    "compactionTokens",
    "contextMeasured",
    "compactPackets",
    "rejectedRequests",
    "outputLimits",
    "uncertain",
    "timeouts",
    "rateLimits",
    "contextStops",
    "invalidReplies",
)


# Older automatic receipts were all produced by Pi. Keep manual entries separate
# even if an imported response contains extraneous worker metadata.
WORKER = """case when json_extract(r.result,'$.manual') is 1 then 'manual'
            when json_extract(r.result,'$.metrics.worker')='direct' then 'direct'
            else 'pi' end"""
CHECK_FIELDS = (
    "checkSupports",
    "checkRejects",
    "checkUncertain",
    "checkIncomplete",
    "supportedConfirmed",
    "supportedDismissed",
    "rejectedConfirmed",
    "rejectedDismissed",
)


def _scorecard(rows, *, by_worker=False):
    """Weight rates by counts across generations, including those outside history."""
    groups = {}
    seen = set()
    for row in rows:
        if row.get("manual"):
            continue
        key = (
            row["provider"],
            row["model"],
            row["effort"],
            row["worker"] if by_worker else None,
        )
        totals = groups.setdefault(key, Counter())
        # A model can use Pi and direct workers on the very same inventory.
        if "generation" not in row:
            totals["inventories"] += row.get("inventories", 1)
        elif (key, row["generation"]) not in seen:
            totals["inventories"] += 1
            seen.add((key, row["generation"]))
        for name in SCORE_FIELDS + (CHECK_FIELDS if by_worker else ()):
            if row.get(name) is not None:
                totals[name] += row[name]
        if row.get("lastCompletedAt"):
            totals["lastCompletedAt"] = max(
                totals.get("lastCompletedAt", ""), row["lastCompletedAt"]
            )
    return [
        {
            "provider": provider,
            "model": model,
            **({"worker": worker} if by_worker else {}),
            "effort": effort,
            **stats,
            **_rates(stats),
        }
        for (provider, model, effort, worker), stats in groups.items()
    ]


def _usage(conn, plans, tables, profile):
    """Separate discovery, checker and manual receipts without rewriting old ledgers."""
    buckets = {}
    if not plans:
        return []
    marks = ",".join("?" for _ in plans)
    for table in ("sweep_results", "sweep_checks"):
        if table not in tables:
            continue
        checking = table == "sweep_checks"
        checker = "json_extract(r.result,'$.checker')" if checking else "null"
        cur = conn.cursor()
        cur.row_factory = sqlite3.Row
        for row in cur.execute(
            f"""select {WORKER} as worker, {checker} as checker,
                count(*) as attempts,
                coalesce(sum(json_extract(result,'$.metrics.tokens')),0) as tokens,
                sum(json_extract(result,'$.metrics.inputTokens')) as inputTokens,
                sum(json_extract(result,'$.metrics.outputTokens')) as outputTokens,
                sum(json_extract(result,'$.metrics.cached')) as cached,
                sum(json_extract(result,'$.metrics.cacheWriteTokens')) as cacheWriteTokens,
                sum(json_extract(result,'$.metrics.reasoningTokens')) as reasoningTokens,
                max(json_extract(result,'$.metrics.completedAt')) as lastCompletedAt,
                count(json_extract(result,'$.metrics.contextLimitHits')) as contextMeasured,
                sum(json_extract(result,'$.metrics.contextLimitHits')) as contextLimitHits,
                sum(json_extract(result,'$.metrics.compactions')) as compactions,
                sum(json_extract(result,'$.metrics.compactionFailures')) as compactionFailures,
                sum(json_extract(result,'$.metrics.compactionTokens')) as compactionTokens,
                sum(json_extract(result,'$.metrics.compactPacket')) as compactPackets,
                sum(json_extract(result,'$.metrics.rejectedRequests')) as rejectedRequests,
                sum(json_extract(result,'$.metrics.status')='length') as outputLimits,
                sum(json_extract(result,'$.verdict')='uncertain') as uncertain,
                sum(json_extract(result,'$.metrics.status') in ('timeout','idle')) as timeouts,
                sum(json_extract(result,'$.metrics.status') in ('quota','rate')) as rateLimits,
                sum(json_extract(result,'$.metrics.status')='context_limit') as contextStops,
                sum(json_extract(result,'$.metrics.status')='format'
                    or json_extract(result,'$.validation') is not null) as invalidReplies,
                count(json_extract(result,'$.metrics.estimatedNanoUsd'))
                    filter(where json_extract(result,'$.metered')=1) as priced,
                sum(json_extract(result,'$.metrics.estimatedNanoUsd'))
                    filter(where json_extract(result,'$.metered')=1) as estimatedNanoUsd,
                sum(json_extract(result,'$.metrics.outputTokens'))
                    filter(where json_extract(result,'$.metrics.seconds')>0) as timedOutput,
                sum(json_extract(result,'$.metrics.seconds'))
                    filter(where json_extract(result,'$.metrics.outputTokens') is not null
                      and json_extract(result,'$.metrics.seconds')>0) as outputSeconds,
                sum(json_extract(result,'$.metered') is not 1) as unmetered,
                coalesce(sum(json_array_length(result,'$.findings')),0) as candidates,
                sum(json_extract(result,'$.verdict')='bug') as flagged,
                sum(json_extract(result,'$.verdict') in ('clean','bug')) as answered,
                coalesce(sum(json_extract(result,'$.metrics.seconds')),0) as seconds,
                count(json_extract(result,'$.metrics.seconds')) as timed,
                sum(json_extract(result,'$.metrics.resources.cpuSeconds')) as cpu,
                max(json_extract(result,'$.metrics.resources.peakPssMiB')) as peakPssMiB,
                max(json_extract(result,'$.metrics.resources.peakRssMiB')) as peakRssMiB
                from {table} r where plan in ({marks}) group by 1,2""",
            plans,
        ):
            bucket = buckets.setdefault((row["worker"], row["checker"]), Counter())
            bucket.update(
                attempts=row["attempts"],
                tokens=row["tokens"],
                unmetered=row["unmetered"],
                candidates=0 if checking else row["candidates"],
                flagged=0 if checking else row["flagged"],
                answered=0 if checking else row["answered"],
                checks=row["attempts"] if checking else 0,
                uncertain=0 if checking else row["uncertain"] or 0,
                timeouts=0 if checking else row["timeouts"] or 0,
                rateLimits=0 if checking else row["rateLimits"] or 0,
                contextStops=0 if checking else row["contextStops"] or 0,
                invalidReplies=0 if checking else row["invalidReplies"] or 0,
                seconds=row["seconds"],
                timed=row["timed"],
                timedOutput=row["timedOutput"] or 0,
                outputSeconds=row["outputSeconds"] or 0,
                contextMeasured=row["contextMeasured"],
                rejectedRequests=row["rejectedRequests"] or 0,
                priced=row["priced"],
                estimatedNanoUsd=row["estimatedNanoUsd"] or 0,
                controls=0,
                falsePositives=0,
                faults=0,
                flaggedFaults=0,
                abstentions=0,
            )
            if row["lastCompletedAt"]:
                bucket["lastCompletedAt"] = max(
                    bucket.get("lastCompletedAt", ""), row["lastCompletedAt"]
                )
            for field in (
                "contextLimitHits",
                "compactions",
                "compactionFailures",
                "compactionTokens",
                "compactPackets",
                "outputLimits",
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
        if checking:
            # Compare individual advisory votes with the latest independent
            # disposition. No check can label its own claim or change coverage.
            disposition = (
                """(select d.status from finding_decisions d
                where d.plan=r.plan and d.job=r.job and d.attempt=j.tries
                  and d.claim=coalesce(json_extract(r.result,'$.focus.claim'),c.key)
                order by d.version desc limit 1)"""
                if "finding_decisions" in tables
                else "null"
            )
            for worker, override, verdict, decision, n in conn.execute(
                f"""select {WORKER}, {checker}, json_extract(c.value, '$.verdict'),
                    {disposition}, count(*) from sweep_checks r join sweep_jobs j using(plan,job)
                    left join json_each(r.result, '$.checks') c
                    where r.plan in ({marks}) group by 1,2,3,4""",
                plans,
            ):
                bucket = buckets[worker, override]
                field = {
                    "bug": "checkSupports",
                    "clean": "checkRejects",
                    "uncertain": "checkUncertain",
                }.get(verdict, "checkIncomplete")
                bucket[field] += n
                if verdict in ("bug", "clean") and decision in (
                    "confirmed",
                    "dismissed",
                ):
                    prefix = "supported" if verdict == "bug" else "rejected"
                    bucket[prefix + decision.title()] += n
        # Historical reviews predate price capture. Only price complete meters.
        if (
            profile.get("provider") == "openai"
            and profile.get("model") in pricing.RATES
        ):
            for worker, override, encoded in conn.execute(
                f"""select {WORKER}, {checker}, json_extract(result,'$.metrics') from {table} r where plan in ({marks})
                    and json_extract(result,'$.manual') is not 1 and json_extract(result,'$.metered')=1
                    and json_extract(result,'$.metrics.pricingAsOf') is null""",
                plans,
            ):
                cost = pricing.recorded(
                    json.loads(override) if override else profile,
                    json.loads(encoded or "{}"),
                )
                if cost is not None:
                    buckets[worker, override]["estimatedNanoUsd"] += cost
                    buckets[worker, override]["priced"] += 1
    if (
        "review_controls" in tables
        and conn.execute("select 1 from review_controls limit 1").fetchone()
    ):
        for worker, label, count, flagged, abstained in conn.execute(
            f"""select {WORKER}, c.status,
                sum(j.state in ('clean','bug')), sum(j.state='bug'), sum(j.state='uncertain')
                from sweep_results r join sweep_jobs j using(plan,job)
                join sweep_plans p on p.id=j.plan join files f on f.gen=p.gen and f.path=j.path
                join review_controls c on c.prompt=r.prompt and c.blob=f.blob and c.path=j.path
                where j.plan in ({marks}) and j.hi>0 and j.tries=r.attempt
                  and c.status in ('clean','faulty') and c.version=(
                    select max(v.version) from review_controls v where v.prompt=c.prompt
                    and v.blob=c.blob and v.path=c.path)
                group by 1,2""",
            plans,
        ):
            buckets[worker, None]["abstentions"] += abstained
            if label == "clean":
                buckets[worker, None].update(controls=count, falsePositives=flagged)
            else:
                buckets[worker, None].update(faults=count, flaggedFaults=flagged)
    if "finding_decisions" in tables:
        for worker, status, count, locations in conn.execute(
            f"""select {WORKER}, d.status, count(*),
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
            if (worker, None) in buckets and status in ("confirmed", "dismissed"):
                buckets[worker, None][status] += count
                if status == "confirmed":
                    buckets[worker, None]["confirmedLocations"] = locations
    rows = []
    for (worker, override), stats in sorted(
        buckets.items(),
        key=lambda pair: (pair[0][0] == "manual", pair[0][0], pair[0][1] or ""),
    ):
        manual = worker == "manual"
        cpu = stats.pop("cpu", None)
        rows.append(
            {
                "cpuSeconds": round(cpu, 3) if cpu is not None else None,
                "peakPssMiB": stats.pop("peakPssMiB", None),
                "peakRssMiB": stats.pop("peakRssMiB", None),
                "manual": manual,
                "worker": worker,
                **{k: stats[k] for k in CHECK_FIELDS},
                **_identity(json.loads(override) if override else profile, manual),
                "confirmed": stats["confirmed"],
                "confirmedLocations": stats["confirmedLocations"],
                "dismissed": stats["dismissed"],
                **stats,
                **_rates(stats),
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
            "scorecard": [],
            "workerScorecard": [],
            "pricingAsOf": pricing.AS_OF,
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
        if {"sweep_checks", "sweep_jobs", "sweep_results"} <= tables:
            from . import spot

            result["spotCheck"] = spot.quota(conn, gen)
        builds = conn.execute(
            """select id, manifest, metrics, id in (?,?)
            or id in (select id from builds order by rowid desc limit 10) as recent from builds
            order by rowid desc""",
            (gen, current),
        )
        all_rows = []
        for key, manifest, metrics, recent in builds:
            config = json.loads(manifest)
            profile = config.get("profile", {})
            queues = list(_queues(conn, key, tables))
            models = _usage(
                conn, [q["plan"] for q in queues if q["prepared"]], tables, profile
            )
            all_rows.extend(dict(m, generation=key) for m in models)
            if not recent:
                continue
            inventory = _inventory(config, json.loads(metrics))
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
        result["scorecard"] = _scorecard(all_rows)
        result["workerScorecard"] = _scorecard(all_rows, by_worker=True)
        return result


def _attempt(number, value, profile):
    metrics = value.get("metrics", {})
    manual = bool(value.get("manual"))
    cost = (
        pricing.recorded(profile, metrics)
        if value.get("metered") and not manual
        else None
    )
    return {
        "attempt": number,
        "worker": "manual"
        if manual
        else "direct"
        if metrics.get("worker") == "direct"
        else "pi",
        "verdict": value["verdict"],
        "manual": manual,
        **_identity(profile, manual),
        "metered": bool(value.get("metered")),
        "tokens": metrics.get("tokens"),
        "estimatedUsd": cost / 1e9 if cost is not None else None,
        "pricingAsOf": (
            metrics.get("pricingAsOf", pricing.AS_OF) if cost is not None else None
        ),
        **{
            k: metrics.get(k)
            for k in (
                "inputTokens",
                "outputTokens",
                "cached",
                "cacheWriteTokens",
                "reasoningTokens",
                "contextWindow",
                "contextLimitHits",
                "peakTurnTokens",
                "compactPacket",
                "compactions",
                "compactionFailures",
                "compactionTokens",
                "tokensBeforeCompaction",
                "estimatedTokensAfter",
                "rejectedRequests",
                "rejectionStatus",
                "httpResponses",
                "completedAt",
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
            votes = value.get("checks", [])
            focus = value.get("focus")
            if focus and votes:
                votes = [
                    votes[0] if i == focus["claim"] else None
                    for i in range(len(latest["findings"]))
                ]
            checks.append(
                {
                    **_attempt(number, value, value.get("checker", profile)),
                    "checks": votes,
                    "focus": focus,
                }
            )
    if queue["scope"] == "links":
        edge = json.loads(
            conn.execute(
                "select edge from sweep_links where plan=? and job=?", key
            ).fetchone()[0]
        )
    verdicts = {}
    control = None
    if (
        "review_controls" in tables
        and queue["scope"] == "source"
        and row["state"] in (*sweep.DONE, "uncertain")
    ):
        gen = conn.execute(
            "select gen from sweep_plans where id=?", (queue["plan"],)
        ).fetchone()[0]
        control = decisions.control(conn, gen, *key, row["tries"])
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
        "control": control,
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
    checker="",
    effort="",
):
    """Bounded keyset page. Pass next back as after with the same filters."""
    filters = {
        "findings": "state='bug'",
        "gaps": "state not in ('clean','bug')",
        "ledger": "1",
        "activity": "state!='pending'",
    }
    signals = {
        "supported": "bug",
        "rejected": "clean",
        "undecided": "uncertain",
        "unchecked": None,
    }
    decision = kind in ("open", "confirmed", "dismissed")
    if isinstance(kind, str) and kind in signals:
        filters[kind] = filters["findings"]
    require(
        isinstance(kind, str) and (decision or kind in filters), "unknown ledger filter"
    )
    require(isinstance(search, str) and len(search) <= 512, "Invalid path search.")
    require(
        by in ("", "manual", "model", "direct", "pi", "direct-check", "pi-check"),
        "Invalid reviewer.",
    )
    require(
        isinstance(checker, str)
        and len(checker) <= 200
        and isinstance(effort, str)
        and len(effort) <= 20
        and (not (checker or effort) or (checker and by.endswith("-check"))),
        "Select a check worker to filter by checker model.",
    )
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
        if kind == "unchecked" and "sweep_checks" in tables:
            conditions.append(
                """not exists(select 1 from sweep_checks c where c.plan=j.plan and c.job=j.job
                   and (json_type(c.result,'$.focus') is null or
                     (select json_array_length(r.result,'$.findings') from sweep_results r
                       where r.plan=j.plan and r.job=j.job and r.attempt=j.tries)=1))"""
            )
        signal = signals.get(kind)
        if signal or by.endswith("-check"):
            if "sweep_checks" not in tables:
                conditions.append("0")
            else:
                # Match the vote and reviewer on the same attempt. A manual
                # retry may have superseded an incomplete check by another worker.
                match = ["r.plan=j.plan", "r.job=j.job"]
                votes = ""
                if signal:
                    votes = "left join json_each(r.result,'$.checks') v"
                    match.append("""r.attempt=(select max(x.attempt) from sweep_checks x
                        where x.plan=r.plan and x.job=r.job)""")
                    match.append(
                        "coalesce(json_extract(v.value,'$.verdict'),'uncertain')=?"
                    )
                    params.append(signal)
                if by.endswith("-check"):
                    match.append(f"{WORKER}=?")
                    params.append(by.removesuffix("-check"))
                if checker and gen:
                    base = conn.execute(
                        """select json_extract(manifest,'$.profile.model'),
                           json_extract(manifest,'$.profile.effort') from builds where id=?""",
                        (gen,),
                    ).fetchone()
                    match.append("""coalesce(json_extract(r.result,'$.checker.model'),?)=?
                        and coalesce(case when json_type(r.result,'$.checker') is null then ?
                        else json_extract(r.result,'$.checker.effort') end,'')=?""")
                    params.extend((base[0], checker, base[1], effort))
                conditions.append(
                    f"""exists(select 1 from sweep_checks r {votes} where {" and ".join(match)})"""
                )
        if by and not by.endswith("-check"):
            condition = (
                "json_extract(r.result,'$.manual') is not 1"
                if by == "model"
                else f"{WORKER}=?"
            )
            conditions.append(f"""exists(select 1 from sweep_results r
                where r.plan=j.plan and r.job=j.job and r.attempt=j.tries and {condition})""")
            if by != "model":
                params.append(by)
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
                    where plan=? and job>=? and {" and ".join(conditions)} order by job limit ?""",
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
