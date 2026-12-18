"""Replay every prompt with the pinned local inputs and compare it to Pi's usage receipt."""

import json
from hashlib import sha256

from lab.enterprise import challenge, sweep
from lab.enterprise.catalog import connect, pin
from lab.v2.index import digest, require
from scripts import expand_cases, expand_check, expand_relations
from scripts.expand_public import OUT, ROOT
from scripts.expand_report import ledger
from scripts.pass_report import load, write


def verify(row, prompt):
    m = row["result"].get("metrics", {})
    require(digest(prompt) == row["prompt"], "ledger drift")
    if not m:
        return 0
    require(
        m["promptHash"] == sha256(prompt.encode()).hexdigest(), "different Pi input"
    )
    require(not m["tools"] and not m["opened"], "unexpected tool access")
    return 1


def main():
    summary = {}
    contract = {}
    for name in (
        "contracts",
        "history",
        "relations",
        "nemotron",
        "check",
        "nemotron-check",
    ):
        expected = load(OUT / f"{name}-plan.json")
        if name == "nemotron":
            prompts = {(1, i): s for (p, i), s in contract.items() if p == 2}
            require(
                expected["items"] == load(OUT / "contracts-plan.json")["items"],
                "mismatched controls",
            )
        else:
            if name.endswith("check"):
                plan, prompts = expand_check.build(
                    "contracts" if name == "check" else "nemotron"
                )
            elif name == "relations":
                plan, prompts = expand_relations.build()
            else:
                plan, prompts = expand_cases.build(name)
                if name == "contracts":
                    contract = prompts
            require(plan == expected, "changed prompts")
        for p, i, h in expected["jobs"]:
            require(h == digest(prompts[p, i]), "unpaired prompts")
        rows = [json.loads(line) for line in ledger(name, False).splitlines()]
        confirmed = sum(verify(r, prompts[r["pass"], r["item"]]) for r in rows)
        summary[name] = {"attempts": len(rows), "verified": confirmed}
    db = connect(ROOT / "merged.sqlite")
    gen = pin(db)[0]
    plans = {
        q["pass"] + ("-links" if q["scope"] == "links" else ""): q["plan"]
        for q in load(OUT / "campaign.json")["queues"]
    }
    for name in ["public", "public-checks"]:
        rows = [json.loads(line) for line in ledger(name, False).splitlines()]
        confirmed = 0
        for r in rows:
            job = db.execute(
                """select j.*, r.result as claims from sweep_jobs j join sweep_results r using(plan,job)
                  where j.plan=? and j.job=? and r.attempt=j.tries""",
                (plans[r["queue"]], r["job"]),
            ).fetchone()
            prompt = (
                challenge.render(db, gen, job)
                if name.endswith("checks")
                else sweep.render(db, gen, job, r["attempt"])
            )
            confirmed += verify(r, prompt)
        summary[name] = {"attempts": len(rows), "verified": confirmed}
    print(summary)
    write(OUT / "verified-inputs.json", summary)


if __name__ == "__main__":
    main()
