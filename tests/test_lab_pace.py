"""Installed Pi, real timing, a synthetic HTTP transport and no provider credentials."""

import json
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab import engine
from tests.project import SyntheticProject
from tests.prerequisites import requires_linux_worker


@requires_linux_worker
class PaceTest(SyntheticProject):
    def test_timing_and_retry_metadata(self):
        timestamps, requests, replies = [], [], []

        class Host(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                timestamps.append(time.monotonic())
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                if len(timestamps) == 2:
                    self.send_response(429)
                    self.send_header("Retry-After", "96")
                    self.send_header("X-Dummy-Header", "ignored-marker")
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"error":{"message":"limited","type":"rate_limit_error"}}')
                    return
                if len(timestamps) == 1:
                    time.sleep(0.3)
                    replies.append(time.monotonic())
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                chunk = {
                    "id": "sample",
                    "model": pi.DEFAULT,
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "role": "assistant",
                                "tool_calls": [
                                    {
                                        "id": "sample-read",
                                        "index": 0,
                                        "type": "function",
                                        "function": {
                                            "name": "read",
                                            "arguments": json.dumps({"path": "Thing.java"}),
                                        },
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                }
                if len(timestamps) == 3:
                    chunk["choices"] = [
                        {
                            "index": 0,
                            "delta": {"role": "assistant", "content": '{"verdict":"clean"}'},
                            "finish_reason": "stop",
                        }
                    ]
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n").encode())

        with tempfile.TemporaryDirectory() as d, HTTPServer(("127.0.0.1", 0), Host) as server:
            original = pi.prepare

            def prepare(folder, model):
                original(folder, model)
                cfg = folder / "models.json"
                cfg.write_text(
                    cfg.read_text().replace(pi.API, f"http://127.0.0.1:{server.server_port}/v1")
                )
                assert "api.nvidia.com" not in cfg.read_text()

            work = Path(d)
            (work / "src").mkdir()
            (work / "src/Thing.java").write_text("class Thing {}")
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with (
                    patch.object(pi, "prepare", prepare),
                    patch.object(pi, "load_key", return_value="offline-placeholder"),
                ):
                    metrics, answer = engine.trial(
                        work, "Check the method", time.time() + 12, engine.Budget(interval_ms=900)
                    )
                    single, report = engine.trial(
                        work,
                        "Read supplied packet only",
                        time.time() + 10,
                        engine.Budget(interval_ms=900),
                        packet_only=True,
                    )
            finally:
                server.shutdown()
        self.assertEqual(len(timestamps), 3)
        self.assertFalse(requests[2].get("tools"))
        self.assertEqual(single["httpResponses"], 1)
        self.assertEqual(report, {"verdict": "clean"})
        self.assertGreaterEqual(timestamps[1] - timestamps[0], 0.8)
        self.assertGreaterEqual(timestamps[1] - replies[0], 0.8)
        self.assertEqual(requests[1]["reasoning_budget"], 1024)
        self.assertEqual(
            {t["function"]["name"] for t in requests[0]["tools"]}, {"read", "find", "grep", "ls"}
        )
        self.assertEqual(metrics["httpResponses"], 2)
        self.assertEqual(metrics["lastStatus"], 429)
        self.assertEqual(metrics["retryAfter"], 96)
        self.assertEqual(metrics["status"], "rate")
        self.assertNotIn("ignored-marker", str(metrics))
        self.assertIsNone(answer)
