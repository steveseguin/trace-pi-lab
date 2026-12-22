"""Checks for the anonymous offline comparison and its paired denominators."""

import csv
import io
import unittest

from scripts import inkling_report as study


class HistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (study.BASE / "calls.csv").read_text()
        cls.page = (study.BASE / "index.html").read_text()
        cls.rows = list(csv.DictReader(io.StringIO(cls.text)))

    def test_download_and_anonymous_receipts_agree(self):
        self.assertEqual(study.render(self.text, self.page), self.page)
        self.assertEqual((len(self.rows), study.validate(self.rows)), (416, 396))
        for bad in ("nvapi-", "/Users/", "sk-proj-", "private/", "apiKey"):
            self.assertNotIn(bad, self.text)
        self.assertNotIn("src=", self.page)
        calls = {r["call"]: r for r in self.rows}.values()
        self.assertEqual(sum(int(r["nanoUsd"] or 0) for r in calls), 64939940)
        self.assertEqual(sum(r["model"] == "luna" for r in calls), 152)
        self.assertTrue(all(not r["nanoUsd"] for r in calls if r["model"] == "inkling"))

    def test_grades_costs_and_usage_cannot_drift_silently(self):
        with self.assertRaises(ValueError):
            study.validate(self.rows[:-1])
        for field, value in [
            ("tokens", "0"),
            ("case", "private/filename"),
            ("worker", "surprise"),
            ("metered", "0"),
            ("answer", "pending"),
        ]:
            with self.subTest(field), self.assertRaises(ValueError):
                study.validate([dict(self.rows[0], **{field: value}), *self.rows[1:]])

    def test_matched_pi_panels_include_every_abstention(self):
        for model, context, cap, hits, repeats in (
            ("inkling", "source", 1800, 0, 0),
            ("luna", "source", 1800, 2, 0),
            ("inkling", "facts", 1800, 8, 0),
            ("luna", "facts", 1800, 14, 0),
            ("inkling", "facts", 4096, 10, 1),
        ):
            panel = [
                r
                for r in self.rows
                if r["model"] == model
                and r["worker"] == "pi"
                and r["mode"] == "blind"
                and r["context"] == context
                and r["packet"] == "excerpt"
                and int(r["outputCap"]) == cap
                and r["case"] not in study.CONTROLS
            ]
            self.assertEqual(len(panel), 28)
            matches = [r["status"] for r in panel if r["answer"] == "same"]
            self.assertEqual(
                (matches.count("confirmed"), matches.count("rejected")), (hits, repeats)
            )

    def test_discovery_in_sweep_chunks_and_overlap(self):
        found = {}
        for model, worker, context, hits, repeats in (
            ("luna", "direct", "source", 2, 0),
            ("luna", "direct", "facts", 12, 1),
            ("inkling", "direct", "facts", 9, 1),
            ("inkling", "pi", "facts", 9, 1),
        ):
            panel = [
                r
                for r in self.rows
                if r["packet"] == "region"
                and r["model"] == model
                and r["worker"] == worker
                and r["context"] == context
                and r["case"] not in study.CONTROLS
            ]
            self.assertEqual(len(panel), 28)
            same = [r for r in panel if r["answer"] == "same"]
            recovered = {r["case"] for r in same if r["status"] == "confirmed"}
            self.assertEqual(
                (len(recovered), len(same) - len(recovered)), (hits, repeats)
            )
            if context == "facts":
                found[model, worker] = recovered
        for worker in ("pi", "direct"):
            self.assertLessEqual(found["inkling", worker], found["luna", "direct"])

    def test_inkling_completion_counts_shared_requests_once(self):
        for worker, valid, tokens in (("pi", 70, 294866), ("direct", 88, 277092)):
            calls = {
                r["call"]: r
                for r in self.rows
                if r["model"] == "inkling"
                and r["worker"] == worker
                and (r["outputCap"] == "4096" or r["mode"] == "verify")
            }.values()
            self.assertEqual(len(calls), 92)
            self.assertEqual(sum(r["transport"] == "ok" for r in calls), valid)
            self.assertEqual(sum(int(r["tokens"] or 0) for r in calls), tokens)
