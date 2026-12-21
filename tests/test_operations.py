"""Exercise the dashboard's real six-queue coordinator using isolated fake Pi calls."""

import json
import re
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path

from lab.enterprise import campaign
from lab.enterprise.catalog import connect
from lab.enterprise.operations import Operations
from scripts.transfer_cases import export
from tests.test_probes import services


def wait_for(f):
    until = time.monotonic() + 6
    while time.monotonic() < until:
        if result := f():
            return result
        time.sleep(0.01)
    raise AssertionError("job status timed out")


class OperationsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.db = root / "trace.db"
        self.config = root / "config.json"
        self.cfg = export(root, services(), "unused")
        self.cfg.update(
            root=".", profile={"provider": "local", "model": "basic", "port": 8096}
        )
        self.config.write_text(json.dumps(self.cfg))
        self.calls = []
        self.release = threading.Event()
        self.release.set()
        self.invalid = set()
        self.unmetered = False
        self.ops = Operations(self.db, self.config, trial=self.trial)
        self.assertIsNone(self.ops.snapshot()["job"])
        self.ops.start("refresh")
        self.gen = self.finished()["generation"]
        self.addCleanup(self.cleanup_work)

    def cleanup_work(self):
        self.release.set()
        wait_for(lambda: self.job()["finished"])

    def job(self):
        return self.ops.snapshot()["job"]

    def finished(self, state="done"):
        wait_for(lambda: self.job()["finished"])
        job = self.job()
        self.assertEqual(job["state"], state, job)
        return job

    def trial(self, path, prompt, deadline, budget, **kwargs):
        self.calls.append((prompt, budget.output, kwargs))
        self.release.wait(5)
        line = int(re.search(r"Cite a real integer line from (\d+)", prompt)[1])
        metrics = {
            "status": "ok",
            "tokens": 0 if self.unmetered else 124,
            "httpResponses": 1,
            "turns": 1,
        }
        if len(self.calls) in self.invalid:
            return metrics, None
        return metrics, {
            "line": line,
            "verdict": "clean",
            "findings": [],
            "summary": "mocked behavior",
        }

    def run_job(self, **opts):
        return self.ops.start("run", generation=self.gen, **{"live": True, **opts})

    def test_implicit_local_profile_matches_dashboard_defaults(self):
        self.cfg["profile"] = {"model": "basic"}
        self.config.write_text(json.dumps(self.cfg))
        self.ops.start("refresh")
        self.gen = self.finished()["generation"]
        self.run_job()
        self.assertEqual(self.finished()["attempted"], 1)
        self.assertEqual(self.calls[0][2]["local_port"], 8000)

    def test_preparation_and_audit_are_offline_and_recover_all_six_queues(self):
        self.ops.start("prepare", generation=self.gen)
        self.finished()
        self.assertFalse(self.calls)
        self.invalid.add(1)
        self.run_job(count=30, tokens=200000, recover_output=8192)
        job = self.finished()
        self.assertEqual(job["attempted"], 16)
        self.assertEqual(job["tokens"], 16 * 124)
        self.assertEqual(job["recent"][0]["attempt"], 2)
        self.assertEqual(self.calls[-1][1], 8192)
        self.assertTrue(all(call[2]["local_port"] == 8096 for call in self.calls))
        self.ops.start("audit", generation=self.gen)
        audit = self.finished()["audit"]
        self.assertEqual(len(audit), 6)
        self.assertEqual(sum(item["promptHashesChecked"] for item in audit), 16)
        self.assertEqual(len(self.calls), 16)

    def test_parallel_pause_and_restart_continue_from_persisted_queue(self):
        self.release.clear()
        active = self.run_job(count=10, workers=2, tokens=500000)
        wait_for(lambda: len(self.calls) == 2)
        job = self.job()
        self.assertEqual(len(job["active"]), 2)
        self.assertEqual({a["scope"] for a in job["active"]}, {"links", "source"})
        self.assertTrue(all(a["pass"] == "connected" for a in job["active"]))
        with self.assertRaises(ValueError):
            self.ops.pause("wrong id")
        with self.assertRaises(ValueError):
            self.ops.start("refresh")
        with self.assertRaises(ValueError), self.ops.idle():
            self.fail("busy console allowed a settings change")
        other = Operations(self.db, self.config, trial=self.trial)
        other.start("run", generation=self.gen, live=True)
        wait_for(lambda: other.snapshot()["job"]["finished"])
        self.assertIn("coordinator", other.snapshot()["job"]["error"])
        self.assertEqual(self.ops.pause(active["id"])["state"], "pausing")
        self.release.set()
        paused = self.finished("paused")
        self.assertFalse(paused["active"])
        self.assertEqual(paused["tokens"], 248)
        self.assertEqual(paused["attempted"], 2)
        self.ops = other
        self.run_job(count=20, tokens=500000)
        self.assertEqual(self.finished()["attempted"], 13)
        with closing(connect(self.db)) as conn:
            self.assertEqual(campaign.apply(conn)["states"], {"clean": 15})
        self.assertEqual(len({c[0] for c in self.calls}), 15)

    def test_rate_limit_does_not_delay_completed_results_and_pause_wakes_it(self):
        active = self.run_job(count=3, workers=3, starts_per_minute=1, tokens=500000)
        wait_for(lambda: self.job()["attempted"] == 1)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.job()["active"])
        self.ops.pause(active["id"])
        self.finished("paused")
        self.assertEqual(len(self.calls), 1)
        self.run_job(count=1, workers=2, starts_per_minute=1, tokens=500000)
        self.assertEqual(self.finished()["stop"], "count")
        self.assertEqual(len(self.calls), 2)

    def test_fail_closed_when_usage_unavailable(self):
        self.unmetered = True
        self.run_job(count=4)
        job = self.finished("failed")
        self.assertEqual(job["stop"], "incomplete accounting")
        self.assertFalse(job["recent"][0]["metered"])
        self.assertEqual(len(self.calls), 1)

    def test_validate_live_admission(self):
        for opts in [
            {"workers": 0},
            {"workers": 33},
            {"tokens": 63999},
            {"tokens": 1e9},
            {"seconds": True},
            {"count": 0},
            {"recover_output": 300},
            {"starts_per_minute": -1},
            {"live": 1},
            {"live": False},
            {"hosted": True},
            {"trial": "dangerous"},
        ]:
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                self.run_job(**opts)
        with self.assertRaises(ValueError):
            self.ops.start("run", generation=self.gen)
        with self.ops.idle(), self.assertRaises(ValueError):
            self.run_job()
        self.ops.start("run", live=True, generation="old")
        self.assertIn("generation", self.finished("failed")["error"])
        self.cfg["profile"]["provider"] = "nvidia"
        self.config.write_text(json.dumps(self.cfg))
        self.run_job()
        self.assertIn("refresh", self.finished("failed")["error"])
        self.ops.start("refresh")
        self.gen = self.finished()["generation"]
        self.run_job()
        self.assertIn("local only", self.finished("failed")["error"])
        self.assertFalse(self.calls)
