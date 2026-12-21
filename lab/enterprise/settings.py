"""Operator-selected inventory settings. No credentials or hosted provider editing."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from lab.v2.index import digest, require

from .catalog import VERSION, validate


def profile(path):
    from .__main__ import doctor

    raw = path.read_bytes()
    data = json.loads(raw)
    check = doctor(data)
    config = data.get("profile", {})
    return {
        **check,
        "demo": data.get("environment") == "Trace demo",
        "inventory": str(path.resolve()),
        "root": str((path.resolve().parent / data["root"]).resolve()),
        "fingerprint": hashlib.sha256(raw).hexdigest(),
        "generation": digest([VERSION, {k: v for k, v in data.items() if k != "root"}]),
        "contracts": bool(data.get("contractEvidence")),
        "model": config.get("model", ""),
        "port": config.get("port", 8000),
        "contextWindow": config.get("contextWindow"),
        "provider": config.get("provider", "local"),
    }


def save_profile(path, *, fingerprint, model, port, contracts, contextWindow=None):
    require(not path.is_symlink() and path.is_file(), "Use a regular inventory file")
    raw = path.read_bytes()
    require(
        hashlib.sha256(raw).hexdigest() == fingerprint,
        "The inventory changed. Reload before editing.",
    )
    data = json.loads(raw)
    require(
        data.get("profile", {}).get("provider", "local") == "local",
        "Hosted profiles are read only. Prepare a separate local inventory.",
    )
    require(
        isinstance(model, str),
        "Use the model identifier served by your local endpoint",
    )
    require(
        type(port) is int and 0 < port < 65536 and type(contracts) is bool,
        "Invalid port or contract selection",
    )
    data["profile"] = {**data.get("profile", {}), "provider": "local", "port": port}
    if contextWindow is None:
        data["profile"].pop("contextWindow", None)
    else:
        data["profile"]["contextWindow"] = contextWindow
    if model:
        data["profile"]["model"] = model
    else:
        data["profile"].pop("model", None)
    if contracts:
        data["contractEvidence"] = 1
    else:
        data.pop("contractEvidence", None)
    validate(data)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        draft = Path(temp) / "inventory"
        draft.write_text(json.dumps(data, indent=2) + "\n")
        os.chmod(draft, 0o600)
        require(path.read_bytes() == raw, "Inventory changed while saving. Reload.")
        draft.replace(path)
    return profile(path)
