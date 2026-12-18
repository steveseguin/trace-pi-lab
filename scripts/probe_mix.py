"""Test an unhinted scan with pinned development controls among public sources."""

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from lab.v2.index import require
from scripts.real_pair import FRACTION_PINS, PINS


def mixed(kit, database, inventory, historical):
    config = json.loads(inventory.read_text())
    root = (inventory.parent / config["root"]).resolve()
    require(all("hashes" in m for m in config["repos"].values()), "use lab exports")
    labels = {}
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for repo, m in config["repos"].items():
            m["active"] = True
            for rel in m["paths"]:
                target = folder / repo / rel
                require(
                    target.resolve().is_relative_to(folder)
                    and target.resolve() == target,
                    "invalid export path",
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / repo / rel, target)
        for case, pins, name in (
            ("time", PINS, "DateUtils.java"),
            ("fraction", FRACTION_PINS, "Fraction.java"),
        ):
            for variant, (revision, sha) in pins.items():
                project = "project-" + sha[:12]
                src = (historical / case / variant / "lang" / name).read_bytes()
                require(hashlib.sha256(src).hexdigest() == sha, "control mismatch")
                labels[project] = {"case": case, "variant": variant}
                (folder / project).mkdir()
                (folder / project / name).write_bytes(src)
                config["repos"][project] = {
                    "active": True,
                    "revision": revision,
                    "paths": [name],
                    "hashes": {name: sha},
                }
        config["root"] = "."
        config["profile"] = {"provider": "local", "model": "offline", "port": 8000}
        config["deployment"] = (
            "Assume each exported source revision active for isolated static calculations only."
        )
        path = folder / "inventory.json"
        path.write_text(json.dumps(config))

        def invoke(*args):
            return json.loads(
                subprocess.check_output(
                    [kit / "trace", "--db", database, *args], cwd=temp
                )
            )

        start = time.monotonic()
        build = invoke("init", "--config", path)
        graph = invoke("map", "--limit", "1")["index"]
        mapped = time.monotonic()
        scan = invoke("probe", "--limit", "1000")
        elapsed = time.monotonic() - mapped
        require(not scan["truncated"], "scan limit reached")
        return {
            "files": build["files"],
            "reused": build["reused"],
            "repositories": len(config["repos"]),
            "parseFailures": len(build["failures"]),
            "setupSeconds": round(mapped - start, 3),
            "graph": graph,
            "scanSeconds": round(elapsed, 3),
            "controls": labels,
            "scan": scan,
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("kit", "database", "inventory", "historical"):
        cli.add_argument(arg, type=Path)
    print(
        json.dumps(
            mixed(*(p.resolve() for p in vars(cli.parse_args()).values())), indent=2
        )
    )
