"""Drive the operator console end to end with an offline in-process model."""

import json
import re
import tempfile
import threading
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

from werkzeug.serving import make_server

import pi_harness as pi
from lab.enterprise import score_exchange, settings, web
from lab.enterprise.operations import Operations
from scripts.browser_support import BROWSER, CHROME, sync_playwright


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
        self.enterContext(patch.object(score_exchange, "SHARED", root / "checkout"))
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

    def test_second_reviews_inspect_one_checker_on_a_shared_worker(self):
        from lab.enterprise import campaign, catalog
        from scripts.transfer_cases import export

        p, expect = self.page, self.expect
        root = self.config.parent
        db = catalog.connect(root / "test.db")
        self.addCleanup(db.close)
        config = export(root, {"a/a.js": "let x = 1;", "b/b.js": "let y = 2;"}, "demo")
        mini = "gpt-4o-mini-2024-07-18"
        config["profile"] = {"provider": "openai", "model": mini, "effort": "default"}
        catalog.refresh(db, root, config)
        self.release.set()

        def review(work, prompt, deadline, budget, **options):
            if not prompt.startswith("Countercheck each"):
                return self.trial(work, prompt, deadline, budget, **options)
            verdict = "bug" if options["model"] == mini else "clean"
            return {"tokens": 50, "turns": 1, "httpResponses": 1, "status": "ok"}, {
                "verdict": verdict,
                "checks": [{"verdict": verdict, "reason": "Synthetic reply."}],
            }

        opts = {
            "live": True,
            "hosted": True,
            "trial": review,
            "check_count": 1,
            "review_pass": "connected",
        }
        campaign.apply(
            db, count=3, check_model="gpt-6-luna", check_effort="low", **opts
        )
        campaign.apply(db, count=1, **opts)
        p.reload()
        p.click('nav a[href="#models"]')
        p.get_by_role("button", name="Second reviews").click()
        expect(p.locator("#scores tbody tr")).to_have_count(2)
        p.set_viewport_size({"width": 375, "height": 780})
        self.assertTrue(
            p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        )
        p.locator("#model-compare tr", has_text="gpt-6-luna").locator("button").click()
        expect(p.locator("#records .record")).to_have_count(1)
        p.select_option("#kind", "supported")
        expect(p.locator("#records .record")).to_have_count(0)
        p.select_option("#kind", "rejected")
        p.locator("#records .record").click()
        expect(p.locator("#details")).to_contain_text("Reviewer check · gpt-6-luna")
        expect(p.locator("#details")).to_contain_text(mini)
        self.assertFalse(self.errors)

    def test_select_served_model_and_run_direct_without_pi(self):
        from tests.test_local_direct import local_endpoint
        from tests.test_spot import MODEL

        server = self.enterContext(local_endpoint())
        p, expect = self.page, self.expect
        p.set_viewport_size({"width": 390, "height": 844})
        p.click('nav a[href="#setup"]')
        p.fill("#port", str(server.server_port))
        p.click("#list-models")
        expect(p.locator("#local-models")).to_contain_text(MODEL)
        p.fill("#port", "9000")
        expect(p.locator("#local-models")).to_be_empty()
        p.fill("#port", str(server.server_port))
        p.click("#list-models")
        p.locator("#local-models button").click()
        expect(p.locator("#model")).to_have_value(MODEL)
        p.select_option("#local-worker", "direct")
        expect(p.locator("#destination")).to_contain_text("Non-streaming")
        self.assertEqual(p.evaluate("document.documentElement.scrollWidth-innerWidth"), 0)
        p.click("#save")
        expect(p.locator("#saved")).to_contain_text("Settings saved")
        p.reload()
        expect(p.locator("#local-worker")).to_have_value("direct")
        p.click('[data-action="refresh"]')
        expect(p.locator("#run")).to_be_enabled(timeout=9000)
        expect(p.locator("#ready")).to_contain_text("Direct API")
        p.click("#run")
        expect(p.locator("#details")).to_contain_text("Direct API")
        self.assertEqual([path for path, _, _ in server.calls], ["/v1/models"] * 2)
        p.get_by_role("button", name="Start local review", exact=True).click()
        expect(p.locator("#recent")).to_contain_text("130 tokens", timeout=9000)
        self.assertEqual(server.calls[-1][0], "/v1/chat/completions")
        self.assertEqual(len(server.calls), 3)
        self.assertFalse(self.calls)
        self.assertFalse(self.errors)

    def test_imported_finding_to_blind_review_and_grade(self):
        p, expect = self.page, self.expect
        p.click('nav a[href="#setup"]')
        p.fill("#model", "review-fixture")
        p.click("#save")
        expect(p.locator("#saved")).to_contain_text("Settings saved")
        p.click('[data-action="refresh"]')
        expect(p.locator("#run")).to_be_enabled(timeout=9000)
        p.click("#leads-nav")
        # A direct visit to #leads can finish painting before the pin arrives.
        held = []
        p.route("**/summary", lambda route: held.append(route), times=1)
        p.reload()
        expect(p.locator("#lead-import")).to_be_visible()
        expect(p.locator("#lead-import")).to_be_disabled()
        expect(p.locator("#lead-file")).to_be_disabled()
        held[0].continue_()
        expect(p.locator("#lead-import")).to_be_enabled()
        p.set_input_files(
            "#lead-file",
            {
                "name": "reports.csv",
                "mimeType": "text/csv",
                "buffer": b"id,file,line,title\n1,stock.js,3,A private claim\n2,old.js,7,A missing file\n",
            },
        )
        expect(p.locator("#details")).to_contain_text("1 mapped")
        p.route(
            "**/leads/import",
            lambda route: route.fulfill(
                status=409, json={"error": "Inventory busy. Retry shortly."}
            ),
            times=1,
        )
        p.get_by_role("button", name="Save report").click()
        expect(p.locator("#details [role=alert]")).to_contain_text("Inventory busy")
        p.get_by_role("button", name="Save report").click()
        expect(p.locator("#lead-table tbody tr")).to_have_count(2)
        expect(p.locator("#lead-workload")).to_contain_text("1 call for blind discovery")
        expect(p.locator("#lead-workload")).to_contain_text("1 call to verify")
        p.fill("#lead-sample", "1")
        p.locator("#lead-sample").blur()
        expect(p.locator("#lead-overview")).to_contain_text("Sample v2")
        expect(p.locator("#lead-table tbody tr")).to_have_count(1)
        p.fill("#lead-sample", "0")
        p.locator("#lead-sample").blur()
        expect(p.locator("#lead-table tbody tr")).to_have_count(2)
        expect(p.locator("#lead-overview")).not_to_contain_text("Sample v2")
        self.assertFalse(self.calls)
        p.click("#lead-plan")
        self.release.set()
        p.get_by_role("button", name="Run local review").click()
        expect(p.locator("#handoff")).to_contain_text(
            "Inspect imported cases", timeout=10000
        )
        p.click("#handoff a")
        expect(p.locator("#lead-table th").last).to_contain_text("review-fixture")
        expect(p.locator("#lead-overview")).to_contain_text("1 unmapped")
        p.get_by_role("button", name="A private claim").click()
        expect(p.locator("#details mark")).to_contain_text("subtractKilograms")
        p.get_by_label("Did any flag identify this cause?").select_option("same")
        p.locator("#details select").nth(1).select_option("confirmed")
        p.locator("#details textarea").fill("Synthetic reproduction")
        p.get_by_role("button", name="Open source →").click()
        expect(p.locator(".focused .line-number")).to_have_text("3")
        card = p.locator(".source-finding")
        expect(card).to_contain_text("A private claim")
        expect(card).to_contain_text("review-fixture")
        expect(card).to_contain_text("Blind · Check match")
        expect(p.locator(".file-head")).to_contain_text("0 / ")
        expect(p.locator(".verdict")).to_contain_text("Awaiting review")
        p.get_by_role("button", name="Return to finding").click()
        expect(p.locator("#details textarea")).to_have_value("Synthetic reproduction")
        expect(p.get_by_label("Did any flag identify this cause?")).to_have_value("same")
        p.get_by_role("button", name="Save decision").click()
        expect(p.locator("#lead-metrics")).to_contain_text("1 / 1")
        expect(p.locator("#lead-overview")).to_contain_text("1 confirmed")
        p.get_by_role("button", name="A private claim").click()
        p.get_by_role("button", name="Open source →").click()
        expect(card).to_contain_text("Confirmed")
        expect(card).to_contain_text("Blind · Same")
        p.select_option("#map-pass", "general")
        expect(card).to_have_count(0)
        p.click("#leads-nav")
        p.select_option("#lead-filter", "unmapped")
        expect(p.locator("#lead-table tbody tr")).to_have_count(1)
        p.set_viewport_size({"width": 375, "height": 780})
        self.assertEqual(
            p.evaluate("document.documentElement.scrollWidth-innerWidth"), 0
        )
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.errors)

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

    def test_inkling_history_drill_down_and_download(self):
        p, expect = self.page, self.expect
        p.locator('a[href="#models"]').click()
        with p.context.expect_page() as opening:
            p.locator('a[href="studies/inkling-history"]').click()
        comparison = opening.value
        expect(comparison.locator("#cards article")).to_have_count(3)
        expect(comparison.locator("#body tr")).to_have_count(14)
        comparison.locator('#tasks [data-value="excerpt"]').click()
        expect(comparison.locator("#cards article")).to_have_count(4)
        comparison.locator('#tasks [data-value="verify"]').click()
        comparison.select_option("#cohort", "later")
        expect(comparison.locator("#body tr")).to_have_count(4)
        comparison.locator('#side [data-value="rejected"]').click()
        comparison.locator("#body button").first.click()
        expect(comparison.locator("dialog")).to_contain_text("After fix")
        expect(comparison.locator("dialog")).to_contain_text("Total tokens")
        comparison.keyboard.press("Escape")
        comparison.set_viewport_size({"width": 375, "height": 780})
        self.assertTrue(comparison.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        with comparison.expect_download() as download:
            comparison.locator("#download").click()
        original = pi.ROOT / "results/inkling-history/calls.csv"
        self.assertEqual(Path(download.value.path()).read_bytes(), original.read_bytes())
        self.assertFalse(self.calls)

    def test_score_sharing_and_archived_studies(self):
        from contextlib import closing

        from lab.enterprise import catalog
        from tests.test_score_exchange import seed

        p, expect = self.page, self.expect
        root = self.config.parent
        with closing(catalog.connect(root / "test.db")) as db:
            seed(db, root)
        with closing(catalog.connect(":memory:")) as peer:
            seed(
                peer,
                root,
                model="peer-model",
                state="incomplete",
                tokens=0,
                reason="idle",
            )
            external = score_exchange.export(peer)
        upload = root / "peer.json"
        upload.write_text(score_exchange.encode(external))
        p.goto(p.url.split("#")[0] + "#models")
        p.reload()
        expect(p.locator("#scores")).to_contain_text("trace-model")
        p.click("#share-scores")
        expect(p.locator("#details")).not_to_contain_text("private.ts")
        expect(p.locator("#details")).to_contain_text("public repository")
        with p.expect_download() as download:
            p.get_by_role("button", name="Download scores").click()
        doc = score_exchange.read(download.value.path())
        p.get_by_role("button", name="Save to checkout").click()
        expect(p.locator("#dialog-title")).to_have_text("Saved to checkout")
        path = score_exchange.SHARED / (doc["source"] + ".json")
        self.assertEqual(doc, score_exchange.read(path))
        p.keyboard.press("Escape")
        p.set_input_files("#score-file", upload)
        p.get_by_role("button", name="Import this snapshot").click()
        expect(p.locator("#score-source")).to_have_value("all")
        expect(p.locator("#scores tbody tr")).to_have_count(2)
        expect(p.locator("#score-scope")).to_contain_text(
            "2 attempts · 100 reported tokens · 1 unmetered"
        )
        p.select_option("#score-source", external["source"])
        expect(p.locator("#score-scope")).to_contain_text("Usage unmetered")
        for view, column in (("Tokens", 1), ("Cost & speed", 2)):
            p.get_by_role("button", name=view, exact=True).click()
            expect(p.locator("#scores tbody td").nth(column)).to_have_text("Unmetered")
        p.get_by_role("button", name="Reliability").click()
        expect(p.locator("#scores tbody tr").first.locator("td").nth(4)).to_have_text(
            "1"
        )
        p.click("#manage-sources")
        p.get_by_role("button", name=re.compile("^Remove import ")).click()
        p.get_by_role("button", name="Remove import", exact=True).click()
        expect(p.locator("#scores")).not_to_contain_text("peer-model")
        p.locator("#archive summary").first.click()
        expect(p.locator("#archive")).to_contain_text("792,777")
        p.locator("#archive summary").nth(1).click()
        expect(p.locator("#archive")).to_contain_text("75 s, 135 s")
        p.set_viewport_size({"width": 375, "height": 780})
        self.assertEqual(
            p.evaluate("document.documentElement.scrollWidth-innerWidth"), 0
        )
        self.assertFalse(self.calls)
        self.assertFalse(self.errors)

    def test_historical_ninja_comparison(self):
        p, expect = self.page, self.expect
        p.click('nav a[href="#models"]')
        with p.expect_popup() as popup:
            p.get_by_role("link", name="Ninja bug benchmark").click()
        report = popup.value
        expect(report.locator("#matrix tbody tr")).to_have_count(10)
        expect(report.locator("#scores tbody tr").nth(1)).to_contain_text("9 / 10")
        report.select_option("#panel", "original")
        report.select_option("#mode", "verify")
        report.select_option("#detail", "rejected")
        expect(report.locator("#matrix tbody tr")).to_have_count(13)
        report.select_option("#panel", "later")
        expect(report.locator("#mode")).to_be_disabled()
        expect(report.locator("#scores tbody tr").nth(1)).to_contain_text("4 / 4")
        report.set_viewport_size({"width": 375, "height": 780})
        self.assertEqual(
            report.evaluate("document.documentElement.scrollWidth-innerWidth"), 0
        )
        with report.expect_download() as download:
            report.click("#download")
        self.assertEqual(len(download.value.path().read_text().splitlines()), 457)
        self.assertFalse(self.calls)

    def test_guide_comparison_report(self):
        p, expect = self.page, self.expect
        p.click('nav a[href="#models"]')
        with p.expect_popup() as popup:
            p.get_by_role("link", name="Guide A/B comparison").click()
        report = popup.value
        expect(report.locator("#body tr")).to_have_count(8)
        report.click("#controls")
        report.select_option("#metric", "falseFlags")
        expect(report.locator(".value").first).to_have_text("8 / 12")
        report.set_viewport_size({"width": 375, "height": 780})
        self.assertEqual(
            report.evaluate("document.documentElement.scrollWidth-innerWidth"), 0
        )
        with report.expect_download() as download:
            report.click("#download")
        data = json.loads(download.value.path().read_text())
        rows = data["application"] + data["controls"]
        self.assertEqual(sum(r["attempts"] for r in rows), 336)
        self.assertEqual(sum(r["tokens"] for r in rows), 547252)
        for row in rows:
            for key, value in row.items():
                if key not in ("model", "effort"):
                    self.assertIsInstance(value, (int, float))
        self.assertFalse(self.calls)

    def test_source_explorer_same_prompt_and_local_decisions(self):
        from contextlib import closing

        from lab.enterprise import catalog, sweep
        from scripts.transfer_cases import export

        p, expect = self.page, self.expect
        root = self.config.parent
        src = {"sample/main.ts": "const s = '<img src=x>';\n" * 241}
        with closing(catalog.connect(root / "test.db")) as db:
            for model in ("first", "second"):
                cfg = export(root, src, model)
                cfg.update(
                    root=str(root), profile={"provider": "local", "model": model}
                )
                self.config.write_text(json.dumps(cfg))
                gen = catalog.refresh(db, root, cfg)["generation"]
                plan = sweep.setup(db, gen, review_pass="behavior")
                jobs = sweep.tasks(db, plan, 2, False)
                self.release.set()
                prompt = sweep.render(db, gen, jobs[1])
                metrics, answer = self.trial(None, prompt, None, None)
                if model == "first":
                    answer.update(verdict="clean", findings=[])
                result = sweep.validate(answer, jobs[1])
                sweep.save(
                    db,
                    jobs[1],
                    prompt,
                    dict(result, metered=True, metrics=metrics),
                    begin=True,
                )
        p.goto(p.url.split("#")[0] + "#source")
        p.reload()
        expect(p.locator(".file-head")).to_contain_text("120 / 241 lines reviewed")
        expect(p.locator(".chunk-strip .slice")).to_have_count(3)
        expect(p.locator(".focused .line-number")).to_have_text("121")
        expect(p.locator(".code-window img")).to_have_count(0)
        expect(p.locator(".code-window")).to_contain_text("<img src=x>")
        p.click(".wrap-lines")
        expect(p.locator(".wrap-lines")).to_have_attribute("aria-pressed", "false")
        p.get_by_role("button", name="Previous chunk").click()
        expect(p.locator(".code-bar")).to_contain_text("Pending")
        p.get_by_role("button", name="Next flagged").click()
        expect(p.locator(".peers")).to_contain_text("first")
        p.click(".peers button")
        expect(p.locator(".verdict")).to_contain_text("first")
        expect(p.locator(".code-bar")).to_contain_text("Clean")
        p.click(".peers button")
        expect(p.locator(".verdict")).to_contain_text("second")
        p.click(".verdict .primary")
        p.locator("#details summary").click()
        p.select_option(".control-label select", "faulty")
        p.fill(".control-label textarea", "Independent regression check")
        p.click(".control-label button")
        expect(p.locator(".control-label")).to_contain_text("Saved · faulty")
        p.select_option(".decision select", "confirmed")
        p.fill(".decision textarea", "Verified with a fixture")
        p.click(".decision button")
        expect(p.locator(".decision")).to_contain_text("Saved · confirmed")
        p.keyboard.press("Escape")
        expect(p.locator(".cite")).to_contain_text("confirmed")
        p.click('nav a[href="#models"]')
        p.reload()
        expect(p.locator("#scores")).to_contain_text("100.0%")
        p.get_by_role("button", name="Controls", exact=True).click()
        expect(
            p.locator("#scores tbody tr").first.locator("td").nth(2)
        ).to_contain_text("100.0%")
        expect(p.locator("#scores tbody tr").last.locator("td").nth(2)).to_contain_text(
            "0.0%"
        )
        p.get_by_role("button", name="Cost & speed").click()
        expect(p.locator("#scores")).to_contain_text("157")
        p.get_by_role("button", name="Context limits").click()
        expect(p.locator("#scores")).to_contain_text("0 / 1")
        expect(
            p.locator("#model-compare tbody tr").first.locator("td").nth(4)
        ).to_have_text("1")
        p.locator("#model-compare button").first.click()
        p.select_option("#kind", "confirmed")
        expect(p.locator("#records")).to_contain_text("1 confirmed")
        p.fill("#result-search", "missing.ts")
        expect(p.locator("#records")).to_contain_text("No matching")
        p.fill("#result-search", "MAIN.ts")
        p.click("#records .record")
        expect(p.locator(".decision textarea")).to_have_value("Verified with a fixture")
        p.get_by_role("button", name="Open source explorer").click()
        expect(p.locator(".focused .line-number")).to_have_text("121")
        p.set_viewport_size({"width": 375, "height": 780})
        self.assertEqual(
            p.evaluate("document.documentElement.scrollWidth - innerWidth"), 0
        )
        p.fill("#map-search", "absent")
        expect(p.locator("#chunk-view")).to_contain_text("No matching chunks")
        self.assertFalse(self.errors, self.errors)

    def test_guide_search_review_and_markdown(self):
        from contextlib import closing

        from lab.enterprise import catalog, guide, sweep
        from tests.test_guide import NOTE, PATH, ROOT

        p, expect = self.page, self.expect
        config = json.loads(self.config.read_text())
        config["profile"]["model"] = "local-fixture"
        self.config.write_text(json.dumps(config))
        observed = "Receiver listens for events. <img src=x>"

        def trial(*args, **kwargs):
            return {"tokens": 45, "turns": 1, "httpResponses": 1, "status": "ok"}, {
                "documentation": dict(NOTE, observed=observed)
            }

        with closing(catalog.connect(self.config.parent / "test.db")) as db:
            gen = catalog.refresh(db, ROOT, config)["generation"]
            sweep.setup(db, gen)
            guide.fill(db, path=PATH, live=True, trial=trial)
        p.goto(p.url.split("#")[0])
        p.click("#guide-nav")
        expect(p.locator("#guide-totals")).to_contain_text("1 draft")
        p.fill("#guide-search", "receive")
        expect(p.locator("#guide-files button")).to_have_count(1)
        expect(p.locator(".guide-step").first).to_contain_text("bus.subscribe")
        p.locator(".guide-step button").first.click()
        expect(p.locator("#details .cited")).to_contain_text("subtractKilograms")
        p.get_by_role("button", name="Open in Source").click()
        expect(p.locator(".file-head")).to_contain_text(PATH)
        expect(p.locator(".source-line.focused")).to_contain_text("subtractKilograms")
        p.get_by_role("button", name="Read guide").click()
        expect(p.locator(".guide-description")).to_contain_text(observed)
        expect(p.locator(".guide-description img")).to_have_count(0)
        p.get_by_role("button", name="Review note").click()
        p.get_by_role("button", name="Approve note").click()
        expect(p.locator("#details [role=alert]")).to_contain_text("Record what")
        reason = p.get_by_label("Evidence for this decision")
        reason.fill("Compared callback to original")
        p.locator("#details .guide-cite").last.click()
        expect(p.locator("#details .cited")).to_contain_text("kilograms")
        p.get_by_label("Go to line").fill("3")
        p.get_by_label("Go to line").press("Tab")
        expect(p.locator("#details .cited")).to_contain_text("subtractKilograms")
        expect(reason).to_have_value("Compared callback to original")
        p.get_by_role("button", name="Approve note").click()
        expect(p.locator("#guide-totals")).to_contain_text("1 approved")
        with p.expect_download() as download:
            p.click("#guide-download")
        self.assertIn(observed, download.value.path().read_text())
        p.set_viewport_size({"width": 375, "height": 780})
        self.assertEqual(
            p.evaluate("document.documentElement.scrollWidth-innerWidth"), 0
        )
        self.assertEqual(self.errors, [])
