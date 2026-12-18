"""Render a standalone pilot viewer. Only approved generated-case receipts enter the page."""

import json
from pathlib import Path

from scripts.transfer_report import report


def render(root):
    data = report(root)
    for name, block in data["blocks"].items():
        for i, item in enumerate(block["outcomes"]):
            row = json.loads((root / name / f"{i}.json").read_text())
            a = row["attempt"]
            item.update(
                rationale=a.get("summary", ""),
                dispute=a.get("counterevidence", {}).get("summary", ""),
                priority=[f.get("priority") for f in a["findings"]],
                states=[f.get("state") for f in a["findings"]],
                witness=row["witness"],
                seconds=round(sum(s["seconds"] for s in a["stages"]), 2),
            )
    payload = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    return (
        Path(__file__).with_suffix(".html").read_text().replace("REPORT_DATA", payload)
    )


if __name__ == "__main__":
    print(render(Path("results/transfer")), end="")
