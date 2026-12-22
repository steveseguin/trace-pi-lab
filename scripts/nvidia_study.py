"""Screen NVIDIA chat models on generated functional bugs and matching controls only."""

import argparse
import hashlib
import json
import os
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

from lab import engine
from lab.enterprise import nvidia
from lab.enterprise.runtime import require_worker
from lab.v2.index import digest, require
from scripts.model_cases import grade
from scripts.model_study import OFF
from scripts.swarm_cases import case_data
from scripts.swarm_models import request

MODELS = (
    "thinkingmachines/inkling-2-mini",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "z-ai/glm-5.3-flash",
    "google/gemma-3-12b-it",
    "minimaxai/minimax-m3.1-flash",
    "qwen/qwen4-35b-a3b",
    "google/gemma-3-4b-it",
    "thinkingmachines/inkling-2-small",
    "poolside/laguna-xs-2.1",
    "nvidia/nemotron-3.5-bolt-e4b",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nvidia/nemotron-3-ultra-550b-a55b",
    "moonshotai/kimi-k3.1-pro",
    "stepfun-ai/step-5-preview",
)
CASES = (
    ("override", True),
    ("cursor", False),
    ("cursor", True),
    ("override", False),
    ("versions", False),
    ("rebalance", True),
    ("rebalance", False),
    ("versions", True),
)
THINKING_TOGGLE = (
    "qwen/qwen4-35b-a3b",
    "z-ai/glm-5.3-flash",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
)
LIMIT = 2048
SECONDS = 45


def evaluate(model, case, *, off=False):
    budget = engine.Budget(
        turns=1,
        tools=0,
        interval_ms=1,
        seconds=SECONDS,
        idle=SECONDS,
        output=LIMIT,
        reasoning=-1,
    )
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "src").mkdir()
        m, reply = engine.trial(
            work,
            request(case, 1),
            time.time() + SECONDS,
            budget,
            model=model,
            packet_only=True,
            nvidia_packet=True,
            sampling=OFF if off else None,
        )
    accounted = m["tokens"] > 0 and m["turns"] == m["httpResponses"] == 1
    valid = accounted and m["status"] == "ok"
    outcome = grade(reply if valid else None, case_data(case)[2])
    return {
        "model": model,
        "case": case[0],
        "fault": case[1],
        "outcome": outcome,
        "metered": accounted,
        **{
            k: m[k]
            for k in (
                "status",
                "lastStatus",
                "seconds",
                "tokens",
                "inputTokens",
                "outputTokens",
                "cached",
                "cacheWriteTokens",
                "reasoningTokens",
                "promptHash",
                "completedAt",
            )
        },
    }


def plan(models, *, off=False):
    require(
        not off or set(models) <= set(THINKING_TOGGLE),
        "No thinking toggle tested for that model.",
    )
    return {
        "models": {name: OFF if off else nvidia.sampling(name) for name in models},
        "caseHashes": [digest(case_data(c)) for c in CASES],
        "promptHashes": [digest(request(c, 1)) for c in CASES],
        "outputLimit": LIMIT,
        "seconds": SECONDS,
        "maxCalls": len(CASES) * len(models),
    }


def run(models, folder, *, off=False):
    require_worker("nvidia", engine.trial)
    available = set(nvidia.models())
    require(set(models) <= available, "Model missing from the current NVIDIA catalog.")
    design = plan(models, off=off)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    (folder / "plan.json").write_text(json.dumps(design, indent=2))
    # One request per model at a time. Stop each arm on lost usage or two
    # unusable replies. An account error or throttling stops new launches.
    stop = threading.Event()
    gate = threading.Lock()
    next_start = 0

    def test(model):
        nonlocal next_start
        failed = 0
        for i, case in enumerate(CASES):
            with gate:
                if stop.wait(max(0, next_start - time.monotonic())):
                    return
                next_start = time.monotonic() + 2
            row = evaluate(model, case, off=off)
            with (folder / f"{models.index(model):02d}-{i}.json").open("x") as f:
                json.dump(row, f)
            print(
                model,
                case,
                row["outcome"],
                row["status"],
                row["tokens"],
                row["seconds"],
                flush=True,
            )
            if row["lastStatus"] in (401, 402, 429) or row["status"] in (
                "quota",
                "auth",
                "rate",
            ):
                stop.set()
            failed += int(row["outcome"] == "incomplete")
            if not row["metered"] or failed >= 2:
                return

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(test, models))


def summarize(study):
    models = list(study["plan"]["models"])
    off = all(v == OFF for v in study["plan"]["models"].values())
    require(
        study["plan"] == plan(models, off=off) and set(models) <= set(MODELS),
        "Study plan changed",
    )
    rows = []
    require(all(a["model"] in models for a in study["attempts"]), "Unknown model")
    for model in models:
        attempts = [a for a in study["attempts"] if a["model"] == model]
        require(len(attempts) <= len(CASES), "Extra attempts")
        counts = Counter()
        errors = Counter()
        for case, row in zip(CASES, attempts):
            require(
                row["case"] == case[0]
                and row["fault"] is case[1]
                and row["promptHash"]
                == hashlib.sha256(request(case, 1).encode()).hexdigest(),
                "Wrong case or prompt",
            )
            require(
                row["tokens"]
                == sum(
                    row[k]
                    for k in (
                        "inputTokens",
                        "cached",
                        "cacheWriteTokens",
                        "outputTokens",
                    )
                )
                and (not row["metered"] or row["tokens"] > 0),
                "Inconsistent token totals",
            )
            outcome = row["outcome"]
            valid = row["metered"] and row["status"] == "ok"
            require((outcome == "incomplete") == (not valid), "Invalid answer credit")
            if valid:
                allowed = (
                    ("witness", "miss", "wrongWitness")
                    if case[1]
                    else ("correctClean", "falseAlarm")
                )
                require(outcome in (*allowed, "abstain"), "Invalid outcome")
            else:
                code = row["lastStatus"]
                reason = f"HTTP {code}" if code >= 400 else row["status"]
                errors[reason] += 1
            counts[outcome] += 1
        rows.append(
            {
                "model": model,
                "attempts": len(attempts),
                "exact": counts["witness"],
                "faultVotes": counts["witness"]
                + counts["wrongWitness"]
                + counts["miss"],
                "controlVotes": counts["correctClean"] + counts["falseAlarm"],
                "wrongWitness": counts["wrongWitness"],
                "misses": counts["miss"],
                "cleared": counts["correctClean"],
                "falseAlarms": counts["falseAlarm"],
                "abstentions": counts["abstain"],
                "failures": dict(errors),
                "unmetered": sum(not r["metered"] for r in attempts),
                "medianSeconds": round(median(r["seconds"] for r in attempts), 3)
                if attempts
                else None,
                **{
                    k: sum(r[k] for r in attempts)
                    for k in (
                        "cacheWriteTokens",
                        "tokens",
                        "inputTokens",
                        "outputTokens",
                        "cached",
                        "reasoningTokens",
                    )
                },
            }
        )
    rows.sort(key=lambda r: (-r["exact"] - r["cleared"], -r["attempts"], r["tokens"]))
    return {
        "models": rows,
        "attempts": len(study["attempts"]),
        "tokens": sum(r["tokens"] for r in rows),
        "unmetered": sum(r["unmetered"] for r in rows),
    }


def read(folder):
    return {
        "plan": json.loads((folder / "plan.json").read_text()),
        "attempts": [
            json.loads(f.read_text()) for f in sorted(folder.glob("??-?.json"))
        ],
    }


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument(
        "--report", type=Path, help="summarize an existing study directory offline"
    )
    parser.add_argument("--model", action="append", choices=MODELS)
    parser.add_argument("--all", action="store_true")
    parser.add_argument(
        "--no-thinking",
        action="store_true",
        help="try the three supported models with enable_thinking=false",
    )
    parser.add_argument("--output", type=Path, default=Path("private/nvidia-study"))
    a = parser.parse_args()
    if a.report:
        print(json.dumps(summarize(read(a.report)), indent=2))
        return
    if a.all and a.model:
        parser.error("Choose --all or one or more --model values.")
    if a.all and a.no_thinking:
        parser.error("Choose --all or --no-thinking.")
    defaults = THINKING_TOGGLE if a.no_thinking else MODELS[:1]
    models = MODELS if a.all else tuple(dict.fromkeys(a.model or defaults))
    if a.live:
        run(models, a.output, off=a.no_thinking)
        print(json.dumps(summarize(read(a.output)), indent=2))
    else:
        print(json.dumps(plan(models, off=a.no_thinking), indent=2))


if __name__ == "__main__":
    main()
