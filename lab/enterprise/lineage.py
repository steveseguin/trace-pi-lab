"""Curator-side overlap checks. Reports contain digests and opaque family IDs only."""

import hashlib
import json
from collections import defaultdict
from pathlib import Path

from dashboard.indexer import DEFS, nodes
from lab.v2.index import digest, require

from .catalog import PARSERS, collect, validate

SPLITS = {"development", "validation", "confirmation", "transfer"}
SKIP = {"line_comment", "block_comment", "comment"}


def shapes(path, text):
    ext = Path(path).suffix
    if ext not in PARSERS:
        return
    tree = PARSERS[ext].parse(text.encode())
    for node in nodes(tree.root_node):
        if node.type not in DEFS or node.child_by_field_name("body") is None:
            continue
        stack = [node]
        sequence = []
        names = {}
        while stack:
            item = stack.pop()
            if item.type in SKIP:
                continue
            if not item.child_count:
                kind = item.type
                if kind.endswith("identifier"):
                    kind += str(names.setdefault(item.text, len(names)))
                sequence.append(kind)
            else:
                stack.extend(reversed(item.children))
        if len(sequence) >= 18:
            yield digest([ext, sequence])


def signatures(root, config):
    validate(config)
    groups = defaultdict(set)
    for name, repo in config["repos"].items():
        groups["revision"].add(repo["revision"])
        for path, body in collect(root.resolve(), name, repo):
            if Path(path).suffix not in PARSERS:
                continue
            groups["content"].add(hashlib.sha256(body.encode()).hexdigest())
            groups["structure"].update(shapes(path, body))
    return {k: sorted(v) for k, v in groups.items()}


def compare(inventories):
    index = defaultdict(list)
    seen = set()
    collisions = []
    for entry in inventories:
        split = entry["split"]
        tag = entry["family"]
        require(
            split in SPLITS and tag and entry["id"] not in seen,
            "invalid or duplicate inventory",
        )
        seen.add(entry["id"])
        keys = {**entry["signatures"], "lineage": [tag]}
        require(
            keys.get("revision") and keys.get("content"), "empty source fingerprints"
        )
        for kind, values in keys.items():
            for value in set(values):
                key = kind, value
                for other, other_split in index[key]:
                    if split != other_split:
                        collisions.append(
                            {
                                "kind": kind,
                                "pair": sorted([entry["id"], other]),
                                "fingerprint": digest(key),
                            }
                        )
                index[key].append((entry["id"], split))
    require(len({e["split"] for e in inventories}) > 1, "multiple splits required")
    return {
        "commitment": digest(inventories),
        "conflicts": sorted(
            collisions, key=lambda r: (r["pair"], r["kind"], r["fingerprint"])
        ),
        "status": "QUARANTINE" if collisions else "MANUAL REVIEW REQUIRED",
    }


def audit(file):
    manifest = json.loads(file.read_text())
    inventories = []
    for item in manifest:
        inventory = file.parent / item["config"]
        config = json.loads(inventory.read_text())
        inventories.append(
            {
                "id": item["id"],
                "family": item["family"],
                "split": item["split"],
                "signatures": signatures(inventory.parent / config["root"], config),
            }
        )
    return compare(inventories)


if __name__ == "__main__":
    import sys

    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
