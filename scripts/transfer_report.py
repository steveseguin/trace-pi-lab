"""Reconcile hosted development receipts without resampling or scoring against hidden data."""

import json
from pathlib import Path

from lab.v2.index import require
from scripts.transfer_cases import design, scenario, witness

HISTORICAL_NEMOTRON = 4900968  # docs/ENTERPRISE-IMPROVEMENTS.md
BLOCKS = (
    "baseline",
    "paced-baseline",
    "nemotron",
    "qwen",
    "qwen-compatible",
    "glm",
    "glm-low",
    "challenged",
    "compact",
)


def report(root):
    models, blocks = {}, {}
    cases = design()[:4]
    require(
        {p.name for p in root.iterdir() if p.is_dir()} == set(BLOCKS),
        "block list changed",
    )
    for block in BLOCKS:
        folder = root / block
        paths = sorted(folder.glob("*.json"))
        require(0 < len(paths) <= len(cases), "empty or oversized block")
        outcomes = []
        tokens = 0
        for i, path in enumerate(paths):
            require(path.name == f"{i}.json", "assignment gap")
            row = json.loads(path.read_text())
            name, broken, signature = cases[i]
            require(
                row["signature"] == signature and row["system"] == name, "case mismatch"
            )
            expected = witness(name, scenario(name, broken))
            require(row["witness"] == expected, "witness mismatch")
            a = row["attempt"]
            require(
                row["audit"]["accounted"] == row["metered"]
                and a["tokens"] == sum(s["tokens"] for s in a["stages"]),
                "meter mismatch",
            )
            if i == 0:
                code, model = row["code"], row["model"]
            require((code, model) == (row["code"], row["model"]), "mixed block")
            stats = models.setdefault(
                model, {"attempts": 0, "unmetered": 0, "knownTokens": 0}
            )
            stats["attempts"] += 1
            stats["unmetered"] += int(not row["metered"])
            stats["knownTokens"] += a["tokens"]
            tokens += a["tokens"]
            outcomes.append(
                {
                    "system": name,
                    "expected": expected["expected"],
                    "verdict": a["verdict"],
                    "stages": [s["status"] for s in a["stages"]],
                    "tokens": a["tokens"],
                    "metered": row["metered"],
                }
            )
        blocks[block] = {
            "model": model,
            "code": code,
            "knownTokens": tokens,
            "outcomes": outcomes,
            "unattempted": [x[0] for x in cases[len(paths) :]],
        }
    return {
        "decision": "INCONCLUSIVE",
        "scope": "Development only. Repeated generated cases, no independent grades.",
        "historicalNemotron": HISTORICAL_NEMOTRON,
        "cumulativeNemotronLowerBound": HISTORICAL_NEMOTRON
        + sum(v["knownTokens"] for k, v in models.items() if "nemotron" in k),
        "models": models,
        "blocks": blocks,
    }


if __name__ == "__main__":
    print(json.dumps(report(Path("results/transfer")), indent=2))
