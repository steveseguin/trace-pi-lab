"""Exercise resumable shared budgets across source and integration passes."""

import argparse
import re
import tempfile
import unittest
from pathlib import Path

from lab.enterprise import campaign, sweep
from lab.enterprise.catalog import connect, refresh
from scripts.transfer_cases import export
from tests.test_probes import services


class CampaignTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cfg = export(root, services(), "unused")
        cfg["profile"] = {"provider": "local", "port": 8000, "model": "basic"}
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.gen = refresh(self.db, root, cfg)["generation"]
        self.sent = []

    def run_batch(self, *args, failures=(), unknown=False, uncertain=False):
        def trial(work, prompt, deadline, budget, **kwargs):
            self.sent.append((prompt, budget.output))
            self.assertEqual(kwargs["local_port"], 8000)
            metrics = {
                "status": "ok",
                "httpResponses": 1,
                "turns": 1,
                "tokens": 0 if unknown else 125,
            }
            if len(self.sent) in failures:
                return dict(metrics, status="length"), None
            line = int(re.search(r"Cite a real integer line from (\d+)", prompt)[1])
            return metrics, {
                "line": line,
                "summary": "triaged",
                "verdict": "uncertain" if uncertain else "clean",
                "findings": [],
            }

        p = argparse.ArgumentParser()
        campaign.configure(p.add_subparsers())
        return campaign.apply(
            self.db, trial=trial, **vars(p.parse_args(["campaign", *args]))
        )

    def test_resume_every_queue(self):
        dry = self.run_batch()
        self.assertEqual(len(dry["queues"]), 6)
        self.assertEqual(dry["states"], {"pending": 15})
        self.assertFalse(self.sent)
        first = self.run_batch("--live", "--count", "4", "--workers", "1")
        self.assertEqual(first["batch"]["stop"], "count")
        self.assertEqual(first["totalTokens"], 500)
        self.assertEqual(
            [
                q["states"].get("clean", 0)
                for q in first["queues"]
                if q["pass"] == "connected"
            ],
            [2, 2],
        )
        done = self.run_batch("--live", "--recover-output", "8192")
        self.assertEqual(done["batch"]["attempted"], 11)
        self.assertEqual(done["states"], {"clean": 15})
        self.assertEqual(done["outstanding"], 0)
        self.assertEqual(done["totalTokens"], 1875)
        self.assertEqual(len(set(self.sent)), 15)
        self.assertEqual(self.run_batch("--live")["batch"]["attempted"], 0)
        for links in (False, True):
            report = sweep.compare(self.db, self.gen, links=links)
            self.assertEqual(report["answeredByAll"], 2 if links else 3)

    def test_recover_after_coverage_no_duplicate(self):
        args = ("--live", "--workers", "1", "--recover-output", "12288")
        self.run_batch(*args, "--count", "5", failures=(1, 3))
        batch = self.run_batch(*args, failures=(16,))
        self.assertEqual([r["attempted"] for r in batch["batch"]["rounds"]], [10, 2])
        self.assertEqual([budget for _, budget in self.sent], [4096] * 15 + [12288] * 2)
        self.assertEqual(batch["states"], {"clean": 14, "incomplete": 1})
        self.assertEqual(self.run_batch(*args)["batch"]["attempted"], 0)
        self.assertEqual(batch["attemptsIncludingChallenges"], 17)

    def test_reservations_and_stop(self):
        first = self.run_batch("--live", "--tokens", "64000", "--workers", "12")
        self.assertEqual(first["batch"]["stop"], "budget")
        self.assertEqual(first["batch"]["attempted"], 1)
        second = self.run_batch("--live", "--workers", "1", unknown=True)
        self.assertEqual(second["batch"]["stop"], "incomplete accounting")
        third = self.run_batch("--live", "--recover-output", "8192", uncertain=True)
        self.assertEqual(third["unmeteredOrInFlight"], 1)
        self.assertEqual(
            third["states"], {"clean": 1, "incomplete": 1, "uncertain": 13}
        )
        self.assertEqual(third["outstanding"], 14)
        self.assertEqual(len(self.sent), 15)
        for key, val in [
            ("--recover-output", "1000"),
            ("--output-tokens", "0"),
            ("--workers", "33"),
            ("--seconds", "0"),
            ("--tokens", "63000"),
        ]:
            self.assertRaises(ValueError, self.run_batch, "--live", key, val)

    def test_stop_unusable_replies_and_preserve_queue(self):
        result = self.run_batch(
            "--live",
            "--max-failures",
            "2",
            "--workers",
            "1",
            "--recover-output",
            "8192",
            failures=(1, 3, 4),
        )
        self.assertEqual(result["batch"]["stop"], "failure limit")
        self.assertEqual(result["batch"]["attempted"], 4)
        self.assertEqual(result["states"]["pending"], 11)
        self.assertEqual(result["totalTokens"], 500)
        self.assertEqual(len(result["batch"]["rounds"]), 1)
        with self.assertRaises(ValueError):
            self.run_batch("--starts-per-minute", "-1")
