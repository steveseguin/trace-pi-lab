"""Run the installed CLI on generated Git checkouts. No real model or site data."""

import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from lab.enterprise.selfcheck import Fixture
from lab.v2.index import require


def generate(root, kit):
    for i in range(50):
        for kind, path in [("p", "dispatch/Dispatch.java"), ("s", "stock/stock.js")]:
            repo = root / f"{kind}{i}"
            dest = repo / path
            dest.parent.mkdir(parents=True)
            src = (kit / "examples/enterprise" / path).read_text()
            src = src.replace("    void publish(String topic, long value) { }\n", "")
            dest.write_text(
                src.replace("shipping.dispatched.v1", f"warehouse{i}.dispatched.v1")
            )
            for args in (
                ["init", "-q"],
                ["add", path],
                [
                    "-c",
                    "user.name=Lab",
                    "-c",
                    "user.email=lab@example.invalid",
                    "commit",
                    "-qm",
                    "fixture",
                ],
            ):
                subprocess.run(["git", *args], cwd=repo, check=True)


def smoke(kit, site, server):
    def command(*args):
        raw = subprocess.check_output([kit / "trace", *args], cwd=site, timeout=90)
        return json.loads(raw)

    repos = site / "repos"
    generate(repos, kit)
    setup = command(
        "prepare", repos, "--model", "basic-fixture", "--port", str(server.server_port)
    )
    index = command("onsite", "--count", "100")
    require(
        setup["repositories"] == 100
        and index["files"] == 100
        and index["setupTokens"] == 0
        and index["starts"] == 100,
        "inventory",
    )
    folder = site / "private/pilot"
    prompts = [p.read_text() for p in sorted(folder.glob("*.txt"))]
    matching = sum(
        any(
            f"p{i}/dispatch/Dispatch.java" in p and f"s{i}/stock/stock.js" in p
            for i in range(50)
        )
        for p in prompts
    )
    require(matching == 100, "missing paired repository")
    (folder / "00001.json").write_text(
        json.dumps(
            {"verdict": "uncertain", "summary": "manual fixture", "findings": []}
        )
    )
    manual = command("batch")
    require(
        manual["verdicts"] == {"uncertain": 1, "pending": 99}
        and manual["tokens"] is None,
        "manual collection",
    )
    repeat = command("onsite", "--count", "4", "--folder", "private/auto")
    require(repeat["reused"] == 100, "incremental reuse")

    def live():
        return command("batch", "--live", "--workers", "2", "--folder", "private/auto")

    auto = live()
    require(
        auto["tokens"] == 520
        and auto["accounted"]
        and auto["verdicts"] == {"uncertain": 4},
        "loopback",
    )
    before = (site / auto["report"]).read_bytes()
    require(
        live() == auto and (site / auto["report"]).read_bytes() == before,
        "rerun changed receipts",
    )
    return {
        "generatedRepositories": setup["repositories"],
        "matchedPackets": matching,
        "setupTokens": index["setupTokens"],
        "reused": repeat["reused"],
        "manual": manual["verdicts"],
        "loopback": auto["verdicts"],
        "syntheticTokens": auto["tokens"],
        "workers": 2,
        "verifiedDefects": 0,
    }


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as scratch,
        ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server,
    ):
        os.environ["HOME"] = scratch
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print(
                json.dumps(
                    smoke(Path(sys.argv[1]).resolve(), Path(scratch), server), indent=2
                )
            )
        finally:
            server.shutdown()
            thread.join()
