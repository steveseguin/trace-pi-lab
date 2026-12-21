"""Dashboard data must describe the operator's real ledger, including failed work."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from lab.enterprise import campaign, challenge, insights, sweep
from lab.enterprise.catalog import connect, refresh, rollback
from scripts.transfer_cases import export
from tests.test_probes import services


class InsightsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = connect(self.root / "work.db")
        self.addCleanup(self.db.close)

    def publish(self, model="basic"):
        cfg = export(self.root, services(), "unused")
        cfg["profile"] = {"provider": "local", "port": 8100, "model": model}
        return refresh(self.db, self.root, cfg)["generation"]

    def test_uninitialized_database_and_preparation_do_not_write(self):
        db = self.db
        self.assertIsNone(insights.snapshot(db)["generation"])
        self.assertEqual(insights.records(db)["items"], [])
        gen = self.publish()
        db.execute("pragma query_only=1")
        result = insights.snapshot(db)
        self.assertFalse(any(q["prepared"] for q in result["queues"]))
        self.assertEqual(result["inventory"]["repositories"], 3)
        self.assertEqual(result["generation"], gen)
        self.assertEqual(result["totals"]["assignments"], 0)
        self.assertFalse(db.in_transaction)
        self.assertTrue(insights.REFERENCE["rows"])
        self.assertNotIn("Final.java", json.dumps(result))
        self.assertEqual(result["models"], [])
        self.assertFalse(
            db.execute(
                "select 1 from sqlite_master where name like 'sweep_%'"
            ).fetchone()
        )

    def test_retry_challenge_manual_and_inflight_accounting(self):
        gen = self.publish()
        db = self.db
        plan = sweep.setup(db, gen, links=True)
        a, b = map(dict, sweep.tasks(db, plan, 2, False))
        first = {
            "verdict": "incomplete",
            "validation": "invalid fields",
            "metered": True,
            "metrics": {
                "tokens": 115,
                "seconds": 1.25,
                "status": "ok",
                "resources": {"cpuSeconds": 0.5, "peakPssMiB": 74.2, "peakRssMiB": 91},
            },
        }
        sweep.save(db, a, "discarded prompt", first, begin=True)
        a["tries"] += 1
        findings = [
            {
                "line": a["first"],
                "priority": "P3",
                "title": title,
                "trigger": "valid input",
                "expected": "30",
                "actual": "3",
                "impact": "value",
            }
            for title in ("Incorrect quantity", "Incorrect conversion")
        ]
        result = sweep.validate(
            {
                "verdict": "bug",
                "line": a["first"],
                "summary": "observed",
                "findings": findings,
            },
            a,
        )
        sweep.save(db, a, "p", dict(result, manual=True, metered=False), begin=True)
        checks = [
            {"verdict": "clean", "reason": "converted downstream"},
            {"verdict": "uncertain", "reason": "units unclear"},
        ]
        challenge.save(
            db,
            dict(a, checks=0),
            "counter",
            {
                "verdict": "uncertain",
                "checks": checks,
                "metered": True,
                "metrics": {
                    "tokens": 85,
                    "seconds": 2.75,
                    "resources": {"cpuSeconds": 1.2, "peakPssMiB": 65, "peakRssMiB": 99},
                },
            },
            begin=True,
        )
        sweep.save(db, b, "p", {"verdict": "interrupted", "metered": False}, begin=True)
        # Exercise the same URI and connection type used by monitor.reader.
        reader = sqlite3.connect(
            (self.root / "work.db").as_uri() + "?mode=ro", uri=True
        )
        self.addCleanup(reader.close)
        reader.execute("begin")
        result = insights.snapshot(reader)
        self.assertTrue(reader.in_transaction)
        self.assertEqual(
            result["totals"],
            {
                "assignments": 2,
                "answered": 1,
                "outstanding": 1,
                "attempts": 4,
                "tokens": 200,
                "unmetered": 2,
                "candidates": 2,
                "checks": 1,
                "manual": 1,
            },
        )
        model, operator = result["models"]
        self.assertEqual((model["cpuSeconds"], model["peakPssMiB"]), (1.7, 74.2))
        self.assertEqual(model["peakRssMiB"], 99)
        self.assertIsNone(operator["peakRssMiB"])
        self.assertIsNone(operator["cpuSeconds"])
        self.assertEqual(result["history"][0]["models"], result["models"])
        self.assertEqual(result["history"][0]["answered"], 1)
        self.assertEqual(
            (model["attempts"], model["meanSeconds"], model["candidates"]), (3, 2, 0)
        )
        self.assertEqual(
            (operator["manual"], operator["candidates"], operator["meanSeconds"]),
            (True, 2, None),
        )
        self.assertEqual(
            insights.records(reader, "gaps")["items"][0]["state"], "interrupted"
        )
        page = insights.records(reader)
        self.assertNotIn("discarded prompt", json.dumps(page))
        (row,) = page["items"]
        self.assertEqual(row["scope"], "links")
        self.assertEqual(row["edge"][-3], "receiver/Final.java")
        self.assertEqual(len(row["partnerRevision"]), 40)
        self.assertEqual(row["findings"][1]["title"], "Incorrect conversion")
        self.assertEqual(row["checks"][0]["checks"], checks)
        self.assertTrue(row["attempts"][1]["manual"])
        self.assertEqual(row["attempts"][0]["status"], "invalid fields")
        self.assertEqual(row["attempts"][0]["peakRssMiB"], 91)

    def test_pagination_consistent_with_campaign_and_published_generation(self):
        db = self.db
        gen = self.publish()
        plans = {
            (p, links): sweep.setup(db, gen, links, p)
            for p in sweep.PASSES
            for links in (False, True)
        }
        old_plan = plans["connected", True]
        j = sweep.tasks(db, old_plan, 1, False)[0]
        sweep.save(
            db,
            j,
            "p",
            {"verdict": "uncertain", "metered": True, "metrics": {"tokens": 14}},
            begin=True,
        )
        expected = campaign.status(db, gen, plans)
        result = insights.snapshot(db)
        self.assertEqual(result["totals"]["assignments"], expected["assignments"])
        self.assertEqual(result["totals"]["outstanding"], expected["outstanding"])
        self.assertEqual(result["totals"]["tokens"], expected["totalTokens"])
        self.assertEqual(len(insights.records(db, "activity")["items"]), 1)
        for plan in [None, *plans.values()]:
            ids, cursor = [], 0
            while cursor is not None:
                page = insights.records(db, "gaps", plan, after=cursor, count=2)
                ids.extend((v["plan"], v["job"]) for v in page["items"])
                if page["next"] is not None:
                    self.assertGreater(page["next"], cursor)
                cursor = page["next"]
            self.assertEqual(len(set(ids)), len(ids))
            self.assertEqual(
                set(ids),
                {
                    (p, i)
                    for p, i in db.execute("select plan,job from sweep_jobs")
                    if plan is None or p == plan
                },
            )
        new = self.publish("other")
        active = insights.snapshot(db)
        self.assertEqual(active["generation"], new)
        self.assertEqual(active["totals"]["tokens"], 0)
        self.assertEqual(insights.records(db, "activity")["items"], [])
        self.assertEqual(
            [(x["model"], x["tokens"]) for x in active["history"]],
            [("other", 0), ("basic", 14)],
        )
        self.assertEqual(
            insights.snapshot(db, generation=gen)["totals"], result["totals"]
        )
        self.assertEqual(
            len(insights.records(db, "activity", generation=gen)["items"]), 1
        )
        self.assertRaises(ValueError, insights.records, db, plan=old_plan)
        rollback(db, gen)
        self.assertEqual(insights.snapshot(db)["totals"], result["totals"])

    def test_monitor_poll_holds_one_snapshot_during_worker_commits(self):
        gen = self.publish()
        plan = sweep.setup(self.db, gen)
        job = sweep.tasks(self.db, plan, 1, False)[0]
        reader = sqlite3.connect(
            (self.root / "work.db").as_uri() + "?mode=ro", uri=True
        )
        self.addCleanup(reader.close)
        reader.execute("begin")
        before = insights.snapshot(reader)
        sweep.save(self.db, job, "test", {"verdict": "interrupted"}, begin=True)
        self.assertEqual(insights.snapshot(reader), before)
        reader.rollback()
        active = insights.snapshot(reader)["totals"]
        self.assertEqual((active["answered"], active["unmetered"]), (0, 1))
        sweep.save(
            self.db,
            job,
            "test",
            {"verdict": "clean", "metered": True, "metrics": {"tokens": 94}},
        )
        done = insights.snapshot(reader)["totals"]
        self.assertEqual(
            (done["answered"], done["attempts"], done["unmetered"]), (1, 1, 0)
        )
        self.assertEqual(done["tokens"], 94)

    def test_bad_filters(self):
        for opts in (
            {"generation": "missing"},
            {"kind": "bogus"},
            {"plan": "missing"},
            {"count": 0},
            {"count": 101},
            {"after": True},
            {"after": -1},
            {"after": 2**54},
        ):
            with self.assertRaises(ValueError):
                insights.records(self.db, **opts)

    def test_reference_matches_experiment(self):
        study = json.loads(
            (
                Path(__file__).resolve().parents[1] / insights.REFERENCE["source"]
            ).read_text()
        )
        models = {v["model"]: v for v in study["models"].values()}
        for row in insights.REFERENCE["rows"]:
            trial = models[row["model"]]["direct"]
            data = trial["assembled"] if "assembled" in trial else trial["test"]
            self.assertEqual(len(data["cases"]), 8)
            self.assertEqual(sum(c["fault"] for c in data["cases"]), 4)
            self.assertEqual(data["outcomes"]["witness"], row["hits"])
            self.assertEqual(data["outcomes"]["correctClean"], row["controls"])
            self.assertEqual(data["tokens"], row["tokens"])
            self.assertEqual(data["medianSeconds"], row["medianSeconds"])
