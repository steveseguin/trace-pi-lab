"""Exercise live dashboard controls with real Pi and a synthetic loopback model."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab.enterprise.web import app_for


class LocalModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        line = re.search(rb"Cite a real integer line from (\d+)", body)
        if (
            self.path != "/v1/chat/completions"
            or self.headers.get("Authorization") != "Bearer trace-local-no-credential"
            or not line
        ):
            return self.send_error(400)
        # The first two calls stay in flight until the console has asked to pause.
        if not self.server.release.wait(10):
            return self.send_error(408)
        answer = json.dumps(
            {
                "verdict": "clean",
                "line": int(line[1]),
                "summary": "Synthetic fixture",
                "findings": [],
            }
        )
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for message in (
            {
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": answer},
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
        ):
            self.wfile.write(("data: " + json.dumps(message) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


@unittest.skipUnless(
    (pi.PI / "dist/bundle/cli.js").is_file()
    and (
        shutil.which("node")
        if sys.platform == "darwin"
        else pi.FD.is_file()
        and Path("/usr/bin/node").is_file()
        and shutil.which("bwrap")
    ),
    "Requires installed Pi and Node, plus fd and Bubblewrap on Linux",
)
class OperatorLoopbackTest(unittest.TestCase):
    origin = "http://127.0.0.1:8732"

    def setUp(self):
        if sys.platform != "darwin":
            probe = subprocess.run(
                [
                    "bwrap",
                    "--unshare-pid",
                    "--ro-bind",
                    "/usr",
                    "/usr",
                    "--symlink",
                    "usr/lib",
                    "/lib",
                    "--symlink",
                    "usr/lib64",
                    "/lib64",
                    "/usr/bin/true",
                ],
                check=False,
                capture_output=True,
                timeout=5,
            )
            if probe.returncode:
                self.skipTest("Bubblewrap isolation unavailable")
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        try:
            server = ThreadingHTTPServer(("127.0.0.1", 0), LocalModel)
        except OSError as exc:
            self.skipTest(f"Loopback unavailable: {exc}")
        self.enterContext(server)
        server.release = self.release = threading.Event()
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.release.set)
        self.key = self.enterContext(
            patch.object(pi, "load_key", side_effect=AssertionError("Hosted request"))
        )
        example = pi.ROOT / "examples/enterprise"
        inventory = json.loads((example / "inventory.json").read_text())
        inventory["root"] = str(example)
        inventory["profile"] = {
            "provider": "local",
            "port": server.server_port,
            "model": "trace-loopback",
        }
        config = root / "inventory.json"
        config.write_text(json.dumps(inventory))
        self.client = app_for(root / "test.db", config, 8732).test_client()

    def read(self, path):
        response = self.client.get(path, base_url=self.origin)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def start(self, action, **settings):
        response = self.client.post(
            f"/control/{action}",
            json=settings,
            headers={"X-Trace": "local", "Origin": self.origin},
            base_url=self.origin,
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def wait_job(self, active=False):
        end = time.monotonic() + 65
        while time.monotonic() < end:
            job = self.read("/pulse")["job"]
            self.assertFalse(job["error"], job)
            if active:
                self.assertFalse(job["finished"], job)
                if len(job["active"]) == 2:
                    return job
            elif job["finished"]:
                return job
            time.sleep(0.04)
        self.fail("Dashboard job timed out")

    def test_parallel_local_pause_resume_and_audit(self):
        self.start("refresh")
        generation = self.wait_job()["generation"]
        settings = {
            "generation": generation,
            "live": True,
            "count": 15,
            "workers": 2,
            "tokens": 500000,
            "seconds": 60,
        }
        first = self.start("run", **settings)
        try:
            active = self.wait_job(active=True)
            self.assertEqual(
                {r["scope"] for r in active["active"]}, {"source", "links"}
            )
            self.assertEqual(self.start("pause", id=first["id"])["state"], "pausing")
        finally:
            self.release.set()
        self.assertEqual(self.wait_job()["state"], "paused")
        self.assertEqual(self.read("/summary")["totals"]["answered"], 2)
        self.start("run", **settings)
        self.assertEqual(self.wait_job()["attempted"], 7)
        summary = self.read("/summary")
        totals = summary["totals"]
        self.assertEqual(totals["answered"], 9)
        self.assertEqual(totals["attempts"], 9)
        self.assertEqual(totals["tokens"], 9 * 130)
        self.assertEqual(totals["outstanding"], 0)
        if sys.platform == "darwin":
            worker = summary["models"][0]
            self.assertGreater(worker["cpuSeconds"], 0)
            self.assertGreater(worker["peakRssMiB"], 0)
            self.assertIsNone(worker["peakPssMiB"])
        self.start("audit", generation=generation)
        checks = self.wait_job()["audit"]
        self.assertEqual(len(checks), 6)
        self.assertEqual(sum(row["promptHashesChecked"] for row in checks), 9)
        self.key.assert_not_called()
