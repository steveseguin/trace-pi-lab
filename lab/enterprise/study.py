"""One isolated cold replicate of the autonomous study. Grading stays external."""

import argparse
import json
import os
import random
import time
from contextlib import closing
from dataclasses import replace
from functools import partial
from pathlib import Path

import pi_harness as pi
from lab import engine
from lab.v2.index import digest, require
from lab.v2.review import LIMIT, review

from .catalog import PARSERS, analyze, collect, connect, refresh, validate
from .runner import execute
from .search import starts

ARMS = ("vanilla", "v1", "on-demand", "uniform", "targeted")


def fallback(config, files, seed, count):
    """Without an index, uniformly sample a service, eligible file and starting method."""
    rng = random.Random(seed)
    eligible = {
        k: sorted(k + "/" + p for p in r["paths"] if Path(p).suffix in PARSERS)
        for k, r in config["repos"].items()
        if r.get("active") is not False
    }
    pools = {}
    found = 0
    while eligible and found < count:
        repo = rng.choice(sorted(eligible))
        if not eligible[repo]:
            del eligible[repo]
            continue
        path = rng.choice(eligible[repo])
        if path not in pools:
            status, spans = analyze(path, files[path])
            pools[path] = [
                (s[0], s[2])
                for s in spans
                if status == "parsed" and s[3] != "declaration"
            ]
        options = pools[path]
        if not options:
            eligible[repo].remove(path)
            continue
        line, name = options.pop(rng.randrange(len(options)))
        found += 1
        yield {
            "target": path,
            "line": line,
            "name": name,
            "fallback": True,
            "intent": "uniform-file",
        }


def run(
    root, c, folder, arm, seed, count, tokens, seconds, live, hosted, trial=engine.trial
):
    start = time.monotonic()
    validate(c)
    require(
        arm in ARMS
        and 0 < count <= 100000
        and LIMIT.tokens <= tokens <= 5000000
        and 0 < seconds <= 86400,
        "invalid study settings",
    )
    profile = c.get("profile", {})
    require(
        set(profile) <= {"provider", "port", "model", "contextWindow"}
        and profile.get("provider", "local") in ("local", "nvidia"),
        "unsupported model profile",
    )
    remote = profile.get("provider") == "nvidia"
    port = None if remote else profile.get("port", 8000)
    require(remote or type(port) is int and 0 < port <= 65535, "invalid loopback port")
    require(
        not remote or not live or hosted, "hosted inference requires explicit approval"
    )
    require(
        profile.get("model", pi.DEFAULT) == pi.DEFAULT,
        "autonomous study uses pinned primary model",
    )
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    params = {
        "arm": arm,
        "seed": seed,
        "count": count,
        "tokens": tokens,
        "seconds": seconds,
        "live": live,
        "inventory": digest(c),
        "model": pi.DEFAULT,
    }
    (folder / "plan.json").write_text(json.dumps(params, indent=2))
    with closing(connect(folder / "study.sqlite")) as db:
        generation = None
        if arm != "on-demand":
            generation = refresh(db, root, c)["generation"]
        files = {}
        if arm == "on-demand":
            for repo, meta in c["repos"].items():
                for rel, body in collect(root.resolve(), repo, meta):
                    files[repo + "/" + rel] = body
        elif arm in ("v1", "vanilla") and live:
            files = dict(
                db.execute(
                    "select path,source from files join blobs using(blob) where gen=?",
                    (generation,),
                )
            )
        setup = time.monotonic() - start
        left = int(seconds - setup)
        if left < 1:
            out = {
                "attempts": [],
                "tokens": 0,
                "stop": "setup budget",
                "accounted": False,
            }
        elif arm in ("uniform", "targeted"):
            out = execute(
                db,
                seed=seed,
                count=count,
                policy=arm,
                tokens=tokens,
                seconds=left,
                live=live,
                hosted=hosted,
                trial=trial,
            )
        else:
            jobs = (
                fallback(c, files, seed, count)
                if arm == "on-demand"
                else starts(db, generation, seed, count, "uniform")
            )
            attempts = []
            spent = 0
            stop = "exhausted"
            for i, selection in enumerate(jobs):
                left = int(seconds - (time.monotonic() - start))
                if left < 1 or live and spent + LIMIT.tokens > tokens:
                    stop = "budget"
                    break
                slot = folder / f"attempt-{i:06}.json"
                slot.write_text(
                    json.dumps(
                        {"verdict": "interrupted", "metered": False, "start": selection}
                    )
                )
                if live:
                    case = {
                        "target": selection["target"],
                        "line": selection["line"],
                        "repos": c["repos"],
                        "diff": "",
                        "deployment": json.dumps(
                            {
                                "description": c.get("deployment"),
                                "environment": c.get("environment"),
                                "operatorAssertions": c.get("facts", []),
                            }
                        ),
                    }
                    a = review(
                        None,
                        case,
                        "v1" if arm == "v1" else "vanilla",
                        variant="on-demand" if arm == "on-demand" else "full",
                        approved=files,
                        trial=partial(trial, model=pi.DEFAULT, local_port=port,
                                      context_window=profile.get("contextWindow")),
                        limit=replace(LIMIT, seconds=min(left, LIMIT.seconds)),
                    )
                    spent += a["tokens"]
                else:
                    a = {"verdict": "unreviewed"}
                a["start"] = selection
                slot.write_text(json.dumps(a))
                attempts.append(a)
                if live and not a["metered"]:
                    stop = "incomplete accounting"
                    break
            out = {
                "attempts": attempts,
                "stop": stop,
                "tokens": spent,
                "accounted": live
                and bool(attempts)
                and all(a["metered"] for a in attempts),
            }
    result = {
        "plan": params,
        "setupSeconds": setup,
        "setupTokens": 0,
        "elapsedSeconds": time.monotonic() - start,
        "result": out,
        "decision": "INCONCLUSIVE",
    }
    (folder / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--arm", choices=ARMS, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--tokens", type=int, default=64000)
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--live", action="store_true")
    p.add_argument("--allow-hosted", action="store_true")
    a = p.parse_args()
    config = json.loads(a.config.read_text())
    r = run(
        a.config.resolve().parent / config["root"],
        config,
        a.output,
        a.arm,
        a.seed,
        a.count,
        a.tokens,
        a.seconds,
        a.live,
        a.allow_hosted,
    )
    print(
        json.dumps(
            {
                "arm": a.arm,
                "attempts": len(r["result"]["attempts"]),
                "tokens": r["result"]["tokens"],
                "status": r["result"]["stop"],
            }
        )
    )


if __name__ == "__main__":
    main()
