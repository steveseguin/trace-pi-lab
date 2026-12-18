"""Build a standalone, offline comparison and evidence explorer."""

import csv
import gzip
import json
from pathlib import Path

from scripts.expand_public import OUT
from scripts.pass_report import load


def table(name):
    with (OUT / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    data = load(OUT / "summary.json")
    data["depth"] = load(OUT / "depth.json")
    data["compare"] = [
        load(OUT / ("compare-" + scope + ".json")) for scope in ("source", "links")
    ]
    for x in data["compare"]:
        x.pop("disagreementsPage")
    for kind in ("contracts", "nemotron", "history", "relations"):
        data[kind]["examples"] = table(kind + "-findings.csv")
    data["public"]["examples"] = table("public-findings.csv")
    with gzip.open(OUT / "public-receipts.jsonl.gz", "rt") as f:
        seconds = sum(
            json.loads(line)["result"].get("metrics", {}).get("seconds", 0)
            for line in f
        )
    jobs = data["public"]["jobs"]
    measures = data["public"]["usage"]
    data["capacity"] = {
        "jobs": load(OUT / "scale.json")["assignments"],
        "seconds": round(seconds / jobs, 2),
        "tokens": round(measures["tokens"] / jobs),
        "memory": round(measures["peakPssMiB"]["p95"], 1),
        "calls": measures["attempts"] / jobs,
    }
    document = Path(__file__).with_suffix(".html").read_text()
    (OUT / "index.html").write_text(
        document.replace(
            "/*STUDY*/",
            json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace(
                "<", r"\u003c"
            ),
        )
    )


if __name__ == "__main__":
    main()
