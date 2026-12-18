"""Validate packaged exports against the pinned inventory and attach a portable receipt."""

from pathlib import Path

from lab.enterprise.catalog import connect
from lab.v2.index import digest, require
from scripts.obligation_report import OUT
from scripts.pass_report import load, write


def main():
    home = Path("private/obligations")
    kit = home / (home / "latest").read_text().strip()
    preview = kit / "private/full"
    receipt = load(home / "kit-contracts.json")
    database = connect(kit / "private/enterprise/trace.sqlite")
    plan = load(preview / "batch.json")
    batches = load(home / "full.json")
    require(
        batches["generation"] == receipt["generation"]
        and plan["plan"] == batches["plan"]
        and len(plan["entries"]) == batches["regions"],
        "changed generation",
    )
    included = []
    for index, (number, tries, key) in enumerate(plan["entries"], 1):
        prompt = (preview / f"{number}.txt").read_bytes().decode()
        require(digest(prompt) == key and number == index and not tries, "bad export")
        if "Pinned contract evidence." in prompt:
            row = database.execute(
                "select path,first,last from sweep_jobs where plan=? and job=?",
                (plan["plan"], number),
            ).fetchone()
            included.append({"job": number, **dict(row), "prompt": key})
    require(included, "contract evidence missing")
    require(
        load(home / "scale-audit.json")["ledger"] == load(OUT / "scale.json")["ledger"],
        "scale replay differed",
    )
    pins = load(home / "inventory.json")["repos"]
    details = {
        "repositories": {
            k: {"revision": v["revision"], "javaFiles": len(v["paths"])}
            for k, v in pins.items()
        },
        "kitRevision": (kit / "REVISION").read_text().strip(),
        "allSource": batches,
        "examples": receipt["examples"],
        "states": receipt["states"],
        "ledger": receipt["ledger"],
        "exportedDigest": digest(plan),
        "withEvidence": included,
        "scaleLedgerReproduced": True,
    }
    write(OUT / "package.json", details)
    print("exported", len(plan["entries"]), "with contract evidence", len(included))


if __name__ == "__main__":
    main()
