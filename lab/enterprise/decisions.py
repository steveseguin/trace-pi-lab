"""Operator dispositions are independent of the original answer and model checks."""

from lab.v2.index import require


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
