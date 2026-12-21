"""Dashboard scope, data freshness and profile persistence."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from dashboard.server import create_app
from lab.enterprise.web import app_for
from tests.project import SyntheticProject


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.root / "inventory.json"
        source = pi.ROOT / "examples/enterprise"
        data = json.loads((source / "inventory.json").read_text())
        data.update(root=str(source))
        self.config.write_text(json.dumps(data))
        self.url = "http://127.0.0.1:8750"
        self.client = app_for(
            self.root / "state.sqlite", self.config, 8750
        ).test_client()

    def post(self, route, data):
        return self.client.post(
            route,
            base_url=self.url,
            json=data,
            headers={"X-Trace": "local", "Origin": self.url},
        )

    def get(self, route):
        return self.client.get(route, base_url=self.url).get_json()

    def test_generation_and_configuration(self):
        self.assertIsNone(self.get("/summary")["generation"])
        self.assertEqual(self.post("/api/init", {}).status_code, 200)
        current = self.get("/settings")
        self.assertEqual(self.get("/summary")["generation"], current["generation"])
        paths = "/coverage-files?generation=" + current["generation"]
        self.assertEqual(
            self.get(paths),
            {"generation": current["generation"], "excluded": [], "parseFailures": []},
        )
        edits = {
            "fingerprint": current["fingerprint"],
            "model": "test-local",
            "port": 8002,
            "contracts": True,
        }
        self.assertEqual(
            self.post("/control/profile", {**edits, "port": False}).status_code, 400
        )
        self.assertEqual(self.post("/control/profile", edits).status_code, 200)
        self.assertEqual(self.post("/control/profile", edits).status_code, 400)
        self.assertNotEqual(self.get("/settings")["generation"], current["generation"])
        self.assertEqual(self.get("/summary")["generation"], current["generation"])
        self.assertEqual(self.post("/api/explore", {"live": True}).status_code, 400)
        self.assertEqual(self.post("/api/refresh", {}).status_code, 200)
        self.assertEqual(self.client.get(paths, base_url=self.url).status_code, 400)
        self.assertEqual(
            self.get("/summary")["generation"], self.get("/settings")["generation"]
        )
        response = self.client.get(
            "/excerpt?path=stock/stock.js&line=1&generation=" + current["generation"],
            base_url=self.url,
        )
        self.assertEqual(response.status_code, 400)
        archive = "/excerpt?path=stock/stock.js&line=1&archive=1&generation="
        self.assertEqual(self.get(archive + current["generation"])["first"], 1)
        self.assertEqual(
            self.client.post("/decision", base_url=self.url, json={}).status_code, 403
        )
        self.assertEqual(self.get("/pulse"), {"job": None})

    def test_hosted_is_read_only(self):
        raw = json.loads(self.config.read_text())
        raw["profile"] = {
            "provider": "openai",
            "model": "gpt-6-luna",
            "effort": "medium",
        }
        self.config.write_text(json.dumps(raw))
        self.assertEqual(
            self.post(
                "/control/profile",
                {
                    "fingerprint": self.get("/settings")["fingerprint"],
                    "model": "",
                    "port": 8888,
                    "contracts": False,
                },
            ).status_code,
            400,
        )


class PublicStudyTest(SyntheticProject):
    def test_separate_read_only_routes(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "study.sqlite"
            app_for(db, pi.ROOT / "examples/enterprise/inventory.json", 8750)
            with (
                patch.dict(os.environ, {"TRACE_PUBLIC_STUDY": str(db)}),
                patch("dashboard.server.subprocess.check_output", return_value="rev"),
            ):
                app = create_app(":memory:", self.index)
            self.addCleanup(app.extensions["queue"].db.close)
            client = app.test_client()
            self.assertTrue(client.get("/api/index").json["publicStudy"])
            summary = client.get("/enterprise/summary").json
            self.assertTrue(summary["example"])
            self.assertNotIn("sharing", summary)
            for route in (
                "coverage-files",
                "source-files",
                "source-chunk",
                "decision",
                "scores/preview",
                "scores/import",
                "scores/export",
                "scores/publish",
                "settings",
                "pulse",
                "control/profile",
                "control/run",
                "advanced",
                "api/explore",
            ):
                self.assertEqual(client.get("/enterprise/" + route).status_code, 404)
