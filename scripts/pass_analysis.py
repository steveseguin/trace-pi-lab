"""Compute paired effort comparisons and audit the model-side prompt receipts."""

import collections
import csv
import gzip
import hashlib
import itertools
import re
from math import comb

from lab.v2.index import require
from scripts.pass_report import load, read_rows, select, usage, write
from scripts.pass_study import OUT


def verify(plan, rows, history):
    # Optional check on the originating machine with its pinned inventory.
    if history:
        from scripts.pass_history import build

        rebuilt, prompts = build(plan["sources"])
    else:
        from scripts.pass_study import build

        rebuilt, prompts = build()
    require(rebuilt == plan, "plan changed")
    for row in rows:
        m = row["result"].get("metrics")
        if m:
            text = prompts[row["pass"], row["item"]]
            require(
                m["promptHash"] == hashlib.sha256(text.encode()).hexdigest(),
                "provider prompt mismatch",
            )
            require(m["tools"] == {} and m["opened"] == 0, "unexpected tool access")


def paired(cells):
    groups = {cell["effort"]: set(cell["buggy"]["target"]) for cell in cells}
    tests = []
    for a, b in itertools.combinations(groups, 2):
        a_only = groups[a] - groups[b]
        b_only = groups[b] - groups[a]
        # Flip signs for whole projects to retain within-project dependence.
        diff = collections.Counter()
        for item in a_only | b_only:
            diff[re.sub("[0-9]+$", "", item)] += 1 if item in a_only else -1
        magnitudes = [abs(v) for v in diff.values() if v]
        permutations = list(itertools.product((-1, 1), repeat=len(magnitudes)))
        observed = abs(len(a_only) - len(b_only))
        p = sum(
            abs(sum(v * s for v, s in zip(magnitudes, signs, strict=True))) >= observed
            for signs in permutations
        ) / len(permutations)
        tests.append(
            {
                "pair": [a, b],
                "onlyFirst": len(a_only),
                "onlySecond": len(b_only),
                "both": len(groups[a] & groups[b]),
                "projectSignFlipP": p,
            }
        )
    union = set.union(*groups.values())
    return {
        "union": sorted(union),
        "intersection": sorted(set.intersection(*groups.values())),
        "exclusive": {
            key: sorted(value - set.union(*(g for k, g in groups.items() if k != key)))
            for key, value in groups.items()
        },
        "paired": tests,
    }


def known(plan, rows, labels):
    lookup = {}
    for r in rows:
        for j, f in enumerate(r["result"].get("findings", []), 1):
            lookup[f"{r['item']}.{r['pass']}.{j}"] = (
                r["pass"],
                r["attempt"],
                f["line"],
            )
    result = {}
    for name, ids in labels.items():
        require(all(i in lookup for i in ids), "missing claim")
        matches = [lookup[i] for i in ids]
        result[name] = {
            "primary": sorted({p for p, a, _ in matches if a == 1}),
            "recovered": sorted({p for p, _, _ in matches}),
        }
    return result


def run(audit=False):
    summary = load(OUT / "summary.json")
    output = {}
    ledger = []
    for prefix in ("", "history-"):
        plan = load(OUT / (prefix + "plan.json"))
        rows = read_rows(
            plan, gzip.decompress((OUT / (prefix + "receipts.jsonl.gz")).read_bytes())
        )
        if audit:
            verify(plan, rows, bool(prefix))
        ledger.extend(rows)
        if not prefix:
            labels = load(OUT / "reproduced.json")["matches"]
            output["known"] = known(plan, rows, labels)
            for kind in ("primary", "recovered"):
                count = [
                    len(v[kind])
                    for k, v in output["known"].items()
                    if k != "bulkSeparators"
                ]
                output[kind + "ExpectedKnownHits"] = [
                    round(sum(1 - comb(12 - d, k) / comb(12, k) for d in count), 3)
                    for k in range(1, 13)
                ]
            output["projects"] = {
                p: dict(
                    collections.Counter(
                        r["result"]["verdict"]
                        for r in select(rows, False)
                        if plan["items"][r["item"] - 1]["project"] == p
                    )
                )
                for p in sorted({i["project"] for i in plan["items"]})
            }
        else:
            for phase in ("primary", "recovered"):
                output[phase] = paired(summary["history"][phase])
            cases = {r["project"] + r["number"]: r["project"] for r in plan["items"]}
            with (OUT / "historical-scores.csv").open("w", newline="") as f:
                writer = csv.writer(f, lineterminator="\n")
                columns = [
                    (phase, c)
                    for phase in ("primary", "recovered")
                    for c in summary["history"][phase]
                ]
                writer.writerow(
                    [
                        "case",
                        "project",
                        *(phase + "-" + c["effort"] for phase, c in columns),
                    ]
                )
                for case, family in cases.items():
                    writer.writerow(
                        [
                            case,
                            family,
                            *(int(case in c["buggy"]["target"]) for _, c in columns),
                        ]
                    )
    output["all"] = usage(ledger)
    output["measuredPlusPreflight"] = (
        output["all"]["tokens"] + load(OUT / "preflight.json")["tokens"]
    )
    write(OUT / "comparison.json", output)
    print(output["all"])


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--verify-prompts", action="store_true")
    run(p.parse_args().verify_prompts)
