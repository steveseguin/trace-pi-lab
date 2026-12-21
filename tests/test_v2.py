"""Offline checks including a synthetic scoring ledger. These are not hosted results."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import server
from lab.v2 import campaign as cp
from lab.v2.index import Graph, digest, sample, snapshot
from lab.v2.review import ARMS, review
from lab.v2.score import evaluate
from lab.v2.slice import matrix, reference
from scripts.browser_support import CHROMIUM_AVAILABLE, launch_chromium, sync_playwright
from tests.project import SyntheticProject


def synthetic():
    cases, labels, rows, grades = {}, {}, [], {}
    for j in range(10):
        for k in range(28):
            i = f"{j}-{k}"
            kind = (
                "http" if k < 2 else "event" if k < 4 else "other" if k < 8 else "clean"
            )
            endpoints = [{"path": f"r{j}{a}/A.java", "line": 1} for a in ("a", "b")]
            c = cases[i] = {"id": i, "repos": {f"r{j}{a}": {} for a in "abc"}}
            labels[i] = {
                "family": j,
                "caseHash": digest(c),
                "witness": i,
                "labeler": "fixture",
                "kind": kind,
                "cause": i,
                "priority": "P2" if k in (0, 2, 4, 5) else "P3",
                "endpoints": endpoints,
                "intermediate": k == 0,
                "mixed": True,
                "origin": ("sender", "receiver")[k % 2],
                "control": "twin" if 8 <= k < 16 else "cross" if k < 22 else "local",
                "twinOf": f"{j}-{k - 8}",
            }
            for a in ARMS:
                hits = a == "v2" and k < 8
                claim = {
                    "id": i,
                    "title": "fixture",
                    "priority": "P2",
                    "trigger": "t",
                    "test": "w",
                    "behavior": "b",
                    "impact": "i",
                    "evidence": endpoints,
                }
                row = {
                    "id": i,
                    "caseHash": digest(c),
                    "arm": a,
                    "metered": True,
                    "tokens": 100 if a == "v2" else 200,
                    "stages": [{"status": "ok", "tokens": 100 if a == "v2" else 200}],
                    "verdict": "bug" if hits else "clean",
                    "findings": [claim] if hits else [],
                    "excerpts": endpoints,
                }
                rows.append(row)
                grades[digest(row)] = {
                    "hash": digest(row),
                    "adjudicator": "fixture",
                    "claims": {i: {"cause": i, "reproduced": True, "actionable": True}}
                    if hits
                    else {},
                }
    return (
        cases,
        labels,
        rows,
        grades,
        dict.fromkeys(
            [
                "sealed",
                "independent",
                "noLeakage",
                "replayed",
                "usageComplete",
                "orderVerified",
                "missesAudited",
                "testsPassed",
            ],
            True,
        ),
    )


class ScoreTest(unittest.TestCase):
    def test_locked(self):
        args = synthetic()
        score = evaluate(*args)
        self.assertEqual(score["outcome"], "PASS", score)
        self.assertEqual(score["pairedP05"], 1)
        self.assertEqual(len(score["lift"]), 40)
        _, _, rows, grades, _ = args
        for r in rows:
            if r["arm"] == "v2" and r["id"].endswith("-0"):
                grades[digest(r)]["claims"][r["id"]]["actionable"] = False
        failed = evaluate(*args)
        self.assertEqual(failed["outcome"], "FAIL")
        self.assertEqual(failed["totals"]["v2"]["behavior"], 80)
        self.assertFalse(failed["checks"]["cross"])
        self.assertFalse(failed["checks"]["http"])
        rows.pop()
        self.assertEqual(evaluate(*args)["outcome"], "INCONCLUSIVE")

    def test_integrity(self):
        for mode in ("usage", "duplicate", "leak", "quarantine", "family"):
            args = synthetic()
            _, labels, rows, grades, audit = args
            if mode == "usage":
                rows[1]["metered"] = False
            if mode == "duplicate":
                rows[1] = rows[0]
            if mode == "leak":
                audit["noLeakage"] = False
            if mode == "quarantine":
                grades[digest(rows[0])]["quarantine"] = True
            if mode == "family":
                labels["1-0"]["family"] = 2
            self.assertEqual(evaluate(*args)["outcome"], "INCONCLUSIVE", mode)


class MatrixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name) / "repos"
        cls.cases = list(matrix(cls.root))

    def test_reference(self):
        keys = set()
        for i, (case, f) in enumerate(self.cases):
            self.assertEqual(
                reference(f),
                ("clean", "bug", "clean", "clean", "clean", "uncertain")[i // 2 % 6],
            )
            files = snapshot(self.root, case)
            g = Graph(self.root.parent / "cache.sqlite", case, files)
            try:
                self.assertNotIn(g.key, keys)
                keys.add(g.key)
                packet = g.packet()
                self.assertEqual(packet, g.packet())
                self.assertFalse(any(x["path"].startswith("archive/") for x in packet))
                self.assertTrue(any(x["path"] == "relay/Relay.java" for x in packet))
                if f["active"] is True:
                    self.assertTrue(
                        {"checkout/checkout.js", "booking/Booking.java"}
                        <= {x["path"] for x in packet}
                    )
                starts = sample(g.items, 8, 1, True)
                self.assertEqual(len(starts), len({x["id"] for _, x in starts}))
                self.assertEqual(starts, sample(g.items, 8, 1, True))
            finally:
                g.close()
        self.assertEqual(len(keys), 24)

    def test_mount_and_limits(self):
        case = self.cases[2][0]
        for arm in ("pr", "vanilla", "v2"):
            calls = []

            def trial(work, prompt, until, budget, arm=arm, calls=calls, **kw):
                self.assertEqual((work / "src/checkout").exists(), arm != "pr")
                self.assertFalse((work / "src/booking/.git").exists())
                if arm == "pr":
                    self.assertNotIn("checkout.js", prompt)
                calls.append(budget.tokens)
                return {
                    "status": "ok",
                    "turns": 1,
                    "httpResponses": 1,
                    "tokens": 300,
                    "tools": {"read": 1},
                }, {
                    "verdict": "uncertain",
                    "summary": "unknown binding",
                    "findings": [],
                }

            row = review(self.root, case, arm, trial=trial)
            self.assertEqual(calls, [64000, 63700] if arm == "v2" else [64000])
            self.assertEqual(row["verdict"], "uncertain")
        with self.assertRaises(ValueError):
            snapshot(
                self.root,
                {
                    **case,
                    "repos": {
                        "booking": {**case["repos"]["booking"], "paths": ["../a"]}
                    },
                },
            )

    def test_checkpoint(self):
        case = self.cases[2][0]
        path = self.root.parent / "campaign"
        with patch.object(cp, "LOCK", self.root.parent / "lock"):
            cp.initialize(path, cp.freeze(self.root, {"t": case}, arms=["v2"]))
            cp.control(path, "pause")

            def fake(*args, **kw):
                return {
                    "tokens": 42,
                    "metered": True,
                    "stages": [{"status": "ok", "retryAfter": 0}],
                    "verdict": "clean",
                }

            self.assertEqual(cp.execute(self.root, path, 64000, 181, fake), "stopped")
            cp.control(path, "run")
            self.assertEqual(cp.execute(self.root, path, 63999, 181, fake), "budget")
            self.assertEqual(cp.execute(self.root, path, 64000, 181, fake), "issued")
            self.assertEqual(cp.execute(self.root, path, 64000, 181, None), "issued")
            self.assertEqual(len(cp.rows(path)), 1)
            self.assertEqual(cp.grade(path, {}, {}, {})["outcome"], "INCONCLUSIVE")
            cp.control(path, "cancel")
            with self.assertRaises(ValueError):
                cp.control(path, "run")


@unittest.skipUnless(sync_playwright and CHROMIUM_AVAILABLE, "Requires Playwright and Chrome")
class BrowserTest(SyntheticProject):
    def test_experiments(self):
        import threading

        from werkzeug.serving import make_server

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(cp, "ROOT", Path(tmp)),
            patch.dict(os.environ, TRACE_EXPERIMENTS="1"),
        ):
            path = cp.folder("demo")
            cp.initialize(
                path,
                {
                    "order": [["x", "v2"]],
                    "model": "fixture",
                    "variant": "full",
                    "confirmation": False,
                },
            )
            cp.write(
                path / "row-0000.json",
                {
                    "id": "x",
                    "arm": "v2",
                    "tokens": 55,
                    "verdict": "bug",
                    "status": "ok",
                    "metered": True,
                    "stages": [],
                    "findings": [],
                    "excerpts": [
                        {
                            "path": "shop/F.java",
                            "start": 4,
                            "revision": "rev1",
                            "text": "<b>source</b>",
                            "reason": "call",
                        }
                    ],
                },
            )
            with patch(
                "dashboard.server.subprocess.check_output", return_value="oldcode"
            ):
                app = server.create_app(":memory:", self.index)
            self.addCleanup(app.extensions["queue"].db.close)
            http = make_server("127.0.0.1", 0, app)
            t = threading.Thread(target=http.serve_forever, daemon=True)
            t.start()
            try:
                with sync_playwright() as pw:
                    browser = launch_chromium(pw)
                    page = browser.new_page()
                    page.set_default_timeout(5000)
                    page.goto(f"http://127.0.0.1:{http.server_port}/experiments")
                    page.locator("summary").click()
                    page.locator("details pre").first.wait_for()
                    self.assertIn("<b>source</b>", page.locator("details").inner_text())
                    for button, action in (("pause", "pause"), ("run", "run")):
                        with page.expect_response(
                            lambda r: r.request.method == "POST"
                        ) as res:
                            page.locator("#" + button).click()
                        self.assertEqual(res.value.status, 200)
                        self.assertEqual(cp.read(path / "state.json")["action"], action)
                    with page.expect_download() as download:
                        page.locator("#export").click()
                    self.assertNotIn("rows", cp.read(download.value.path()))
                    browser.close()
            finally:
                http.shutdown()
                t.join()
                http.server_close()
