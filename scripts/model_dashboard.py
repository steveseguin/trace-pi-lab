"""Standalone, offline model comparison dashboard."""

import json
from pathlib import Path

from lab.v2.index import digest
from scripts.model_cases import CALIBRATE, COMPARE, materialize
from scripts.model_report import report


def render():
    data = report()
    data["labels"] = {
        digest(materialize(*c)): c[0] + (" · defect" if c[1] else " · control")
        for c in CALIBRATE + COMPARE
    }
    payload = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    return (
        Path(__file__)
        .with_suffix(".html")
        .read_text()
        .replace("STUDY_PAYLOAD", payload)
    )


if __name__ == "__main__":
    print(render(), end="")
