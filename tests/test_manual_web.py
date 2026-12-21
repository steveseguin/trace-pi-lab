"""Manual review shares the campaign ledger and never launches inference."""

import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from werkzeug.serving import make_server

from lab.enterprise import campaign, sweep, web
from lab.enterprise.catalog import connect, refresh
from lab.enterprise.operations import Operations
from lab.enterprise.runner import coordinator
from scripts.browser_support import CHROMIUM_AVAILABLE, launch_chromium, sync_playwright


class ManualReviewTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = root / "inventory.json"
        self.db = root / "test.sqlite"
        self.example = Path(__file__).resolve().parents[1] / "examples/enterprise"
        self.data = json.loads((self.example / "inventory.json").read_text())
        self.data.update(root=str(self.example), profile={"provider": "local"})
        self.config.write_text(json.dumps(self.data))
        self.ops = Operations(self.db, self.config)
        self.enterContext(patch.object(web, "Operations", return_value=self.ops))
        self.origin = "http://127.0.0.1:28351"
        self.client = web.app_for(self.db, self.config, 28351).test_client()
        self.conn = self.enterContext(closing(connect(self.db)))

    def prepare(self):
        refresh(self.conn, self.example, self.data)
        return campaign.apply(self.conn)

    def post(self, action, code=200, **data):
        response = self.client.post(
            "/manual/" + action,
            json=data,
            base_url=self.origin,
            headers={"X-Trace": "local", "Origin": self.origin},
        )
        self.assertEqual(response.status_code, code, response.get_json())
        return response.get_json()

    def answer(self, line, verdict="clean"):
        return json.dumps(
            {
                "line": line,
                "summary": "Fixture checks the shipping event.",
                "verdict": verdict,
                "findings": [],
            }
        )

    def test_all_six_queues_are_auditable_and_reject_duplicate_answers(self):
        initial = self.prepare()
        self.assertEqual(initial["assignments"], 9)
        seen = set()
        for i in range(9):
            item = self.post("next")
            seen.add((item["pass"], item["scope"]))
            self.assertEqual(item["generation"], initial["generation"])
            opts = {
                "ticket": item["ticket"],
                "answer": self.answer(item["first"], "clean" if i else "uncertain"),
            }
            self.post("answer", **opts)
            self.post("answer", 400, **opts)
        self.assertEqual(len(seen), 6)
        self.assertIn("No pending", self.post("next")["message"])
        final = campaign.apply(self.conn)
        self.assertEqual(final["states"], {"clean": 8, "uncertain": 1})
        self.assertEqual(final["unmeteredOrInFlight"], 9)
        self.assertEqual(final["outstanding"], 1)
        for queue in final["queues"]:
            audit = sweep.audit_links if queue["scope"] == "links" else sweep.audit
            audit(self.conn, final["generation"], queue["plan"])

    def test_rejects_incomplete_stale_and_busy_without_spending_an_attempt(self):
        self.assertIn("Build index", self.post("next", 400)["error"])
        first = self.prepare()
        item = self.post("next")
        self.post("next", 400, folder="/tmp")
        for answer in ("{}", "text", self.answer(0)):
            self.post("answer", 400, ticket=item["ticket"], answer=answer)
        opts = {"ticket": item["ticket"], "answer": self.answer(item["first"])}
        with self.ops.idle():
            self.assertIn("progress", self.post("answer", 400, **opts)["error"])

        @coordinator
        def occupied(conn, *, live):
            self.assertIn("coordinator", self.post("answer", 400, **opts)["error"])

        occupied(self.conn, live=True)
        self.data["environment"] = "Changed deployment"
        self.config.write_text(json.dumps(self.data))
        self.assertIn("differs", self.post("answer", 400, **opts)["error"])
        self.assertEqual(campaign.apply(self.conn), first)
        self.prepare()
        self.assertIn("changed", self.post("answer", 400, **opts)["error"])
        self.assertEqual(campaign.apply(self.conn)["states"], {"pending": 9})

    @unittest.skipUnless(CHROMIUM_AVAILABLE and sync_playwright, "Chrome and Playwright required")
    def test_browser_copy_correct_save_inspect_and_continue(self):
        from playwright.sync_api import expect

        self.prepare()
        server = make_server("127.0.0.1", 0, lambda e, s: [])
        server.app = web.app_for(self.db, self.config, server.server_port)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join, 5)
        self.addCleanup(server.shutdown)
        pw = self.enterContext(sync_playwright())
        browser = launch_chromium(pw)
        self.addCleanup(browser.close)
        page = browser.new_page(permissions=["clipboard-read", "clipboard-write"])
        page.set_default_timeout(5000)
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.locator("#manual").click()
        status = page.locator("#status")
        expect(status).to_contain_text("Connected · source")
        page.get_by_text("Copy prompt").click()
        expect(status).to_contain_text("Prompt copied")
        self.assertEqual(
            page.evaluate("navigator.clipboard.readText()"), page.input_value("#prompt")
        )
        reply = page.get_by_label("JSON reply")
        expect(reply).to_have_value("")
        reply.fill("invalid")
        page.get_by_text("Save answer").click()
        expect(status).to_contain_text("Paste one JSON")
        expect(reply).to_have_value("invalid")
        reply.fill(self.answer(4))
        page.get_by_text("Save answer").click()
        expect(status).to_contain_text("Saved as clean")
        page.get_by_text("Next assignment").click()
        expect(status).to_contain_text("Connected · links")
        expect(reply).to_have_value("")
        page.get_by_text("View results").click()
        page.locator("#kind").select_option("activity")
        expect(page.locator("#records")).to_contain_text("Dispatch.java")
        self.assertEqual(
            campaign.apply(self.conn)["states"], {"clean": 1, "pending": 8}
        )
