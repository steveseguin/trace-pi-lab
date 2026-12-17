"""Browser regression for model choice. All HTTP traffic stays in the test."""

import shutil
import unittest
from pathlib import Path
from urllib.parse import urlsplit

import pi_harness as pi

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

STATIC = Path(__file__).resolve().parents[1] / "dashboard/static"
CHROME = shutil.which("google-chrome") or shutil.which("chromium")


@unittest.skipUnless(sync_playwright and CHROME, "Requires Playwright and Chrome")
class ModelUITest(unittest.TestCase):
    def test_old_glm_default_and_later_explicit_choice(self):
        submitted = []
        index = {
            "default": pi.DEFAULT,
            "revision": "1234567",
            "digest": "test",
            "priorities": {"P1": "Example"},
            "functions": [{"id": 0, "name": "sample", "cluster": "example", "start": 1, "end": 1}],
            "clusters": [{"name": "example", "area": "Booking", "files": 1, "ids": [0]}],
        }
        status = {
            "version": 1,
            "jobs": [],
            "models": [pi.GLM_FLASH, pi.DEFAULT],
            "active": False,
            "ready": True,
        }

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.method == "POST":
                submitted.append((path, route.request.post_data_json))
                return route.fulfill(json={"ok": True})
            if path == "/api/index":
                return route.fulfill(json=index)
            if path == "/api/status":
                return route.fulfill(json=status)
            if path == "/":
                return route.fulfill(path=STATIC / "index.html")
            if path.startswith("/static/"):
                return route.fulfill(path=STATIC / path.removeprefix("/static/"))
            return route.abort()

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROME)
            page = browser.new_page()
            page.set_default_timeout(4000)
            page.route("**/*", serve)
            page.add_init_script("if (!localStorage.model) localStorage.model='z-ai/glm-5.3-flash';")
            page.goto("http://trace.test/")
            page.locator("main").wait_for()
            self.assertEqual(page.locator("#model").inner_text(), "Nemotron 3.5 Lightning")
            page.locator(".model").click()
            self.assertEqual(page.locator("#selectModel").input_value(), pi.DEFAULT)
            page.locator("dialog [data-do=save]").click()
            page.locator("#new").click()
            self.assertIn("Nemotron 3.5 Lightning", page.locator("#modal").inner_text())
            page.locator("dialog [data-do=run]").click()
            page.wait_for_url("**/#reviews")
            self.assertEqual(
                submitted, [("/api/queue", {"count": 1, "model": pi.DEFAULT, "intent": "start"})]
            )
            page.locator(".model").click()
            page.locator("#selectModel").select_option(pi.GLM_FLASH)
            page.locator("dialog [data-do=save]").click()
            page.reload()
            page.locator("main").wait_for()
            self.assertEqual(page.locator("#model").inner_text(), "GLM-5.3-Flash")
            browser.close()
