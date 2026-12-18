"""End-to-end multi-pass review with in-memory sources and no remote inference."""

import argparse
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.enterprise import graph, neighbors, sweep
from lab.enterprise.catalog import connect, refresh, rollback
from lab.v2.index import digest
from scripts.transfer_cases import export
from tests.test_probes import services


class PassTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.gen = self.index(services())
        self.sent = []

    def index(self, sources):
        config = export(self.root, sources, "unused")
        config["profile"] = {"provider": "local", "port": 8000, "model": "basic"}
        return refresh(self.db, self.root, config)["generation"]

    def cli(self, *args, verdict="clean"):
        parser = argparse.ArgumentParser()
        sweep.configure(parser.add_subparsers())
        opts = vars(parser.parse_args(["sweep", *args]))
        return sweep.apply(self.db, **opts, trial=self.trial(verdict))

    def trial(self, verdict):
        def fake(work, prompt, deadline, budget, **kwargs):
            self.sent.append((prompt, budget.output))
            self.assertEqual(kwargs["local_port"], 8000)
            self.assertTrue(kwargs["packet_only"])
            self.assertEqual((budget.tools, budget.turns), (0, 1))
            metrics = {"status": "ok", "turns": 1, "httpResponses": 1, "tokens": 125}
            if verdict == "incomplete":
                return dict(metrics, status="length"), None
            if verdict == "challenge":
                return metrics, {
                    "verdict": "clean",
                    "checks": [{"verdict": "clean", "reason": "correcting adapter"}],
                }
            line = int(re.search(r"Cite a real integer line from (\d+)", prompt)[1])
            findings = []
            if verdict == "bug":
                findings = [
                    {
                        "line": line,
                        "priority": "P2",
                        "title": "wrong unit",
                        "trigger": "one minute",
                        "expected": "60",
                        "actual": "1",
                        "impact": "duration",
                    }
                ]
            return metrics, {
                "line": line,
                "summary": "previous response marker",
                "verdict": verdict,
                "findings": findings,
            }

        return fake

    def test_stable_general_and_distinct_pass_ids(self):
        g = self.gen
        self.assertEqual(
            sweep.setup(self.db, g), digest([g, "full-source", 1, 6000, 120])
        )
        self.assertEqual(
            sweep.setup(self.db, g, True), digest([g, "boundary", 1, graph.VERSION])
        )
        plans = {
            sweep.setup(self.db, g, links, p)
            for links in (False, True)
            for p in sweep.PASSES
        }
        self.assertEqual(len(plans), 6)
        with patch.object(neighbors, "VERSION", neighbors.VERSION + 1):
            self.assertNotIn(sweep.plan_id(g, False, "connected"), plans)
            self.assertNotIn(sweep.plan_id(g, True, "behavior"), plans)
            self.assertIn(sweep.plan_id(g, True, "general"), plans)
        self.assertRaises(ValueError, sweep.setup, self.db, g, False, "unknown")

    def test_independent_blind_prompts_and_coverage(self):
        self.cli("run", "--live")
        result = self.cli("compare")
        self.assertEqual(result["answeredByAny"], 3)
        self.assertEqual(result["answeredByAll"], 0)
        self.assertIsNone(result["passes"]["connected"])
        self.assertIsNone(result["passes"]["behavior"])
        self.cli("run", "--live", "--pass", "connected", verdict="bug")
        self.cli("run", "--live", "--pass", "behavior")
        self.assertEqual(len(self.sent), 9)
        self.assertEqual(len(set(self.sent)), 9)
        self.assertTrue(all("previous response marker" not in t for t, _ in self.sent))
        for index in (3, 6):
            text, limit = self.sent[index]
            self.assertEqual(limit, 4096)
            self.assertIn("sender/Rate.java", text)
            self.assertIn("receiver/Final.java", text)
        self.assertIn("boundary example", self.sent[6][0])
        result = self.cli("compare", "--after", "1", "--count", "1")
        self.assertEqual(result["jobs"], 3)
        self.assertEqual(result["answeredByAll"], 3)
        self.assertEqual(result["disagreements"], 3)
        self.assertEqual(result["flaggedByAny"], 3)
        self.assertEqual(result["totalTokens"], 9 * 125)
        self.assertEqual(len(result["disagreementsPage"]), 1)
        self.assertEqual(result["disagreementsPage"][0]["job"], 2)
        self.assertEqual(
            result["disagreementsPage"][0]["verdicts"],
            {"general": "clean", "connected": "bug", "behavior": "clean"},
        )
        self.assertEqual(
            self.cli("run", "--live", "--pass", "behavior")["batch"]["attempted"], 0
        )
        self.assertEqual(
            self.cli("audit", "--pass", "connected")["audit"]["promptHashesChecked"], 3
        )
        with patch.object(neighbors, "render", return_value="tampered"):
            self.assertRaisesRegex(
                ValueError, "bad prompt", self.cli, "audit", "--pass", "connected"
            )
            self.assertEqual(self.cli("audit")["audit"]["promptHashesChecked"], 3)

    def test_limits_retries_challenges(self):
        for limit in ("-1", "0", "12289"):
            self.assertRaisesRegex(
                ValueError,
                "output token",
                self.cli,
                "run",
                "--live",
                "--output-tokens",
                limit,
            )
        self.assertFalse(self.sent)
        self.cli("run", "--live", "--pass", "behavior", verdict="incomplete")
        self.cli(
            "run",
            "--live",
            "--pass",
            "behavior",
            "--retry",
            "--output-tokens",
            "12288",
            verdict="bug",
        )
        self.cli(
            "challenge",
            "--live",
            "--pass",
            "behavior",
            "--output-tokens",
            "9000",
            verdict="challenge",
        )
        self.assertEqual(
            [limit for _, limit in self.sent], [4096] * 3 + [12288] * 3 + [9000] * 3
        )
        result = self.cli("compare")
        self.assertEqual(result["totalTokens"], 9 * 125)
        self.assertEqual(result["passes"]["behavior"]["attempts"], 6)
        self.assertEqual(result["passes"]["behavior"]["challengeAttempts"], 3)
        self.assertEqual(result["passes"]["general"]["attempts"], 0)
        self.assertEqual(result["flaggedByAny"], 3)
        self.assertEqual(result["disagreements"], 0)
        audit = self.cli("audit", "--pass", "behavior")["audit"]
        self.assertEqual(
            (audit["promptHashesChecked"], audit["challengeHashesChecked"]), (6, 3)
        )

    def test_manual_links_cannot_cross_passes(self):
        directory = self.root / "manual"
        opts = ["--links", "--folder", str(directory)]
        self.cli("export", "--pass", "connected", *opts)
        self.assertIn("Connected code", (directory / "1.txt").read_text())
        job = self.cli("ledger", "--links", "--pass", "connected")["rows"][0]
        (directory / "1.json").write_text(
            json.dumps(
                {
                    "verdict": "clean",
                    "line": job["first"],
                    "summary": "checked units",
                    "findings": [],
                }
            )
        )
        self.assertRaisesRegex(ValueError, "stale manual", self.cli, "collect", *opts)
        self.assertRaisesRegex(
            ValueError, "stale manual", self.cli, "collect", "--pass", "behavior", *opts
        )
        self.assertEqual(
            self.cli("collect", "--pass", "connected", *opts)["batch"]["received"], 1
        )
        self.assertEqual(
            self.cli("collect", "--pass", "connected", *opts)["batch"]["received"], 0
        )
        self.cli("run", "--live", "--links", "--pass", "behavior", verdict="bug")
        self.cli("run", "--live", "--links", verdict="uncertain")
        status = self.cli("compare", "--links")
        self.assertEqual(
            (status["jobs"], status["answeredByAny"], status["answeredByAll"]),
            (2, 2, 0),
        )
        self.assertEqual(status["unmeteredOrInFlight"], 1)
        self.assertEqual(status["disagreements"], 1)
        self.assertEqual(status["totalTokens"], 4 * 125)
        self.assertEqual(
            self.cli("audit", "--links", "--pass", "connected")["audit"][
                "promptHashesChecked"
            ],
            1,
        )
        self.assertEqual(self.cli("compare")["answeredByAny"], 0)

    def test_followup_and_generation_isolation(self):
        self.cli("run", "--live", "--pass", "connected", verdict="uncertain")
        refs = self.root / "ranges.json"
        refs.write_text(
            json.dumps({"1": [{"path": "receiver/Final.java", "first": 1, "last": 3}]})
        )
        self.cli("run", "--live", "--pass", "connected", "--context", str(refs))
        self.assertIn("Additional pinned excerpts", self.sent[-1][0])
        self.assertEqual(
            self.cli("audit", "--pass", "connected")["audit"]["promptHashesChecked"], 4
        )
        self.assertEqual(self.cli("compare")["answeredByAny"], 1)
        self.index(services("v * 60"))
        self.assertEqual(self.cli("compare")["answeredByAny"], 0)
        self.assertEqual(self.cli("plan", "--pass", "connected")["attempts"], 0)
        rollback(self.db, self.gen)
        self.assertEqual(self.cli("compare")["answeredByAny"], 1)
        self.assertEqual(
            self.cli("audit", "--pass", "connected")["audit"]["promptHashesChecked"], 4
        )
