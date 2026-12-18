"""Offline reconstruction of model selection, counterexamples, service quality and costs."""

import json
from collections import Counter
from pathlib import Path
from statistics import median

from lab.v2.index import digest, require
from scripts.model_cases import CALIBRATE, COMPARE, grade, materialize
from scripts.model_rules import FRESH, compare
from scripts.model_study import MODELS, OUT, PROMPTS, SETTINGS, plan, select


def read(path):
    return json.loads(path.read_text())


def summarize(rows):
    m = [r["metrics"] for r in rows]
    return {
        "attempts": len(rows),
        "missingMeters": sum(not x["tokens"] for x in m),
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "transport": dict(Counter(x["status"] for x in m)),
        "medianSeconds": round(median(x["seconds"] for x in m), 3) if m else None,
        **{
            k: sum(x[k] for x in m)
            for k in (
                "tokens",
                "inputTokens",
                "outputTokens",
                "cached",
                "reasoningTokens",
            )
        },
    }


def audit_direct(root, family, name):
    folder = root / name
    require(read(folder / "plan.json")["study"] == digest(plan()), "study drift")
    selection = read(folder / "selection.json")
    choice = selection["profile"]
    rows = {}
    for receipt in sorted(folder.glob("*-started.json")):
        key = receipt.stem.removesuffix("-started")
        row = read(folder / (key + ".json"))
        stage, *_, idx = key.split("-")
        tuning = stage == "tune"
        case = (CALIBRATE if tuning else COMPARE)[int(idx)]
        material = materialize(*case)
        profile = int(key.split("-")[1]) if tuning else choice
        require(
            row["model"] == MODELS[family]
            and profile is not None
            and row["profile"] == profile
            and row["fault"] == case[1]
            and row["case"] == digest(material)
            and read(receipt) == {"case": row["case"], "profile": profile}
            and row["assistance"] == bool(stage != "unaided" and material[1])
            and row["outcome"] == grade(row["answer"], material[-1]),
            "wrong assignment or grade",
        )
        m = row["metrics"]
        require(
            row["accounted"]
            == (m["tokens"] > 0 and m["httpResponses"] == m["turns"] == 1),
            "meter drift",
        )
        rows[key] = row
    if name == family:
        blocks = [
            [
                rows[f"tune-{p}-{i}"]
                for i in range(len(CALIBRATE))
                if f"tune-{p}-{i}" in rows
            ]
            for p in range(2)
        ]
        require(
            choice == select(blocks) and selection["calibration"] == digest(blocks),
            "selection changed",
        )
    else:
        require(selection == read(root / family / "selection.json"), "reselection")
    return rows


def report(root=OUT):
    require(plan() == read(root / "design.json"), "modified design")
    summary = {"decision": "INCONCLUSIVE", "models": {}, "rules": {}}
    for family, model in MODELS.items():
        all_rows = []
        blocks = {}
        for name in (family, family + "-comparison", family + "-supplement"):
            if not (root / name).is_dir():
                continue
            rows = audit_direct(root, family, name)
            all_rows.extend(rows.values())
            for prefix in ("tune-0", "tune-1", "test", "unaided"):
                block = [v for k, v in rows.items() if k.startswith(prefix + "-")]
                if not block:
                    continue
                key = prefix if name == family else "repeat-" + prefix
                if name.endswith("-supplement"):
                    key = "supplement-" + prefix
                    original = audit_direct(root, family, family + "-comparison")
                    require(
                        not any(original.get(k, {}).get("accounted") for k in rows),
                        "repeated graded row",
                    )
                blocks[key] = {
                    **summarize(block),
                    "profile": block[0]["profile"],
                    "missing": [
                        i
                        for i, c in enumerate(
                            CALIBRATE if prefix.startswith("tune") else COMPARE
                        )
                        if (prefix != "unaided" or materialize(*c)[1])
                        and f"{prefix}-{i}" not in rows
                    ],
                    "cases": [
                        {
                            "outcome": r["outcome"],
                            "answer": r["answer"],
                            "fault": r["fault"],
                            "case": r["case"],
                        }
                        for r in block
                    ],
                }
        if "supplement-test" in blocks:
            # Descriptive reconciliation. Keep each attempt and all usage in its own block.
            history = audit_direct(root, family, family + "-comparison")
            history.update(audit_direct(root, family, family + "-supplement"))
            accounted = [
                history[f"test-{i}"]
                for i in range(len(COMPARE))
                if f"test-{i}" in history and history[f"test-{i}"]["accounted"]
            ]
            if len(accounted) == len(COMPARE):
                blocks["assembled"] = {
                    **summarize(accounted),
                    "profile": accounted[0]["profile"],
                    "missing": [],
                    "cases": [
                        {k: r[k] for k in ("case", "outcome", "answer", "fault")}
                        for r in accounted
                    ],
                }
        folder = root / ("rules-" + family)
        if folder.exists():
            spec = read(folder / "plan.json")
            groups = {}
            scores = [[0, 0, i] for i in range(len(spec["profiles"]))]
            for path in sorted(
                [*folder.glob("tune-*.json"), *folder.glob("test-*.json")]
            ):
                r = read(path)
                check = compare(r["name"], r.get("values"))
                require(all(r[k] == v for k, v in check.items()), "rule grade mismatch")
                if path.stem.startswith("test"):
                    profile = read(folder / "selection.json")["profile"]
                    key = "test"
                    require(
                        path.stem == "test-" + r["name"] and r["name"] in FRESH,
                        "wrong comparison",
                    )
                else:
                    profile = int(path.stem.split("-")[1])
                    require([r["name"], profile] in spec["order"], "wrong calibration")
                    key = f"tune-{profile}"
                    scores[profile][0] -= int(r["outcome"] == "exact")
                    scores[profile][1] += r["metrics"]["tokens"]
                require(
                    [r["effort"], r["style"]] == spec["profiles"][profile],
                    "profile mismatch",
                )
                groups.setdefault(key, []).append(r)
                all_rows.append(r)
            if (folder / "selection.json").exists():
                require(
                    all(len(groups[f"tune-{i}"]) == 4 for i in range(len(scores)))
                    and read(folder / "selection.json")
                    == {
                        "scores": scores,
                        "commitment": digest(scores),
                        "profile": min(scores)[2],
                    },
                    "rule selection drift",
                )
            summary["rules"][family] = {
                k: {
                    **summarize(v),
                    "effort": v[0]["effort"],
                    "style": v[0]["style"],
                    "witnesses": sum(r.get("witness", False) for r in v),
                    "cleanAlarms": sum(r.get("cleanAlarm", False) for r in v),
                }
                for k, v in groups.items()
            }
        fixed = root / ("rules-" + family + "-fixed")
        if fixed.exists():
            spec = read(fixed / "plan.json")
            profile = read(root / family / "selection.json")["profile"]
            require(
                spec["lockedEffort"] == profile
                and spec["style"] == 0
                and spec["comparison"] == FRESH,
                "altered fixed profile",
            )
            for stage, names in [("diagnostic", ["returns"]), ("test", FRESH)]:
                checks = []
                for name in names:
                    path = fixed / (stage + "-" + name + ".json")
                    if not path.exists():
                        continue
                    r = read(path)
                    truth = compare(name, r.get("values"))
                    require(
                        r["name"] == name
                        and r["effort"] == profile
                        and r["style"] == 0
                        and all(r[k] == v for k, v in truth.items()),
                        "fixed rule mismatch",
                    )
                    checks.append(r)
                all_rows.extend(checks)
                summary["rules"].setdefault(family, {})["fixed-" + stage] = {
                    **summarize(checks),
                    "missing": len(names) - len(checks),
                    "witnesses": sum(r.get("witness", False) for r in checks),
                    "cleanAlarms": sum(r.get("cleanAlarm", False) for r in checks),
                }
        if family == "luna":
            all_rows.append(
                {"outcome": "probe", "metrics": read(root / "luna-probe.json")}
            )
        summary["models"][family] = {
            "model": model,
            "chosen": read(root / family / "selection.json")["profile"],
            "settings": SETTINGS[family],
            "prompts": PROMPTS,
            "direct": blocks,
            "total": summarize(all_rows),
        }
    prior = read(Path("results/transfer/summary.json"))["cumulativeNemotronLowerBound"]
    summary["cumulativeNemotronLowerBound"] = (
        prior + summary["models"]["nemotron"]["total"]["tokens"]
    )
    usage = summary["models"]["luna"]["total"]
    summary["illustrativeLunaUSD"] = round(
        (
            usage["inputTokens"] * 0.10
            + usage["outputTokens"] * 0.50
            + usage["cached"] * 0.01
        )
        / 1e6,
        6,
    )
    retrieval = read(root / "retrieval.json")
    summary["locationExposure"] = {
        p: {
            metric: sum(
                c[p][metric] is not None for r in retrieval["runs"] for c in r["cases"]
            )
            for metric in ("firstStartWithin1000", "firstPacketWithin100")
        }
        for p in ("linked", "uniform", "targeted", "imports")
    }
    return summary


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
