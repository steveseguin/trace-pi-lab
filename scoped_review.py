"""Opt-in static review of one Java business operation. Local summary unless --live is set."""

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import tempfile
import time
from pathlib import Path

from lab.engine import RULES, Budget, trial
from lab.run import PRIVATE
from review_packet import JavaSnapshot

GUIDANCE = """Follow the public caller, argument bindings and state changes through the next service and
back to the result visible to the user. Compare a peer or consumer of the same state if available.
Check field meanings, units, ranges, retries, ordering and compensation. Derive the expected
result from an identifiable promise in the source. Compute what the implementation would do
for a small legal example. Try to disprove the discrepancy by checking guards and later corrections.
The links in the packet are leads. Verify the actual binding. State uncertainty if evidence is missing."""

OUTPUT = """Return a single JSON object. Choose {"verdict":"clean"} if the examined operation satisfies its
contract. Choose {"verdict":"uncertain"} if there is insufficient evidence. Otherwise provide one
finding as {"verdict":"bug","where":"relative/path/File.java:line","quote":"exact source line",
"input":"legal example","expected":"promised outcome","actual":"inferred outcome","reason":"cause",
"impact":"affected operation and reach","priority":"P2"}. Number lines from 1. Use P1 for likely
core journey failure, broad system impact or material sales exposure, P2 for ordinary failures,
P3 for credible edge cases with consequences and P4 for negligible impact. Avoid assumptions
about frequency or revenue. Keep the final answer under 180 words. No other text."""


def prepare(index, target, mode):
    task = f"Review {target.name} in {target.path}:{target.start}. Does it meet the business contract visible to its callers?"
    parts = [RULES, task]
    if mode in ("guided", "packet"):
        if mode == "packet":
            parts[0] = RULES.replace(
                "Work only in /review with read-only tools.",
                "Use only the supplied source. No tools are available.",
            )
        parts.extend([GUIDANCE, index.packet(target, 10000)])
    elif mode != "vanilla":
        raise ValueError("Unsupported review mode")
    return "\n\n".join([*parts, OUTPUT])


def assess(index, answer):
    """Validate fields and local source evidence. Business correctness still requires an oracle."""
    if not answer:
        return {"outcome": "incomplete"}
    if answer.get("verdict") in ("clean", "uncertain"):
        return {"outcome": answer["verdict"], "verified": False}
    fields = ("where", "quote", "input", "expected", "actual", "reason", "impact", "priority")
    if (
        answer.get("verdict") != "bug"
        or answer.get("priority") not in ("P1", "P2", "P3", "P4")
        or not all(isinstance(answer.get(k), str) and 0 < len(answer[k].strip()) <= 1000 for k in fields)
    ):
        return {"outcome": "incomplete", "reason": "invalid_schema"}
    key, _, line = answer["where"].removeprefix("/review/").removeprefix("./").rpartition(":")
    if key not in index.digests or not re.fullmatch("[1-9][0-9]{0,6}", line):
        return {"outcome": "incomplete", "reason": "invalid_location"}
    source = index.read(key)
    quote = answer["quote"].strip()
    number = int(line)
    if number > len(source) or source[number - 1].strip() != quote or not re.search(r"\w", quote):
        return {"outcome": "incomplete", "reason": "unmatched_source_quote"}
    if answer["expected"].strip() == answer["actual"].strip():
        return {"outcome": "incomplete", "reason": "identical_outcomes"}
    return {
        "outcome": "candidate",
        "sourceMatched": True,
        "verified": False,
        "finding": {k: answer[k] for k in fields},
    }


def snapshot(index, src):
    """Only copy indexed Java bytes from the selected snapshot. Never bind the project root."""
    src.mkdir()
    for key in index.digests:
        lines = index.read(key)
        dest = src / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(lines) + "\n")


def review(index, target, mode, until, interval_ms=10000):
    if not 0 <= interval_ms <= 60000:
        raise ValueError("Invalid interval")
    os.umask(0o077)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with (PRIVATE / "active.lock").open("w") as lock, tempfile.TemporaryDirectory() as d:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        work = Path(d)
        if mode == "packet":
            (work / "src").mkdir()
        else:
            snapshot(index, work / "src")
        prompt = prepare(index, target, mode)
        if until - time.time() < 5 or (PRIVATE / "STOP").exists():
            return {"outcome": "incomplete", "reason": "stopped"}
        budget = Budget(turns=1 if mode == "packet" else 14, interval_ms=interval_ms)
        metrics, answer = trial(work, prompt, until, budget, packet_only=mode == "packet")
        decision = assess(index, answer) if metrics["status"] == "ok" else {"outcome": "incomplete"}
        return {"metrics": metrics, **decision}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="Approved Java-only snapshot root")
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--sample-seed", type=int)
    target.add_argument("--target", help="Relative Java path and a line within the method")
    p.add_argument("--mode", choices=("vanilla", "guided", "packet"), default="guided")
    p.add_argument(
        "--live",
        action="store_true",
        help="Authorize sending source from this snapshot to NVIDIA via Pi",
    )
    p.add_argument("--until", help="Absolute ISO 8601 deadline with timezone, required for --live")
    args = p.parse_args()
    index = JavaSnapshot(args.source)
    if args.target:
        key, _, number = args.target.rpartition(":")
        if not number.isdigit():
            p.error("Use path:line")
        method = index.target(key, int(number))
    else:
        method = index.sample(args.sample_seed)
    result = {
        "mode": args.mode,
        "snapshot": index.digest,
        "javaFiles": len(index.digests),
        "partialParses": index.partial,
        "target": f"{method.path}:{method.start}",
        "function": method.name,
        "seed": args.sample_seed,
        "promptCharacters": len(prepare(index, method, args.mode)),
        "live": args.live,
    }
    if args.live:
        if not args.until:
            p.error("Set a live deadline with --until")
        until = dt.datetime.fromisoformat(args.until)
        if not until.tzinfo:
            p.error("Use a timezone")
        result.update(review(index, method, args.mode, until.timestamp()))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
