"""Check a real isolated Pi process against a loopback fixture with synthetic usage."""

import json
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import pi_harness as pi
from lab.v2.index import require

from .catalog import connect, refresh
from .runner import execute, verify


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if (
            self.path != "/v1/chat/completions"
            or not all(
                k in body for k in (b"stock/stock.js", b"dispatch/Dispatch.java")
            )
            or self.headers.get("Authorization") != "Bearer trace-local-no-credential"
        ):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        reply = json.dumps(
            {"verdict": "uncertain", "summary": "transport test", "findings": []}
        )
        for chunk in [
            {
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": reply},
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
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def check():
    root = pi.ROOT / "examples/enterprise"
    c = json.loads((root / "inventory.json").read_text())
    with (
        HTTPServer(("127.0.0.1", 0), Fixture) as server,
        closing(connect(":memory:")) as conn,
    ):
        c["profile"]["port"] = server.server_port
        m = refresh(conn, root, c)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with patch.object(
                pi,
                "load_key",
                side_effect=AssertionError("unexpected credential request"),
            ):
                out = execute(
                    conn,
                    change={"target": "dispatch/Dispatch.java", "line": 4, "diff": ""},
                    live=True,
                    seconds=30,
                )
        finally:
            server.shutdown()
            t.join()
        a = out["attempts"][0]
        require(
            out["tokens"] == 130
            and out["accounted"]
            and a["summary"] == "transport test",
            f"loopback fixture failed {a['stages']}",
        )
        return {
            "files": m["files"],
            "loopback": "ok",
            "usage": "synthetic",
            "audit": verify(conn, out),
        }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
