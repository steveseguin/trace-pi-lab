"""Regression tests for study bookkeeping, entirely offline."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.pass_report import (
    changes,
    grade_case,
    main_scores,
    read_rows,
    select,
    usage,
)
from scripts.pass_study import run


class Study(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "items": [{"case": ["a", True, True]}],
            "cells": [{"id": 1}, {"id": 2}],
            "jobs": [[1, 1, "a"], [2, 1, "b"]],
            "cap": 1000000,
        }
        self.result = {
            "metered": True,
            "verdict": "clean",
            "metrics": {
                "status": "ok",
                "httpResponses": 1,
                "turns": 1,
                "tokens": 10,
                "inputTokens": 3,
                "cacheWriteTokens": 5,
                "outputTokens": 2,
                "reasoningTokens": 1,
            },
        }

    def row(self, p, attempt=1, complete=True):
        return {
            "item": 1,
            "pass": p,
            "attempt": attempt,
            "prompt": "ab"[p - 1],
            "started": 1,
            "ended": 2,
            "result": self.result if complete else {"verdict": "incomplete"},
        }

    def read(self, *rows):
        return read_rows(self.plan, "\n".join(map(json.dumps, rows)))

    def test_no_extra_credit_for_retries(self):
        rows = self.read(self.row(1, complete=False), self.row(2), self.row(1, 2))
        self.assertEqual(len(select(rows, False)), 2)
        self.assertEqual(
            usage(select(rows, True))["verdicts"], {"incomplete": 1, "clean": 1}
        )
        self.assertEqual(usage(rows)["tokens"], 20)

    def test_invalid_attempt_chains(self):
        for sequence in [
            [self.row(1)],
            [self.row(1), self.row(1)],
            [self.row(1), self.row(2), self.row(1, 2)],
            [self.row(1, complete=False), self.row(1, 2), self.row(2)],
            [self.row(1, complete=False), self.row(2), self.row(1, 3)],
        ]:
            with self.assertRaises(ValueError):
                self.read(*sequence)

    def test_bad_plan_or_accounting(self):
        for field, wrong in [("prompt", "other"), ("item", 2), ("pass", 7)]:
            with self.assertRaises(ValueError):
                self.read({**self.row(1), field: wrong}, self.row(2))
        self.result["metrics"]["tokens"] = 11
        with self.assertRaises(ValueError):
            self.read(self.row(1), self.row(2))

    def test_verdict_without_meter(self):
        self.result["metered"] = False
        with self.assertRaises(ValueError):
            self.read(self.row(1), self.row(2))

    def test_disjoint_patch_localization(self):
        sample = "@@ -2,4 +2,3 @@\n b\n-old\n-new\n+other\n unchanged\n@@ -20,3 +19,2 @@\n same\n-z\n end"
        self.assertEqual(changes(sample), {"fixed": [3, 4, 21], "buggy": [3, 20]})

    def test_exact_integer_and_legal_input(self):
        truth = {("a", True): {"2": [1, 3], "3": [1, 1]}}
        positive = {"verdict": "bug", "x": 2, "expected": 1, "actual": 3}
        case = ("a", True, True)
        self.assertEqual(grade_case(positive, case, truth), "exact")
        self.assertEqual(grade_case(positive, ("a", False, True), truth), "falseAlarm")
        for change in [
            {"x": 4},
            {"expected": True},
            {"x": "2"},
            {"actual": 2},
            {"x": 3, "actual": 1},
        ]:
            self.assertEqual(
                grade_case({**positive, **change}, case, truth), "wrongExample"
            )

    def test_order_independent_coverage(self):
        self.plan["items"] = [{"project": "exec"}]
        a = self.row(1)
        b = self.row(2)
        b["result"] = {**b["result"], "verdict": "bug"}
        for order in [[a, b], [b, a]]:
            self.assertEqual(
                main_scores(self.plan, order, {"generated": []})[
                    "expectedDistinctFlaggedRegions"
                ],
                [0.5, 1.0],
            )

    @patch("scripts.pass_study.time.sleep")
    @patch("scripts.pass_study.run_one")
    def test_resume_only_incomplete(self, mock, _):
        with tempfile.TemporaryDirectory() as tmp:
            mock.side_effect = [{"verdict": "incomplete"}, self.result, self.result]
            inputs = {(1, 1): "one", (2, 1): "two"}
            for attempt in (1, 1, 2, 2):
                run(self.plan, inputs, 1, 2, attempt, Path(tmp))
            self.assertEqual(mock.call_count, 3)
            rows = read_rows(self.plan, (Path(tmp) / "attempts.jsonl").read_bytes())
            self.assertEqual(
                [(r["pass"], r["attempt"]) for r in rows], [(1, 1), (2, 1), (1, 2)]
            )


class PairedResults(unittest.TestCase):
    def test_project_is_the_sign_flip_unit(self):
        from scripts.pass_analysis import paired

        cells = [
            {"effort": "low", "buggy": {"target": ["Csv1", "Csv2", "Time1"]}},
            {"effort": "high", "buggy": {"target": ["Time1"]}},
        ]
        result = paired(cells)
        self.assertEqual(result["paired"][0]["projectSignFlipP"], 1)
        self.assertEqual(result["exclusive"]["low"], ["Csv1", "Csv2"])
        self.assertEqual(result["intersection"], ["Time1"])

    def test_recorded_targets_deduplicate_multiple_reports(self):
        from scripts.pass_analysis import known

        rows = [
            {"item": i, "pass": 1, "attempt": 2, "result": {"findings": [{"line": 10}]}}
            for i in (1, 2)
        ]
        result = known(rows, {"one": ["1.1.1", "2.1.1"]})
        self.assertEqual(result, {"one": {"primary": [], "recovered": [1]}})
        with self.assertRaises(ValueError):
            known(rows, {"unknown": ["2.3.1"]})
