"""Source, attempt and disposition data must agree across live and archived inventories."""

import tempfile
import unittest
from pathlib import Path

from lab.enterprise import decisions, insights, source_map, sweep
from lab.enterprise.catalog import connect, refresh
from scripts.transfer_cases import export


class SourceMapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.path = "repo/file.ts"
        self.body = "x" * 12500 + "\nlast\n"
        self.gen, self.plan = self.publish("small")

    def publish(self, model):
        config = export(self.root, {self.path: self.body}, model)
        config["profile"] = {"provider": "local", "model": model}
        gen = refresh(self.db, self.root, config)["generation"]
        return gen, sweep.setup(self.db, gen)

    def review(self, plan, state="clean", prompt="same prompt"):
        job = sweep.tasks(self.db, plan, 1, False)[0]
        sweep.save(
            self.db,
            job,
            prompt,
            {
                "verdict": state,
                "metered": True,
                "findings": [{"line": 1, "title": "One"}] if state == "bug" else [],
                "metrics": {
                    "tokens": 100,
                    "inputTokens": 60,
                    "outputTokens": 30,
                    "cached": 8,
                    "cacheWriteTokens": 2,
                    "reasoningTokens": 5,
                },
            },
            begin=True,
        )

    def test_exact_fragments_and_file_coverage(self):
        gen, db = self.gen, self.db
        self.review(self.plan)
        self.review(self.plan, "bug")
        files = source_map.files(db, gen, "general", search="FILE", kind="flagged")
        self.assertEqual(files["files"][0]["answered"], 2)
        self.assertEqual(source_map.files(db, gen, "general", kind="done")["files"], [])
        self.assertFalse(source_map.files(db, gen, "behavior")["prepared"])
        item = source_map.chunk(db, gen, "general", self.path)
        self.assertEqual(item["record"]["job"], 2)
        self.assertEqual(item["reviewed"], 0)
        self.assertEqual(item["chunks"][1]["candidates"], 1)
        self.assertTrue(item["fragment"])
        self.assertEqual(insights.snapshot(db)["queues"][0]["linesReviewed"], 0)
        self.review(self.plan)
        db.execute("pragma query_only=1")
        parts = [source_map.chunk(db, gen, "general", self.path, n) for n in (1, 2, 3)]
        self.assertEqual("".join(p["source"] for p in parts), self.body)
        self.assertEqual(parts[2]["reviewed"], 2)
        self.assertEqual(insights.snapshot(db)["queues"][0]["linesReviewed"], 2)
        for name, path, n in (
            ("links", self.path, 1),
            ("general", "../file", 1),
            ("general", self.path, 4),
            ("general", self.path, -1),
        ):
            self.assertRaises(ValueError, source_map.chunk, db, gen, name, path, n)

    def test_model_comparison_and_operator_decisions_preserve_receipts(self):
        self.review(self.plan, "bug")
        other, plan = self.publish("other")
        self.review(plan)
        _, different = self.publish("third")
        self.review(different, prompt="different")
        item = source_map.chunk(self.db, self.gen, "general", self.path)
        self.assertEqual([x["generation"] for x in item["matches"]], [other])
        a = item["record"]["attempts"][0]
        self.assertEqual((a["model"], a["tokens"], a["cached"]), ("small", 100, 8))
        args = dict(
            generation=self.gen,
            plan=self.plan,
            job=1,
            attempt=1,
            claim=0,
            version=0,
            status="confirmed",
            note="Reproduced at boundary",
        )
        for change in (
            {"generation": other},
            {"claim": 1},
            {"note": " "},
            {"status": "maybe"},
            {"attempt": 2},
            {"job": True},
            {"version": -1},
        ):
            self.assertRaises(ValueError, decisions.save, self.db, **(args | change))
        decisions.save(self.db, **args)
        self.assertRaisesRegex(
            ValueError, "Another reviewer", decisions.save, self.db, **args
        )
        model = insights.snapshot(self.db, self.gen)["models"][0]
        self.assertEqual(
            (model["flagged"], model["candidates"], model["confirmed"]), (1, 1, 1)
        )
        self.assertEqual(
            (model["tokens"], model["outputTokens"], model["reasoningTokens"]),
            (100, 30, 5),
        )
        self.assertEqual(insights.snapshot(self.db, other)["models"][0]["confirmed"], 0)
        decisions.save(
            self.db, **(args | {"version": 1, "status": "dismissed", "note": "Control"})
        )
        record = insights.records(self.db, generation=self.gen)["items"][0]
        self.assertEqual(record["decisions"][0]["status"], "dismissed")
        self.assertEqual(record["findings"], item["record"]["findings"])
        model = insights.snapshot(self.db, self.gen)["models"][0]
        self.assertEqual((model["confirmed"], model["dismissed"]), (0, 1))
        decisions.save(self.db, **(args | {"version": 2, "status": "open", "note": ""}))
        self.assertEqual(
            self.db.execute("select count(*) from finding_decisions").fetchone()[0], 3
        )
        self.assertEqual(
            insights.snapshot(self.db, self.gen)["models"][0]["dismissed"], 0
        )

    def test_file_pages_and_filter(self):
        data = {f"repo{i:03}/file.ts": "x" for i in range(43)}
        gen = refresh(self.db, self.root, export(self.root, data, "model"))[
            "generation"
        ]
        sweep.setup(self.db, gen)
        a = source_map.files(self.db, gen, "general", kind="gaps")
        b = source_map.files(self.db, gen, "general", after=a["next"])
        self.assertEqual([x["path"] for x in a["files"] + b["files"]], sorted(data))
        self.assertIsNone(b["next"])
        self.assertRaises(
            ValueError, source_map.files, self.db, gen, "general", kind="other"
        )
