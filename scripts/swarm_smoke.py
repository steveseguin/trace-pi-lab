"""Check a live four-worker enterprise run entirely on the generated inventory."""

import argparse
import json
import tempfile
from contextlib import closing
from pathlib import Path

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.runner import execute, status, verify
from scripts.swarm_scale import inventory


def run(output):
    with tempfile.TemporaryDirectory() as temp, closing(connect(":memory:")) as db:
        root = Path(temp)
        config = inventory(root, 8000)
        config["profile"] = {
            "model": "gpt-6-luna",
            "provider": "openai",
            "effort": "high",
        }
        refresh(db, root, config)
        bundle = execute(
            db,
            workers=4,
            live=True,
            hosted=True,
            count=4,
            policy="linked",
            tokens=320000,
            seconds=120,
        )
        record = {
            "model": config["profile"],
            "scope": "generated integration smoke, no model grades",
            "status": status(db, bundle["run"]),
            "verify": verify(db, bundle),
            "calls": [m for a in bundle["attempts"] for m in a["stages"]],
        }
        json.dump(record, output, indent=2)
        output.write("\n")
        print(record["status"], record["verify"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true", required=True)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    with args.output.open("x") as f:
        run(f)
