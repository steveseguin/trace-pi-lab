"""Developer-independent audit of the additional transfer objectives. No inference."""

from collections import Counter
from collections.abc import Mapping

from lab.v2.index import digest, require

from .evaluate import transfer


def assess(plan, labels, rows, observations, seal):
    # Keep this commitment outside the reviewer, with the independent adjudicator.
    require(
        seal == digest([plan["commitment"], labels, rows, observations]),
        "audit commitment mismatch",
    )
    original = transfer(plan, labels, rows)
    require(
        observations and len({x["id"] for x in observations}) == len(observations),
        "duplicate or absent observations",
    )
    counts = Counter()
    families = set()
    for record in observations:
        require(
            record["grader"]
            and record["witness"]
            and record["grader"] != record["witness"]
            and record["family"] in labels
            and record["artifact"],
            "unwitnessed grade",
        )
        families.add(record["family"])
        for field in (
            "causalChain",
            "evidence",
            "validIntegration",
            "preserved",
            "familiar",
            "unfamiliar",
            "reproducible",
        ):
            if field in record:
                value = record[field]
                require(type(value) is bool, "missing boolean observation")
                counts[field] += value
                counts[field + "N"] += 1
        for field in ("falseRules", "strongerCalls", "investigations", "rulesChecked"):
            value = record[field]
            require(type(value) is int and value >= 0, "bad event count")
            counts[field] += value
        require(
            record["falseRules"] <= record["rulesChecked"],
            "impossible false rule count",
        )
        require(
            ("familiar" in record) == ("unfamiliar" in record),
            "unpaired framework comparison",
        )
        if "repeat" in record:
            r = record["repeat"]
            require(
                isinstance(r, Mapping)
                and r["sameInputs"] is True
                and r["unchangedOutcome"] is True
                and all(
                    type(r[k]) is int and r[k] >= 0
                    for k in ("baseline", "current", "duplicates", "avoided")
                )
                and r["baseline"] > 0
                and r["duplicates"] >= r["avoided"],
                "unmatched memory comparison",
            )
            counts.update(
                {k: r[k] for k in ("baseline", "current", "duplicates", "avoided")}
            )
    rates = {
        k: counts[k] / counts[k + "N"] if counts[k + "N"] else None
        for k in (
            "causalChain",
            "evidence",
            "validIntegration",
            "preserved",
            "familiar",
            "unfamiliar",
            "reproducible",
        )
    }
    rates["avoidance"] = (
        counts["avoided"] / counts["duplicates"] if counts["duplicates"] else None
    )
    rates["savings"] = (
        1 - counts["current"] / counts["baseline"] if counts["baseline"] else None
    )
    checks = {
        k: rates[k] >= threshold if rates[k] is not None else None
        for k, threshold in {
            "causalChain": 0.90,
            "evidence": 0.95,
            "validIntegration": 0.98,
            "preserved": 0.90,
            "reproducible": 0.95,
            "avoidance": 0.9,
            "savings": 0.7,
        }.items()
    }
    v = original["means"]["targeted"]["yield"]
    checks.update(
        yieldDouble=v > 0 and v >= 2 * original["means"]["uniform"]["yield"],
        degradation=rates["unfamiliar"] + 0.10 >= rates["familiar"]
        if None not in (rates["familiar"], rates["unfamiliar"])
        else None,
        noFalseRules=counts["falseRules"] == 0 if counts["rulesChecked"] else None,
        setup=original["checks"]["setup"],
        noStronger=counts["strongerCalls"] == 0 if counts["investigations"] else None,
    )
    return {
        "counts": counts,
        "rates": rates,
        "families": len(families),
        "checks": checks,
        "original": original,
        "unmeasured": [k for k, v in checks.items() if v is None],
        "labDecision": "INCONCLUSIVE",
    }


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    print(json.dumps(assess(**json.loads(Path(sys.argv[1]).read_text())), indent=2))
