"""Build a network-free view from replayed grades and worker measurements."""

import json
from pathlib import Path

from scripts.swarm_report import report


def render(data):
    template = Path(__file__).with_suffix(".html").read_text()
    return template.replace(
        "STUDY_DATA", json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    )


if __name__ == "__main__":
    print(render(report()), end="")
