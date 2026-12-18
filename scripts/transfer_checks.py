"""Controlled transformations and memory accounting on generated data, no hosted calls."""

import json
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pi_harness as pi
from lab.enterprise.catalog import connect, refresh
from lab.enterprise.runner import execute, verify
from lab.enterprise.search import packet, starts
from lab.v2.index import require
from scripts.transfer_cases import design, export, scenario, witness


def check():
    results = []
    for domain, broken, key in design():
        base = witness(domain, scenario(domain, broken))
        require((base["expected"] == "bug") == broken, "bad reference")
        for variant in range(6):
            src = scenario(domain, broken, variant)
            w = witness(domain, src)
            require(base == w, "transformation changed observed outcome")
            with (
                tempfile.TemporaryDirectory() as tmp,
                closing(connect(":memory:")) as db,
            ):
                root = Path(tmp)
                config = export(root, src, pi.DEFAULT)
                gen = refresh(db, root, config)["generation"]
                sampled = list(starts(db, gen, 40721, 20, "targeted"))
                retrieved = []
                for start in sampled:
                    p = packet(db, start["target"], start["line"])
                    actual = {e["path"] for e in p["excerpts"]}
                    require(
                        not any(path.startswith("archive/") for path in actual),
                        "retired source selected",
                    )
                    retrieved.append(
                        actual == {p for p in src if not p.startswith("archive/")}
                    )
                require(len(sampled) == 3, "incorrect starting population")
                response = (
                    {
                        "tokens": 123,
                        "turns": 1,
                        "tools": {},
                        "status": "ok",
                        "httpResponses": 1,
                    },
                    {"verdict": "clean", "summary": "synthetic meter", "findings": []},
                )
                trial = Mock(return_value=response)
                first = execute(
                    db,
                    live=True,
                    hosted=True,
                    memory=True,
                    trial=trial,
                    count=3,
                    tokens=200000,
                )
                repeat = execute(
                    db,
                    live=True,
                    hosted=True,
                    memory=True,
                    trial=trial,
                    count=3,
                    tokens=200000,
                    seed=8803,
                )
                require(
                    verify(db, repeat)["replayed"] == 3
                    and repeat["duplicatesAvoided"] == 3
                    and trial.call_count == 3,
                    "reuse check",
                )
                config["repos"]["client"]["active"] = None
                refresh(db, root, config)
                again = execute(
                    db,
                    live=True,
                    hosted=True,
                    memory=True,
                    trial=trial,
                    count=3,
                    tokens=200000,
                )
                require(
                    trial.call_count == 6
                    and all(a["verdict"] == "uncertain" for a in again["attempts"]),
                    "unknown deployment or stale reuse",
                )
                results.append(
                    {
                        "case": key,
                        "variant": variant,
                        "witness": w,
                        "fullChain": sum(retrieved),
                        "sampled": len(sampled),
                        "syntheticInitialTokens": first["tokens"],
                        "syntheticRepeatTokens": repeat["tokens"],
                        "avoided": repeat["duplicatesAvoided"],
                    }
                )
    return {
        "scope": "development, 12 correlated arithmetic rules, synthetic usage, no inference",
        "examples": len(results),
        "referenceInputs": sum(x["witness"]["checked"] for x in results),
        "starts": sum(x["sampled"] for x in results),
        "fullChain": sum(x["fullChain"] for x in results),
        "avoided": sum(x["avoided"] for x in results),
        "results": results,
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
