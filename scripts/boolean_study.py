"""Build and score a paired, synthetic Findings Lab test for booleanEvidence."""

import argparse
import hashlib
import json
import subprocess
from contextlib import closing
from pathlib import Path

from lab.enterprise import boolean_evidence, catalog, lead_report, leads, replay, sweep
from lab.v2.index import digest, require

# Flag, argument, body, contract, example, expected, failure. The failing
# value of the flag varies. Both versions share the same cited region.
CASES = (
    (
        "metric",
        "kg",
        "metric ? kg * 1000 : kg",
        "Convert kilograms to grams",
        3,
        3000,
        3,
    ),
    (
        "waive",
        "price",
        "waive ? price : price + 20",
        "Add a fixed fee of 20 cents to the price in cents",
        100,
        120,
        100,
    ),
    (
        "hideOffline",
        "online",
        'hideOffline && !online ? "hidden" : "visible"',
        "Hide offline users",
        False,
        "hidden",
        "visible",
    ),
    (
        "whole",
        "ratio",
        "whole ? ratio : ratio * 100",
        "Convert a fraction to percentage points",
        0.5,
        50,
        0.5,
    ),
    (
        "roundUp",
        "ms",
        "roundUp ? Math.ceil(ms / 1000) : Math.floor(ms / 1000)",
        "Return the number of complete seconds in a positive millisecond interval",
        1200,
        1,
        2,
    ),
    (
        "allowZero",
        "stock",
        "allowZero ? stock >= 0 : stock > 0",
        "Allow purchases only when stock is positive",
        0,
        False,
        True,
    ),
)


def fixtures():
    for name, arg, body, contract, sample, expected, wrong in CASES:
        observed = set()
        for value in ("true", "false"):
            declaration = f"const {name} = {value};"
            # Keep the assignment outside both the neighboring line window
            # and the 650-character halo.
            js = (
                declaration
                + "\n"
                + "// unrelated setup\n" * 119
                + f"// {contract}.\nfunction apply({arg}) {{\n  return {body};\n}}\n"
            )
            invoke = "apply(" + json.dumps(sample) + ")"
            actual = (
                subprocess.check_output(
                    ["node", "-e", js + "console.log(JSON.stringify(" + invoke + "));"]
                )
                .decode()
                .strip()
            )
            observed.add(actual)
            issue = digest([name, value])[:10]
            claim = f"{invoke} returns {json.dumps(wrong)} instead of {json.dumps(expected)}."
            yield issue, js, claim, actual, actual == json.dumps(wrong)
        require(observed == {json.dumps(wrong), json.dumps(expected)}, "Fixture drift")


def prepare(folder):
    examples = list(fixtures())
    prompts = {}
    for condition in ("baseline", "flags"):
        root = (folder / condition).resolve()
        repo = root / "demo"
        repo.mkdir(mode=0o700, parents=True)
        cases = []
        hashes = {}
        truth = {}
        for issue, src, claim, observed, bad in examples:
            name = issue + ".js"
            (repo / name).write_bytes(src.encode())
            hashes[name] = hashlib.sha256(src.encode()).hexdigest()
            truth[issue] = (observed, bad)
            cases.append(
                {"id": issue, "path": "demo/" + name, "line": 123, "description": claim}
            )
        revision = digest(hashes)[:40]
        for c in cases:
            c["revision"] = revision
        config = {
            "root": str(root),
            "profile": {"provider": "openai", "model": "gpt-6-luna", "effort": "low"},
            "repos": {
                "demo": {
                    "active": True,
                    "revision": revision,
                    "hashes": hashes,
                    "paths": sorted(hashes),
                }
            },
        }
        if condition == "flags":
            config["booleanEvidence"] = 1
        (root / "inventory.json").write_text(json.dumps(config, indent=2))
        with closing(catalog.connect(root / "study.sqlite")) as db:
            gen = catalog.refresh(db, root, config)["generation"]
            leads.ingest(db, name="synthetic.json", text=json.dumps(cases))
            panel = leads.load(db)
            plan = sweep.setup(db, gen, False, "behavior")
            require(len(panel["items"]) == 12, "Missing controls")
            for item in panel["items"]:
                issue = item["occurrences"][0]["reference"]
                observed, bad = truth[issue]
                lead_report.grade(
                    db,
                    batch=panel["batch"],
                    issue=item["id"],
                    version=0,
                    status="confirmed" if bad else "rejected",
                    cause=issue,
                    note="Node produced " + observed,
                )
                job = replay.assignment(item, "verify", plan, 1, 0, "", 0)
                prompt = replay.Replay(panel["scope"], [], "verify").render(
                    db, gen, job
                )
                declaration = (
                    (root / item["path"]).read_text().splitlines()[0].rstrip(";")
                )
                if condition == "baseline":
                    require(declaration not in prompt, "Control leaked")
                    prompts[issue] = prompt
                else:
                    extra = (
                        boolean_evidence.HEADER
                        + "1|"
                        + declaration
                        + "; (used at line 123)\n"
                    )
                    require(
                        prompt.count(extra) == 1
                        and prompt.replace(extra, "") == prompts[issue],
                        "Unexpected prompt difference",
                    )
        print(condition, "12 pinned cases, offline")


def report(folder):
    for condition in ("baseline", "flags"):
        path = folder / condition / "study.sqlite"
        require(path.is_file(), "Study not prepared")
        with closing(catalog.connect(path)) as db:
            scores = lead_report.report(db)["scores"]
            require(
                len(scores) == 1
                and scores[0]["mode"] == "verify"
                and scores[0]["attempts"] == 12,
                "Incomplete panel",
            )
            print(condition, json.dumps(scores[0], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "report"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    (prepare if args.action == "prepare" else report)(args.folder)
