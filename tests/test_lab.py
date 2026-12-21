"""Offline tests for evaluation isolation, repeat detection and executable scoring."""

import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab import cases, engine
from lab.run import PROFILES, evaluate, schedule
from tests.project import SyntheticProject
from tests.prerequisites import requires_jdk, requires_linux_worker


class LabTest(unittest.TestCase):
    def test_repeat_oscillation_and_real_pagination(self):
        for series in ("AAA", "ABABAB", "ABCABCABC"):
            progress = engine.Progress()
            for ch in series[:-1]:
                self.assertIsNone(progress.record("read", {"path": ch}, ch, False))
            self.assertEqual(progress.record("read", {"path": series[-1]}, series[-1], False), "loop")
        progress = engine.Progress()
        for i in range(12):
            self.assertIsNone(progress.record("read", {"path": "one", "offset": i + 1}, str(i), False))
        for x in ("a", "b"):
            self.assertIsNone(progress.record("read", {"path": x}, "empty", True))
        self.assertEqual(progress.record("read", {"path": "c"}, "empty", True), "tool_errors")

    def test_repeated_failed_calls_and_scattered_no_progress(self):
        p = engine.Progress()
        for item in "ABCDEABECAD":
            stop = p.record("grep", {"pattern": item}, item, False)
        self.assertEqual(stop, "no_progress")
        self.assertEqual(engine.category("daily limit reached"), "quota")
        self.assertEqual(engine.category("429 slow down"), "rate")
        self.assertEqual(engine.category("402 payment required"), "quota")

    @requires_jdk
    def test_counterexamples_execute_not_just_match_a_label(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            flow = cases.DEV[0]
            prod = cases.build(work / "src", flow, True)
            oracle = cases.compile_case(work, flow, prod)
            self.assertGreater(cases.verify(oracle, flow, True), 0)
            answer = {
                "verdict": "bug",
                "input": [3, 50, 5],
                "expected": 135,
                "actual": 145,
                "priority": "P2",
                "where": "CheckoutPolicy.java:5",
                "reason": "The coupon applies only once.",
            }
            grade = lambda a: evaluate(a, flow, True, oracle, prod)
            self.assertTrue(grade(answer)["verified"])
            for change in [
                {"expected": 145},
                {"actual": 135},
                {"input": [1, 50, 5]},
                {"input": [True, 1, 5]},
                {"input": [-1, 2, 2]},
                {"where": "Other.java:5"},
                {"reason": ""},
            ]:
                self.assertFalse(grade(answer | change)["verified"])
            self.assertFalse(grade(None)["cleanControl"])
            self.assertTrue(evaluate(answer, flow, False, oracle, prod)["falseAlarm"])

    def test_paired_balance_and_independent_retrieval(self):
        self.assertFalse(set(cases.DEV) & set(cases.HOLDOUT))
        blocks = list(schedule(cases.DEV, PROFILES, 9601, 1))
        self.assertEqual(len(blocks), 2 * len(cases.DEV))
        for _, flow, broken, order in blocks:
            self.assertEqual(set(order), set(PROFILES))
            with tempfile.TemporaryDirectory() as d:
                root = Path(d)
                cases.distractors(root, 4)
                prod = cases.build(root, flow, broken)
                target = next(k for k in prod if "Workflow" in k)
                packet = engine.JavaMap(root).packet(target)
                for path in prod:
                    self.assertIn(path, packet)
                self.assertNotIn("Partition", packet)
                self.assertNotIn("oracle", packet)
                self.assertNotIn(flow.rule, engine.instruction(target, "vanilla", packet))
                self.assertIn(flow.rule, engine.instruction(target, "map", packet))
                self.assertNotIn(engine.GUIDE, engine.instruction(target, "map", packet))
                self.assertIn(engine.GUIDE, engine.instruction(target, "guide", packet))

    def test_every_fixture_has_one_changed_line(self):
        for flow in cases.DEV + cases.HOLDOUT:
            a, b = cases.files(flow, False), cases.files(flow, True)
            changed = [
                (p, i)
                for p in a
                for i, (x, y) in enumerate(zip(a[p].splitlines(), b[p].splitlines(), strict=True))
                if x != y
            ]
            self.assertEqual(len(changed), 1, flow.name)


@requires_linux_worker
class TransportTest(SyntheticProject):
    def test_installed_pi_enforces_model_config_and_stops_loop(self):
        seen = []

        class Host(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(body)
                delta = {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "call-" + str(len(seen)),
                            "type": "function",
                            "function": {
                                "name": "read",
                                "arguments": json.dumps({"path": "Example.java"}),
                            },
                        }
                    ],
                }
                if len(seen) > 4:
                    delta = {"role": "assistant", "content": '{"verdict":"clean"}'}
                chunk = {
                    "id": "fixture",
                    "model": pi.DEFAULT,
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "choices": [
                        {
                            "index": 0,
                            "delta": delta,
                            "finish_reason": "tool_calls" if len(seen) <= 4 else "stop",
                        }
                    ],
                }
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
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
            (work / "src" / "Example.java").write_text("class Example {}")
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with (
                    patch.object(pi, "prepare", prepare),
                    patch.object(pi, "load_key", return_value="offline-placeholder"),
                ):
                    metrics, answer = engine.trial(work, "Read example", time.time() + 12)
            finally:
                server.shutdown()
        self.assertTrue(seen)
        self.assertEqual(seen[0].get("reasoning_budget"), 1024)
        self.assertEqual(seen[0].get("max_tokens"), 4096)
        self.assertEqual(metrics["status"], "loop")
        self.assertEqual(metrics["tools"], {"read": 3})
        self.assertIsNone(answer)
