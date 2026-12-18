"""Drive the operator console end to end with an offline in-process model."""

import json
import os
import re
import tempfile
import threading
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

from werkzeug.serving import make_server

import pi_harness as pi
from lab.enterprise import settings, web
from lab.enterprise.operations import Operations
from tests.test_model_ui import CHROME, sync_playwright

BROWSER = os.environ.get("TRACE_TEST_BROWSER")


@unittest.skipUnless(
    (BROWSER or CHROME) and sync_playwright, "Chrome and Playwright required"
)
class OperatorBrowserTest(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import expect

        self.expect = expect
        self.calls = []
        self.release = threading.Event()
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = root / "inventory.json"
        example = pi.ROOT / "examples/enterprise"
        data = json.loads((example / "inventory.json").read_text())
        data.update(root=str(example), profile={"provider": "local", "port": 8000})
        self.config.write_text(json.dumps(data))

        # Use the real profile writer and index. A scripted trial needs no Pi install.
        profile = settings.profile

        def available(config):
            return {**profile(config), "available": True}

        for module in (settings, web):
            self.enterContext(patch.object(module, "profile", available))
        self.enterContext(
            patch.object(web, "Operations", partial(Operations, trial=self.trial))
        )
        server = make_server("127.0.0.1", 0, lambda e, s: [], threaded=True)
        server.app = web.app_for(root / "test.db", self.config, server.server_port)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join, 5)
        self.addCleanup(server.shutdown)
        pw = self.enterContext(sync_playwright())
        browser = (
            pw[BROWSER].launch()
            if BROWSER
            else pw.chromium.launch(executable_path=CHROME)
        )
        self.addCleanup(browser.close)
        self.addCleanup(self.release.set)
        self.page = browser.new_page(viewport={"width": 1280, "height": 850})
        self.page.set_default_timeout(8000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(f"http://127.0.0.1:{server.server_port}/")

    def trial(self, work, prompt, deadline, budget, **options):
        self.calls.append(options)
        self.release.wait(15)
        line = int(re.search(r"Cite a real integer line from (\d+)", prompt)[1])
        metrics = {"tokens": 157, "turns": 1, "httpResponses": 1, "status": "ok"}
        return metrics, {
            "line": line,
            "verdict": "bug",
            "summary": "Synthetic finding for display checks.",
            "findings": [
                {
                    "title": "Scripted candidate",
                    "line": line,
                    "priority": "P3",
                    "trigger": "Sample input",
                    "expected": "Two",
                    "actual": "Three",
                    "impact": "One extra unit",
                }
            ],
        }

    def test_setup_confirm_poll_inspect_and_export(self):
        p, expect = self.page, self.expect
        expect(p.locator("#next")).to_contain_text("No inventory")
        p.click('nav a[href="#setup"]')
        expect(p.locator("#runtime")).to_contain_text("Pi version")
        p.fill("#model", "local-fixture")
        p.fill("#port", "8456")
        p.check("#contracts")
        p.click("#save")
        expect(p.locator("#saved")).to_contain_text("Settings saved")
        self.assertEqual(json.loads(self.config.read_text())["contractEvidence"], 1)
        p.click('[data-action="refresh"]')
        expect(p.locator("#run")).to_be_enabled(timeout=9000)
        expect(p.locator("#ready")).to_contain_text("local-fixture")
        p.fill('[name="count"]', "3")
        p.click("#run")
        expect(p.locator("#dialog")).to_contain_text("127.0.0.1:8456")
        p.get_by_role("button", name="Close", exact=True).click()
        self.assertFalse(self.calls)
        p.click("#run")
        p.get_by_role("button", name="Start local review", exact=True).click()
        expect(p.locator("#workers")).to_contain_text("Connected")
        p.click("#pause")
        expect(p.locator("#live")).to_contain_text("Pausing")
        self.release.set()
        expect(p.locator("#live")).to_contain_text("Paused")
        expect(p.locator("#recent")).to_contain_text("157 tokens")
        expect(p.locator("#badge")).to_have_text("1")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0]["model"], "local-fixture")
        self.assertEqual(self.calls[0]["local_port"], 8456)

        p.click('nav a[href="#results"]')
        p.locator("#records .record").filter(has_text="Scripted candidate").click()
        expect(p.locator("#details")).to_contain_text("One extra unit")
        source = p.locator("#details button").filter(has_text="Show source").first
        p.route(
            "**/excerpt?**",
            lambda route: route.fulfill(
                status=400, json={"error": "Source unavailable for this revision."}
            ),
            times=1,
        )
        source.click()
        expect(p.locator("#details")).to_contain_text(
            "Source unavailable", timeout=2000
        )
        source.click()
        expect(p.locator("#details pre mark")).to_be_visible()
        expect(p.locator("#details")).not_to_contain_text("Source unavailable")
        with p.expect_download() as download:
            p.get_by_role("button", name="Export record").click()
        row = json.loads(download.value.path().read_text())
        self.assertEqual(row["findings"][0]["title"], "Scripted candidate")
        self.assertEqual(row["attempts"][0]["tokens"], 157)
        p.keyboard.press("Escape")
        p.click('nav a[href="#models"]')
        expect(p.locator("#model-usage")).to_contain_text("local-fixture")
        expect(p.locator("#model-usage")).to_contain_text("157")
        p.click('nav a[href="#inventory"]')
        expect(p.locator("#breakdown tbody tr")).to_have_count(6)
        p.locator("#breakdown .queue-link").first.click()
        p.select_option("#kind", "gaps")
        p.click('nav a[href="#overview"]')
        p.click("#show-findings")
        expect(p.locator("#kind")).to_have_value("findings")
        expect(p.locator("#queue")).to_have_value("")
        expect(p.locator("#records")).to_contain_text("Scripted candidate")
        p.click('nav a[href="#inventory"]')
        p.fill("#filter", "stock")
        expect(p.locator("#repos tbody tr")).to_have_count(1)
        p.click('[data-action="audit"]')
        expect(p.locator("#audit .kv")).to_have_count(6, timeout=9000)
        p.reload()
        p.click('nav a[href="#setup"]')
        expect(p.locator("#model")).to_have_value("local-fixture")
        expect(p.locator("#contracts")).to_be_checked()
        self.assertEqual(len(self.calls), 1)
        expect(p.locator("#error")).to_be_hidden()
        self.assertFalse(self.errors, self.errors)

    def test_recovers_when_initial_summary_is_unavailable(self):
        p, expect = self.page, self.expect
        expect(p.locator("#next")).to_contain_text("No inventory")
        p.route(
            "**/summary",
            lambda route: route.fulfill(
                status=503, json={"error": "Summary unavailable"}
            ),
            times=2,
        )
        p.reload()
        expect(p.locator("#error")).to_contain_text("Summary unavailable")
        expect(p.locator("#next")).to_contain_text("No inventory", timeout=8000)
        expect(p.locator("#error")).to_be_hidden()
        p.click('nav a[href="#setup"]')
        expect(p.locator("#model")).to_be_enabled()
        self.assertFalse(self.errors, self.errors)
        self.assertFalse(self.calls)

    def test_failed_filter_cannot_export_previous_records(self):
        p, expect = self.page, self.expect
        p.click('nav a[href="#setup"]')
        p.click('[data-action="refresh"]')
        expect(p.locator("#live")).to_contain_text("Done", timeout=9000)
        p.click('nav a[href="#results"]')
        p.select_option("#kind", "ledger")
        expect(p.locator("#records .record")).to_have_count(9)
        expect(p.locator("#page-export")).to_be_enabled()
        p.route(
            "**/records?kind=gaps**",
            lambda route: route.fulfill(
                status=503, json={"error": "Filters unavailable"}
            ),
            times=1,
        )
        p.select_option("#kind", "gaps")
        expect(p.locator("#error")).to_contain_text("Filters unavailable")
        expect(p.locator("#page-export")).to_be_disabled(timeout=1000)
        expect(p.locator("#records .record")).to_have_count(0)
        expect(p.locator("#more")).to_be_disabled()
        p.click("#reload")
        expect(p.locator("#records .record")).to_have_count(9)
        expect(p.locator("#page-export")).to_be_enabled()
        self.assertFalse(self.errors, self.errors)
        self.assertFalse(self.calls)

    def test_unsaved_destination_blocks_launch(self):
        p, expect = self.page, self.expect
        p.click('nav a[href="#setup"]')
        p.fill("#model", "local-fixture")
        p.click("#save")
        expect(p.locator("#saved")).to_contain_text("Settings saved")
        p.click('[data-action="refresh"]')
        expect(p.locator("#run")).to_be_enabled(timeout=9000)
        p.click('nav a[href="#setup"]')
        p.fill("#port", "8888")
        p.click('nav a[href="#activity"]')
        expect(p.locator("#run")).to_be_disabled(timeout=1000)
        expect(p.locator("#ready")).to_contain_text("Save")
        p.click('nav a[href="#setup"]')
        p.fill("#port", "8000")
        p.click('nav a[href="#activity"]')
        expect(p.locator("#run")).to_be_enabled()
        self.assertFalse(self.errors, self.errors)
        self.assertFalse(self.calls)
