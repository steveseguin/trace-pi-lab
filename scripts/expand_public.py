"""Controlled lab deployment of two public Java exports. No application code executed."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from lab.enterprise import sweep
from lab.enterprise.catalog import connect, pin, refresh
from lab.v2.index import require

ROOT = Path("private/expand")
OUT = Path("results/expand")
REPOS = ("apache--commons-statistics", "apache--commons-numbers")


def prepare(db):
    source = connect(Path("private/sweep/large/base.sqlite"))
    expected = json.loads(Path("results/whole/large-audit.json").read_text())[
        "generation"
    ]
    gen, conf = pin(source, expected)
    repos = {}
    for repo in REPOS:
        meta = conf["repos"][repo]
        repos[repo] = {**meta, "active": True}
        for path, body in source.execute(
            "select path,source from files join blobs using(blob) where gen=? and repo=?",
            (gen, repo),
        ):
            target = ROOT / "src" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            require(
                hashlib.sha256(body.encode()).hexdigest()
                == meta["hashes"][path.split("/", 1)[1]],
                "source drift",
            )
            target.write_bytes(body.encode())
    source.close()
    cfg = {
        "repos": repos,
        "deployment": "Lab source pair only. Runtime version compatibility unknown.",
        "profile": {"provider": "openai", "model": "gpt-6-luna", "effort": "medium"},
    }
    (ROOT / "site.json").write_text(json.dumps({**cfg, "root": "src"}, indent=2) + "\n")
    receipt = refresh(db, ROOT / "src", cfg)
    receipt["pins"] = {k: m["revision"] for k, m in repos.items()}
    receipt["profile"] = cfg["profile"]
    receipt["queues"] = [
        sweep.setup(db, receipt["generation"], l) for l in (False, True)
    ]
    return receipt


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name", choices=["prepare", "general", "connected", "behavior"])
    p.add_argument("--live-luna", action="store_true")
    p.add_argument("--links", action="store_true")
    p.add_argument("--retry", action="store_true")
    p.add_argument("--workers", type=int, default=32)
    args = p.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    location = "study" if args.name in ("prepare", "general") else args.name
    db = connect(ROOT / (location + ".sqlite"))
    pinfile = OUT / "source.json"
    if args.name == "prepare":
        receipt = prepare(db)
        if pinfile.exists():
            require(
                json.loads(pinfile.read_text())["generation"] == receipt["generation"],
                "source mismatch",
            )
        else:
            pinfile.write_text(json.dumps(receipt, indent=2) + "\n")
        print(receipt)
        return
    meta = json.loads(pinfile.read_text())
    if not db.execute("select 1 from live").fetchone():
        config = json.loads((ROOT / "site.json").read_text())
        refresh(db, ROOT / "src", config)
    gen, cfg = pin(db)
    require(
        gen == meta["generation"] and cfg["profile"] == meta["profile"],
        "changed inventory",
    )
    opts = {} if args.name == "general" else {"review_pass": args.name}
    plan = sweep.setup(db, gen, args.links, **opts)
    if args.name == "general":
        require(plan == meta["queues"][int(args.links)], "base mismatch")
    label = args.name + ("-links" if args.links else "")
    start = time.time()
    if args.live_luna:
        while True:
            result = sweep.run(
                db,
                live=True,
                gen=gen,
                plan=plan,
                workers=args.workers,
                count=5000,
                seconds=900,
                tokens=5000000,
                retry=args.retry,
                hosted=True,
                **({"output_tokens": 12288} if args.retry else {}),
            )
            with (ROOT / (label + ".log")).open("a") as f:
                print(
                    json.dumps(
                        {
                            **result,
                            "elapsed": round(time.time() - start, 2),
                            "retry": args.retry,
                        }
                    ),
                    file=f,
                )
            print(label, result, flush=True)
            if result["stop"] != "budget" or args.retry or result["attempted"] == 0:
                break
    report = sweep.apply(
        db,
        "audit",
        folder=None,
        count=10,
        retry=False,
        after=0,
        links=args.links,
        **opts,
    )
    (OUT / (label + ".json")).write_text(json.dumps(report, indent=2) + "\n")
    print(label, report["states"], report["totalTokens"])


if __name__ == "__main__":
    main()
