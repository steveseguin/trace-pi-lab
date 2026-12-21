"""Offline matched run for the real host evaluator and report format."""

import argparse
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from lab import journeys, report, run, variants
from tests.prerequisites import requires_jdk


class FollowupTest(unittest.TestCase):
    @requires_jdk
    def test_quote_resolves_off_by_one_without_replacing_score(self):
        flow = journeys.JOURNEYS[0]
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            prod = journeys.build(work / "src", flow, True)
            correct = journeys.files(flow, False)
            oracle = journeys.compile_case(work, prod)
            a = {
                "verdict": "bug",
                "where": "AccountView.java:1",
                "quote": flow.faulty,
                "expected": 135,
                "actual": 270,
                "input": [1, 100, 4],
                "priority": "P1",
                "reason": "Repeat delivery collected twice.",
            }
            raw = run.evaluate(a, flow, True, oracle, prod, correct=correct)
            self.assertFalse(raw["verified"])
            extra = run.extra_scores(a, flow, True, oracle, prod, correct, raw, None)
            self.assertTrue(extra["quoteVerified"])
            self.assertFalse(raw["verified"])
            self.assertFalse(extra["usedProbe"])

    @requires_jdk
    def test_complete_observation_pair(self):
        seen = []

        def local_trial(work, prompt, until, budget, *, mount_skill, packet_only):
            self.assertFalse(mount_skill)
            seen.append(prompt)
            return {
                "status": "ok",
                "format": "strict",
                "tokens": 18,
                "turns": 1,
                "cached": 0,
                "answerCharacters": 19,
                "errors": 0,
                "opened": 0,
                "inputTokens": 11,
                "outputTokens": 7,
                "reasoningTokens": 0,
                "seconds": 0.5,
                "repeated": 0,
                "promptHash": "1" * 64,
                "skillRead": False,
            }, {"verdict": "clean"}

        args = argparse.Namespace(
            run="offline",
            stage="journey",
            background=3,
            seed=24007,
            seconds=100,
            tokens=10000,
            no_thinking=False,
            reasoning=1024,
            turns=14,
            profiles=list(variants.CHECKOUT),
            reps=1,
        )
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(run, "PRIVATE", Path(d)),
            patch.dict(run.STAGES, journey=journeys.JOURNEYS[:1]),
            patch.object(run, "trial", local_trial),
            patch.object(run, "subprocess") as commands,
            patch.object(time, "sleep"),
        ):
            commands.check_output.return_value = "1.10.0"
            self.assertEqual(run.run(args, time.time() + 100), "complete")
            self.assertEqual(run.run(args, time.time() + 100), "complete")
            folder = Path(d) / args.run
            rows = list(map(json.loads, (folder / "trials.jsonl").read_text().splitlines()))
            self.assertEqual(len(seen), 6)
            self.assertEqual(sum("->" in s for s in seen), 2)
            self.assertEqual(sum(r["probeExposes"] for r in rows), 1)
            self.assertEqual(sum(r["cleanControl"] for r in rows), 3)
            self.assertEqual(sum(r["verified"] for r in rows), 0)
            report.render(
                args.run, Path(d) / "out", rows, json.loads((folder / "settings.json").read_text())
            )
            self.assertIn("6 of 6", (Path(d) / "out/README.md").read_text())

    def test_only_fixed_output_table_changes_in_single_call_comparison(self):
        plain = run.assignment("single", "packet", "target", "CODE")
        probes = run.assignment("single", "observed", "target", "CODE", [0] * len(variants.PROBES))
        for prompt in (plain, probes):
            self.assertIn("CODE", prompt)
            self.assertIn("If essential evidence is missing", prompt)
            self.assertNotIn("read-only tools", prompt)
            self.assertNotIn("Verify by reading more", prompt)
        self.assertNotIn("->", plain)
        self.assertEqual(probes.count("-> 0"), len(variants.PROBES))
        self.assertEqual(
            run.assignment("paced", "vanilla", "target", "CODE"),
            run.instruction("target", "vanilla", "CODE"),
        )
        with self.assertRaises(ValueError):
            run.assignment("single", "route", "target", "CODE")
