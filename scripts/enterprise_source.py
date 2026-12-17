"""Local-only, familiar Java checkout. Count parses and packets without grades."""

import json
import tempfile
from contextlib import closing
from pathlib import Path

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.search import packet, starts
from lab.v2.index import git


def smoke(root, name, revision):
    files = (
        git(root / name, "ls-tree", "-r", "--name-only", revision).decode().splitlines()
    )
    approved = [p for p in files if "/src/main/" in p and p.endswith(".java")]
    with (
        tempfile.TemporaryDirectory() as tmp,
        closing(connect(Path(tmp) / "db")) as conn,
    ):
        c = {"repos": {name: {"paths": approved, "revision": revision, "active": None}}}
        m = refresh(conn, root, c)
        excluded = len(m.pop("excluded")[name])
        result = {
            "inventory": m,
            "excluded": excluded,
            "revision": revision,
            "repository": name,
            "knownDeployment": False,
            "independentSystems": 0,
        }
        for policy in ("targeted", "uniform"):
            jobs = list(starts(conn, m["generation"], 40721, 100, policy))
            packets = [packet(conn, j["target"], j["line"]) for j in jobs]
            result[policy] = {
                "starts": len(jobs),
                "unknown": sum(bool(p["unknown"]) for p in packets),
                "totalExcerpts": sum(len(p["excerpts"]) for p in packets),
                "fallbacks": sum(j["fallback"] for j in jobs),
            }
        return result


if __name__ == "__main__":
    print(
        json.dumps(
            smoke(
                Path.cwd(),
                "train-ticket-with-test-suites",
                "462a80cc8a9645bdd2edf82bfb62575528726979",
            ),
            indent=2,
        )
    )
