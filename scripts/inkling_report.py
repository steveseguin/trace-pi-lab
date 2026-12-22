"""Build an anonymous comparison from separately pinned historical runs."""

import argparse
import csv
import io
import json
import math
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from lab.enterprise import catalog
from lab.v2.index import require
from scripts import ninja_benchmark as study

BASE = Path(__file__).resolve().parents[1] / "results" / "inkling-history"
# Fixed layout of the completed trials. One folder per preparation, including
# the four later pairs separately. Two TSV targets share a blind call.
GROUPS = (
    ("source", "fresh", "excerpt", "source"),
    ("facts", "assisted", "excerpt", "facts"),
    ("extended", "extended4", "excerpt", "facts"),
    ("plain", "plain4", "excerpt", "facts"),
    ("regions", "regions4", "region", "source"),
    ("noted", "noted4", "region", "facts"),
)
FIELDS = [
    "sample",
    "packet",
    "context",
    "model",
    "worker",
    "mode",
    "outputCap",
    "case",
    "status",
    "answer",
    "call",
    "tokens",
    "nanoUsd",
    "seconds",
    "transport",
    "metered",
    "inputTokens",
    "cached",
    "cacheWriteTokens",
    "outputTokens",
    "reasoningTokens",
    "contextLimitHits",
    "compactions",
]
CONTROLS = {"zero", "return"}
LATER = {"choice", "jitter", "pending", "callback"}
MARKER = '<script id="ledger" type="text/plain">'


def collect(root):
    # Pair the user-prompt hashes privately, independently of model names,
    # system messages and transport. Never publish the hashes or raw prompts.
    expected = {}
    for main, later, packet, context in GROUPS:
        for name in (main, later):
            p = root / name
            truth = json.loads((p / "oracle.json").read_text())
            require((p / "study.sqlite").is_file(), "Missing database")
            with closing(catalog.connect(p / "study.sqlite")) as db:
                facts = catalog.pin(db)[1].get("factEvidence")
                require(
                    bool(facts) == (context == "facts"), "Unexpected operator context"
                )
                require(
                    all(
                        ("region" in x) == (packet == "region") for x in truth.values()
                    ),
                    "Unexpected region",
                )
                prompts = defaultdict(set)
                for mode, profile, prompt in db.execute(
                    "select mode, profile, prompt from lead_calls"
                ):
                    prompts[mode, profile].add(prompt)
                for (mode, _), group in prompts.items():
                    key = (name == later, packet, context, mode)
                    require(
                        expected.setdefault(key, group) == group,
                        "Unpaired user prompts",
                    )
                for r in study.measurements(db, truth, name, usage=True):
                    r["sample"] = "later" if name == later else "initial"
                    r.update(
                        packet=packet, context=context, call=name + "-" + str(r["call"])
                    )
                    r["model"] = r["model"].removesuffix("-pi")
                    if r["transport"] == "ok" and not r["metered"]:
                        r["transport"] = "unmetered"
                    elif r["transport"] == "format" and r["emptyAnswer"]:
                        r["transport"] = "empty"
                    elif r["transport"] == "ok" and r["answer"] == "incomplete":
                        r["transport"] = "invalid"
                    yield {k: r[k] for k in FIELDS}


def validate(rows):
    """Only permit a complete paired panel with explicitly accounted attempts."""
    seen = set()
    calls = {}
    panels = defaultdict(set)
    for r in rows:
        condition = tuple(r[k] for k in FIELDS[1:7])
        case = r["case"]
        require(case in {*study.FACTS, *CONTROLS}, "Unknown case")
        require(
            r["sample"] == ("later" if case in LATER else "initial"), "Wrong sample"
        )
        require(r["status"] in ("confirmed", "rejected"), "Unknown status")
        key = (*condition, case, r["status"])
        require(key not in seen, "Duplicate grade")
        seen.add(key)
        panels[condition].add((case, r["status"]))
        answers = (
            ("same", "different", "no flag")
            if r["mode"] == "blind"
            else ("supported", "refuted")
        )
        require(r["answer"] in (*answers, "uncertain", "incomplete"), "Bad decision")
        require(
            r["transport"]
            in (
                "ok",
                "format",
                "empty",
                "invalid",
                "length",
                "timeout",
                "network",
                "rate",
                "server",
                "provider",
                "unmetered",
                "idle",
                "context_limit",
            ),
            "Unknown transport status",
        )
        require(
            r["transport"] == "ok" or r["answer"] == "incomplete",
            "Credit on failed request",
        )
        require(
            math.isfinite(float(r["seconds"])) and float(r["seconds"]) >= 0,
            "Invalid latency",
        )
        require(r["metered"] in ("0", "1"), "Missing meter flag")
        require(
            all(r[k].isdigit() for k in ("contextLimitHits", "compactions")),
            "Missing context counts",
        )
        amounts = (
            "tokens",
            "inputTokens",
            "cached",
            "cacheWriteTokens",
            "outputTokens",
            "reasoningTokens",
        )
        if r["metered"] == "1":
            require(
                all(r[k].isdigit() for k in amounts) and int(r["tokens"]) > 0,
                "Bad meter",
            )
            require(
                sum(int(r[k]) for k in amounts[1:5]) == int(r["tokens"]),
                "Usage mismatch",
            )
            require(
                int(r["reasoningTokens"]) <= int(r["outputTokens"]),
                "Invalid reasoning meter",
            )
        else:
            require(
                r["answer"] == "incomplete" and all(r[k] == "" for k in amounts),
                "Unknown usage must be blank",
            )
        if r["model"] == "luna" and r["metered"] == "1":
            require(r["nanoUsd"].isdigit(), "Missing OpenAI cost")
        else:
            require(r["nanoUsd"] == "", "Unexpected dollar estimate")
        name, n = r["call"].split("-")
        require(
            name in {g[i] for g in GROUPS for i in (0, 1)} and n.isdigit(),
            "Invalid call",
        )
        identity = tuple(r[k] for k in FIELDS if k not in ("case", "answer"))
        if r["call"] in calls:
            prev, base = calls[r["call"]]
            require(
                identity == base and {prev, case} == CONTROLS and r["mode"] == "blind",
                "Unexpected shared receipt",
            )
        calls[r["call"]] = (case, identity)
    expected = set()
    for reviewer, worker in (("inkling", "pi"), ("inkling", "direct"), ("luna", "pi")):
        expected.add(("excerpt", "facts", reviewer, worker, "verify", "1800"))
        if worker == "pi":
            for context in ("source", "facts"):
                expected.add(("excerpt", context, reviewer, worker, "blind", "1800"))
        if reviewer == "inkling":
            for window in ("excerpt", "region"):
                expected.add((window, "facts", reviewer, worker, "blind", "4096"))
    for context in ("source", "facts"):
        expected.add(("region", context, "luna", "direct", "blind", "1800"))
    require(set(panels) == expected, "Unexpected experimental conditions")
    require(
        all(len(v) == 32 for v in panels.values()) and len(calls) == 396,
        "Incomplete comparison",
    )
    return len(calls)


def render(text, page):
    rows = list(csv.DictReader(io.StringIO(text)))
    require(
        rows
        and list(rows[0]) == FIELDS
        and all(len(row) == len(FIELDS) for row in rows)
        and not any(c in text for c in '<>&"'),
        "Unexpected CSV format",
    )
    validate(rows)
    start, old = page.split(MARKER)
    _, end = old.split("</script>", 1)
    return start + MARKER + "\n" + text + "</script>" + end


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from-private",
        type=Path,
        help="prepare a fresh public CSV in memory from audited study databases",
    )
    parser.add_argument(
        "--write", action="store_true", help="update the CSV and its offline copy"
    )
    args = parser.parse_args()
    csv_path = BASE / "calls.csv"
    html_path = BASE / "index.html"
    if args.from_private:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(collect(args.from_private))
        text = buf.getvalue()
    else:
        text = csv_path.read_text()
    page = render(text, html_path.read_text())
    if args.write:
        csv_path.write_text(text)
        html_path.write_text(page)
    else:
        require(
            text == csv_path.read_text() and page == html_path.read_text(),
            "Published data drift",
        )
    print("Checked 396 calls and all paired outcomes.")


if __name__ == "__main__":
    main()
