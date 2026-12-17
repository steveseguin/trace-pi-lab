"""Publish bounded witness fields or replay them from Git with no model or host secrets."""

import argparse
import csv
import json
import re
import tempfile
from collections import defaultdict
from pathlib import Path

from lab import cases, journeys
from lab.run import PRIVATE, STAGES
from studies import routes

FIELDS = ["id", "x", "y", "z", "expected", "actual", "file", "line", "priority", "hasReason"]


def read_csv(path):
    with path.open() as handle:
        return list(csv.DictReader(handle))


def dataset(run):
    if not re.fullmatch("[a-z0-9-]+", run):
        raise ValueError("Invalid run ID")
    folder = Path("results") / run
    stage = json.loads((folder / "settings.json").read_text())["stage"]
    records = read_csv(folder / "trials.csv")
    if len({row["id"] for row in records}) != len(records):
        raise ValueError("Duplicate trial")
    flows = {f.name: f for f in STAGES[stage]}
    module = {
        "journey": journeys,
        "single": journeys,
        "routes": routes,
        "paced": routes,
        "remainder": routes,
    }.get(stage, cases)
    return folder, module, flows, {r["id"]: r for r in records if r["witness"] == "True"}


def validated(ident, answer, flow, module):
    # No arbitrary model text. Locations must match a known fixture basename.
    if not re.fullmatch(r"[0-9]+-[A-Za-z]+-1-[a-z]+", ident):
        raise ValueError("Unexpected trial ID")
    xs = answer["input"]
    if not flow.valid(xs):
        raise ValueError("Invalid witness input")
    expected, actual = answer["expected"], answer["actual"]
    if any(type(n) is not int or abs(n) > 2**31 for n in (expected, actual)):
        raise ValueError("Invalid result type")
    loc = answer.get("where")
    match = (
        re.fullmatch(r"(?:.*/)?([A-Za-z0-9]+\.java):([0-9]{1,5})", loc) if isinstance(loc, str) else None
    )
    names = {Path(p).name for p in module.files(flow, True)}
    file, line = (match[1], int(match[2])) if match and match[1] in names else ("", 0)
    reason = answer.get("reason")
    priority = answer.get("priority")
    return dict(
        zip(
            FIELDS,
            [
                ident,
                *xs,
                expected,
                actual,
                file,
                line,
                priority if priority in ("P1", "P2", "P3", "P4") else "",
                int(isinstance(reason, str) and bool(reason.strip())),
            ],
            strict=True,
        )
    )


def export(run):
    folder, module, flows, records = dataset(run)
    out = []
    if records:
        with (PRIVATE / run / "answers.jsonl").open() as handle:
            for line in handle:
                data = json.loads(line)
                ident = data["id"]
                if ident in records:
                    out.append(validated(ident, data["answer"], flows[records[ident]["flow"]], module))
    if len(out) != len(records) or {row["id"] for row in out} != set(records):
        raise ValueError("Missing or duplicate witness")
    with (folder / "witnesses.csv").open("w") as handle:
        writer = csv.DictWriter(handle, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)


def audit(run):
    folder, module, flows, records = dataset(run)
    evidence = read_csv(folder / "witnesses.csv")
    if len(evidence) != len(records) or {row["id"] for row in evidence} != set(records):
        raise ValueError("Witness set differs from published results")
    groups = defaultdict(list)
    for entry in evidence:
        groups[records[entry["id"]]["flow"]].append(entry)
    verified = 0
    for name, group in groups.items():
        flow = flows[name]
        inputs = [[int(r[k]) for k in ("x", "y", "z")] for r in group]
        if not all(flow.valid(xs) for xs in inputs):
            raise ValueError("Invalid witness input")
        versions = {}
        observations = {}
        for broken in (False, True):
            with tempfile.TemporaryDirectory() as d:
                work = Path(d)
                prod = module.build(work / "src", flow, broken)
                versions[broken] = prod
                oracle = (
                    module.compile_case(work, prod)
                    if module is journeys
                    else module.compile_case(work, flow, prod)
                )
                observations[broken] = cases.observe(oracle, inputs)
        correct, assigned = versions[False], versions[True]
        changes = [
            (Path(p).name, i)
            for p in correct
            for i, (a, b) in enumerate(
                zip(correct[p].splitlines(), assigned[p].splitlines(), strict=True), 1
            )
            if a != b
        ]
        if len(changes) != 1:
            raise ValueError("Expected a single change")
        for entry, xs, original, observed in zip(
            group, inputs, observations[False], observations[True], strict=True
        ):
            trial = records[entry["id"]]
            if trial["broken"] != "True" or cases.fingerprint(assigned) != trial["digest"]:
                raise ValueError("Source or label mismatch")
            if (
                original != flow.expected(*xs)
                or original == observed
                or original != int(entry["expected"])
                or observed != int(entry["actual"])
            ):
                raise ValueError("Cannot reproduce witness " + entry["id"])
            located = (entry["file"], int(entry["line"])) == changes[0]
            qualified = (
                located and entry["hasReason"] == "1" and entry["priority"] in ("P1", "P2", "P3", "P4")
            )
            if str(qualified) != trial["verified"] or str(located) != trial["localized"]:
                raise ValueError("Grade differs from publication " + entry["id"])
            verified += int(qualified)
    print(f"{run} · {len(records)} witnesses replayed, {verified} meet the strict score", flush=True)
    return len(records), verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export",
        action="store_true",
        help="Host only. Export filtered evidence from private trial answers first.",
    )
    parser.add_argument("runs", nargs="+")
    args = parser.parse_args()
    for run in args.runs:
        if args.export:
            export(run)
        audit(run)


if __name__ == "__main__":
    main()
