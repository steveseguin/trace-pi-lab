"""Count review packets with an explicit direct cross-project Java type import.

These are supporting clues, never independent labels of deployed dependencies.
"""

import argparse
import json
import re
import sqlite3
from functools import lru_cache
from pathlib import Path

PACKAGE = re.compile(r"(?m)^\s*package\s+([\w.]+)\s*;")
IMPORT = re.compile(r"(?m)^\s*import\s+([\w.]+)\s*;")


def measure(conn, folder):
    plan = json.loads((folder / "plan.json").read_text())

    @lru_cache(maxsize=1200)
    def file_info(path):
        row = conn.execute(
            "select source from files join blobs using(blob) where gen=? and path=?",
            (plan["generation"], path),
        ).fetchone()
        if not row:
            raise ValueError("no matching pinned source")
        package = PACKAGE.search(row[0])
        owner = package[1] + "." + Path(path).stem if package else None
        return owner, set(IMPORT.findall(row[0]))

    def imports(a, b):
        owner = file_info(b)[0]
        return bool(owner and owner in file_info(a)[1])

    found = []
    multi = 0
    for row in plan["rows"]:
        first = row["start"]["target"]
        text = (folder / (row["name"] + ".txt")).read_text()
        paths = set(
            re.findall(
                r"(?m)^(?:E[1-9]\d* )?([\w./-]+\.java) \(?active=(?:None|False|True)\)?$",
                text,
            )
        )
        if first not in paths:
            raise ValueError("missing starting excerpt")
        others = {p for p in paths if p.split("/")[0] != first.split("/")[0]}
        multi += bool(others)
        edges = []
        for other in sorted(others):
            for src, dst in ((first, other), (other, first)):
                if imports(src, dst):
                    edges.append([src, dst])
        if edges:
            found.append({"packet": row["name"], "imports": edges})
    return {
        "starts": len(plan["rows"]),
        "multiRepository": multi,
        "directImportPackets": len(found),
        "matches": found,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("db", type=Path)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    con = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    print(json.dumps(measure(con, args.folder), indent=2))
