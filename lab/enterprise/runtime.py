"""Local worker prerequisites for diagnostics and live admission."""

import json
import os
import platform
import shutil

import pi_harness as pi
from lab import engine
from lab.v2.index import require

from .node_runtime import compatible, find_node


def inspect_runtime():
    mac = engine.DARWIN
    node, node_version = find_node(os.environ.get("PATH", "") if mac else "/usr/bin")
    checks = {
        "git": shutil.which("git"),
        "node": node,
    }
    if not mac:
        checks.update(
            bwrap=shutil.which("bwrap"),
            fd=str(pi.FD) if os.access(pi.FD, os.X_OK) else None,
        )
    checks["pi"] = str(pi.PI) if (pi.PI / "dist/bundle/cli.js").is_file() else None
    try:
        pi_version = json.loads((pi.PI / "package.json").read_text())["version"]
    except (OSError, ValueError, KeyError, TypeError):
        pi_version = None
    missing = [k for k, v in checks.items() if not v and k not in ("node", "pi")]
    if not compatible(node_version):
        missing.append("Node 22.19+")
    if not checks["pi"] or pi_version != "1.10.0":
        missing.append("Pi 1.10.0")
    return {
        "platform": "macOS" if mac else platform.system(),
        "architecture": platform.machine(),
        "dependencies": checks,
        "piVersion": pi_version,
        "nodeVersion": node_version,
        "available": not missing,
        "missing": missing,
    }


def require_worker(provider, trial):
    """Reject known launch failures before reserving a review."""
    from . import direct

    if trial is direct.trial:
        if provider == "local":
            return
        if provider == "nvidia":
            from . import nvidia

            nvidia.key()
            return
        require(
            provider == "openai",
            "Unknown direct review provider.",
        )
        engine.openai_key()
        return
    if trial is not engine.trial:
        return  # Injected transports do not use the installed Pi worker.
    require(
        provider in ("local", "openai", "nvidia"),
        "Unknown packet provider.",
    )
    runtime = inspect_runtime()
    if not runtime["available"]:
        raise ValueError(
            f"Live review needs {', '.join(runtime['missing'])}. Run ./install.sh --check "
            "and ./install.sh, or use manual review."
        )
    if provider == "nvidia":
        from . import nvidia

        nvidia.key()
    if provider == "openai":
        engine.openai_key()  # Reject a missing or unusable file before reserving work.
