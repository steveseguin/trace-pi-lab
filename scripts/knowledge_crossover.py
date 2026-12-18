"""Cross selection and retrieval on the same inventory without inference."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from lab.enterprise.catalog import connect, pin
from lab.enterprise.onsite import assignment
from lab.v2.index import digest, require
from scripts.real_links import measure


def compare(db, folders):
    gen, config = pin(db)
    results = []
    for folder in folders:
        plan = json.loads((folder / "plan.json").read_text())
        require(
            plan["generation"] == gen and plan["focused"],
            "different generation or focus",
        )
        selection = "mapped" if "notesThrough" in plan else "focused"
        require(not plan.get("notesThrough"), "use an empty notebook")
        for retrieval in ("mapped", "focused"):
            with TemporaryDirectory() as tmp:
                path = Path(tmp)
                (path / "plan.json").write_text(json.dumps(plan))
                lengths = []
                for row in plan["rows"]:
                    _, _, _, prompt = assignment(
                        db,
                        gen,
                        config,
                        row["start"],
                        True,
                        0 if retrieval == "mapped" else None,
                    )
                    if selection == retrieval:
                        require(digest(prompt) == row["hash"], "preview changed")
                    lengths.append(len(prompt))
                    (path / (row["name"] + ".txt")).write_text(prompt)
                stats = measure(db, path)
                hits = [r["packet"] for r in stats.pop("matches")]
                results.append(
                    dict(
                        selection=selection,
                        retrieval=retrieval,
                        **stats,
                        startingRepositories=len(
                            {r["start"]["target"].split("/")[0] for r in plan["rows"]}
                        ),
                        promptCharacters=sum(lengths),
                        packetsWithDirectImport=hits,
                    )
                )
    return {"generation": gen, "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(connect(args.database), args.folders), indent=2))
