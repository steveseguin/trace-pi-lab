"""Compare one local model on four generated bugs and four working controls."""

import time
from collections import Counter
from statistics import median

from lab import engine
from lab.v2.index import digest, require

from . import direct, local_chat, sweep
from .catalog import validate_local_model
from .runtime import require_worker


def configure(sub):
    p = sub.add_parser("local-screen", help=__doc__)
    p.add_argument(
        "--port", type=int, required=True, help="loopback or SSH tunnel port"
    )
    p.add_argument("--model", help="exact served ID, required for --live")
    p.add_argument(
        "--live", action="store_true", help="run at most eight synthetic reviews"
    )
    p.add_argument(
        "--pi",
        action="store_true",
        help="use streaming Pi instead of the direct worker",
    )
    p.add_argument("--seconds", type=int, default=480, help="whole screen deadline")
    p.add_argument(
        "--output-tokens", type=int, default=4096, help="output cap per request"
    )
    p.add_argument(
        "--context-window", type=int, help="active server context limit in tokens"
    )


def screen(
    *,
    port,
    model=None,
    live=False,
    pi=False,
    seconds=480,
    output_tokens=4096,
    context_window=None,
):
    # Import the existing screen only for this command. Never read a site
    # inventory, credentials, prior answers or the production score database.
    from scripts.model_cases import grade
    from scripts.swarm_cases import SCREEN, case_data
    from scripts.swarm_models import request

    require(
        1 <= seconds <= 3600 and 1 <= output_tokens <= 12288, "Invalid screen limits."
    )
    profile = {"provider": "local", "model": model, "port": port}
    if context_window is not None:
        require(1024 <= context_window <= 10000000, "Invalid local context window.")
        profile["contextWindow"] = context_window
    if live or model is not None:
        validate_local_model(model)
    served = local_chat.models(port)["models"]
    if model is not None:
        require(model in served, "The selected model is not listed by this server.")
    prompts = [request(case, 1) for case in SCREEN]
    result = {
        "worker": "pi" if pi else "direct",
        "model": model,
        "port": port,
        "contextWindow": context_window,
        "screen": digest(prompts),
        "outputCap": output_tokens,
        "maxCalls": len(SCREEN),
        "deadlineSeconds": seconds,
        "attempted": 0,
    }
    if not live:
        return {**result, "stop": "preview", "served": served}
    worker = engine.trial if pi else direct.trial
    require_worker("local", worker)
    deadline = time.time() + seconds
    rows = []
    counts = Counter()
    stop = "complete"

    def score(reply, job):
        return {"verdict": reply["verdict"], "outcome": grade(reply, job["truth"])}

    for (name, fault), prompt in zip(SCREEN, prompts, strict=True):
        if time.time() >= deadline:
            stop = "deadline"
            break
        answer = sweep.call(
            worker,
            profile,
            prompt,
            {"truth": case_data((name, fault))[2]},
            deadline,
            validator=score,
            output_tokens=output_tokens,
        )
        metrics = answer["metrics"]
        outcome = answer.get("outcome", "incomplete")
        counts[outcome] += 1
        rows.append(
            {
                "case": name,
                "fault": fault,
                "outcome": outcome,
                "metered": answer["metered"],
                **{
                    k: metrics.get(k)
                    for k in (
                        "status",
                        "seconds",
                        "tokens",
                        "inputTokens",
                        "outputTokens",
                        "cached",
                        "cacheWriteTokens",
                        "reasoningTokens",
                        "contextLimitHits",
                        "compactions",
                        "completedAt",
                        "promptHash",
                    )
                },
            }
        )
        if not answer["metered"] or metrics["status"] == "model_mismatch":
            stop = metrics["status"]
            break
        if counts["incomplete"] >= 2:
            stop = "two incomplete calls"
            break
    bugs = sum(row["fault"] for row in rows)
    return {
        **result,
        "stop": stop,
        "attempted": len(rows),
        "bugCases": bugs,
        "exactWitnesses": counts["witness"],
        "controlCases": len(rows) - bugs,
        "correctClean": counts["correctClean"],
        "falseAlarms": counts["falseAlarm"],
        "abstained": counts["abstain"],
        "incomplete": counts["incomplete"],
        "meteredTokens": sum(row["tokens"] for row in rows if row["metered"]),
        "unmetered": sum(not row["metered"] for row in rows),
        "medianSeconds": median(row["seconds"] for row in rows) if rows else None,
        "calls": rows,
    }
