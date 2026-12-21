"""Cumulative model scores use independent labels and avoid inferred pricing."""

import tempfile
import unittest
from pathlib import Path

from lab import engine
from lab.enterprise import catalog, decisions, insights, pricing, sweep, challenge
from scripts.transfer_cases import export


class ScorecardTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = catalog.connect(":memory:")
        self.addCleanup(self.db.close)

    def publish(
        self, model="gpt-6-luna", effort="low", tag="first", body="const n = 4;"
    ):
        cfg = export(self.root, {"example/sample.js": body}, tag)
        cfg["environment"] = tag
        cfg["profile"] = {"provider": "openai", "model": model, "effort": effort}
        gen = catalog.refresh(self.db, self.root, cfg)["generation"]
        plan = sweep.setup(self.db, gen)
        return dict(generation=gen, plan=plan, job=1, attempt=1, version=0)

    def save(
        self, ref, state, *, prompt="matching", n=1, seconds=1, metered=True, **metrics
    ):
        job = sweep.tasks(self.db, ref["plan"], 1, False)[0]
        sweep.save(
            self.db,
            job,
            prompt,
            {
                "verdict": state,
                "metered": metered,
                "metrics": {
                    "inputTokens": 60,
                    "cached": 8,
                    "cacheWriteTokens": 2,
                    "outputTokens": 30,
                    "tokens": 100,
                    "reasoningTokens": 8,
                    "seconds": seconds,
                    **metrics,
                },
                "findings": [{"line": 1}] * n if state == "bug" else [],
            },
            begin=True,
        )
        return dict(job)

    def scores(self):
        return {r["model"]: r for r in insights.snapshot(self.db)["scorecard"]}

    def test_history_rates_and_legacy_prices(self):
        first = self.publish()
        self.save(first, "bug", n=3, seconds=2)
        decisions.save(self.db, **first, claim=0, status="confirmed", note="Tested")
        decisions.save(self.db, **first, claim=1, status="dismissed", note="Rejected")
        for i in range(10):
            self.publish(tag="inventory" + str(i))
        job = self.save(
            self.publish(tag="latest"),
            "uncertain",
            seconds=4,
            contextLimitHits=2,
            compactPacket=True,
            compactions=1,
            compactionFailures=0,
            compactionTokens=0,
            pricingAsOf="previous",
            estimatedNanoUsd=300,
        )
        challenge.save(
            self.db,
            dict(job, checks=0),
            "check",
            {"verdict": "clean", "metered": False, "metrics": {"tokens": 12}},
            begin=True,
        )
        self.assertEqual(len(insights.snapshot(self.db)["history"]), 10)
        row = self.scores()["gpt-6-luna"]
        self.assertEqual(
            (row["inventories"], row["attempts"], row["checks"], row["answered"]),
            (2, 3, 1, 1),
        )
        self.assertEqual(
            (row["open"], row["confirmationRate"], row["dismissalRate"]), (1, 0.5, 0.5)
        )
        self.assertEqual(
            (row["answerRate"], row["meanSeconds"], row["outputTokensPerSecond"]),
            (0.5, 3, 10),
        )
        self.assertEqual(
            (row["contextMeasured"], row["contextLimitHits"], row["compactPackets"]),
            (1, 2, 1),
        )
        self.assertEqual(
            (row["tokens"], row["priced"], row["estimatedNanoUsd"]), (212, 2, 21630)
        )
        self.assertIsNone(row["tokensPerAnswer"])
        self.assertIsNone(row["falsePositiveRate"])
        decisions.save(
            self.db, **(first | {"version": 1}), claim=1, status="open", note=""
        )
        row = self.scores()["gpt-6-luna"]
        self.assertEqual(
            (row["open"], row["confirmationRate"], row["dismissalRate"]), (2, 1, 0)
        )

    def test_shared_labels_and_stale_updates(self):
        first = self.publish()
        self.save(first, "clean")
        other = self.publish("gpt-6.1-terra")
        self.save(other, "bug")
        different = self.publish("other")
        self.save(different, "bug", prompt="other prompt")
        self.save(self.publish("changed", body="updated"), "clean")
        self.save(self.publish("unsure"), "uncertain")
        decisions.save_control(self.db, **first, status="clean", note="Tested")
        rows = self.scores()
        self.assertEqual(rows["gpt-6-luna"]["falsePositiveRate"], 0)
        self.assertEqual(rows["gpt-6.1-terra"]["falsePositiveRate"], 1)
        self.assertEqual(rows["unsure"]["abstentions"], 1)
        for model in ("other", "changed", "unsure"):
            self.assertIsNone(rows[model]["falsePositiveRate"])
            self.assertIsNone(rows[model]["estimatedUsd"])
        self.assertRaises(
            ValueError,
            decisions.save_control,
            self.db,
            **other,
            status="faulty",
            note="stale"
        )
        decisions.save_control(
            self.db, **(other | {"version": 1}), status="faulty", note="Counterexample"
        )
        rows = self.scores()
        self.assertEqual(rows["gpt-6-luna"]["faultFlagRate"], 0)
        self.assertEqual(rows["gpt-6.1-terra"]["faultFlagRate"], 1)
        self.assertIsNone(rows["gpt-6.1-terra"]["falsePositiveRate"])
        decisions.save_control(
            self.db, **(first | {"version": 2}), status="unlabeled", note="Pending"
        )
        self.assertIsNone(self.scores()["gpt-6-luna"]["faultFlagRate"])
        self.assertEqual(
            insights.records(self.db, "activity", generation=other["generation"])[
                "items"
            ][0]["control"]["version"],
            3,
        )

    def test_price_guards_and_effort(self):
        self.assertEqual(set(engine.PACKET_MODELS), set(pricing.RATES))
        for effort in ("low", "high"):
            self.save(self.publish(effort=effort), "clean", tokens=999)
        self.assertEqual(len(insights.snapshot(self.db)["scorecard"]), 2)
        metrics = dict(
            inputTokens=272000,
            cached=1,
            cacheWriteTokens=0,
            outputTokens=10,
            tokens=272011,
        )
        self.assertEqual(pricing.estimate("gpt-6.1-terra", metrics), 544075100)
        self.assertIsNone(pricing.estimate("gpt-6.1-terra", metrics | {"tokens": 1}))
        self.assertIsNone(
            pricing.recorded({"provider": "local", "model": "gpt-6.1-terra"}, metrics)
        )
        self.assertIsNone(self.scores()["gpt-6-luna"]["estimatedUsd"])
