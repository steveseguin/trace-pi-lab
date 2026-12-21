"""Bounded automatic checks, independent grades and worker attribution."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lab import engine
from lab.enterprise import (
    campaign,
    catalog,
    challenge,
    decisions,
    direct,
    insights,
    score_exchange,
    sweep,
)
from scripts.transfer_cases import export

MINI = "gpt-4o-mini-2024-07-18"
LUNA = "gpt-6-luna"


class CampaignCheckTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = catalog.connect(":memory:")
        self.addCleanup(self.db.close)
        cfg = export(
            root,
            {"one/unit.js": "const a = 7;", "two/unit.js": "const b = 9;"},
            "sample",
        )
        cfg["profile"] = {"provider": "openai", "model": MINI, "effort": "default"}
        self.gen = catalog.refresh(self.db, root, cfg)["generation"]
        self.plan = sweep.plan_id(self.gen, False, "connected")
        self.sent = []
        self.kw = {
            "live": True,
            "workers": 1,
            "hosted": True,
            "review_pass": "connected",
            "count": 4,
            "check_count": 2,
            "trial": self.trial,
        }
        self.fail_check = False

    def trial(self, work, prompt, deadline, budget, **options):
        check = prompt.startswith("Countercheck each")
        self.sent.append((check, options["model"], options["luna_effort"]))
        metrics = {
            "tokens": 100,
            "inputTokens": 80,
            "outputTokens": 20,
            "cached": 0,
            "cacheWriteTokens": 0,
            "turns": 1,
            "httpResponses": 1,
            "status": "ok",
            "seconds": 2,
        }
        if check:
            if self.fail_check:
                raise TimeoutError
            return metrics, {
                "verdict": "clean",
                "checks": [{"verdict": "clean", "reason": "Guard applies."}],
            }
        return metrics, {
            "verdict": "bug",
            "summary": "test",
            "line": 1,
            "findings": [
                {
                    "title": "Wrong value",
                    "trigger": "legal input",
                    "expected": "7",
                    "actual": "8",
                    "impact": "wrong result",
                    "line": 1,
                    "priority": "P2",
                }
            ],
        }

    def run_batch(self, **opts):
        return campaign.apply(self.db, **(self.kw | opts))

    def test_shared_limits_resume_and_no_automatic_decisions(self):
        dry = self.run_batch(live=False)
        self.assertEqual(
            (dry["assignments"], len(dry["queues"]), self.sent), (2, 2, [])
        )
        one = self.run_batch(count=3, check_count=1)
        self.assertEqual(
            (one["batch"]["attempted"], one["batch"]["checks"], one["unchecked"]),
            (3, 1, 1),
        )
        two = self.run_batch(count=1, check_count=1)
        self.assertEqual(
            (two["batch"]["attempted"], two["batch"]["checks"], two["unchecked"]),
            (1, 1, 0),
        )
        self.assertEqual(self.run_batch()["batch"]["attempted"], 0)
        self.assertEqual(two["totalTokens"], 400)
        self.assertEqual(two["states"], {"bug": 2})
        self.assertEqual(challenge.audit(self.db, self.gen, self.plan), 2)
        self.assertEqual(
            sweep.audit(self.db, self.gen, self.plan)["promptHashesChecked"], 2
        )
        data = insights.snapshot(self.db)
        self.assertEqual(data["scorecard"][0]["open"], 2)
        self.assertEqual(data["workerScorecard"][0]["checkRejects"], 2)
        self.assertEqual(
            len(insights.records(self.db, "rejected", by="pi-check")["items"]), 2
        )
        self.assertEqual(insights.records(self.db, "supported")["items"], [])
        self.assertEqual(insights.records(self.db, "unchecked")["items"], [])

    def test_backlog_prioritized_and_token_cap_shared(self):
        first = self.run_batch(tokens=64000)
        self.assertEqual(first["batch"]["stop"], "budget")
        self.assertEqual(first["unchecked"], 1)
        second = self.run_batch(count=2, check_count=1)
        self.assertEqual([x[0] for x in self.sent], [False, True, False])
        self.assertEqual(second["unchecked"], 1)
        self.assertEqual(second["batch"]["tokens"], 200)

    def test_check_limit_does_not_mask_spent_budget(self):
        self.run_batch(count=1, check_count=0)
        result = self.run_batch(tokens=64000, check_count=1)
        self.assertEqual(result["batch"]["stop"], "budget")
        self.assertEqual(result["batch"]["checks"], 1)
        self.assertEqual(result["states"]["pending"], 1)

    def test_two_checkers_on_one_worker_and_latest_vote(self):
        self.run_batch(count=3, check_count=1, check_model=LUNA, check_effort="low")
        self.run_batch(count=1, check_count=1)

        def jobs(**kwargs):
            page = insights.records(self.db, "rejected", **kwargs)
            return [row["job"] for row in page["items"]]

        self.assertEqual(jobs(by="pi-check", checker=LUNA, effort="low"), [1])
        self.assertEqual(jobs(by="pi-check", checker=LUNA, effort="high"), [])
        self.assertEqual(jobs(by="pi-check", checker=MINI, effort="default"), [2])
        self.assertEqual(jobs(by="pi"), [1, 2])
        # A previous incomplete Pi attempt cannot take credit for a direct retry.
        with self.db:
            self.db.execute("""insert into sweep_checks
                select plan,job,2,prompt,json_set(result,'$.metrics.worker','direct')
                from sweep_checks where job=1""")
            self.db.execute("""update sweep_checks set result='{"verdict":"incomplete"}'
                where job=1 and attempt=1""")
        self.assertEqual(jobs(by="pi-check"), [2])
        self.assertEqual(jobs(by="direct-check"), [1])

    def test_reviewer_and_discovery_credit_stay_separate(self):
        self.run_batch(check_model=LUNA, check_effort="low")
        self.assertEqual(
            self.sent, [(False, MINI, "default")] * 2 + [(True, LUNA, "low")] * 2
        )
        for j in (1, 2):
            decisions.save(
                self.db,
                generation=self.gen,
                plan=self.plan,
                job=j,
                attempt=1,
                claim=0,
                version=0,
                status="confirmed" if j == 1 else "dismissed",
                note="Reproduced",
            )
        result = insights.snapshot(self.db)
        models = {m["model"]: m for m in result["workerScorecard"]}
        self.assertEqual((models[MINI]["confirmed"], models[MINI]["dismissed"]), (1, 1))
        self.assertEqual((models[LUNA]["confirmed"], models[LUNA]["checks"]), (0, 2))
        self.assertEqual(
            (models[LUNA]["rejectedConfirmed"], models[LUNA]["rejectedDismissed"]),
            (1, 1),
        )
        self.assertEqual(models[LUNA]["estimatedNanoUsd"], 2 * (80 * 100 + 20 * 500))
        row = insights.records(self.db, "confirmed")["items"][0]
        self.assertEqual(row["checks"][0]["model"], LUNA)
        self.assertEqual(row["attempts"][0]["model"], MINI)
        decisions.save(
            self.db,
            generation=self.gen,
            plan=self.plan,
            job=1,
            attempt=1,
            claim=0,
            version=1,
            status="open",
            note="",
        )
        self.assertEqual(
            sum(
                m["rejectedConfirmed"]
                for m in insights.snapshot(self.db)["workerScorecard"]
            ),
            0,
        )
        shared = score_exchange.export(self.db)
        self.assertEqual(len(shared["rows"]), 2)
        self.assertNotIn("rejectedConfirmed", json.dumps(shared))

    def test_skip_manual_and_decided_claims(self):
        self.run_batch(check_count=0)
        decisions.save(
            self.db,
            generation=self.gen,
            plan=self.plan,
            job=1,
            attempt=1,
            claim=0,
            version=0,
            status="dismissed",
            note="Control",
        )
        with self.db:
            self.db.execute(
                "update sweep_results set result=json_set(result,'$.manual',1) where job=2"
            )
        self.assertEqual(self.run_batch()["batch"]["attempted"], 0)
        self.assertEqual(len(self.sent), 2)

    def test_no_second_charge_after_interruption(self):
        self.fail_check = True
        failed = self.run_batch(check_model=LUNA, check_effort="low")
        self.assertEqual(failed["batch"]["stop"], "incomplete accounting")
        self.assertEqual(failed["unchecked"], 1)
        self.assertEqual(len(insights.records(self.db, "undecided")["items"]), 1)
        self.fail_check = False
        self.assertEqual(self.run_batch()["batch"]["attempted"], 1)
        self.assertEqual(self.run_batch()["batch"]["attempted"], 0)
        self.assertEqual(
            sum(
                m["checkIncomplete"]
                for m in insights.snapshot(self.db)["workerScorecard"]
            ),
            1,
        )

    def test_direct_check_preserves_worker_through_failure(self):
        with (
            patch.object(engine, "openai_key", return_value="dummy"),
            patch.object(direct, "exchange", side_effect=RuntimeError),
        ):
            self.run_batch(check_worker="direct")
        data = insights.snapshot(self.db)
        self.assertEqual(len(data["scorecard"]), 1)
        self.assertEqual(data["scorecard"][0]["inventories"], 1)
        self.assertEqual(data["scorecard"][0]["attempts"], 3)
        self.assertEqual(
            {r["worker"] for r in data["workerScorecard"]}, {"pi", "direct"}
        )
        self.assertEqual(
            len(insights.records(self.db, "undecided", by="direct-check")["items"]), 1
        )
        self.assertEqual(
            len(insights.records(self.db, "findings", by="direct")["items"]), 0
        )
        self.assertEqual(score_exchange.export(self.db)["rows"][0]["inventories"], 1)

    def test_invalid_combinations_fail_before_billing(self):
        for cfg in (
            {"check_count": 5},
            {"check_count": -1},
            {"check_model": LUNA},
            {"check_worker": "local"},
            {"check_effort": "low"},
            {"check_model": "other"},
            {"check_count": 0, "check_worker": "pi"},
            {"hosted": False, "check_model": LUNA, "check_effort": "low"},
        ):
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                self.run_batch(**cfg)
        self.assertEqual(self.sent, [])
        with (
            patch.object(engine, "openai_key", side_effect=ValueError("key missing")),
            self.assertRaisesRegex(ValueError, "key missing"),
        ):
            self.run_batch(check_worker="direct")
        self.assertEqual(self.sent, [])
