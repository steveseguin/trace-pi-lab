"""Exercise installed Pi with synthetic input overflows and no hosted credentials."""

import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab import engine
from lab.enterprise import sweep
from lab.enterprise.node_runtime import mac_node


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(request)
        number = len(self.server.requests)
        mode = self.server.mode
        if (
            mode == "fail"
            or mode == "packet"
            and number == 1
            or mode == "tools"
            and number == 2
        ):
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {
                        "error": {
                            "message": "Your input exceeds the context window of this model. private-marker",
                            "code": "context_length_exceeded",
                            "type": "invalid_request_error",
                        }
                    }
                ).encode()
            )
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        delta = {"role": "assistant", "content": '{"verdict":"clean"}'}
        stop = "stop"
        if mode in ("tools", "threshold") and number == 1:
            delta = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "read1",
                        "index": 0,
                        "type": "function",
                        "function": {
                            "name": "read",
                            "arguments": '{"path":"thing.txt"}',
                        },
                    }
                ],
            }
            stop = "tool_calls"
        elif mode in ("tools", "threshold") and not request.get("tools"):
            delta["content"] = "private-marker"
        tokens = 6600 if mode == "threshold" and number == 1 else 110
        if mode == "silent":
            tokens = 8200
        if mode == "truncated":
            stop = "length"
        for msg in [
            {"choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
            {
                "choices": [{"index": 0, "delta": {}, "finish_reason": stop}],
                "usage": {
                    "prompt_tokens": tokens,
                    "completion_tokens": 20,
                    "total_tokens": tokens + 20,
                },
            },
        ]:
            self.wfile.write(("data: " + json.dumps(msg) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


class SettingsTest(unittest.TestCase):
    def test_windows_and_limits(self):
        self.assertEqual(set(engine.OPENAI_WINDOWS), set(engine.PACKET_MODELS))
        self.assertEqual(
            pi.compaction_settings(8192),
            {"enabled": True, "reserveTokens": 2048, "keepRecentTokens": 2048},
        )
        self.assertEqual(pi.compaction_settings(128000)["reserveTokens"], 16384)
        self.assertEqual(
            engine.category("400 context_length_exceeded"), "context_limit"
        )
        self.assertEqual(engine.category("429 rate limit exceeded"), "rate")
        self.assertEqual(engine.category("400 unsupported parameter"), "invalid")


@unittest.skipUnless(
    (pi.PI / "dist/bundle/cli.js").is_file(), "Install Pi for loopback checks"
)
class CompactionTest(unittest.TestCase):
    def setUp(self):
        try:
            self.node = mac_node(os.environ["PATH"])
            self.server = self.enterContext(
                ThreadingHTTPServer(("127.0.0.1", 0), Model)
            )
        except (OSError, ValueError) as exc:
            self.skipTest(str(exc))
        self.server.requests = []
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.shutdown)
        self.profile = {
            "provider": "local",
            "model": "trace-test",
            "port": self.server.server_port,
            "contextWindow": 8192,
        }

    def packet(self, mode):
        self.server.mode = mode
        with patch.object(engine, "DARWIN", True):
            result = sweep.call(
                engine.trial,
                self.profile,
                "Unmodified source packet",
                {},
                time.time() + 15,
                validator=lambda reply, job: reply,
                output_tokens=1024,
            )
        self.assertNotIn("private-marker", str(result))
        return result

    def test_hosted_nvidia_packet_on_synthetic_endpoint(self):
        from lab.enterprise import nvidia

        model = nvidia.INKLING[0]
        self.profile = {"provider": "nvidia", "model": model}
        with (
            patch.object(pi, "API", f"http://127.0.0.1:{self.server.server_port}/v1"),
            patch.object(nvidia, "key", return_value="loopback-fixture-only"),
            patch.object(engine, "openai_key", side_effect=AssertionError),
        ):
            result = self.packet("ok")
        self.assertTrue(result["metered"])
        self.assertEqual(result["metrics"]["tokens"], 130)
        request, = self.server.requests
        self.assertEqual(request["model"], model)
        self.assertEqual(request["max_tokens"], 1024)
        self.assertEqual(request["reasoning_effort"], "low")
        self.assertTrue(request["stream_options"]["include_usage"])
        self.assertFalse(request.get("tools"))
        self.assertNotIn("loopback-fixture-only", json.dumps(request))

    def test_rejected_packet_recovers_with_original_source(self):
        result = self.packet("packet")
        first, second = self.server.requests
        self.assertEqual(first["messages"][1:], second["messages"][1:])
        self.assertLess(len(str(second["messages"][0])), len(str(first["messages"][0])))
        self.assertTrue(result["metered"])
        self.assertEqual(result["verdict"], "clean")
        m = result["metrics"]
        self.assertEqual(
            (m["contextLimitHits"], m["compactions"], m["tokens"], m["httpResponses"]),
            (1, 1, 130, 2),
        )

    def test_unsplittable_packet_stops(self):
        result = self.packet("fail")
        self.assertEqual(len(self.server.requests), 2)
        self.assertFalse(result["metered"])
        self.assertEqual(result["verdict"], "incomplete")
        self.assertEqual(result["metrics"]["status"], "context_limit")
        self.assertEqual(result["metrics"]["contextLimitHits"], 2)

    def test_charged_overflow_or_output_limit_cannot_replay_or_earn_coverage(self):
        for mode, reason, hits in [
            ("silent", "context_limit", 1),
            ("truncated", "length", 0),
        ]:
            with self.subTest(mode=mode):
                self.server.requests.clear()
                result = self.packet(mode)
                self.assertEqual(len(self.server.requests), 1)
                self.assertEqual(result["verdict"], "incomplete")
                self.assertEqual(result["metrics"]["status"], reason)
                self.assertEqual(result["metrics"]["contextLimitHits"], hits)
                self.assertTrue(result["metered"])

    def test_preflight(self):
        self.profile["contextWindow"] = 2048
        result = self.packet("ok")
        self.assertEqual(len(self.server.requests), 1)
        self.assertTrue(result["metrics"]["compactPacket"])
        self.assertEqual(result["metrics"]["contextLimitHits"], 0)

    def test_pi_summarizes_and_recovers(self):
        # Exercise the same CLI with a synthetic read-only fixture on either OS.
        # Replace only the Linux process launcher. No host keys or repository.
        launch = engine.ReviewStop.launch

        def native(control, cmd, env):
            folder = work / "pi"
            base = cmd.index("/pi/dist/bundle/cli.js")
            cmd = [self.node, str(pi.PI / "dist/bundle/cli.js"), *cmd[base + 1 :]]
            cmd[cmd.index("/trace-extensions/pace.ts")] = str(
                pi.ROOT / "pi/extensions/pace.ts"
            )
            return launch(
                control,
                cmd,
                {**env, "PI_CODING_AGENT_DIR": str(folder), "HOME": str(folder)},
                cwd=work / "src",
            )

        for mode, hits, tokens in [("tools", 1, 390), ("threshold", 0, 6880)]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d:
                self.server.mode = mode
                self.server.requests.clear()
                work = Path(d)
                (work / "src").mkdir()
                (work / "src/thing.txt").write_text("test file data " * 800)
                with patch.object(engine, "DARWIN", False), patch.object(
                    engine.ReviewStop, "launch", native
                ):
                    m, reply = engine.trial(
                        work,
                        "Please read thing.txt",
                        time.time() + 15,
                        engine.Budget(interval_ms=1, output=1024),
                        model="trace-test",
                        local_port=self.server.server_port,
                        context_window=8192,
                    )
                self.assertEqual(reply, {"verdict": "clean"})
                self.assertEqual(
                    (m["contextLimitHits"], m["compactions"], m["compactionTokens"]),
                    (hits, 1, 130),
                )
                self.assertEqual(m["tokens"], tokens)
                self.assertNotIn("private-marker", str(m))
