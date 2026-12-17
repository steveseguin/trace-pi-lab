"""Detect whether this build of Pi loads an explicitly requested skill in isolated mode."""

import json
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab.engine import trial
from lab.skill import MOUNT, with_skill
from tests.project import SyntheticProject


class ExplicitSkillTest(SyntheticProject):
    def test_explicit_skill_is_discoverable_with_only_read_tools(self):
        seen = []

        class Host(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(payload)
                if len(seen) == 1:
                    delta = {
                        "role": "assistant",
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "case1",
                                "type": "function",
                                "function": {"name": "read", "arguments": json.dumps({"path": MOUNT})},
                            }
                        ],
                    }
                else:
                    delta = {"role": "assistant", "content": '{"verdict":"clean"}'}
                chunk = {
                    "id": "mock",
                    "model": pi.DEFAULT,
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "choices": [
                        {
                            "index": 0,
                            "delta": delta,
                            "finish_reason": "tool_calls" if len(seen) == 1 else "stop",
                        }
                    ],
                }
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n").encode())

        with tempfile.TemporaryDirectory() as d, HTTPServer(("127.0.0.1", 0), Host) as server:
            original, original_command = pi.prepare, pi.command

            def prepare(folder, model):
                original(folder, model)
                cfg = folder / "models.json"
                cfg.write_text(
                    cfg.read_text().replace(pi.API, f"http://127.0.0.1:{server.server_port}/v1")
                )
                assert "api.nvidia.com" not in cfg.read_text()

            def command(*args, **kwargs):
                return with_skill(original_command(*args, **kwargs))

            work = Path(d)
            (work / "src").mkdir()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with (
                    patch.object(pi, "prepare", prepare),
                    patch.object(pi, "command", command),
                    patch.object(pi, "load_key", return_value="offline-placeholder"),
                ):
                    metrics, answer = trial(work, "Review the function.", time.time() + 12)
            finally:
                server.shutdown()
        self.assertEqual(metrics["status"], "ok")
        self.assertEqual(answer, {"verdict": "clean"})
        self.assertEqual(len(seen), 2)
        self.assertEqual(
            {t["function"]["name"] for t in seen[0]["tools"]}, {"read", "grep", "find", "ls"}
        )
        self.assertTrue(MOUNT in str(seen[0]["messages"]))
        self.assertTrue("Pick small unequal inputs." in str(seen[1]["messages"]))
