"""Run complete, independent reviews of the same inventory with shared limits."""

import heapq
import time
from collections import Counter
from itertools import islice

from lab.v2.index import require

from . import sweep
from .catalog import pin
from .runner import coordinator


def pages(db, plan, recover):
    """Read a bounded page before writes. Avoid a cursor over rows changing state."""
    last = 0
    while True:
        if recover:
            rows = db.execute(
                """select j.* from sweep_jobs j join sweep_results r
                using(plan,job) where j.plan=? and j.job>? and j.state='incomplete'
                and j.tries=1 and r.attempt=1 and json_extract(r.result,'$.metered')=1
                order by j.job limit 128""",
                (plan, last),
            ).fetchall()
        else:
            rows = db.execute(
                """select * from sweep_jobs where plan=? and state='pending'
                                  and job>? order by job limit 128""",
                (plan, last),
            ).fetchall()
        if not rows:
            return
        yield from rows
        last = rows[-1]["job"]


def schedule(db, plans, recover):
    # Reach the entire inventory before spending another pass on the same items.
    # At equal job number, admit a source and a link. No ranking or answer reuse.
    for name in ("connected", "behavior", "general"):
        yield from heapq.merge(
            *(pages(db, plans[name, links], recover) for links in (False, True)),
            key=lambda r: r["job"],
        )


def status(db, gen, plans):
    queues = []
    all_states = Counter()
    calls = tokens = unknown = 0
    for (name, links), plan in plans.items():
        states = dict(
            db.execute(
                "select state,count(*) from sweep_jobs where plan=? group by state",
                (plan,),
            )
        )
        all_states.update(states)
        for table in ("sweep_results", "sweep_checks"):
            n, spent, missing = db.execute(
                f"""select count(*),sum(json_extract(result,'$.metrics.tokens')),
                sum(json_extract(result,'$.metered') is not 1)
                from {table} where plan=?""",
                (plan,),
            ).fetchone()
            calls += n
            tokens += spent or 0
            unknown += missing or 0
        queues.append(
            {
                "pass": name,
                "scope": "links" if links else "source",
                "plan": plan,
                "states": states,
            }
        )
    require(pin(db)[0] == gen, "generation changed during status")
    return {
        "generation": gen,
        "queues": queues,
        "assignments": all_states.total(),
        "attemptsIncludingChallenges": calls,
        "totalTokens": tokens,
        "unmeteredOrInFlight": unknown,
        "states": dict(all_states),
        "outstanding": sum(
            n for state, n in all_states.items() if state not in sweep.DONE
        ),
        "meaning": "Counts reviews across six queues. Flags still require independent verification.",
    }


@coordinator
def apply(
    db,
    *,
    live=False,
    count=500,
    seconds=900,
    tokens=500000,
    workers=2,
    hosted=False,
    output_tokens=4096,
    recover_output=0,
    trial=None,
    observer=None,
    collect_docs=True,
    use_docs=False,
    starts_per_minute=0,
    max_failures=3,
):
    require(
        1 <= count <= 2_000_000
        and 1 <= seconds <= 86400
        and sweep.RESERVE <= tokens <= 2_000_000_000,
        "invalid campaign limits",
    )
    require(
        1 <= workers <= 32
        and 1 <= output_tokens <= 12288
        and (recover_output == 0 or output_tokens <= recover_output <= 12288),
        "invalid worker or output limit",
    )
    guard = sweep.RunGuard(starts_per_minute, max_failures)
    deadline = time.time() + seconds
    gen, _ = pin(db)
    if observer:
        observer.check(db, gen)
    plans = {}
    for name in sweep.PASSES:
        for links in (False, True):
            if observer:
                observer.preparing(name, links)
            plans[name, links] = sweep.setup(db, gen, links, name)
    if not live:
        return status(db, gen, plans)
    spent = finished = 0
    rounds = []
    for recover, output in [(False, output_tokens), (True, recover_output)]:
        if not output:
            break
        remaining = deadline - time.time()
        if finished >= count or tokens - spent < sweep.RESERVE or remaining <= 0:
            break
        if pin(db)[0] != gen:
            break
        if observer:
            observer.reviewing(plans, recover)
        batch = sweep.dispatch(
            db,
            gen=gen,
            plan=None,
            live=True,
            workers=workers,
            count=count - finished,
            tokens=tokens - spent,
            seconds=seconds,
            campaign_deadline=deadline,
            hosted=hosted,
            output_tokens=output,
            retry=False,
            schedule=islice(schedule(db, plans, recover), count - finished),
            observer=observer,
            guard=guard,
            collect_docs=collect_docs,
            use_docs=use_docs,
            **({"trial": trial} if trial else {}),
        )
        rounds.append(
            {
                "stage": "recovery" if recover else "initial",
                "outputTokens": output,
                **batch,
            }
        )
        spent += batch["tokens"]
        finished += batch["attempted"]
        if batch["stop"] != "batch exhausted":
            break
    stop = rounds[-1]["stop"] if rounds else "deadline"
    if stop in ("batch exhausted", "budget") and finished >= count and spent <= tokens:
        stop = "count"
    elif stop == "batch exhausted":
        if tokens - spent < sweep.RESERVE:
            stop = "budget"
        elif time.time() >= deadline:
            stop = "deadline"
    switched = pin(db)[0] != gen
    # The operator dashboard already maintains counts from the database.
    result = {"generation": gen} if switched or observer else status(db, gen, plans)
    result["batch"] = {
        "rounds": rounds,
        "attempted": finished,
        "tokens": spent,
        "stop": "generation changed" if switched else stop,
    }
    return result


def configure(sub):
    p = sub.add_parser("campaign", help=__doc__)
    p.add_argument(
        "--live",
        action="store_true",
        help="without this flag only prepare and count work",
    )
    p.add_argument("--allow-hosted", dest="hosted", action="store_true")
    sweep.guard_options(p)
    sweep.doc_options(p)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--seconds", type=int, default=900)
    p.add_argument("--tokens", type=int, default=500000)
    p.add_argument("--count", type=int, default=500)
    p.add_argument("--output-tokens", type=int, default=4096)
    p.add_argument(
        "--recover-output",
        type=int,
        default=0,
        help="retry metered incomplete jobs once with this output allowance after all initial attempts",
    )
