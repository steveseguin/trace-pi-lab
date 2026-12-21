"""Run Pi's connection check against an isolated streaming HTTP fixture."""

import io
import json
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from tests.prerequisites import requires_linux_worker


@requires_linux_worker
class ProbeTest(unittest.TestCase):
    def run_probe(self, status, *, stall=False, model=pi.DEFAULT):
        calls = []
        release = threading.Event()

        class Host(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append((self.path, self.headers["Accept"], body))
                if stall:
                    release.wait(8)
                    return
                self.send_response(status)
                if status != 200:
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"error":{"message":"untrusted fixture detail"}}')
                    return
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                # An initial reasoning delta must not be treated as the final answer.
                for delta, finish in (
                    ({"role": "assistant", "reasoning_content": "sample"}, None),
                    ({"content": "READY"}, None),
                    ({}, "stop"),
                ):
                    data = {
                        "id": "test",
                        "model": model,
                        "created": 1,
                        "object": "chat.completion.chunk",
                        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
                    }
                    self.wfile.write(("data: " + json.dumps(data) + "\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n")

        output = io.StringIO()
        with (
            ThreadingHTTPServer(("127.0.0.1", 0), Host) as server,
            tempfile.TemporaryDirectory() as work,
        ):
            base = "http://127.0.0.1:" + str(server.server_port) + "/v1"
            agent = Path(work)
            (agent / "models.json").write_text(
                json.dumps(
                    {
                        "providers": {
                            "nvidia": {
                                "apiKey": "${NVIDIA_API_KEY}",
                                "baseUrl": base,
                                "models": [
                                    {
                                        "id": model,
                                        "compat": {
                                            "maxTokensField": "max_tokens",
                                            "supportsStore": False,
                                            "supportsReasoningEffort": False,
                                        },
                                    }
                                ],
                            }
                        }
                    }
                )
            )
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with (
                    patch.object(pi, "AGENT", agent),
                    patch.object(pi, "API", base),
                    patch.object(pi, "load_key", return_value="offline-placeholder"),
                    patch.object(pi, "PROBE_TIMEOUT", 2 if stall else 6),
                    patch.object(
                        sys,
                        "argv",
                        ["pi-review", "test"] + (["--model", model] if model != pi.DEFAULT else []),
                    ),
                    patch.object(pi.os, "umask"),
                    redirect_stdout(output),
                    redirect_stderr(output),
                ):
                    code = 0
                    try:
                        pi.main()
                    except SystemExit as exc:
                        code = exc.code
            finally:
                release.set()
                server.shutdown()
        self.assertEqual(len(calls), 1)
        path, accept, body = calls[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(accept, "text/event-stream")
        self.assertEqual(body["model"], model)
        self.assertTrue(body["stream"])
        self.assertNotIn("stream_options", body)
        self.assertNotIn("tools", body)
        if model == pi.GLM_FLASH:
            self.assertEqual(body["reasoning_effort"], "low")
        else:
            self.assertNotIn("reasoning_effort", body)
            self.assertNotIn("chat_template_kwargs", body)
        self.assertEqual(body["max_tokens"], 1024)
        self.assertIn("Reply with exactly READY.", str(body["messages"]))
        self.assertNotIn("TrainTicket", str(body))
        self.assertNotIn("offline-placeholder", output.getvalue())
        self.assertNotIn("untrusted fixture detail", output.getvalue())
        return code, output.getvalue()

    def test_ready(self):
        code, result = self.run_probe(200)
        self.assertEqual(code, 0)
        self.assertIn("verified", result)

    def test_glm_still_available(self):
        code, _ = self.run_probe(200, model=pi.GLM_FLASH)
        self.assertEqual(code, 0)

    def test_rejected_busy_and_rate_limit_are_distinct_and_never_retried(self):
        for status, expected in ((401, 20), (429, 24), (503, 25)):
            with self.subTest(status=status):
                code, result = self.run_probe(status)
                self.assertEqual(code, expected)
                self.assertIn(pi.PROBE_ERRORS[expected], result)

    def test_stalled_stream(self):
        code, _ = self.run_probe(200, stall=True)
        self.assertEqual(code, 26)
