"""Run complete, independent reviews of the same inventory with shared limits."""

import heapq
import time
from collections import Counter
from itertools import islice

from lab import engine
from lab.v2.index import require

from . import challenge, direct, sweep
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


def schedule(db, plans, recover, *, checks=False):
    # Reach the entire inventory before spending another pass on the same items.
    # At equal job number, admit a source and a link. No ranking or answer reuse.
    for name in ("connected", "behavior", "general"):
        if (name, False) not in plans:
            continue
        yield from heapq.merge(
            *(
                challenge.pending(db, plans[name, links])
                if checks
                else pages(db, plans[name, links], recover)
                for links in (False, True)
            ),
            key=lambda r: r["job"],
        )


def status(db, gen, plans, *, show_checks=False):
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
                **(
                    {"unchecked": challenge.pending_count(db, plan)}
                    if show_checks
                    else {}
                ),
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
        **({"unchecked": sum(q["unchecked"] for q in queues)} if show_checks else {}),
        "meaning": "Counts reviews across selected queues. Flags still require independent verification.",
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
    review_pass=None,
    direct_worker=False,
    check_count=0,
    check_worker=None,
    check_model=None,
    check_effort=None,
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
    gen, manifest = pin(db)
    require(review_pass is None or review_pass in sweep.PASSES, "invalid review pass")
    require(
        type(check_count) is int and 0 <= check_count <= count,
        "check count must fit the campaign count",
    )
    require(
        check_worker is None or (check_count and check_worker in ("pi", "direct")),
        "select a check worker only with --check-count",
    )
    require(
        check_effort is None or check_model, "select a check model with --check-effort"
    )
    check_profile = None
    if check_model:
        require(check_count, "set --check-count when selecting a check model")
        require(check_model in engine.PACKET_MODELS, "unsupported check model")
        check_profile = {
            "provider": "openai",
            "model": check_model,
            "effort": check_effort or "default",
        }
        sweep.validate_profile(check_profile, True)
    provider = manifest.get("profile", {}).get("provider", "local")
    if check_profile:
        require(provider == "openai", "An OpenAI check model requires an OpenAI inventory")
    if direct_worker or check_worker == "direct":
        require(
            provider in ("local", "openai", "nvidia"),
            "Unknown direct campaign provider",
        )
    worker = direct.trial if direct_worker else (trial or engine.trial)
    checker = {"direct": direct.trial, "pi": engine.trial, None: worker}[check_worker]
    if live and check_count:
        # Discover a missing second runtime before any billed work on the first.
        profile = manifest.get("profile", {})
        sweep.validate_profile(profile, hosted)
        if checker is not worker:
            for transport in (worker, checker):
                sweep.require_worker(profile.get("provider", "local"), transport)
    if observer:
        observer.check(db, gen)
    plans = {}
    for name in [review_pass] if review_pass else sweep.PASSES:
        for links in (False, True):
            if observer:
                observer.preparing(name, links)
            plans[name, links] = sweep.setup(db, gen, links, name)
    if not live:
        return status(db, gen, plans, show_checks=bool(check_count))
    spent = finished = 0
    rounds = []
    # Clear an earlier backlog first so a small recurring batch cannot starve
    # checks. Spend any spare check allowance on new findings after discovery.
    checked = 0
    for stage, output in [
        ("backlog", output_tokens),
        ("initial", output_tokens),
        ("recovery", recover_output),
        ("checks", output_tokens),
    ]:
        checking = stage in ("backlog", "checks")
        recover = stage == "recovery"
        if checking and checked >= check_count:
            continue
        if not output:
            continue
        remaining = deadline - time.time()
        if finished >= count or tokens - spent < sweep.RESERVE or remaining <= 0:
            break
        if pin(db)[0] != gen:
            break
        if observer:
            observer.reviewing(plans, recover)
        limit = (
            min(check_count - checked, count - finished)
            if checking
            else count - finished
        )
        batch = sweep.dispatch(
            db,
            gen=gen,
            plan=None,
            live=True,
            workers=workers,
            count=limit,
            tokens=tokens - spent,
            seconds=seconds,
            campaign_deadline=deadline,
            hosted=hosted,
            output_tokens=output,
            retry=False,
            schedule=islice(schedule(db, plans, recover, checks=checking), limit),
            countercheck=checking,
            check_profile=check_profile if checking else None,
            observer=observer,
            guard=guard,
            collect_docs=collect_docs,
            use_docs=use_docs,
            trial=checker if checking else worker,
        )
        rounds.append(
            {
                "stage": stage,
                "outputTokens": output,
                **batch,
            }
        )
        spent += batch["tokens"]
        finished += batch["attempted"]
        if checking:
            checked += batch["attempted"]
            if batch["stop"] == "count" and finished < count:
                continue
        if batch["stop"] != "batch exhausted":
            break
    stop = rounds[-1]["stop"] if rounds else "deadline"
    if stop in ("batch exhausted", "budget") and finished >= count and spent <= tokens:
        stop = "count"
    elif stop == "batch exhausted" or (stop == "count" and finished < count):
        if tokens - spent < sweep.RESERVE:
            stop = "budget"
        elif time.time() >= deadline:
            stop = "deadline"
    switched = pin(db)[0] != gen
    # The operator dashboard already maintains counts from the database.
    result = (
        {"generation": gen}
        if switched or observer
        else status(db, gen, plans, show_checks=bool(check_count))
    )
    result["batch"] = {
        "rounds": rounds,
        "checks": checked,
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
    p.add_argument(
        "--pass",
        dest="review_pass",
        choices=sweep.PASSES,
        help="limit discovery and checks to one pass, including its links",
    )
    p.add_argument(
        "--direct",
        dest="direct_worker",
        action="store_true",
        help="use direct local, OpenAI or NVIDIA packets for this campaign",
    )
    p.add_argument(
        "--check-count",
        type=int,
        default=0,
        help="maximum follow-up calls within the overall count, default zero",
    )
    p.add_argument(
        "--check-worker",
        choices=("pi", "direct"),
        help="worker for advisory checks, defaults to the discovery worker and same model",
    )
    p.add_argument(
        "--check-model",
        choices=tuple(engine.PACKET_MODELS),
        help="optional OpenAI checker for OpenAI campaigns only",
    )
    p.add_argument(
        "--check-effort",
        choices=("default", "low", "medium", "high"),
        help="effort for --check-model, required for reasoning models",
    )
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
