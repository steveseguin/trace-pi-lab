"""Offline regression checks against a synthetic checkout and an in-memory queue."""

import json
import sqlite3
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from dashboard import reviewer
from dashboard.jobs import Queue
from dashboard.server import create_app
from tests.project import SyntheticProject


def sample_finding(f, priority):
    return {
        "priority": priority,
        "title": "Test finding",
        "trigger": "Ordinary order",
        "behavior": "Example expected and observed behavior",
        "impact": "Test rationale",
        "test": "Create an order",
        "evidence": [{"path": f["path"], "line": f["start"]}],
    }


def wait_for(check):
    deadline = time.monotonic() + 3
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("Timed out waiting for queue")
        time.sleep(0.02)


class DashboardTest(SyntheticProject):
    def setUp(self):
        self.enterContext(patch("dashboard.server.configured", return_value=False))

        def run(idx, i, model, stop, notify):
            notify("trace", "test")
            return self.review(idx.functions[i], stop)

        with patch("dashboard.server.subprocess.check_output", return_value="fixture-revision"):
            self.app = create_app(":memory:", self.index, run)
        self.client = self.app.test_client()
        self.queue = self.app.extensions["queue"]
        self.review = lambda f, stop: {"trace": "test trace", "summary": "test coverage", "findings": []}
        self.headers = {
            "Origin": "http://localhost",
            "X-Review-UI": "1",
            "X-Snapshot": self.index.digest,
        }

    def tearDown(self):
        self.queue.pause()
        self.queue.stop.set()
        wait_for(lambda: self.queue.current is None)
        self.queue.db.close()

    def post(self, action, **body):
        return self.client.post("/api/" + action, json=body, headers=self.headers)

    def test_cross_service_navigation(self):
        context = self.client.get("/api/function/" + str(self.f["id"]), headers=self.headers).get_json()
        self.assertIn(self.f["name"], context["source"])
        self.assertTrue(context["callers"])
        self.assertTrue(
            any(self.index.functions[l["id"]]["cluster"] != self.f["cluster"] for l in context["calls"])
        )
        self.assertTrue(context["similar"])
        self.assertNotIn("ts-ui-test", self.index.clusters)
        self.assertFalse(any("/src/test/" in p for p in self.index.files))

    def test_lan_controls(self):
        self.assertEqual(
            self.client.get("/api/index", environ_base={"REMOTE_ADDR": "8.8.8.8"}).status_code, 403
        )
        self.assertEqual(self.client.post("/api/queue", json={}).status_code, 403)
        self.assertEqual(self.post("queue", fid=True).status_code, 400)
        self.assertEqual(self.post("queue", count=5, fid=0).status_code, 400)
        self.assertEqual(self.post("queue", model="unavailable").status_code, 400)
        self.assertEqual(
            self.client.get(
                "/api/source?path=private/reviews.sqlite3", headers=self.headers
            ).status_code,
            404,
        )
        self.headers["X-Snapshot"] = "old"
        self.assertEqual(self.post("queue").status_code, 409)

    def test_reads_belong_to_one_index(self):
        self.post("queue", fid=0)
        for url in [
            "/api/function/0",
            "/api/source?path=" + self.f["path"],
            "/api/job/1",
            "/api/status?version=0",
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, headers=self.headers).status_code, 200)
                for headers in ({}, {"X-Snapshot": "previous"}):
                    res = self.client.get(url, headers=headers)
                    self.assertEqual(res.status_code, 409)
                    self.assertEqual(res.get_json()["code"], "index_changed")
        for version in (0, self.queue.version):
            status = self.client.get(f"/api/status?version={version}", headers=self.headers).get_json()
            self.assertEqual(status["digest"], self.index.digest)
        self.headers["X-Review-Inputs"] = "previous-config"
        self.assertEqual(self.post("queue", fid=1).status_code, 409)
        self.assertEqual(self.client.get("/api/job/1", headers=self.headers).status_code, 409)

    def test_legacy_reports_keep_unknown_revision_and_do_not_count_as_current(self):
        with tempfile.TemporaryDirectory() as work:
            db = Path(work) / "history.db"
            connection = sqlite3.connect(db)
            with connection:
                connection.execute("""CREATE TABLE jobs (
                    id INTEGER PRIMARY KEY, snapshot TEXT, fid INTEGER, model TEXT, state TEXT,
                    created INTEGER, started INTEGER, finished INTEGER, activity TEXT DEFAULT '[]',
                    result TEXT DEFAULT '{}', error TEXT DEFAULT '')""")
                connection.execute(
                    """INSERT INTO jobs(snapshot,fid,model,state,result)
                    VALUES(?,0,?,'done',?)""",
                    (self.index.digest, pi.DEFAULT, json.dumps({"summary": "legacy", "findings": []})),
                )
            connection.close()
            for _ in range(2):
                queue = Queue(db, self.index, revision="new")
                try:
                    report = queue.detail(1)
                    self.assertIsNone(report["revision"])
                    self.assertIsNone(report["input_digest"])
                    self.assertEqual(report["summary"], "legacy")
                    self.assertTrue(queue.snapshot()["jobs"][0]["previousInputs"])
                    with patch("dashboard.jobs.secrets.choice", side_effect=lambda seq: seq[0]):
                        self.assertEqual(queue.random(pi.DEFAULT), 0)
                finally:
                    queue.db.close()

    def test_no_models_disables_start_without_consuming_job(self):
        self.post("queue", fid=0)
        with (
            patch("dashboard.server.models", return_value=[]),
            patch("dashboard.reviewer.configured", return_value=True),
        ):
            self.assertEqual(self.post("start").status_code, 400)
            self.assertEqual(self.queue.detail(1)["state"], "queued")

    @patch("dashboard.reviewer.configured", return_value=True)
    def test_stale_queue_only_cannot_join_another_clients_run(self, _):
        started, finish = threading.Event(), threading.Event()
        calls = []

        def review(f, stop):
            calls.append(f["id"])
            started.set()
            finish.wait(3)
            return {"summary": "finished", "trace": "sample", "findings": []}

        self.review = review
        other = self.app.test_client()
        res = other.post("/api/queue", json={"fid": 0, "intent": "start"}, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(started.wait(1))
        try:
            for body in ({"fid": 1, "intent": "hold"}, {"fid": 1}):
                result = self.post("queue", **body)
                self.assertEqual(result.status_code, 409)
                self.assertEqual(result.get_json()["code"], "queue_changed")
            self.assertEqual(len(self.queue.snapshot()["jobs"]), 1)
            self.assertEqual(self.post("queue", fid=2, intent="join").status_code, 200)
        finally:
            finish.set()
        wait_for(lambda: not self.queue.running)
        self.assertEqual(calls, [0, 2])
        self.assertEqual(self.post("queue", fid=1, intent="join").status_code, 409)
        self.assertEqual(self.post("queue", fid=1, intent="hold").status_code, 200)
        self.assertEqual(self.queue.snapshot()["jobs"][0]["state"], "queued")
        self.assertEqual(self.post("queue", fid=3, intent="invalid").status_code, 400)

    @patch("dashboard.reviewer.configured", return_value=True)
    def test_missing_checkout_pauses_and_releases_worker(self, _):
        normal = self.queue.runner
        self.queue.runner = reviewer.review
        self.post("queue", fid=0)
        self.post("queue", fid=1)
        with (
            patch.object(pi, "REPO", self.index.repo / "missing"),
            patch.object(pi, "load_key", return_value="offline-placeholder"),
            patch("dashboard.reviewer.subprocess.Popen") as launch,
        ):
            self.post("start")
            wait_for(lambda: not self.queue.running)
            launch.assert_not_called()
        self.assertIsNone(self.queue.current)
        jobs = self.queue.snapshot()["jobs"]
        self.assertEqual([j["state"] for j in jobs], ["queued", "failed"])
        self.assertIn("Checkout missing", jobs[1]["error"])
        self.queue.runner = normal
        self.post("start")
        wait_for(lambda: not self.queue.running)
        self.assertEqual(self.queue.snapshot()["jobs"][0]["state"], "done")

    @patch("dashboard.reviewer.configured", return_value=True)
    def test_unexpected_cli_exit_also_releases_worker(self, _):
        def exit_early(*args):
            raise SystemExit(1)

        self.queue.runner = exit_early
        self.post("queue", fid=0, intent="start")
        wait_for(lambda: not self.queue.running)
        self.assertIsNone(self.queue.current)
        self.assertEqual(self.queue.snapshot()["jobs"][0]["state"], "failed")

    def test_random_cluster_then_function(self):
        with patch("dashboard.jobs.secrets.choice", side_effect=lambda seq: seq[-1]) as choose:
            fid = self.post("random").get_json()["fid"]
            self.assertEqual(len(choose.call_args_list[0].args[0]), len(self.index.clusters))
            self.assertEqual(
                choose.call_args_list[1].args[0], list(self.index.clusters.values())[-1]["ids"]
            )
            self.assertEqual(self.post("queue", fid=fid).status_code, 200)
            self.assertNotEqual(self.post("random").get_json()["fid"], fid)
            self.assertEqual(self.post("queue", fid=fid).status_code, 400)
        self.assertEqual(self.post("queue", count=25).status_code, 200)
        self.assertEqual(len({j["fid"] for j in self.queue.snapshot()["jobs"]}), 26)
        with patch.object(reviewer, "configured", return_value=False):
            self.assertEqual(self.post("start").status_code, 400)
        self.assertTrue(all(j["state"] == "queued" for j in self.queue.snapshot()["jobs"]))

    def test_review_validation(self):
        report = {
            "summary": "Test coverage",
            "findings": [sample_finding(self.f, p) for p in ("P3", "P1", "P4", "P2")],
        }
        checked = reviewer.parse_report(json.dumps(report), self.index)
        self.assertEqual([v["priority"] for v in checked["findings"]], ["P1", "P2", "P3", "P4"])
        for field, bad in [
            ("priority", "P5"),
            ("impact", ""),
            ("evidence", []),
            ("evidence", [{"path": self.f["path"], "line": 0}]),
            ("evidence", [{"path": "/other", "line": 1}]),
        ]:
            broken = dict(report["findings"][0], **{field: bad})
            with self.assertRaises(reviewer.ReviewError):
                reviewer.parse_report(json.dumps({"summary": "test", "findings": [broken]}), self.index)

    @patch("dashboard.reviewer.configured", return_value=True)
    def test_clean_review_and_report(self, _):
        self.post("queue", fid=0)
        self.post("start")
        wait_for(lambda: not self.queue.running)
        j = self.client.get("/api/status").get_json()["jobs"][0]
        self.assertEqual((j["state"], j["findings"]), ("done", []))
        self.assertEqual(
            self.client.get("/api/job/1", headers=self.headers).get_json()["trace"], "test trace"
        )
        with patch("dashboard.jobs.secrets.choice", side_effect=lambda seq: seq[0]):
            self.assertNotEqual(self.queue.random(pi.DEFAULT), 0)
            self.assertEqual(self.queue.random("another"), 0)

    @patch("dashboard.reviewer.configured", return_value=True)
    def test_cancel_pause_failure(self, _):
        entered = threading.Event()

        def wait(f, stop):
            entered.set()
            stop.wait(2)
            return {"summary": "discarded", "findings": []}

        self.review = wait
        self.post("queue", fid=2)
        self.post("queue", fid=3)
        self.post("queue", fid=4)
        self.post("start")
        self.assertTrue(entered.wait(2))
        self.post("pause")
        self.assertEqual(self.post("cancel", id=1).status_code, 200)
        wait_for(lambda: self.queue.current is None)

        def fail(f, stop):
            raise reviewer.ReviewError("Invalid report")

        self.review = fail
        self.post("start")
        wait_for(lambda: not self.queue.running)
        self.assertEqual(
            [j["state"] for j in self.queue.snapshot()["jobs"]], ["queued", "failed", "cancelled"]
        )
        self.assertNotIn("summary", self.queue.detail(1))
        self.assertEqual(self.post("cancel", id=3).status_code, 200)

    @patch("dashboard.server.subprocess.run")
    def test_probe_requires_setup_and_omits_source(self, run):
        with patch("dashboard.server.configured", return_value=False):
            self.assertEqual(self.post("probe").status_code, 400)
        run.assert_not_called()
        with patch("dashboard.server.configured", return_value=True):
            run.return_value.returncode = 0
            self.assertTrue(self.post("probe").get_json()["ok"])
            self.assertEqual(run.call_args.args[0][1:], ["test", "--model", pi.DEFAULT])
            self.assertEqual(run.call_args.kwargs["stdout"], subprocess.DEVNULL)
            self.assertEqual(run.call_args.kwargs["stderr"], subprocess.DEVNULL)

    @patch("dashboard.server.configured", return_value=True)
    @patch("dashboard.server.subprocess.run")
    def test_probe_errors_remain_distinct_and_safe(self, run, _):
        run.return_value.stderr = b"private provider text"
        for code in (20, 24, 25, 26, 28, 99):
            run.return_value.returncode = code
            response = self.post("probe")
            self.assertEqual(response.status_code, 504 if code == 26 else 502)
            self.assertEqual(
                response.get_json()["error"], pi.PROBE_ERRORS.get(code, pi.PROBE_ERRORS[29])
            )
        run.side_effect = subprocess.TimeoutExpired("test", pi.PROBE_TIMEOUT + 5)
        self.assertEqual(self.post("probe").status_code, 504)
        self.assertEqual(self.queue.snapshot()["jobs"], [])

    @patch("dashboard.reviewer.configured", return_value=True)
    def test_files_opened_are_distinct_from_reviews(self, _):
        ready = threading.Event()

        def observe(idx, i, model, stop, notify):
            notify("read", self.f["path"])
            notify("read", self.f["path"])
            notify("grep", "All projects")
            ready.set()
            stop.wait(2)
            return {"summary": "Sample", "findings": []}

        self.queue.runner = observe
        self.post("queue", fid=0)
        self.post("start")
        self.assertTrue(ready.wait(2))
        jobs = self.queue.snapshot()["jobs"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["opened"], [self.f["path"]])
        self.assertEqual(jobs[0]["state"], "running")
        self.post("cancel", id=1)
