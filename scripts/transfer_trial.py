"""Small predeclared hosted pilot. Only the generated inputs leave the lab."""

import argparse
import json
import subprocess
import tempfile
import time
from contextlib import closing
from pathlib import Path

import pi_harness as pi
from lab.enterprise.catalog import connect, refresh
from lab.enterprise.runner import execute, verify
from lab.v2.index import require
from scripts.transfer_cases import design, export, scenario, witness

MODELS = {"nemotron": pi.DEFAULT, "glm": pi.GLM_FLASH, "qwen": "qwen/qwen4-35b-a3b"}


def trial(root, model, live, challenge=False, compact=False):
    code = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    root.mkdir(parents=True, exist_ok=True)
    for i, (name, broken, signature) in enumerate(design()[:4]):
        path = root / f"{i}.json"
        if path.exists():
            row = json.loads(path.read_text())
            require(
                row.get("metered")
                and row["signature"] == signature
                and row["model"] == model
                and row.get("challenge", False) == challenge
                and row.get("compact", False) == compact,
                "previous attempt incomplete or differs",
            )
            continue
        src = scenario(name, broken)
        with (
            tempfile.TemporaryDirectory() as folder,
            closing(connect(":memory:")) as db,
        ):
            config = export(Path(folder), src, model)
            refresh(db, Path(folder), config)
            if live:
                with path.open("x") as f:
                    json.dump(
                        {
                            "model": model,
                            "signature": signature,
                            "state": "interrupted",
                        },
                        f,
                    )
            out = execute(
                db, live=live, hosted=live, challenge=challenge, compact=compact
            )
            audit = verify(db, out)
            item = out["attempts"][0]
            row = {
                "model": model,
                "signature": signature,
                "system": name,
                "challenge": challenge,
                "compact": compact,
                "metered": out["accounted"],
                "code": code,
                "witness": witness(name, src),
                "audit": audit,
                "attempt": item,
            }
            if live:
                path.write_text(json.dumps(row, indent=2) + "\n")
            print(
                i,
                name,
                row["witness"]["expected"],
                item["verdict"],
                out["tokens"],
                out["accounted"],
                flush=True,
            )
            if live and not out["accounted"]:
                break
            if live and i < 3:
                time.sleep(70 if compact or challenge else 45)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--profile", choices=MODELS, default="nemotron")
    p.add_argument("--allow-hosted", action="store_true")
    p.add_argument("--challenge", action="store_true")
    p.add_argument("--compact", action="store_true")
    a = p.parse_args()
    trial(a.output, MODELS[a.profile], a.allow_hosted, a.challenge, a.compact)
