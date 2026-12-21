"""Find Chrome on a developer Mac or Linux host, or use Playwright's browser."""

import os
import shutil
import sys
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def chrome_path():
    if path := os.environ.get("TRACE_TEST_CHROME"):
        return path
    for name in ("google-chrome", "chromium"):
        if path := shutil.which(name):
            return str(Path(path).resolve()) if sys.platform == "darwin" else path
    if sys.platform == "darwin":
        for directory in (Path("/Applications"), Path.home() / "Applications"):
            chrome = directory / "Google Chrome.app/Contents/MacOS/Google Chrome"
            if chrome.is_file() and os.access(chrome, os.X_OK):
                return str(chrome)
    return None


BROWSER = os.environ.get("TRACE_TEST_BROWSER")
CHROME = chrome_path()
CHROMIUM_AVAILABLE = BROWSER == "chromium" or bool(CHROME)


def launch_chromium(pw):
    if BROWSER == "chromium":
        return pw.chromium.launch()
    return pw.chromium.launch(executable_path=CHROME)
