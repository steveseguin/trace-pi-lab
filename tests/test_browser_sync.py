"""Drive the actual web app in Chrome against replaceable, in-memory Flask services."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import pi_harness as pi
from dashboard import server
from dashboard.indexer import Index
from scripts.browser_support import CHROMIUM_AVAILABLE, launch_chromium, sync_playwright
from tests.project import SyntheticProject
from tests.test_dashboard import sample_finding, wait_for


@unittest.skipUnless(sync_playwright and CHROMIUM_AVAILABLE, "Requires Playwright and Chrome")
class BrowserSyncTest(SyntheticProject):
    def make_client(self, index, rev, db=":memory:"):
        with patch("dashboard.server.subprocess.check_output", return_value=rev):
            app = server.create_app(db, index, self.run_job)
        self.queue = app.extensions["queue"]
        self.addCleanup(self.queue.db.close)
        return app.test_client()

    def run_job(self, index, fid, model, stop, notify):
        self.started.set()
        self.release.wait(8)
        return {"summary": "fixture result", "trace": "fixture trace", "findings": []}

    def intercept(self, route):
        request = route.request
        url = urlsplit(request.url)
        headers = {
            k: v
            for k, v in request.headers.items()
            if k in ("content-type", "origin", "x-review-ui", "x-snapshot", "x-review-inputs")
        }
        with self.client.open(
            url.path + ("?" + url.query if url.query else ""),
            method=request.method,
            headers=headers,
            data=request.post_data,
            base_url="http://trace.test",
        ) as res:
            route.fulfill(status=res.status_code, body=res.data, content_type=res.content_type)

    def setUp(self):
        self.enterContext(patch("dashboard.server.configured", return_value=True))
        self.enterContext(patch("dashboard.reviewer.configured", return_value=True))
        self.started, self.release = threading.Event(), threading.Event()
        self.client = self.make_client(self.index, "oldcode")
        pw = self.enterContext(sync_playwright())
        self.browser = launch_chromium(pw)
        self.addCleanup(self.browser.close)
        self.browser_context = self.browser.new_context()
        self.browser_context.route("**/*", self.intercept)

    def open_tab(self):
        page = self.browser_context.new_page()
        page.set_default_timeout(4500)
        page.goto("http://trace.test/")
        page.locator("main").wait_for()
        return page

    def finish(self, fid, model=pi.DEFAULT, *, flagged=False):
        finding = sample_finding(self.index.functions[fid], "P1")
        self.queue.runner = lambda *_: {
            "summary": "One finding" if flagged else "No findings",
            "trace": "fixture",
            "findings": [finding] if flagged else [],
        }
        self.queue.add(model, fid, 1)
        self.queue.running = True
        self.queue.work()

    def test_conflicting_models_keep_findings_and_both_reports(self):
        for fid, first_flagged in [(0, True), (1, False)]:
            self.finish(fid, flagged=first_flagged)
            self.finish(fid, pi.GLM_FLASH, flagged=not first_flagged)
        page = self.open_tab()
        page.locator('[data-mode="status"]').click()
        self.assertEqual(page.locator("#total").inner_text(), "2")
        for fid in (0, 1):
            cell = page.locator(f'[data-fid="{fid}"]')
            self.assertEqual(cell.evaluate('el=>el.style.getPropertyValue("--tone")'), "#fd8487")
            cell.click()
            page.locator(f'[data-fid="{fid}"].chosen').wait_for()
            page.locator("#targetState [data-status=issue]").wait_for()
            for number in (1, 2):
                page.locator("#targetState button").click()
                self.assertEqual(page.locator("dialog .entry").count(), 2)
                jid = fid * 2 + number
                page.locator(f'dialog .entry[data-id="{jid}"]').click()
                page.locator("dialog h2").filter(has_text=f"Review #{jid}").wait_for()
                self.assertEqual(page.locator("dialog .issue").count(), int(jid in (1, 4)))
                page.locator('dialog [aria-label="Close"]').click()

    def test_preview_preserves_source_and_failed_selection_keeps_actions(self):
        page = self.open_tab()
        ticket = next(f for f in self.index.functions if f["name"] == "ticket")
        cancel = next(f for f in self.index.functions if f["name"] == "cancel")
        for f in (self.f, ticket):
            page.locator(f'[data-fid="{f["id"]}"]').click()
            page.locator("#inspect .fun").filter(has_text=f["name"]).wait_for()
            lines = page.locator("#inspect pre .line").all_text_contents()
            expected = self.index.snippet(f["id"]).splitlines()
            self.assertEqual([x.strip() for x in lines], [x.strip() for x in expected])
        page.route(
            f"**/api/function/{cancel['id']}",
            lambda r: r.fulfill(status=503, json={"error": "Load failed"}),
        )
        page.locator(f'[data-fid="{cancel["id"]}"]').click()
        page.locator("#toast").filter(has_text="Load failed").wait_for()
        self.assertEqual(page.locator(".cell.chosen").get_attribute("data-fid"), str(ticket["id"]))
        self.assertIn("ticket()", page.locator("#inspect .fun").inner_text())
        page.locator("#inspect [data-do=source]").click()
        self.assertIn("function ticket", page.locator("dialog .mark").inner_text())
        page.locator('dialog [aria-label="Close"]').click()
        page.locator("#new").click()
        self.assertIn("ticket()", page.locator("dialog .mono").inner_text())
        page.locator("dialog [data-intent=hold]").click()
        page.wait_for_url("**/#reviews")
        self.assertEqual(self.queue.detail(1)["fid"], ticket["id"])

    def test_detail_is_consistent_before_poll_and_updates_while_open(self):
        page = self.open_tab()
        for jid in (1, 2):
            self.started.clear()
            self.release.clear()

            def run(*_):
                self.started.set()
                self.release.wait(8)
                return {
                    "summary": "One finding",
                    "trace": "sample",
                    "findings": [sample_finding(self.f, "P1")],
                }

            self.queue.runner = run
            self.queue.add(pi.DEFAULT, self.f["id"], 1, intent="start")
            self.assertTrue(self.started.wait(2))
            page.evaluate("refresh(true)")
            try:
                if jid == 1:
                    page.locator("#live button").click()
                    page.locator("dialog .running").wait_for()
            finally:
                self.release.set()
                wait_for(lambda: not self.queue.running)
            if jid == 1:
                page.evaluate("refresh(true)")
            else:
                # Browser's last poll still describes the running job.
                page.evaluate("id => job(id)", jid)
            page.locator("dialog .done").wait_for()
            self.assertEqual(page.locator("dialog .issue").count(), 1)
            self.assertIn("One finding", page.locator("dialog .block p").first.inner_text())
            page.locator("dialog .issue summary").click()
            page.locator("dialog [data-do=evidence]").click()
            page.locator("dialog .mark").first.wait_for()
            page.locator('dialog [aria-label="Close"]').click()

    def test_export_keeps_original_revision_across_config_changes(self):
        db = Path(self.enterContext(tempfile.TemporaryDirectory())) / "jobs.sqlite3"
        self.client = self.make_client(self.index, "commitA", db)
        self.finish(0)
        self.queue.add(pi.DEFAULT, 1, 1)
        self.queue.db.close()
        config = self.index.repo / "docker-compose.yml"
        self.addCleanup(config.write_text, config.read_text())
        config.write_text("services: {}\n")
        changed = Index(self.index.repo)
        self.assertEqual(changed.digest, self.index.digest)
        self.assertNotEqual(changed.input_digest, self.index.input_digest)
        self.client = self.make_client(changed, "commitB", db)
        self.assertEqual(self.queue.detail(2)["state"], "interrupted")
        page = self.open_tab()
        self.assertIn("0 /", page.locator("#progress").inner_text())
        page.locator('[data-tab="reviews"]').click()
        page.locator('.job [data-do="job"][data-id="1"]').click()
        with page.expect_download() as download:
            page.locator("dialog [data-do=export]").click()
        report = json.loads(download.value.path().read_text())
        self.assertEqual(report["revision"], "commitA")
        self.assertEqual(report["input_digest"], self.index.input_digest)
        self.assertEqual(report["snapshot"], self.index.digest)
        self.assertEqual(report["target"], self.index.functions[0])

    def test_available_model_on_startup_removal_and_empty_list(self):
        choices = self.enterContext(patch("dashboard.server.models", return_value=[pi.GLM_FLASH]))
        page = self.open_tab()
        self.assertEqual(page.locator("#model").inner_text(), "GLM-5.3-Flash")
        page.locator(".model").click()
        self.assertEqual(page.locator("#selectModel").input_value(), pi.GLM_FLASH)
        page.locator("dialog [data-do=save]").click()
        page.locator("#shuffle").click()
        page.locator(".cell.chosen").wait_for()
        page.locator("#new").click()
        self.assertIn("GLM-5.3-Flash", page.locator("dialog").inner_text())
        choices.return_value = [pi.DEFAULT]
        page.evaluate("refresh()")
        self.assertFalse(page.locator("dialog").is_visible())
        self.assertEqual(page.locator("#model").inner_text(), "Nemotron 3.5 Lightning")
        page.locator("#new").click()
        page.locator("dialog [data-intent=hold]").click()
        page.wait_for_url("**/#reviews")
        self.assertEqual(self.queue.detail(1)["model"], pi.DEFAULT)
        page.locator(".model").click()
        choices.return_value = []
        page.evaluate("refresh()")
        self.assertTrue(page.locator("#selectModel").is_disabled())
        self.assertEqual(page.locator("dialog [data-do=probe]").count(), 0)
        for control in ("#new", "#shuffle"):
            self.assertTrue(page.locator(control).is_disabled())
        self.assertEqual(page.locator("#reviews [data-do=start]").count(), 0)
        choices.return_value = [pi.DEFAULT]
        page.evaluate("refresh()")
        self.assertTrue(page.locator("#new").is_enabled())
        self.assertEqual(page.locator("#selectModel").input_value(), pi.DEFAULT)

    def test_another_tab_started_while_queue_only_was_open(self):
        first = self.open_tab()
        second = self.open_tab()
        first.locator('[data-fid="0"]').click()
        first.locator("#new").click()
        second.locator('[data-fid="1"]').click()
        second.locator("#new").click()
        try:
            second.locator("dialog [data-do=run]").click()
            self.assertTrue(self.started.wait(2))
            first.evaluate("refresh(true)")
            first.locator("dialog [data-do=enqueue]").click()
            first.locator("#toast").filter(has_text="Nothing was added").wait_for()
            self.assertEqual([j["fid"] for j in self.queue.snapshot()["jobs"]], [1])
            first.locator("#new").click()
            first.locator("dialog [data-intent=join]").click()
            first.wait_for_url("**/#reviews")
            self.assertEqual([j["fid"] for j in self.queue.snapshot()["jobs"]], [0, 1])
        finally:
            self.release.set()
            first.locator("#reviews .done").first.wait_for()

    def test_read_after_reindex_reloads_without_selection(self):
        page = self.open_tab()
        page.locator('[data-fid="0"]').click()
        page.locator("#inspect .fun").wait_for()
        old = self.index.functions[0]
        replacement = self.index.repo / old["path"]
        text = replacement.read_text()
        try:
            replacement.write_text(text.replace(old["name"], "reindexedMethod"))
            changed = Index(self.index.repo)
        finally:
            replacement.write_text(text)
        self.client = self.make_client(changed, "newcode")
        page.locator('[data-fid="0"]').click()
        page.locator("#commit").filter(has_text="newcode").wait_for()
        self.assertEqual(page.locator(".cell.chosen").count(), 0)
        page.locator('[data-fid="0"]').click()
        page.locator("#inspect .fun").filter(has_text="reindexedMethod").wait_for()
        self.assertIn("reindexedMethod", page.locator("#inspect pre").inner_text())
