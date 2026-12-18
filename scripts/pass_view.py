"""Render the offline study dashboard from scored receipts, without provider access."""

import csv
import json

from scripts.pass_study import OUT


def render(folder=OUT):
    summary = json.loads((folder / "summary.json").read_text())
    with (OUT / "targets.tsv").open() as f:
        targets = dict(list(csv.reader(f, delimiter="\t"))[1:])
    with (folder / "history-candidates.csv").open() as f:
        claims = list(csv.DictReader(f))
    labels = json.loads((OUT / "review.json").read_text())["matches"]
    payload = {
        "targets": targets,
        "summary": summary,
        "claims": [r for r in claims if int(r["distance"]) <= 3],
        "labels": labels,
    }
    return (
        (OUT / "../../scripts/pass_view.html")
        .read_text()
        .replace(
            "__STUDY__",
            json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c"),
        )
    )


if __name__ == "__main__":
    (OUT / "index.html").write_text(render())
