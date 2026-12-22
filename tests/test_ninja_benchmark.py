"""Historical comparisons must keep delivery, grades and spending separate."""

import json
import unittest
from unittest.mock import patch

from lab import engine
from lab.enterprise import catalog, direct, lead_report, leads, neighbors, replay, sweep
from scripts import ninja_benchmark as study
from tests.test_leads import ROOT, ROW


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.db = catalog.connect(":memory:")
        self.addCleanup(self.db.close)
        self.config = json.loads((ROOT / "inventory.json").read_text())
        self.config["profile"] = {
            "provider": "openai",
            "model": "gpt-6-luna",
            "effort": "low",
        }
        self.gen = catalog.refresh(self.db, ROOT, self.config)["generation"]
        self.prompts = []
        self.batch = leads.ingest(
            self.db,
            name="test.json",
            text=json.dumps([ROW, dict(ROW, description="second report", id="2")]),
        )["batch"]
        for row in lead_report.report(self.db)["items"]:
            lead_report.grade(
                self.db,
                batch=self.batch,
                issue=row["id"],
                version=0,
                cause="one",
                status="confirmed",
                note="Independently reproduced",
            )

    def trial(self, work, prompt, deadline, budget, **opts):
        self.prompts.append(prompt)
        return {
            "status": "ok",
            "estimatedNanoUsd": 14000,
            "pricingAsOf": "test",
            "tokens": 100,
            "worker": "direct",
            "turns": 1,
            "httpResponses": 1,
            "seconds": 0.5,
        }, {
            "verdict": "bug",
            "line": 3,
            "summary": "Unit mismatch",
            "findings": [
                {
                    "line": 3,
                    "title": "wrong units",
                    "expected": "one",
                    "actual": "1000",
                    "impact": "stock",
                    "trigger": "ship",
                    "priority": "P2",
                }
            ],
        }

    def test_workers_distinct_and_dollar_yield_deduplicates(self):
        with (
            patch.object(engine, "openai_key", return_value="fixture"),
            patch.object(direct, "trial", self.trial),
        ):
            for _ in range(2):
                replay.run(self.db, live=True, hosted=True, direct_worker=True)
        self.assertEqual(len(self.prompts), 1)
        self.assertNotIn(ROW["description"], self.prompts[0])
        self.assertEqual(replay.run(self.db)["remaining"], 1)
        grades = [dict(r, match="same") for _, _, r in study.masked(self.db).values()]
        self.assertEqual(len(grades), 2)
        self.assertNotIn("gpt", json.dumps(grades))
        with self.assertRaises(ValueError):
            study.bind(self.db, grades[:1])
        study.bind(self.db, grades)
        study.bind(self.db, grades)
        row = lead_report.report(self.db)["scores"][0]
        self.assertEqual(row["profile"]["worker"], "direct")
        self.assertEqual(
            (row["confirmed"], row["hits"], row["matchedCauses"]), (2, 2, 1)
        )
        self.assertEqual(row["causesPerMillionTokens"], 10000)
        self.assertAlmostEqual(row["estimatedUsdPerCause"], 0.000014)
        with self.db:
            self.db.execute("update lead_calls set reused=1")
        row = lead_report.report(self.db)["scores"][0]
        self.assertEqual(row["matchedCauses"], 1)
        self.assertIsNone(row["estimatedUsdPerCause"])
        self.assertIsNone(row["causesPerMillionTokens"])

    def test_prior_honors_worker_and_approval(self):
        plan = sweep.setup(self.db, self.gen, False, "behavior")
        job = next(
            j
            for j in sweep.tasks(self.db, plan, 10, False)
            if j["path"] == "stock/stock.js"
        )
        sweep.save(
            self.db,
            job,
            sweep.render(self.db, self.gen, job),
            {
                "verdict": "clean",
                "metered": True,
                "metrics": {"worker": "direct", "tokens": 123},
            },
            begin=True,
        )
        self.assertEqual(replay.run(self.db, reuse_only=True)["reused"], 0)
        self.assertEqual(
            replay.run(self.db, reuse_only=True, direct_worker=True)["reused"], 1
        )
        with self.assertRaisesRegex(ValueError, "allow-hosted"):
            replay.run(self.db, direct_worker=True, mode="verify", live=True)
        cfg = dict(self.config, profile={"provider": "local", "model": "fixture"})
        local = replay.run(self.db, configs=[cfg], direct_worker=True)
        self.assertEqual((local["worker"], local["remaining"]), ("direct", 1))

    def test_export_keeps_worker_provider_and_unknown_cost(self):
        def trial(*args, **kwargs):
            metrics, answer = self.trial(*args, **kwargs)
            metrics.pop("worker")
            return metrics, answer

        profile = dict(zip(("provider", "model", "effort"), study.PROFILES["inkling"]))
        with (
            patch.object(engine, "openai_key", return_value="fixture"),
            patch.object(study.nvidia, "key", return_value="fixture"),
            patch.object(direct, "trial", self.trial),
        ):
            replay.run(self.db, live=True, hosted=True, direct_worker=True)
            replay.run(
                self.db,
                live=True,
                hosted=True,
                trial=trial,
                tokens=2 * sweep.RESERVE,
                count=2,
                configs=[self.config, dict(self.config, profile=profile)],
            )
        study.bind(
            self.db,
            [dict(r, match="same") for _, _, r in study.masked(self.db).values()],
        )
        rows = study.measurements(self.db, {}, "source", usage=True)
        self.assertEqual(len(rows), 6)
        self.assertEqual(len({r["call"] for r in rows}), 3)
        self.assertEqual(
            {(r["model"], r["worker"], r["nanoUsd"]) for r in rows},
            {
                ("luna", "direct", 14000),
                ("luna-pi", "pi", 14000),
                ("inkling-pi", "pi", None),
            },
        )
        audit = study.audit(self.db)
        self.assertEqual((audit["priced"], audit["tokens"]), (2, 300))
        self.assertIsNone(audit["nanoUsd"])
        self.assertNotIn(ROW["id"], json.dumps(rows))

    def test_unmetered_failure_has_no_credit_or_invented_zero_price(self):
        def missing(*args, **kwargs):
            metrics, answer = self.trial(*args, **kwargs)
            metrics.pop("worker")
            return dict(metrics, tokens=0), answer

        with patch.object(engine, "openai_key", return_value="fixture"):
            replay.run(self.db, live=True, hosted=True, trial=missing)
        audit = study.audit(self.db)
        self.assertEqual(audit["unmetered"], 1)
        self.assertIsNone(audit["tokens"])
        for r in study.measurements(self.db, {}, "source", usage=True):
            self.assertEqual((r["answer"], r["metered"]), ("incomplete", 0))
            self.assertIsNone(r["nanoUsd"])
            self.assertIsNone(r["tokens"])
        with self.db:
            self.db.execute(
                "update lead_calls set result=json_set(result,'$.verdict','clean')"
            )
        with self.assertRaisesRegex(ValueError, "Unmetered"):
            study.audit(self.db)

    def test_context_requires_opt_in_and_only_uses_the_assigned_file(self):
        fact = {
            "kind": "journey",
            "path": "stock/stock.js",
            "line": 3,
            "statement": "Stock uses kg.",
            "minutes": 2,
        }
        other = dict(
            fact, path="dispatch/Dispatch.java", statement="Private unrelated condition"
        )
        cfg = dict(self.config, facts=[other, fact])
        for enabled in (False, True):
            if enabled:
                cfg["factEvidence"] = 1
            gen = catalog.refresh(self.db, ROOT, cfg)["generation"]
            plan = sweep.setup(self.db, gen, False, "behavior")
            job = next(
                j
                for j in sweep.tasks(self.db, plan, 10, False)
                if j["path"] == fact["path"]
            )
            prompt = sweep.render(self.db, gen, job)
            self.assertEqual(fact["statement"] in prompt, enabled)
            self.assertNotIn(other["statement"], prompt)
            self.assertNotIn('"minutes":', prompt)
        with self.assertRaises(ValueError):
            catalog.validate(dict(cfg, factEvidence=True))
        large = dict(cfg, facts=[dict(fact, statement="A" * 500)] * 20)
        self.assertLess(len(neighbors.operator_facts(large, fact["path"])), 1750)


class RegionTests(unittest.TestCase):
    def test_use_the_exact_production_partition_without_appending_helpers(self):
        body = "".join(f"item {n} ✓\n" for n in range(1, 250))
        target = {
            "line": 121,
            "ranges": [[120, 121], [4, 4]],
            "source": "item 120 ✓\nitem 121 ✓\n\nitem 4 ✓\n",
        }
        region, bounds = study.assigned_region(body, target)
        self.assertEqual(bounds, [121, 240])
        self.assertEqual(region, "".join(body.splitlines(keepends=True)[120:240]))
        self.assertEqual(list(sweep.ranges(region)), [(0, len(region), 1, 120)])
        with self.assertRaisesRegex(ValueError, "drift"):
            study.assigned_region(body, dict(target, source="stale"))
        with self.assertRaisesRegex(ValueError, "line endings"):
            study.assigned_region(body.replace("✓", "\u2028"), target)

    def test_ambiguous_and_partial_lines_do_not_receive_credit(self):
        body = "x" * (sweep.CHARS + 1) + "\nnext"
        target = {"line": 1, "ranges": [[1, 2]], "source": body + "\n"}
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            study.assigned_region(body, target)
        with self.assertRaisesRegex(ValueError, "cuts through"):
            study.assigned_region(body, dict(target, line=2))


class PublishedHistoryTests(unittest.TestCase):
    def test_offline_report_and_billed_calls(self):
        import csv
        from pathlib import Path

        base = Path(__file__).resolve().parents[1] / "results/ninja-history"
        expected = []
        calls = {}
        hits = {}
        for name in ("source", "facts", "fresh", "assisted"):
            with (base / (name + ".csv")).open() as file:
                for row in csv.DictReader(file):
                    row["call"] = name + "-" + row["call"]
                    for field in ("tokens", "nanoUsd"):
                        row[field] = int(row[field])
                    row["seconds"] = float(row["seconds"])
                    expected.append(list(row.values()))
                    charge = tuple(
                        row[f] for f in ("tokens", "nanoUsd", "mode", "model")
                    )
                    self.assertEqual(calls.setdefault(row["call"], charge), charge)
                    if row["case"].startswith("archive") or row["case"] in (
                        "return",
                        "zero",
                    ):
                        continue
                    if row["status"] == "confirmed" and row["mode"] == "blind":
                        hits.setdefault((name, row["model"]), []).append(
                            row["answer"] == "same"
                        )
        embedded = (
            (base / "index.html")
            .read_text()
            .split("const data=", 1)[1]
            .split(";\n", 1)[0]
        )
        self.assertEqual(json.loads(embedded), expected)
        self.assertEqual(len(calls), 432)
        self.assertEqual(sum(c[0] for c in calls.values()), 449455)
        self.assertEqual(sum(c[1] for c in calls.values()), 348842400)
        for model, totals in (("luna", [2, 9, 0, 4]), ("terra", [2, 6, 0, 2])):
            answers = [
                hits[name, model] for name in ("source", "facts", "fresh", "assisted")
            ]
            self.assertEqual(list(map(len, answers)), [10, 10, 4, 4])
            self.assertEqual(list(map(sum, answers)), totals)
