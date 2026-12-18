"""Countercheck every first-pass general finding on a frozen lab inventory."""

import argparse

from lab.enterprise import sweep
from lab.enterprise.catalog import connect, pin
from lab.v2.index import require
from scripts.expand_public import OUT, ROOT
from scripts.pass_report import load, write


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--live-luna", action="store_true")
    args = p.parse_args()
    db = connect(ROOT / "study.sqlite")
    gen, cfg = pin(db)
    source = load(OUT / "source.json")
    require(
        gen == source["generation"] and cfg["profile"] == source["profile"],
        "wrong deployment",
    )
    for links in (False, True):
        pid = sweep.setup(db, gen, links)
        label = "general-links" if links else "general"
        original = load(OUT / (label + ".json"))
        require(
            pid == original["plan"] and "pending" not in original["states"], "unready"
        )
        if args.live_luna:
            for retry in (False, True):
                report = sweep.run(
                    db,
                    gen=gen,
                    plan=pid,
                    count=5000,
                    workers=24,
                    seconds=720,
                    tokens=5000000,
                    retry=retry,
                    hosted=True,
                    live=True,
                    countercheck=True,
                    output_tokens=12288 if retry else 4096,
                )
                print(label, report, flush=True)
                if report["stop"] != "batch exhausted":
                    break
        after = sweep.apply(db, "audit", None, 1, False, 0, links)
        require(after["states"] == original["states"], "base results changed")
        write(OUT / (label + "-checked.json"), after)


if __name__ == "__main__":
    main()
