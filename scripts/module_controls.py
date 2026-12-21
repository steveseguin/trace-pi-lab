"""Generate TypeScript control pairs with the business rule in the caller."""

import hashlib
import json
import os
import subprocess
from contextlib import closing
from pathlib import Path

from lab.enterprise import catalog
from lab.v2.index import require
from scripts import transfer_cases as cases
from scripts.guide_controls import PROFILES


def create(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    repos, truth, targets = {}, {}, []
    for i, (domain, broken, _) in enumerate(cases.design(), 1):
        rule, inputs, sender, choices, client, expected = cases.SPEC[domain]
        example = inputs[len(inputs) // 2]
        body = f"""export function calculate(x: number): number {{
    const v = {sender};
    const y = {choices[int(broken)]};
    return {client};
}}
"""
        sources = {
            "calculate.ts": body,
            "endpoint.ts": f"""import {{ calculate as compute }} from "./calculate.js";
// {rule}
// Input is an integer from {min(inputs)} to {max(inputs)} in steps of {inputs.step}.
export function submit(x: number) {{
    return compute(x);
}}
""",
            "calculate.spec.ts": f"""import {{ calculate }} from "./calculate.js";
it("calculates the sample", () => {{
    expect(calculate({example})).toBe({expected(example)});
}});
""",
        }
        # Execute only repository templates, stripping their two type annotations.
        js = body.replace("export ", "").replace(": number", "")
        output = json.loads(
            subprocess.check_output(
                [
                    "node",
                    "-e",
                    js
                    + "console.log(JSON.stringify("
                    + json.dumps(list(inputs))
                    + ".map(calculate)))",
                ]
            )
        )
        differences = [
            [x, expected(x), actual]
            for x, actual in zip(inputs, output, strict=True)
            if expected(x) != actual
        ]
        require(bool(differences) == broken, "Control disagrees with reference")
        repo = f"unit{i:02}"
        (root / repo).mkdir()
        hashes = {}
        for name, text in sources.items():
            (root / repo / name).write_bytes(text.encode())
            hashes[name] = hashlib.sha256(text.encode()).hexdigest()
        repos[repo] = {
            "paths": list(sources),
            "active": True,
            "hashes": hashes,
            "revision": hashlib.sha1(json.dumps(hashes).encode()).hexdigest(),
        }
        path = repo + "/calculate.ts"
        targets.append(path)
        truth[path] = {
            "domain": domain,
            "checked": len(inputs),
            "first": differences[:1],
            "expected": "bug" if broken else "clean",
        }
    cfg = {"repos": repos, "moduleEvidence": 1}
    for name in ("luna", "4o"):
        model, effort = PROFILES[name]
        cfg["profile"] = {"provider": "openai", "model": model, "effort": effort}
        (root / (name + ".json")).write_text(json.dumps(cfg, indent=2))
    with closing(catalog.connect(root / "study.sqlite")) as db:
        catalog.refresh(db, root, cfg)
    (root / "truth.json").write_text(json.dumps(truth, indent=2))
    (root / "targets.json").write_text(json.dumps(targets, indent=2))
    return {
        "cases": len(truth),
        "checked": sum(v["checked"] for v in truth.values()),
        "providerCalls": 0,
    }


if __name__ == "__main__":
    import argparse

    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(create(parser.parse_args().directory)))
