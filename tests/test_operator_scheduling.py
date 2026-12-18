"""Exercise dashboard admission limits with a real queue and synthetic replies."""

import json
import re
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from lab.enterprise import campaign, sweep
from lab.enterprise.catalog import connect
from lab.enterprise.operations import Operations
from tests.test_operations import wait_for


class OperatorSchedulingTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = root / "trace.sqlite"
        self.config = root / "config.json"
        example = Path(__file__).resolve().parents[1] / "examples/enterprise"
        inventory = json.loads((example / "inventory.json").read_text())
        inventory.update(
            root=str(example), profile={"provider": "local", "model": "test"}
        )
        self.config.write_text(json.dumps(inventory))
        self.ops = Operations(self.db, self.config, trial=self.trial)
        self.ops.start("refresh")
        self.gen = self.finished()["generation"]

    def job(self):
        return self.ops.snapshot()["job"]

    def finished(self, state="done"):
        wait_for(lambda: self.job()["finished"])
        job = self.job()
        self.assertEqual(job["state"], state, job)
        return job

    def start(self, **limits):
        return self.ops.start("run", generation=self.gen, live=True, **limits)

    def status(self):
        with closing(connect(self.db)) as db:
            return campaign.apply(db)

    def trial(self, path, prompt, deadline, budget, **options):
        return {"status": "ok", "httpResponses": 1, "turns": 1, "tokens": 150}, {
            "line": int(re.search(r"Cite a real integer line from (\d+)", prompt)[1]),
            "verdict": "clean",
            "summary": "Synthetic response",
            "findings": [],
        }

    def test_one_default_assignment_finishes_at_count(self):
        self.start()
        job = self.finished()
        self.assertEqual((job["attempted"], job["stop"]), (1, "count"))

    def test_short_deadline_caps_wait_for_next_start(self):
        # The first start needs no delay. The next one would take a full minute.
        self.start(count=3, tokens=192000, workers=3, seconds=1, starts_per_minute=1)
        job = self.finished()
        self.assertEqual(job["stop"], "deadline")
        self.assertEqual(job["attempted"], 1)
        self.assertGreaterEqual(job["finished"] - job["started"], 0.95)
        self.assertEqual(self.status()["states"], {"clean": 1, "pending": 8})

    def test_last_initial_call_and_recovery_share_rate_and_token_limits(self):
        self.start(count=8, tokens=128000)
        self.assertEqual(self.finished()["attempted"], 8)
        deadlines = []

        def truncated(path, prompt, deadline, budget, **options):
            deadlines.append(deadline)
            metrics, answer = self.trial(path, prompt, deadline, budget, **options)
            if budget.output == 4096:
                return dict(metrics, status="length"), None
            return metrics, answer

        self.ops.trial = truncated
        self.start(count=2, starts_per_minute=300, tokens=64150, recover_output=8192)
        job = self.finished()
        self.assertEqual(job["attempted"], 2)
        self.assertEqual(job["tokens"], 300)
        self.assertEqual(deadlines[0], deadlines[1])
        retry, initial = job["recent"]
        self.assertEqual((initial["attempt"], retry["attempt"]), (1, 2))
        self.assertEqual(retry["verdict"], "clean")
        self.assertGreaterEqual(retry["started"] - initial["started"], 0.19)
        self.assertEqual(self.status()["states"], {"clean": 9})

    def test_reported_use_leaves_one_token_too_few_for_next_reservation(self):
        self.start(count=9, workers=4, tokens=64299)
        job = self.finished()
        self.assertEqual(job["stop"], "budget")
        self.assertEqual(job["attempted"], 2)
        self.assertEqual(job["tokens"], 300)
        self.assertEqual(self.status()["states"], {"clean": 2, "pending": 7})

    def test_pause_during_prompt_preparation_leaves_job_unclaimed(self):
        preparing = threading.Event()
        release = threading.Event()
        render = sweep.render

        def blocked(*args, **kwargs):
            preparing.set()
            release.wait(5)
            return render(*args, **kwargs)

        with patch.object(sweep, "render", blocked):
            current = self.start()
            try:
                self.assertTrue(preparing.wait(5))
                self.ops.pause(current["id"])
            finally:
                release.set()
            self.assertEqual(self.finished("paused")["attempted"], 0)
        self.assertEqual(self.status()["states"], {"pending": 9})
        self.ops = Operations(self.db, self.config, trial=self.trial)
        self.assertIsNone(self.job())
        self.start()
        self.assertEqual(self.finished()["attempted"], 1)
        self.assertEqual(self.status()["states"], {"clean": 1, "pending": 8})

    def test_missing_usage_drains_peer_and_restart_skips_unmetered_attempt(self):
        release = threading.Event()
        started = threading.Barrier(2)

        def pair(*args, **kwargs):
            metrics, answer = self.trial(*args, **kwargs)
            if started.wait(5) == 0:
                return dict(metrics, tokens=0), None
            release.wait(5)
            return metrics, answer

        self.ops.trial = pair
        self.start(count=9, workers=2, tokens=500000, recover_output=8192)
        try:
            wait_for(lambda: self.job()["attempted"] == 1)
            self.assertEqual(len(self.job()["active"]), 1)
        finally:
            release.set()
        job = self.finished("failed")
        self.assertEqual(job["stop"], "incomplete accounting")
        self.assertEqual(job["attempted"], 2)
        self.assertEqual(job["tokens"], 150)
        self.ops = Operations(self.db, self.config, trial=self.trial)
        self.start(count=20, tokens=500000, recover_output=8192)
        self.assertEqual(self.finished()["attempted"], 7)
        report = self.status()
        self.assertEqual(report["states"], {"clean": 8, "incomplete": 1})
        self.assertEqual(report["unmeteredOrInFlight"], 1)

    def test_pause_while_waiting_for_database_claim(self):
        preparing = threading.Event()
        writer_ready = threading.Event()
        claiming = threading.Event()
        render = sweep.render

        def blocked(db, *args, **kwargs):
            prompt = render(db, *args, **kwargs)
            preparing.set()
            writer_ready.wait(5)
            db.set_trace_callback(
                lambda sql: claiming.set() if sql.upper().startswith("BEGIN") else None
            )
            return prompt

        with (
            closing(connect(self.db)) as writer,
            patch.object(sweep, "render", blocked),
        ):
            current = self.start()
            try:
                self.assertTrue(preparing.wait(5))
                writer.execute("begin immediate")
                writer_ready.set()
                self.assertTrue(claiming.wait(5))
                self.ops.pause(current["id"])
            finally:
                writer_ready.set()
                writer.rollback()
            self.assertEqual(self.finished("paused")["attempted"], 0)
        self.assertEqual(self.status()["states"], {"pending": 9})

    def test_finished_unmetered_worker_stops_admissions_during_render(self):
        rendering = threading.Event()
        done = threading.Event()
        render = sweep.render

        class Pool(sweep.ThreadPoolExecutor):
            def submit(self, *args, **kwargs):
                future = super().submit(*args, **kwargs)
                future.add_done_callback(lambda _: done.set())
                return future

        def unmetered(*args, **kwargs):
            rendering.wait(5)
            metrics, _ = self.trial(*args, **kwargs)
            return dict(metrics, tokens=0), None

        def delayed(db, gen, row):
            if row["hi"] == 0:
                rendering.set()
                self.assertTrue(done.wait(5))
            return render(db, gen, row)

        self.ops.trial = unmetered
        with (
            patch.object(sweep, "ThreadPoolExecutor", Pool),
            patch.object(sweep, "render", delayed),
        ):
            self.start(count=2, workers=2, tokens=128000)
            self.assertEqual(self.finished("failed")["attempted"], 1)
        self.assertEqual(self.status()["states"], {"incomplete": 1, "pending": 8})

    def test_prompt_error_preserves_calls_already_in_flight(self):
        failed = threading.Event()
        render = sweep.render

        def delayed(*args, **kwargs):
            failed.wait(5)
            return self.trial(*args, **kwargs)

        def broken(db, gen, row):
            if row["hi"] == 0:
                failed.set()
                raise ValueError("cannot prepare link")
            return render(db, gen, row)

        self.ops.trial = delayed
        with patch.object(sweep, "render", broken):
            self.start(count=2, workers=2, tokens=128000)
            job = self.finished("failed")
        self.assertEqual(job["error"], "cannot prepare link")
        self.assertEqual((job["attempted"], job["tokens"]), (1, 150))
        self.assertEqual(self.status()["states"], {"clean": 1, "pending": 8})

    def test_cli_manual_collection_excludes_active_live_workers(self):
        release = threading.Event()

        def delayed(*args, **kwargs):
            release.wait(5)
            return self.trial(*args, **kwargs)

        self.ops.trial = delayed
        folder = self.config.parent / "manual"
        with closing(connect(self.db)) as db:
            plan = sweep.plan_id(self.gen, False, "connected")
            sweep.export_batch(db, self.gen, plan, folder, 2, False)
            prompt = (folder / "2.txt").read_text()
            _, answer = self.trial(None, prompt, None, None)
            (folder / "2.json").write_text(json.dumps(answer))
            self.start()
            try:
                wait_for(lambda: self.job()["active"])
                with self.assertRaisesRegex(ValueError, "coordinator"):
                    sweep.collect(db, self.gen, plan, folder)
                with self.assertRaisesRegex(ValueError, "coordinator"):
                    sweep.export_batch(db, self.gen, plan, folder / "retry", 2, True)
            finally:
                release.set()
                self.finished()
            self.assertEqual(sweep.collect(db, self.gen, plan, folder)["received"], 1)
        self.assertEqual(self.status()["states"], {"clean": 2, "pending": 7})
