"""Create source-only working and faulty arithmetic fixtures for the guide comparison."""

import argparse
import json
import os
import subprocess
from contextlib import closing
from pathlib import Path

from lab.enterprise import catalog, doc_notes, sweep
from lab.v2.index import require
from scripts import transfer_cases as cases

PROFILES = {
    "4o": ("gpt-4o-mini-2024-07-18", "default"),
    "4.1": ("gpt-4.1-mini-2025-04-14", "default"),
    "nano": ("gpt-5.4-nano-2026-03-17", "low"),
    "luna": ("gpt-6-luna", "low"),
}


def create(root):
    root = root.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    # Execute only templates defined in this repository. The input ranges and
    # reference functions in SPEC are independent of the two implementations.
    sources = {}
    truth = {}
    notes = {}
    for i, (domain, broken, _) in enumerate(cases.design()):
        text, inputs, sender, choices, client, expected = cases.SPEC[domain]
        adapter = choices[int(broken)]
        name = f"unit{i+1:02}"
        path = f"{name}/calculate.js"
        code = f"""// {text}
// x is an integer from {min(inputs)} to {max(inputs)} inclusive in steps of {inputs.step}.
function calculate(x) {{
    const v = {sender};
    const y = {adapter};
    return {client};
}}
"""
        sources[path] = code
        witness = cases.witness(domain, cases.scenario(domain, broken))
        run = json.loads(
            subprocess.check_output(
                [
                    "node",
                    "-e",
                    code
                    + "console.log(JSON.stringify("
                    + json.dumps(list(inputs))
                    + ".map(calculate)))",
                ]
            )
        )
        mismatches = [
            [n, expected(n), actual]
            for n, actual in zip(inputs, run, strict=True)
            if expected(n) != actual
        ]
        require(
            bool(mismatches) == broken
            and witness["differences"] == len(mismatches)
            and mismatches[:1] == witness["first"],
            "Control disagrees with reference.",
        )
        truth[path] = dict(domain=domain, **witness)
        notes[path] = dict(
            observed="calculate transforms an integer input in three steps and returns the numeric result.",
            line=3,
            steps=[
                f"Compute v as {sender}.",
                f"Compute y as {adapter}.",
                f"Return {client}.",
            ],
            intent=dict(text=text, line=1),
            assumptions=[],
        )
    cfg = cases.export(root, sources, "model")
    cfg.pop("deployment")
    for name, (model, effort) in PROFILES.items():
        cfg["profile"] = dict(provider="openai", model=model, effort=effort)
        (root / (name + ".json")).write_text(json.dumps(cfg, indent=2))
    # These template approvals are confined to the new generated database.
    with closing(catalog.connect(root / "study.sqlite")) as db:
        gen = catalog.refresh(db, root, cfg)["generation"]
        plan = sweep.setup(db, gen, review_pass="connected")
        for j in db.execute(
            "select * from sweep_jobs where plan=? order by job", (plan,)
        ).fetchall():
            note = notes[j["path"]]
            require(doc_notes.validate(note, j), "Invalid generated note.")
            with db:
                key = doc_notes.record(
                    db,
                    gen,
                    j,
                    "source-only arithmetic template",
                    note,
                    "editor",
                    dict(model="template", provider="local"),
                )
            doc_notes.decide(
                db,
                generation=gen,
                note=key,
                version=0,
                state="approved",
                reason="Checked the source comment and all three calculation expressions against their exact source fields.",
            )
            prompt = sweep.render(db, gen, j, fresh=True)
            require(
                not any(p in prompt for p in truth if p != j["path"]),
                "Another case leaked into this prompt.",
            )
    (root / "truth.json").write_text(json.dumps(truth, indent=2))
    return dict(
        cases=len(truth),
        checked=sum(v["checked"] for v in truth.values()),
        providerCalls=0,
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new private study directory")
    print(json.dumps(create(parser.parse_args().directory), indent=2))
