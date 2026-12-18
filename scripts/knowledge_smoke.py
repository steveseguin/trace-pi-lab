"""Exercise the installed offline kit with two loopback Pi reviews. No real model."""

import json
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Replies(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if (
            self.path != "/v1/chat/completions"
            or self.headers.get("Authorization") != "Bearer trace-local-no-credential"
        ):
            return self.send_error(400)
        sender = b"E1 dispatch/Dispatch.java" in body
        peer = b"E1 stock/stock.js" in body and b"Publishes the weight." in body
        if not (sender or peer):
            return self.send_error(400)
        self.server.calls.append("dispatch" if sender else "stock")
        answer = {
            "verdict": "uncertain",
            "summary": "synthetic loopback",
            "line": 4 if sender else 3,
            "does": "Publishes the weight." if sender else "Reads the event.",
            "unknown": "Check receiver units." if sender else "",
        }
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for obj in [
            {
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": json.dumps(answer)},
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
            self.wfile.write(("data: " + json.dumps(obj) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def smoke(kit):
    root = kit / "examples/enterprise"
    config = json.loads((root / "inventory.json").read_text())
    with (
        tempfile.TemporaryDirectory() as temp,
        HTTPServer(("127.0.0.1", 0), Replies) as server,
    ):

        def run(*args):
            return json.loads(
                subprocess.check_output([kit / "trace", *args], cwd=temp, timeout=50)
            )

        server.calls = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        config["root"] = str(root)
        config["profile"]["port"] = server.server_port
        (Path(temp) / "site.json").write_text(json.dumps(config))
        try:
            for folder in ("first", "peer"):
                run(
                    "onsite",
                    "--mapped",
                    "--config",
                    "site.json",
                    "--folder",
                    folder,
                    "--count",
                    "1",
                )
                run("batch", "--folder", folder, "--live")
            notes = run("notes")["unverified"]
            run("notes", "--retire", "1", "--reason", "exercise withdrawal")
            run("verify", "--bundle", "peer/live-report.json")
            run("batch", "--folder", "peer", "--live")
            run(
                "onsite",
                "--mapped",
                "--config",
                "site.json",
                "--folder",
                "after",
                "--count",
                "1",
            )
            if "Publishes the weight." in (Path(temp) / "after/00001.txt").read_text():
                raise ValueError("retired observation visible")
            if server.calls != ["dispatch", "stock"] or len(notes) != 2:
                raise ValueError((server.calls, notes))
            print(
                json.dumps(
                    {
                        "usage": "synthetic",
                        "calls": server.calls,
                        "notes": len(notes),
                        "peerReceivedNote": True,
                        "replayAfterRetirement": True,
                        "withdrawnFromNewBatch": True,
                    },
                    indent=2,
                )
            )
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    smoke(Path(sys.argv[1]).resolve())
