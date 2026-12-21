"""Browse pinned source chunks. File paths always refer to the database."""

import json

from lab.v2.index import require

from . import insights, sweep

PAGE = 40


def _queue(conn, generation, name):
    require(bool(generation), "Select an inventory.")
    gen, _, tables = insights._context(conn, generation)
    for q in insights._queues(conn, gen, tables):
        if q["pass"] == name and q["scope"] == "source":
            return q, tables
    raise ValueError("Unknown source pass.")


def files(conn, generation, name, search="", kind="all", after=""):
    filters = {
        "all": "1",
        "flagged": "flagged > 0",
        "gaps": "answered < count(*)",
        "done": "answered = count(*)",
    }
    require(kind in filters and len(search) <= 512, "Invalid file filter.")
    q, _ = _queue(conn, generation, name)
    result = {**q, "generation": generation, "files": [], "next": None}
    if not q["prepared"]:
        return result
    rows = conn.execute(
        f"""select path,max(last) as lines,count(*) as chunks,
            sum(state in ('clean','bug')) as answered,sum(state='bug') as flagged
            from sweep_jobs where plan=? and path>? and instr(lower(path),lower(?))>0
            group by path having {filters[kind]} order by path limit ?""",
        (q["plan"], after, search, PAGE + 1),
    ).fetchall()
    result["files"] = [dict(r) for r in rows[:PAGE]]
    if len(rows) > PAGE:
        result["next"] = rows[PAGE - 1]["path"]
    return result


def _matches(conn, generation, name, path, job, plan):
    """Compare final reviews only when both the packet and pinned file match."""
    prompt = conn.execute(
        "select prompt from sweep_results where plan=? and job=? and attempt=?",
        (plan, job["job"], job["tries"]),
    ).fetchone()
    if not prompt:
        return []
    matches = []
    for (gen,) in conn.execute(
        """select id from builds where id in (select id from builds order by rowid desc limit 10)
           or id in (select gen from live) order by rowid desc"""
    ):
        if gen == generation:
            continue
        other = sweep.plan_id(gen, False, name)
        row = conn.execute(
            f"""select {insights.WORKER} as worker,j.job,j.state,json_array_length(r.result,'$.findings') as candidates,
                      json_extract(r.result,'$.metrics.tokens') as tokens,
                      json_extract(r.result,'$.manual') is 1 as manual,
                      json_extract(b.manifest,'$.profile') as profile
               from sweep_jobs j join sweep_results r on j.plan=r.plan and j.job=r.job
               join builds b on b.id=?
               join files f on f.gen=b.id and f.path=j.path
               join files original on original.gen=? and original.path=f.path and original.blob=f.blob
               where j.plan=? and j.path=? and j.lo=? and j.hi=?
                 and j.tries=r.attempt and r.prompt=?""",
            (gen, generation, other, path, job["lo"], job["hi"], prompt[0]),
        ).fetchone()
        if row:
            data = dict(row)
            profile = json.loads(data.pop("profile") or "{}")
            matches.append(
                {
                    "generation": gen,
                    **data,
                    **insights._identity(profile, data["manual"]),
                }
            )
    return matches


def chunk(conn, generation, name, path, number=0):
    q, tables = _queue(conn, generation, name)
    require(q["prepared"] and 0 <= number < 2**53, "Unknown source queue or chunk.")
    rows = conn.execute(
        """select j.job,j.first,j.last,j.state,j.tries,j.lo,j.hi,
                  coalesce(json_array_length(r.result,'$.findings'),0) as candidates
           from sweep_jobs j left join sweep_results r
             on j.plan=r.plan and j.job=r.job and j.tries=r.attempt
           where j.plan=? and j.path=? order by j.job""",
        (q["plan"], path),
    ).fetchall()
    require(rows, "No source chunks for this file in the selected pass.")
    if not number:
        number = next((r["job"] for r in rows if r["state"] == "bug"), rows[0]["job"])
    job = next((r for r in rows if r["job"] == number), None)
    require(job, "The chunk does not belong to this file.")
    config = json.loads(
        conn.execute(
            "select manifest from builds where id=?", (generation,)
        ).fetchone()[0]
    )
    record = insights._record(
        conn,
        tables,
        config,
        q,
        (number, path, job["first"], job["last"], job["state"], job["tries"]),
    )
    body = sweep.source(conn, generation, path)[0]
    lo, hi = job["lo"], job["hi"]
    require(
        0 <= lo < hi <= len(body) and hi - lo <= sweep.CHARS, "Invalid chunk bounds."
    )
    # Consecutive chunks can share one very long line. A single unresolved
    # fragment keeps that whole line outstanding.
    missing = end = 0
    for row in rows:
        if row["state"] not in sweep.DONE:
            missing += row["last"] - max(end, row["first"] - 1)
            end = row["last"]
    return {
        "generation": generation,
        "record": record,
        "matches": _matches(conn, generation, name, path, job, q["plan"]),
        "chunks": [dict(r) for r in rows],
        "lines": rows[-1]["last"],
        "reviewed": rows[-1]["last"] - missing,
        "source": body[lo:hi],
        "fragment": (lo > 0 and body[lo - 1] not in "\n\r")
        or (hi < len(body) and body[hi - 1] not in "\n\r"),
    }
