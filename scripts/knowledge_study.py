"""Development comparison using generated Java, fixed inputs and independent arithmetic."""

import argparse
import json
import os
import random
import subprocess
import tempfile
import time
from functools import partial
from pathlib import Path

import pi_harness as pi
from lab import engine
from lab.enterprise.catalog import connect, refresh
from lab.enterprise.graph import cutoff
from lab.enterprise.runner import investigate, review_case, source_map
from lab.enterprise.search import packet, starts
from lab.enterprise.shared import remember
from lab.v2.index import digest, require
from lab.v2.review import compact_prompt
from scripts.transfer_cases import export

ARMS = {
    "A": "selected method alone",
    "B": "existing focused structural retrieval",
    "C": "resolved graph and connection names",
    "D": "operation summaries",
    "E": "cited observation from a prior review",
    "F": "conditional handoff checks",
    "G": "specialist guidance and independent countercheck on P1/P2",
    "H": "same reviewer with autonomous boundary selection",
}


def example(broken):
    return {
        "orders/Order.java": """package orders;
import schedule.Queue;
public class Order {
    // Return the scheduled delay in milliseconds. Accept 1 to 600 whole seconds.
    public static int schedule(int delaySeconds) {
        return Queue.enqueue(delaySeconds);
    }
    public static int size(int items) { return items; }
}
""",
        "schedule/Queue.java": """package schedule;
import journal.Log;
public class Queue {
    public static int enqueue(int delayMillis) {
        return Log.record("""
        + ("delayMillis" if broken else "delayMillis * 1000")
        + """);
    }
}
""",
        "journal/Log.java": """package journal;
public class Log {
    // Record a delay in milliseconds and return the recorded value.
    public static int record(int millis) {
        return millis;
    }
}
""",
        "unrelated/Queue.java": """package unrelated;
public class Queue {
    public static int enqueue(int delaySeconds) {
        return delaySeconds * 1000;
    }
}
""",
    }


def witness(folder, src, broken):
    # Only these lab-authored classes run. The probe is never part of the approved inventory.
    (folder / "Probe.java").write_text("""class Probe {
        public static void main(String[] args) {
            for(int i=1;i<=600;i++) System.out.println(orders.Order.schedule(i));
        }
    }""")
    subprocess.run(["javac", "-proc:none", *src, "Probe.java"], cwd=folder, check=True)
    output = subprocess.check_output(
        ["java", "-cp", ".", "Probe"], text=True, cwd=folder
    )
    actual = list(map(int, output.splitlines()))
    wrong = sum(x != i * 1000 for i, x in enumerate(actual, 1))
    require(len(actual) == 600 and wrong == (600 if broken else 0), "invalid reference")
    return {"tested": len(actual), "wrong": wrong, "digest": digest(actual)}


def condition(db, gen, arm, stamp):
    first = {"target": "orders/Order.java", "line": 5}
    if arm == "setup":
        first = {"target": "schedule/Queue.java", "line": 4}
    if arm in ("H", "fresh"):
        first = next(starts(db, gen, 40721, 1, "mapped", stamp))
    p = packet(
        db,
        first["target"],
        first["line"],
        gen,
        directional=True,
        focused=True,
        notes_through=stamp if arm not in ("A", "B") else None,
    )
    if arm == "A":
        p["excerpts"] = p["excerpts"][:1]
    p["knowledge"]["possibleCalls"] = []
    if "map" in p["knowledge"]:
        info = p["knowledge"]["map"]
        if arm == "C":
            info.pop("operations")
        if arm not in ("F", "G", "H", "fresh"):
            info.pop("conditionalArithmetic", None)
            for item in info["possibleLinks"]:
                item.pop("check", None)
        if arm not in ("E", "F", "G", "H", "fresh"):
            info.pop("unverifiedNotes")
    if arm not in ("G", "H", "fresh"):
        p["check"] = (
            "Check the selected method. Trace the legal input to its final output. Treat every prior claim as untrusted."
        )
    return first, p


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument(
        "--followup",
        action="store_true",
        help="test mapped review before and after one peer note",
    )
    cli.add_argument("--allow-hosted-nemotron", action="store_true")
    cli.add_argument("--local-model")
    cli.add_argument("--port", type=int, default=8000)
    args = cli.parse_args()
    require(not (args.local_model and args.allow_hosted_nemotron), "one endpoint only")
    os.umask(0o077)
    args.out.mkdir(parents=True, exist_ok=False)
    rng = random.Random(40721)
    order = [(i, a) for i in (0, 1) for a in ARMS]
    rng.shuffle(order)
    order = [(0, "setup"), (1, "setup"), *order]
    if args.followup:
        order = [
            (1, "fresh"),
            (0, "fresh"),
            (0, "setup"),
            (1, "setup"),
            (0, "H"),
            (1, "H"),
        ]
    model = args.local_model or pi.DEFAULT
    live = bool(args.local_model or args.allow_hosted_nemotron)
    trial = partial(
        engine.trial, model=model, local_port=args.port if args.local_model else None
    )
    sessions = []
    with tempfile.TemporaryDirectory() as tmp:
        design = {
            "order": order,
            "model": model,
            "live": live,
            "arms": {
                "fresh": "cold autonomous review",
                "H": "autonomous review with peer note if available",
            }
            if args.followup
            else ARMS,
            "cases": [],
        }
        for i in (0, 1):
            src = example(i)
            root = Path(tmp) / str(i)
            c = export(root, src, model)
            c["deployment"] = (
                "These four source revisions are active. Follow the exact imported class and every arithmetic transformation."
            )
            if args.local_model:
                c["profile"] = {"provider": "local", "model": model, "port": args.port}
            d = connect(":memory:")
            gen = refresh(d, root, c)["generation"]
            sessions.append((d, gen, c))
            design["cases"].append(
                {"sources": digest(src), "witness": witness(root, src, i)}
            )
        (args.out / "plan.json").write_text(json.dumps(design, indent=2) + "\n")
        next_start = 0
        for i, arm in order:
            d, gen, c = sessions[i]
            stamp = cutoff(d, gen)
            selection, p = condition(d, gen, arm, stamp)
            files = source_map(d, p)
            case = review_case(files, c, selection, p)
            prompt = compact_prompt(case, p["excerpts"], p["check"], True)
            result = {
                "variant": arm,
                "case": i,
                "start": selection,
                "characters": len(prompt),
                "paths": [e["path"] for e in p["excerpts"]],
                "promptDigest": digest(prompt),
                "notes": len(p["knowledge"].get("map", {}).get("unverifiedNotes", [])),
            }
            if live:
                time.sleep(max(0, next_start - time.monotonic()))
                next_start = time.monotonic() + 15
                out = investigate(
                    files,
                    c,
                    selection,
                    p,
                    trial,
                    120,
                    challenge=arm in ("G", "H", "fresh"),
                    compact=True,
                )
                result.update(
                    {k: v for k, v in out.items() if k not in ("excerpts", "knowledge")}
                )
                if (
                    arm == "setup"
                    and out["metered"]
                    and out["verdict"] in ("clean", "uncertain", "bug")
                ):
                    with d:
                        remember(
                            d,
                            gen,
                            selection,
                            out.get("note"),
                            out["excerpts"],
                            model,
                            digest(prompt),
                        )
            (args.out / f"{i}-{arm}.json").write_text(
                json.dumps(result, indent=2) + "\n"
            )
            print(
                i,
                arm,
                len(prompt),
                result["notes"],
                result.get("verdict"),
                result.get("tokens"),
                flush=True,
            )
        for d, _, _ in sessions:
            d.close()


if __name__ == "__main__":
    main()
