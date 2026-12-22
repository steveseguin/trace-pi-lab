"""Export every current sweep candidate, keeping contradictory reviews visible."""

import csv
import json
import os
import re
import tempfile
from pathlib import Path

from . import decisions, sweep
from .catalog import pin

FIELDS = [
    "path",
    "line",
    "revision",
    "distinct_passes",
    "scope",
    "pass",
    "job",
    "claim",
    "priority",
    "title",
    "trigger",
    "expected",
    "actual",
    "impact",
    "status",
    "challenge_verdict",
    "challenge_reason",
    "link_path",
    "link_first",
    "link_last",
    "link_revision",
    "generation",
    "plan",
    "attempt",
    "challenge_attempt",
    "model",
    "provider",
    "effort",
    "review_tokens",
    "operator_status",
    "operator_note",
    "reviewed_utc",
]
FORMULA = re.compile(r"^[\s\x00-\x1f\ufeff]*[=+@\-＝＋＠－\r\n\t]")


def configure(sub):
    parser = sub.add_parser("triage", help=__doc__)
    parser.add_argument("--csv", dest="output", type=Path, required=True)


def _safe(value):
    if isinstance(value, str) and FORMULA.match(value):
        return "'" + value
    return value


def _rows(db, plans, config, gen):
    repos = config["repos"]
    # Group only narrow references. Keep claim bodies out of the grouping key
    # and use the original claim position to align each challenge independently.
    values = ",".join("(?,?,?)" for _ in plans)
    rows = db.execute(
        f"""with plans(plan,scope,pass) as (values {values}),
        claims as (
            select p.*,j.job,j.path,j.tries,f.key as idx,json_extract(f.value,'$.line') as line
            from plans p join sweep_jobs j using(plan)
            join sweep_results r on r.plan=j.plan and r.job=j.job and r.attempt=j.tries
            join json_each(r.result,'$.findings') f
            where j.state='bug'
        ), totals as (
            select path,line,count(distinct pass) as passes from claims group by path,line
        )
        select x.*,t.passes,l.edge,r.result,c.attempt,c.result as challenge
        from claims x join totals t using(path,line)
        join sweep_results r on r.plan=x.plan and r.job=x.job and r.attempt=x.tries
        left join sweep_links l on l.plan=x.plan and l.job=x.job
        left join sweep_checks c on c.plan=x.plan and c.job=x.job and c.attempt=(
            select max(attempt) from sweep_checks where plan=x.plan and job=x.job)
        order by x.path,x.line,x.scope,x.pass,x.job,x.idx""",
        [value for plan in plans for value in plan],
    )

    def revision(path):
        return repos[path.split("/", 1)[0]]["revision"]

    for row in rows:
        idx = row["idx"]
        result = json.loads(row["result"])
        claim = result["findings"][idx]
        profile = (
            {"model": "Manual submission", "provider": "manual"}
            if result.get("manual")
            else config.get("profile", {})
        )
        decision = decisions.latest(db, row["plan"], row["job"], row["tries"]).get(
            idx, {}
        )
        check = (
            json.loads(row["challenge"])
            if row["challenge"]
            else {"verdict": "unchecked"}
        )
        focus = check.get("focus")
        if focus and focus["claim"] != idx:
            check = {"verdict": "unchecked"}
        elif "checks" in check:
            check = check["checks"][0 if focus else idx]
        path, first, last = (
            json.loads(row["edge"])[-3:] if row["edge"] else ("", "", "")
        )
        yield (
            row["path"],
            row["line"],
            revision(row["path"]),
            row["passes"],
            row["scope"],
            row["pass"],
            row["job"],
            idx + 1,
            claim["priority"],
            claim["title"],
            claim["trigger"],
            claim["expected"],
            claim["actual"],
            claim["impact"],
            claim.get("state", "candidate"),
            check["verdict"],
            check.get("reason", ""),
            path,
            first,
            last,
            revision(path) if path else "",
            gen,
            row["plan"],
            row["tries"],
            row["attempt"] if check["verdict"] != "unchecked" else None,
            profile.get("model", ""),
            profile.get("provider", "local"),
            profile.get("effort", ""),
            result.get("metrics", {}).get("tokens", ""),
            decision.get("status", "open"),
            decision.get("note", ""),
            decision.get("reviewed", ""),
        )


def apply(db, output):
    output = Path(output)
    count = 0
    # Publish a complete file exclusively, even when two operators choose the same path.
    with tempfile.NamedTemporaryFile(
        dir=output.parent, mode="w", encoding="utf-8", newline=""
    ) as tmp:
        writer = csv.writer(tmp, quoting=csv.QUOTE_ALL)
        writer.writerow(FIELDS)
        with db:
            db.execute("begin")
            gen, config = pin(db)
            exists = db.execute(
                "select 1 from sqlite_master where type='table' and name='sweep_plans'"
            ).fetchone()
            active = set()
            if exists:
                active = {
                    r[0]
                    for r in db.execute(
                        "select id from sweep_plans where gen=?", (gen,)
                    )
                }
            plans = []
            for scope in ("source", "links"):
                for name in sweep.PASSES:
                    plan = sweep.plan_id(gen, scope == "links", name)
                    if plan in active:
                        plans.append((plan, scope, name))
            if plans:
                for row in _rows(db, plans, config, gen):
                    writer.writerow(map(_safe, row))
                    count += 1
        tmp.flush()
        os.link(tmp.name, output)
    return {
        "generation": gen,
        "csv": str(output),
        "plans": len(plans),
        "candidates": count,
    }
