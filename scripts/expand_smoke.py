"""Use the installed kit, a real Pi process per assignment and a synthetic loopback model."""

import json
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from lab.v2.index import require
from scripts.transfer_cases import export
from tests.test_probes import services


class Transport(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = json.dumps(req["messages"])
        line = re.search(r"Cite a real integer line from (\d+)", text)
        if not line or req.get("tools") or self.path != "/v1/chat/completions":
            return self.send_error(400)
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        reply = {
            "verdict": "uncertain",
            "line": int(line[1]),
            "summary": "fixture only",
            "findings": [],
        }
        for data in [
            {
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": json.dumps(reply)},
                        "finish_reason": None,
                    }
                ]
            },
            {
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 30,
                    "total_tokens": 130,
                },
            },
        ]:
            self.wfile.write(("data: " + json.dumps(data) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def exercise(kit, site, port):
    def cli(*args):
        return json.loads(
            subprocess.check_output([kit / "trace", *args], cwd=site, timeout=180)
        )

    config = export(site / "src", services(), "unused")
    config.update(
        root="src",
        profile={"provider": "local", "port": port, "model": "basic-fixture"},
    )
    (site / "config.json").write_text(json.dumps(config))
    cli("init", "--config", "config.json")
    stats = cli("campaign")
    require(stats["assignments"] == 15, "wrong scope")
    batches = []
    for size in (4, 11, 0):
        report = cli("campaign", "--live", "--workers", "3", "--count", str(size or 1))
        batch = report["batch"]
        require(
            batch["attempted"] == size and batch["tokens"] == size * 130,
            "fixture accounting",
        )
        batches.append(batch)
    require(
        report["states"] == {"uncertain": 15} and report["outstanding"] == 15,
        "hidden gap",
    )
    audits = 0
    for name in ["general", "connected", "behavior"]:
        for scope in [[], ["--links"]]:
            audits += cli("sweep", "audit", "--pass", name, *scope)["audit"][
                "promptHashesChecked"
            ]
    require(audits == 15, "incomplete audit")
    return {
        "revision": (kit / "REVISION").read_text().strip(),
        "synthetic": True,
        "checks": audits,
        "states": report["states"],
        "batches": batches,
    }


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        ThreadingHTTPServer(("127.0.0.1", 0), Transport) as server,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            print(
                json.dumps(
                    exercise(
                        Path(sys.argv[1]).resolve(), Path(tmp), server.server_port
                    ),
                    indent=2,
                )
            )
        finally:
            server.shutdown()
