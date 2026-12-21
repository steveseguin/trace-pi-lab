"""Exercise the installed Pi CLI and its read-only tools against scripted SSE replies."""

import json
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from dashboard import reviewer
from dashboard.jobs import Queue
from tests.project import SyntheticProject
from tests.prerequisites import requires_linux_worker


class PiTest(SyntheticProject):
    @requires_linux_worker
    def test_sandbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pi.prepare(root, pi.DEFAULT)
            cmd = pi.command(root, pi.DEFAULT, "check")
            probe = cmd[: cmd.index("/usr/bin/node")] + [
                "/bin/sh",
                "-ec",
                """
                test ! -e /proc/self/environ
                test ! -e /review/.git
                test ! -e /review/private
                test ! -e /review/ts-order-service/src/test
                test ! -w /review/pom.xml
                test ! -w /review/ts-order-service/src/main
                test -r /review/ts-ui-dashboard/nginx.conf
            """,
            ]
            subprocess.run(probe, env={"PATH": "/usr/bin"}, check=True, timeout=10)

    @requires_linux_worker
    def simulate(self, search_path, *, limit=20, glob=None, cancel=False, edit=False):
        """Use the real Pi process. Neither the key file nor a hosted model is used."""
        seen = []
        activity = []
        f = self.f

        class Scripted(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                delta = {"role": "assistant"}
                finish = "stop"
                if len(seen) == 0:
                    calls = [
                        ("read", {"path": f["path"], "offset": f["start"], "limit": limit}),
                        ("grep", {"pattern": "deleteOrder", "path": search_path, "limit": 6}),
                    ]
                    if glob:
                        calls[1][1]["glob"] = glob
                    delta["tool_calls"] = [
                        {
                            "index": i,
                            "id": "call" + str(i),
                            "type": "function",
                            "function": {"name": op, "arguments": json.dumps(args)},
                        }
                        for i, (op, args) in enumerate(calls)
                    ]
                    finish = "tool_calls"
                elif len(seen) == 1:
                    delta["content"] = "Test observation about order changes."
                else:
                    delta["content"] = json.dumps({"summary": "Sample clean review", "findings": []})
                seen.append(data)
                chunk = {
                    "id": "scripted",
                    "model": pi.DEFAULT,
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
                }
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n").encode())

        real_prepare = pi.prepare
        real_command = pi.command
        queue = Queue(":memory:", self.index)
        self.addCleanup(queue.db.close)
        launches = []
        peer = "ts-order-service/src/main/Orders.java"
        checkout = self.index.repo / peer
        original = checkout.read_text()

        def command(*args, sources, **kw):
            cmd = real_command(*args, sources=sources, **kw)
            self.assertIn(str(sources), cmd)
            launches.append((sources / peer).read_text())
            if len(launches) == 1 and edit:
                self.addCleanup(checkout.write_text, original)
                checkout.write_text(original.replace("return 1;", "return 22222;"))
            if len(launches) == 2 and cancel:
                queue.cancel(1)
                self.assertEqual(queue.detail(1)["state"], "cancelled")
            return cmd

        def prepare(folder, model):
            real_prepare(folder, model)
            cfg = folder / "models.json"
            cfg.write_text(cfg.read_text().replace(pi.API, f"http://127.0.0.1:{server.server_port}/v1"))
            assert "api.nvidia.com" not in cfg.read_text()

        with HTTPServer(("127.0.0.1", 0), Scripted) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with (
                    patch.object(pi, "prepare", prepare),
                    patch.object(pi, "command", command),
                    patch.object(pi, "load_key", return_value="offline-placeholder"),
                ):
                    if cancel:
                        queue.add(pi.DEFAULT, f["id"], 1)
                        queue.running = True
                        queue.work()
                        self.assertEqual(queue.detail(1)["state"], "cancelled")
                        self.assertEqual(len(launches), 2)
                        self.assertEqual(len(seen), 2)
                        return
                    result = reviewer.review(
                        self.index,
                        f["id"],
                        pi.DEFAULT,
                        threading.Event(),
                        lambda action, label: activity.append(action),
                    )
            finally:
                server.shutdown()
        self.assertEqual(len(seen), 3)
        self.assertEqual(launches, [original, original])
        self.assertEqual(seen[0]["model"], pi.DEFAULT)
        self.assertEqual(
            {t["function"]["name"] for t in seen[0]["tools"]}, {"read", "grep", "ls", "find"}
        )
        self.assertTrue(seen[0]["stream"])
        responses = [m["content"] for m in seen[1]["messages"] if m["role"] == "tool"]
        self.assertEqual(len(responses), 2)
        self.assertTrue(all("deleteOrder" in r for r in responses))
        self.assertIn("Test observation", str(seen[2]["messages"][-1]["content"]))
        self.assertIn("P4", str(seen[2]["messages"][-1]["content"]))
        self.assertEqual(activity[0], "trace")
        self.assertEqual(activity[-1], "assess")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["summary"], "Sample clean review")

    def test_both_stages(self):
        self.simulate("/review")

    def test_signature_alone_cannot_count_as_a_review(self):
        with self.assertRaisesRegex(reviewer.ReviewError, "Review incomplete"):
            self.simulate("/review", limit=1)

    def test_missing_global_search(self):
        with self.assertRaisesRegex(reviewer.ReviewError, "project-wide search"):
            self.simulate("ts-rebook-service")

    def test_filtered_project_search_is_insufficient(self):
        with self.assertRaisesRegex(reviewer.ReviewError, "unfiltered project-wide search"):
            self.simulate("/review", glob="**/Booking.java")

    def test_cancellation_during_command_preparation_stops_assessment(self):
        self.simulate("/review", cancel=True)

    def test_cancel_active_process_waits_for_exit(self):
        stop = reviewer.ReviewStop()
        proc = stop.launch([sys.executable, "-c", "import time; time.sleep(20)"], {})
        self.addCleanup(stop.finish)
        stop.set()
        self.assertIsNotNone(proc.poll())
        with self.assertRaisesRegex(reviewer.ReviewError, "Cancelled"):
            stop.launch(["/usr/bin/true"], {})

    def test_both_stages_use_the_same_copy_after_live_edit(self):
        self.simulate("/review", edit=True)

    def test_changed_neighbor_or_config_rejected_before_launch(self):
        for peer in ("ts-order-service/src/main/Orders.java", "docker-compose.yml"):
            with self.subTest(peer=peer):
                source = self.index.repo / peer
                original = source.read_text()
                try:
                    source.write_text(original + "\n")
                    with (
                        patch.object(pi, "load_key", return_value="offline-placeholder"),
                        patch.object(pi, "command") as cmd,
                        self.assertRaisesRegex(reviewer.ReviewError, "Source files changed"),
                    ):
                        reviewer.review(
                            self.index, self.f["id"], pi.DEFAULT, reviewer.ReviewStop(), lambda *_: None
                        )
                    cmd.assert_not_called()
                finally:
                    source.write_text(original)
