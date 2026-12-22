"""Check an extracted kit in a fresh private workspace, with no real model calls."""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

if __package__:
    from .browser_support import BROWSER, CHROME
else:
    from browser_support import BROWSER, CHROME


def invoke(root, *args, ok=True):
    result = subprocess.run(
        args, check=False, cwd=root, text=True, capture_output=True, timeout=135
    )
    if (result.returncode == 0) != ok:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout + result.stderr


@contextmanager
def server(root, *args):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    process = subprocess.Popen([*args, "--port", str(port)], cwd=root)
    try:
        for _ in range(300):
            if process.poll() is not None:
                raise RuntimeError("Dashboard did not start")
            try:
                with urlopen(url + "summary", timeout=2) as response:
                    json.load(response)
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise TimeoutError("Dashboard did not answer")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


def check_guides(kit):
    for guide in [kit / "SETUP.md", kit / "AGENTS.md", *(kit / "docs").glob("*.md")]:
        for url in re.findall(r"\]\(([^)]+)\)", guide.read_text()):
            name = url.partition("#")[0]
            if name and ":" not in name and not (guide.parent / name).exists():
                raise ValueError(f"{guide.name} points to missing file {name}")


def check(kit):
    check_guides(kit)
    license_file = Path(__file__).resolve().parents[1] / "LICENSE"
    if (kit / "LICENSE").read_bytes() != license_file.read_bytes():
        raise ValueError("The kit license differs from the source checkout.")
    if not BROWSER and not CHROME:
        raise RuntimeError(
            "Install Chrome or use TRACE_TEST_BROWSER=chromium with Playwright."
        )
    with (
        tempfile.TemporaryDirectory(prefix="Trace first run ") as temp,
        sync_playwright() as pw,
    ):
        root = Path(temp) / "Trace kit"
        # Avoid a second full copy of Pi on APFS. Keep the kit and the
        # disposable workspace independent, including file permissions.
        ignore = [".venv", "private", "__pycache__"]
        if sys.platform == "darwin":
            ignore.append("runtime")
        shutil.copytree(kit, root, symlinks=True, ignore=shutil.ignore_patterns(*ignore))
        if sys.platform == "darwin":
            invoke(root, "/bin/cp", "-ac", kit.resolve() / "runtime", root / "runtime")
        os.environ["HOME"] = str(Path(temp) / "fresh-home")
        Path.home().mkdir()
        os.environ["PIP_NO_INDEX"] = "1"
        errors = []
        browser = (
            pw[BROWSER].launch()
            if BROWSER
            else pw.chromium.launch(executable_path=CHROME)
        )
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
        with server(root, "./setup.sh", "--demo") as url:
            page.goto(url)
            expect(page.locator("#stats")).to_contain_text("0 / 9")
            page.click('nav a[href="#source"]')
            expect(page.locator(".code-bar")).to_contain_text("Pending")
            expect(page.locator(".code-window")).to_contain_text("Dispatch")
            page.click('nav a[href="#setup"]')
            expect(page.locator("#model")).to_have_value("")
            assert not (root / "private/site.json").exists()
            page.click('nav a[href="#inventory"]')
            expect(page.locator("#repos tbody tr")).to_have_count(2)
            page.click('[data-action="audit"]')
            expect(page.locator("#audit .kv")).to_have_count(6, timeout=10000)
            print("Demo opened. Six queues audited. No real project or model required.")
        missing = invoke(root, "./trace", "serve", ok=False)
        assert "No inventory" in missing and "Traceback" not in missing
        repo = Path(temp) / "My projects" / "shipping"
        repo.mkdir(parents=True)
        shutil.copy(root / "examples/enterprise/dispatch/Dispatch.java", repo)
        (repo / "Template.java").write_text("class {{classname}} {}")
        (repo / "Notes.md").write_text("Outside the source inventory.")
        invoke(repo, "git", "init", "-q")
        invoke(repo, "git", "add", "Dispatch.java", "Template.java", "Notes.md")
        invoke(
            repo,
            "git",
            "-c",
            "user.name=Trace",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-qm",
            "example",
        )
        invoke(root, "./setup.sh", "--manual", repo, "--all-source", "--contracts")
        cfg = root / "private/site.json"
        contents = cfg.read_bytes()
        assert list(json.loads(contents)["repos"]) == ["shipping"]
        assert "already exists" in invoke(
            root, "./setup.sh", "--manual", repo, ok=False
        )
        assert cfg.read_bytes() == contents
        with server(root, "./trace", "serve", "--direct") as url:
            page.goto(url)
            expect(page.locator("#next")).to_contain_text("No inventory")
            page.click('nav a[href="#setup"]')
            expect(page.locator("#local-worker")).to_have_value("direct")
            expect(page.locator("#fact-status")).to_contain_text("Operator facts off")
            page.get_by_text("What can the reviewer see?").click()
            expect(
                page.get_by_text("Neither worker inherits", exact=False)
            ).to_be_visible()
            page.select_option("#local-worker", "pi")
            page.reload()
            expect(page.locator("#profile-box")).to_be_visible()
            expect(page.locator("#local-worker")).to_have_value("pi")
            page.select_option("#local-worker", "direct")
            page.click('[data-action="refresh"]')
            expect(page.locator("#live")).to_contain_text("Done", timeout=12000)
            page.click('nav a[href="#inventory"]')
            expect(page.locator("#repos tbody tr")).to_have_count(1)
            page.click("#coverage-files")
            expect(page.locator("#details")).to_contain_text("shipping/Template.java")
            expect(page.locator("#details")).to_contain_text("shipping/Notes.md")
            page.fill('#details input[type="search"]', "template")
            expect(page.locator("#details")).not_to_contain_text("Notes.md")
            with page.expect_download() as export:
                page.get_by_role("button", name="Export all paths in this list").click()
            paths = json.loads(export.value.path().read_text())
            assert paths["parseFailures"] == ["shipping/Template.java"]
            assert paths["excluded"] == ["shipping/Notes.md"]
            page.click("#dialog button:has-text('Close')")
            page.click('[data-action="audit"]')
            expect(page.locator("#audit .kv")).to_have_count(6, timeout=10000)
            page.click('nav a[href="#activity"]')
            expect(page.locator("#run")).to_be_disabled()
            page.set_viewport_size({"width": 390, "height": 850})
            for tab in (
                "setup",
                "activity",
                "overview",
                "results",
                "source",
                "inventory",
                "models",
            ):
                page.click('nav a[href="#' + tab + '"]')
                expect(page.locator("#" + tab)).to_be_visible()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                ), tab
            print(
                "Fresh single-project install, inventory protection, first build, audit and narrow views passed."
            )
        browser.close()
        assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    check(parser.parse_args().kit.resolve())
