"""Operator dispositions are independent of the original answer and model checks."""

from lab.v2.index import require


def _control_key(db, generation, plan, job, attempt):
    return db.execute(
        """select r.prompt,f.blob,j.path from sweep_results r
           join sweep_jobs j using(plan,job) join sweep_plans p on p.id=j.plan
           join files f on f.gen=p.gen and f.path=j.path
           where r.plan=? and r.job=? and r.attempt=? and p.gen=? and j.tries=r.attempt
             and j.state in ('clean','bug','uncertain')""",
        (plan, job, attempt, generation),
    ).fetchone()


def control(db, generation, plan, job, attempt):
    key = _control_key(db, generation, plan, job, attempt)
    if key:
        row = db.execute(
            """select status,note,version,reviewed from review_controls
               where prompt=? and blob=? and path=? order by version desc limit 1""",
            tuple(key),
        ).fetchone()
        if row:
            return dict(zip(("status", "note", "version", "reviewed"), row))


def save_control(db, *, generation, plan, job, attempt, version, status, note):
    """An independent label applies to every matching review packet."""
    from . import sweep

    require(
        isinstance(generation, str)
        and isinstance(plan, str)
        and all(type(v) is int and 0 <= v < 2**53 for v in (job, attempt, version))
        and any(
            plan == sweep.plan_id(generation, False, name) for name in sweep.PASSES
        ),
        "Invalid source assignment.",
    )
    require(status in ("unlabeled", "clean", "faulty"), "Unknown control label.")
    require(
        isinstance(note, str)
        and 0 < len(note.strip())
        and len(note) <= 2000
        and "\0" not in note,
        "Explain the independent check in up to 2,000 characters.",
    )
    ref = (generation, plan, job, attempt)
    with db:
        db.execute("begin immediate")
        key = _control_key(db, *ref)
        require(key, "Answered source assignment unavailable.")
        previous = control(db, *ref)
        require(
            version == (previous or {}).get("version", 0),
            "Control changed. Reopen the assignment.",
        )
        db.execute(
            """insert into review_controls(prompt,blob,path,version,status,note)
               values (?,?,?,?,?,?)""",
            (*key, version + 1, status, note.strip()),
        )
        return control(db, *ref)


def latest(db, plan, job, attempt):
    rows = db.execute(
        """select claim,status,note,version,reviewed from finding_decisions
           where plan=? and job=? and attempt=? order by claim,version""",
        (plan, job, attempt),
    )
    return {
        i: {"status": status, "note": note, "version": version, "reviewed": reviewed}
        for i, status, note, version, reviewed in rows
    }


def save(db, *, generation, plan, job, attempt, claim, version, status, note):
    require(
        all(type(v) is int and 0 <= v < 2**53 for v in (job, attempt, claim, version))
        and isinstance(plan, str)
        and isinstance(generation, str),
        "Invalid finding reference.",
    )
    require(status in ("open", "confirmed", "dismissed"), "Unknown decision.")
    require(
        isinstance(note, str)
        and len(note) <= 2000
        and "\0" not in note
        and (status == "open" or note.strip()),
        "Record evidence or a reason in up to 2,000 characters.",
    )
    key = (plan, job, attempt)
    with db:
        db.execute("begin immediate")
        row = db.execute(
            """select json_array_length(r.result,'$.findings')
               from sweep_jobs j join sweep_plans p on p.id=j.plan
               join sweep_results r on r.plan=j.plan and r.job=j.job and r.attempt=j.tries
               where j.plan=? and j.job=? and j.tries=? and p.gen=? and j.state='bug'""",
            (*key, generation),
        ).fetchone()
        require(row and claim < (row[0] or 0), "Finding unavailable. Refresh results.")
        previous = latest(db, *key).get(claim)
        require(
            version == (previous["version"] if previous else 0),
            "Another reviewer changed this finding. Refresh and reopen the record.",
        )
        db.execute(
            """insert into finding_decisions(plan,job,attempt,claim,version,status,note)
               values (?,?,?,?,?,?,?)""",
            (*key, claim, version + 1, status, note.strip()),
        )
        return latest(db, *key)[claim]
