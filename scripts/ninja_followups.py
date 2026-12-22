"""Reproduce a few extra historical flags locally, outside the scored study."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from lab.v2.index import require
from scripts.browser_support import launch_chromium, sync_playwright

FIX = "6ee290e7f1d7f85b863023562838d7600d6ebc72"


def lookup(page, root):
    """Test the exact historical selector against an isolated DOM with the expected shape."""
    for revision, line in ((FIX + "^", 966), (FIX, 981)):
        body = subprocess.check_output(
            [
                "git",
                "--no-replace-objects",
                "-C",
                root / "social_stream",
                "show",
                revision + ":sources/facebook.js",
            ]
        ).decode()
        match = re.search(
            r"""document.querySelector\("(svg \[d='([^']+)')"\)""",
            body.splitlines()[line - 1],
        )
        require(match is not None, "Expected the original selector")
        selector, path = match.groups()
        page.set_content(
            "<div><div><div><div><svg><path/></svg></div></div></div>"
            "<div><div><span>counts</span></div></div></div>"
        )
        result = page.evaluate(
            """([selector, path]) => {
          document.querySelector("path").setAttribute("d", path);
          return document.querySelector(selector)
             .parentNode.parentNode.parentNode.parentNode.nextSibling
             .querySelector("div div span").textContent;
        }""",
            [selector, path],
        )
        require(result == "counts", "Fallback lookup failed in this browser")
        yield {"revision": revision, "line": line, "fallback": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repos", type=Path)
    parser.add_argument(
        "--browser",
        action="store_true",
        help="also check SVG selector behavior in Chrome with Playwright",
    )
    args = parser.parse_args()
    observations = json.loads(
        subprocess.check_output(
            [
                "node",
                Path(__file__).with_name("ninja_history.mjs"),
                args.repos,
                "--followups",
            ]
        )
    )
    if args.browser:
        require(sync_playwright is not None, "Install Playwright for --browser")
        with sync_playwright() as pw:
            browser = launch_chromium(pw)
            try:
                observations.extend(
                    dict(row, chromium=browser.version)
                    for row in lookup(browser.new_page(), args.repos)
                )
            finally:
                browser.close()
    print(json.dumps(observations, indent=2))


if __name__ == "__main__":
    main()
