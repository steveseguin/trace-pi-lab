"""Independent evidence and model comparisons for the imported backlog."""

import json
from collections import Counter, defaultdict
from itertools import combinations

from lab.v2.index import require

from . import leads, pricing, sweep
from .catalog import pin


def grade(
    db, *, batch, issue, version, status, note, cause="", severity="", matches=None
):
    require(
        status in ("confirmed", "rejected", "open", "uncertain")
        and type(version) is int,
        "Invalid decision.",
    )
    require(
        isinstance(note, str)
        and len(note) <= 4000
        and (status == "open" or note.strip()),
        "Record evidence for this decision.",
    )
    require(
        isinstance(cause, str)
        and len(cause) <= 200
        and severity in ("", "P1", "P2", "P3", "P4"),
        "Check cause or severity.",
    )
    matches = {} if matches is None else matches
    require(
        isinstance(matches, dict)
        and all(v in ("same", "different") for v in matches.values()),
        "Choose a valid blind match.",
    )
    with db:
        db.execute("begin immediate")
        record = detail(db, batch, issue)
        require(
            record["grade"]["version"] == version,
            "Decision changed. Reload before saving.",
        )
        require(
            matches.keys()
            <= {
                str(c["id"])
                for c in record["reviews"]
                if c["mode"] == "blind" and c["verdict"] == "bug"
            },
            "Only a blind flag on this region can be matched.",
        )
        data = {
            "status": status,
            "note": note.strip(),
            "cause": cause.strip(),
            "severity": severity,
            "matches": matches,
        }
        db.execute(
            "insert into lead_grades(issue,version,grade) values(?,?,?)",
            (issue, version + 1, json.dumps(data)),
        )
        return {**data, "version": version + 1}


def label(call, decision):
    verdict = call["verdict"]
    if call["mode"] == "blind" and verdict == "bug":
        return decision.get("matches", {}).get(str(call["id"]), "check match")
    if call["mode"] == "blind" and verdict == "clean":
        return "no flag"
    return {"clean": "refuted", "bug": "supported"}.get(verdict, verdict)


def outcomes(call, decision):
    answer = label(call, decision)
    if answer in ("supported", "same"):
        return True
    if answer in ("refuted", "no flag", "different"):
        return False
    return None


def failure_reason(call):
    """One primary reason per failed attempt. Abstaining is a valid response."""
    if call["verdict"] == "interrupted":
        return "Interrupted or in flight"
    if call["verdict"] != "incomplete":
        return None
    status = call.get("metrics", {}).get("status")
    if status == "format" and call["metrics"].get("format") == "empty":
        return "Empty final answer"
    if status == "ok" and not call.get("metered"):
        return "Usage missing or inconsistent"
    return {
        "length": "Output cap",
        "context_limit": "Context limit",
        "ok": "Invalid answer",
        "format": "Invalid format",
        "unmetered": "Usage missing or inconsistent",
        "server": "Provider server error",
        "provider": "Invalid provider response",
        "network": "Network error",
        "rate": "Rate limit",
        "quota": "Quota exhausted",
        "auth": "Authentication error",
        "denied": "Access denied",
        "model": "Model unavailable",
        "model_mismatch": "Server returned another model ID",
        "invalid": "Rejected request",
        "idle": "Idle timeout",
        "timeout": "Timeout",
    }.get(status, "Other failure")


def detail(db, batch, issue):
    cohort = leads.load(db, batch)
    item = next((i for i in cohort["items"] if i["id"] == issue), None)
    require(item, "Unknown finding.")
    history = [
        dict(version=v, reviewed=t, **json.loads(g))
        for v, g, t in db.execute(
            "select version,grade,reviewed from lead_grades where issue=? order by version desc",
            (issue,),
        )
    ]
    grade = history[0] if history else {"version": 0, "status": "open"}
    reviews = []
    lines = []
    job = None
    if "blind" in item:
        gen = cohort["generation"]
        body = sweep.source(db, gen, item["path"])[0]
        lines = [
            [i, s]
            for i, s in enumerate(body.splitlines(), 1)
            if item["first"] - 10 <= i <= item["last"] + 10
        ]
        plan = sweep.plan_id(gen, False, "behavior")
        if db.execute("select 1 from sqlite_master where name='sweep_jobs'").fetchone():
            match = db.execute(
                "select job from sweep_jobs where plan=? and path=? and lo=?",
                (plan, item["path"], item["region"][0]),
            ).fetchone()
            job = match[0] if match else None
        for mode in leads.MODES:
            for r in db.execute(
                "select * from lead_calls where task=? order by id desc",
                (leads.task(item, mode),),
            ):
                call = dict(r)
                call.update(json.loads(call.pop("result")))
                call.update(
                    profile=json.loads(call["profile"]),
                    label=label(call, grade),
                    failure=failure_reason(call),
                )
                reviews.append(call)
    return {
        **item,
        "history": history,
        "grade": grade,
        "reviews": reviews,
        "lines": lines,
        "job": job,
        "generation": cohort["generation"],
    }


def report(
    db,
    *,
    batch=None,
    sample=0,
    seed="pilot",
    legacy_sample=False,
    kind="all",
    search="",
    offset=0,
    full=False,
):
    data = leads.load(db, batch, sample, seed, legacy_sample=legacy_sample)
    items = data.pop("items")
    grades = {
        k: json.loads(v)
        for k, v in db.execute(
            """select issue,grade from lead_grades g where version=(select max(version) from lead_grades g2 where g2.issue=g.issue)"""
        )
    }
    tasks = {leads.task(i, m) for i in items if "blind" in i for m in leads.MODES}
    totals = defaultdict(Counter)
    failures = defaultdict(Counter)
    latest = defaultdict(dict)
    for r in db.execute(
        "select * from lead_calls where scope=? order by id", (data["scope"],)
    ):
        if r["task"] not in tasks:
            continue
        result = json.loads(r["result"])
        result.update(id=r["id"], mode=r["mode"], prompt=r["prompt"])
        key = (r["mode"], r["profile"])
        latest[r["task"]][key] = result
        counters = totals[key]
        if r["reused"]:
            counters["reused"] += 1
            continue
        counters["attempts"] += 1
        reason = failure_reason(result)
        if reason:
            failures[key][reason] += 1
        if result["verdict"] == "uncertain":
            counters["abstentions"] += 1
        metrics = result.get("metrics", {})
        counters["tokens"] += metrics.get("tokens", 0)
        counters["unmetered"] += int(not result.get("metered"))
        counters["seconds"] += metrics.get("seconds") or 0
        counters["timed"] += int(metrics.get("seconds") is not None)
        counters["limitHits"] += metrics.get("contextLimitHits") or 0
        counters["compactions"] += metrics.get("compactions") or 0
        counters["measured"] += int("contextLimitHits" in metrics)
        price = (
            pricing.recorded(json.loads(r["profile"]), metrics)
            if result.get("metered")
            else None
        )
        if price is not None:
            counters["priced"] += 1
            counters["nanoUsd"] += price
    keys = sorted(totals, key=lambda k: (leads.MODES.index(k[0]), k[1]))
    positions = {k: i for i, k in enumerate(keys)}
    pairs = defaultdict(Counter)
    counts = Counter()
    rows = []
    causes = set()
    attempted_causes = defaultdict(set)
    matched_causes = defaultdict(set)
    require(
        kind
        in (
            "all",
            "ready",
            "unmapped",
            "disputed",
            "match",
            "incomplete",
            "unreviewed",
            "open",
            "confirmed",
            "rejected",
            "uncertain",
        )
        and offset >= 0,
        "Invalid report filter.",
    )
    for i in items:
        g = grades.get(i["id"], {"status": "open"})
        status = g["status"]
        mapped = "blind" in i
        calls = (
            {key: c for m in leads.MODES for key, c in latest[leads.task(i, m)].items()}
            if mapped
            else {}
        )
        labels = [label(calls[k], g) if k in calls else None for k in keys]
        answers = {k: outcomes(c, g) for k, c in calls.items()}
        resolved = status in ("confirmed", "rejected")
        if status == "confirmed" and g.get("cause"):
            causes.add(g["cause"])
        for key, value in answers.items():
            stats = totals[key]
            stats["seen"] += 1
            if resolved:
                stats[status] += 1
            if status == "confirmed" and g.get("cause"):
                attempted_causes[key].add(g["cause"])
                if value is True:
                    matched_causes[key].add(g["cause"])
            stats["awaitingMatch"] += int(label(calls[key], g) == "check match")
            if value is None:
                stats["unresolved"] += 1
            elif resolved:
                stats[
                    {
                        (True, True): "hits",
                        (True, False): "misses",
                        (False, True): "falseFlags",
                        (False, False): "cleared",
                    }[status == "confirmed", value]
                ] += 1
        if resolved:
            for a, b in combinations(sorted(answers), 2):
                if a[0] != b[0] or calls[a]["prompt"] != calls[b]["prompt"]:
                    continue
                pair = pairs[positions[a], positions[b]]
                if answers[a] is None or answers[b] is None:
                    pair["unresolved"] += 1
                else:
                    right = status == "confirmed"
                    pair[
                        (
                            "both"
                            if answers[a] == answers[b] == right
                            else (
                                "neither"
                                if answers[a] == answers[b]
                                else "aOnly"
                                if answers[a] == right
                                else "bOnly"
                            )
                        )
                    ] += 1
        flags = {status, "ready" if mapped else "unmapped"}
        if {
            value
            for (mode, _), value in answers.items()
            if mode != "blind" and value is not None
        } == {True, False}:
            flags.add("disputed")
        if "check match" in labels:
            flags.add("match")
        if "incomplete" in labels or "interrupted" in labels:
            flags.add("incomplete")
        if mapped and not calls:
            flags.add("unreviewed")
        occurrences = i["occurrences"]
        counts.update(flags)
        counts["rows"] += len(occurrences)
        if kind != "all" and kind not in flags:
            continue
        if (
            search.casefold()
            not in " ".join(
                [i["path"], i["claim"], *(o["reference"] for o in occurrences)]
            ).casefold()
        ):
            continue
        original = occurrences[0]
        rows.append(
            dict(
                id=i["id"],
                path=i["path"],
                first=i["first"],
                last=i["last"],
                claim=i["claim"],
                priority=original["priority"],
                reference=original["reference"],
                mapping=i["mapping"],
                copies=len(occurrences),
                status=status,
                disputed="disputed" in flags,
                labels=labels,
                **({"grade": g, "occurrences": occurrences} if full else {}),
            )
        )
    scores = []
    for key in keys:
        c = totals[key]
        # Repeated reports, retries and overlapping tasks can add cost but
        # cannot increase the number of independent causes recovered.
        found = len(matched_causes[key])
        metered = c["attempts"] and not (c["reused"] or c["unmetered"])
        priced = metered and c["priced"] == c["attempts"]
        profile = json.loads(key[1])
        profile.setdefault("worker", "pi")
        scores.append(
            dict(
                mode=key[0],
                profile=profile,
                failures=dict(failures[key]),
                failedAttempts=failures[key].total(),
                abstentions=c["abstentions"],
                confirmedCauses=len(attempted_causes[key]),
                matchedCauses=found,
                causesPerMillionTokens=(
                    ratio(found * 1_000_000, c["tokens"])
                    if metered and attempted_causes[key]
                    else None
                ),
                estimatedUsdPerCause=(
                    c["nanoUsd"] / 1e9 / found if priced and found else None
                ),
                **{
                    n: c[n]
                    for n in (
                        "hits",
                        "misses",
                        "falseFlags",
                        "cleared",
                        "confirmed",
                        "rejected",
                        "unresolved",
                        "awaitingMatch",
                        "seen",
                        "attempts",
                        "tokens",
                        "reused",
                        "timed",
                        "seconds",
                        "priced",
                        "unmetered",
                        "measured",
                        "limitHits",
                        "compactions",
                    )
                },
                estimatedUsd=c["nanoUsd"] / 1e9 if c["priced"] else None,
                hitRate=ratio(c["hits"], c["confirmed"]),
                falseFlagRate=ratio(c["falseFlags"], c["falseFlags"] + c["cleared"]),
            )
        )
    manifest = pin(db, data["generation"])[1]
    return {
        **data,
        "counts": dict(counts),
        "unique": len(items),
        "blindRegions": len({i["blind"] for i in items if "blind" in i}),
        "namedCauses": len(causes),
        "factEvidence": bool(manifest.get("factEvidence")),
        "booleanEvidence": bool(manifest.get("booleanEvidence")),
        "scores": scores,
        "pairs": [dict(a=a, b=b, **pair) for (a, b), pair in pairs.items()],
        "total": len(rows),
        "items": rows if full else rows[offset : offset + 40],
    }


def ratio(n, d):
    return round(n / d, 5) if d else None
