"""Draw and score an offline, two-reviewer sample of P3 alerts or clean decisions."""

import argparse
import hashlib
import json
import math
import os
import secrets
from collections import Counter
from pathlib import Path


def check(condition, message):
    if not condition:
        raise ValueError(message)


def label(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip() == value


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def inventory(source):
    """Keep distinct alert occurrences, even when their suspected cause is identical."""
    if isinstance(source, list):
        index = {}
        for row in source:
            key = row.get("id")
            check(label(key) and key not in index, "expected unique string row IDs")
            if row.get("verdict") == "clean":
                check(
                    "priority" not in row and not row.get("findings"),
                    "ambiguous clean row",
                )
                kind = "clean"
            else:
                kind = row.get("priority")
                check(
                    kind in ("P1", "P2", "P3", "P4"),
                    "expected a priority or clean decision",
                )
            index[key] = (kind, digest(row))
        return index, Counter()

    check(
        source["current"] is True and source["parameters"]["live"] is True,
        "expected a current live Trace report",
    )
    index, decisions = {}, Counter()
    for i, attempt in enumerate(source["attempts"]):
        verdict = attempt["verdict"]
        decisions[verdict] += 1
        findings = attempt.get("findings", [])
        key = f"attempts/{i}"
        if verdict == "clean":
            check(not findings, "clean decision with findings")
            index[key] = ("clean", digest(attempt))
        for j, finding in enumerate(findings):
            if verdict == "bug" and finding["state"] == "candidate":
                index[f"{key}/findings/{j}"] = (finding["priority"], digest(finding))
            else:
                decisions["excludedFindings"] += 1
    return index, decisions


def plan(source, cohort, size, seed):
    index, decisions = inventory(source)
    counts = Counter(kind for kind, _ in index.values())
    check(cohort in ("P3", "clean") and counts[cohort], "empty or invalid cohort")
    check(
        type(size) is int and 0 < size <= counts[cohort],
        "sample size outside population",
    )
    check(label(seed), "missing seed")
    population = digest(index if isinstance(source, list) else source)
    # SHA-256 priorities give a reproducible simple random sample without replacement.
    order = sorted(
        (digest([population, seed, cohort, k]), k)
        for k, (kind, _) in index.items()
        if kind == cohort
    )
    return {
        "population": population,
        "counts": dict(counts),
        "decisions": dict(decisions),
        "cohort": cohort,
        "size": size,
        "seed": seed,
        "lookup": dict(order[:size]),
    }


def draw(source, folder, cohort, size, seed):
    manifest = plan(source, cohort, size, seed)
    commitment = digest(manifest)
    template = {
        "commitment": commitment,
        "reviewer": "",
        "grades": {
            key: {
                "outcome": "pending",
                "minutes": 0,
                "evidence": "",
                "cause": "",
                "severity": "",
                "actionable": None,
            }
            for key in manifest["lookup"]
        },
    }
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    for name, obj in (
        ("manifest", manifest),
        ("first", template),
        ("second", template),
    ):
        with (folder / (name + ".json")).open("x") as file:
            json.dump(obj, file, indent=2)
            file.write("\n")
    return {k: v for k, v in manifest.items() if k != "lookup"} | {
        "commitment": commitment
    }


def lower_total(N, n, hits):
    """Invert the exact hypergeometric upper tail at 1/40 using integer arithmetic."""
    if hits == 0 or n == N:
        return hits
    denominator = math.comb(N, n)
    low, high = hits, N - n + hits
    while low < high:
        K = (low + high) // 2
        term = math.comb(K, hits) * math.comb(N - K, n - hits)
        total = term
        for x in range(hits, min(n, K)):
            if total * 40 >= denominator:
                break
            term = term * (K - x) * (n - x) // ((x + 1) * (N - K - n + x + 1))
            total += term
        if total * 40 >= denominator:
            high = K
        else:
            low = K + 1
    return low


def interval(N, n, hits, unknown):
    # Allow every unresolved item to be either a hit or a miss.
    return [lower_total(N, n, hits), N - lower_total(N, n, n - hits - unknown)]


def read_grade(row):
    outcome = row["outcome"]
    minutes = row["minutes"]
    check(
        type(minutes) in (float, int) and math.isfinite(minutes) and minutes >= 0,
        "expected finite nonnegative reviewer minutes",
    )
    check(
        outcome in ("pending", "confirmed", "rejected", "uncertain"), "invalid outcome"
    )
    if outcome != "pending":
        check(label(row["evidence"]) and minutes > 0, "review needs time and evidence")
    if outcome == "confirmed":
        check(
            label(row["cause"])
            and row["severity"] in ("P1", "P2", "P3", "P4")
            and type(row["actionable"]) is bool,
            "incomplete cause classification",
        )
        return outcome, row["cause"], row["severity"], row["actionable"]
    return (outcome,)


def score(source, folder):
    def load(name):
        return json.loads((folder / (name + ".json")).read_text())

    manifest = load("manifest")
    cohort, n = manifest["cohort"], manifest["size"]
    check(
        manifest == plan(source, cohort, n, manifest["seed"]), "changed export or draw"
    )
    N = manifest["counts"][cohort]
    first, second = load("first"), load("second")
    for sheet in (first, second):
        check(
            sheet["commitment"] == digest(manifest)
            and sheet["grades"].keys() == manifest["lookup"].keys(),
            "changed sample or foreign grades",
        )
        check(label(sheet["reviewer"]), "missing reviewer identity")
    check(
        first["reviewer"].casefold() != second["reviewer"].casefold(),
        "distinct reviewers required",
    )
    causes = {}
    confirmed = rejected = minutes = disagreements = high = 0
    for key in manifest["lookup"]:
        a, b = first["grades"][key], second["grades"][key]
        left, right = read_grade(a), read_grade(b)
        minutes += a["minutes"] + b["minutes"]
        if left != right:
            disagreements += "pending" not in (left[0], right[0])
        elif left[0] == "rejected":
            rejected += 1
        elif left[0] == "confirmed":
            _, cause, severity, actionable = left
            check(
                causes.setdefault(cause, (severity, actionable))
                == (severity, actionable),
                "conflicting classifications for one cause",
            )
            high += severity in ("P1", "P2")
            confirmed += 1

    unknown = n - confirmed - rejected
    useful = sum(actionable for _, actionable in causes.values())
    return dict(
        commitment=digest(manifest),
        cohort=cohort,
        populationRows=N,
        sampleRows=n,
        unresolved=unknown,
        disagreements=disagreements,
        status="INCONCLUSIVE" if unknown else "AUDITED",
        **(
            {
                "confirmedAlerts": confirmed,
                "refutedAlerts": rejected,
                "confirmedAlertTotal95": interval(N, n, confirmed, unknown),
                "upgradedP1P2Alerts": high,
            }
            if cohort == "P3"
            else {
                "missedDefectStarts": confirmed,
                "noDefectDemonstrated": rejected,
                "missedStartTotal95": interval(N, n, confirmed, unknown),
                "missedP1P2Starts": high,
            }
        ),
        observedCauses=len(causes),
        repeatedCauseRows=confirmed - len(causes),
        observedSeverity=dict(Counter(s for s, _ in causes.values())),
        observedActionableCauses=useful,
        reviewerMinutes=minutes,
        minutesPerObservedActionableCause=minutes / useful if useful else None,
    )


def configure(parser):
    sub = parser.add_subparsers(dest="action", required=True)
    draw_parser = sub.add_parser(
        "draw", help="create a private sample and two grading sheets"
    )
    draw_parser.add_argument("--cohort", choices=("P3", "clean"), default="P3")
    draw_parser.add_argument("--size", type=int, required=True)
    draw_parser.add_argument("--seed", help="defaults to a fresh random seed")
    for command in (
        draw_parser,
        sub.add_parser("score", help="verify and summarize both sheets"),
    ):
        command.add_argument("input", type=Path)
        command.add_argument("folder", type=Path)


def run(action, input, folder, **options):
    try:
        source = json.loads(input.read_text())
        if action == "draw":
            options["seed"] = options["seed"] or secrets.token_hex(32)
            result = draw(source, folder, **options)
        else:
            result = score(source, folder)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
    ) as exc:
        raise SystemExit(f"Audit failed ({exc})") from None


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    configure(parser)
    run(**vars(parser.parse_args()))
