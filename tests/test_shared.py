import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.graph import build, cutoff
from lab.enterprise.onsite import preview, review_batch
from lab.enterprise.runner import execute, verify
from lab.enterprise.search import packet
from lab.enterprise.shared import notebook, overview
from lab.v2.review import mapped_answer
from scripts.knowledge_study import example
from scripts.transfer_cases import export
from tests.test_enterprise import ROOT, response


def services(value="delaySeconds", name="clock", guard="", active=True):
    return {
        "cli/Client.java": f"""package client;
import {name}.Timer;
class Client {{
    Timer timer;
    long submit(long delaySeconds) {{
        {guard}
        return timer.schedule({value});
    }}
}}""",
        "timer/Timer.java": """package clock;
import workers.Job;
class Timer {
    Job job;
    long schedule(long delayMillis) {
        return job.start(delayMillis);
    }
}""",
        "jobs/Job.java": """package workers;
class Job {
    long start(long delayMillis) { return delayMillis; }
}""",
        "unrelated/Timer.java": """package unrelated;
class Timer {
    long schedule(long ticks) { return ticks; }
}""",
    }


class Shared(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def init(self, source=None, active=True):
        c = export(self.dir, source or services(), "model")
        c["repos"]["timer"]["active"] = active
        c["profile"] = {"provider": "local", "model": "basic"}
        self.gen = refresh(self.db, self.dir, c)["generation"]
        return c

    def test_binding_and_journey(self):
        self.init()
        summary = overview(self.db)
        self.assertEqual(summary["index"]["crossRepository"], 2)
        self.assertEqual(summary["index"]["possibleContradictions"], 1)
        self.assertTrue(build(self.db)["cached"])
        self.assertIn("1000", summary["openChecks"][0]["question"])
        self.assertEqual(overview(self.db, repo="cli")["groups"][0]["scope"], "client")
        self.assertEqual(
            overview(self.db, repo="cli", package="client")["groups"][0]["scope"],
            "cli/Client.java",
        )
        self.assertEqual(
            overview(self.db, path="cli/Client.java")["groups"][0]["method"], "submit"
        )
        trace = overview(self.db, path="cli/Client.java", line=5)
        self.assertEqual(
            [r["path"] for r in trace["operations"]],
            ["cli/Client.java", "timer/Timer.java", "jobs/Job.java"],
        )
        self.assertEqual(
            len(overview(self.db, path="jobs/Job.java", line=3, hops=1)["operations"]),
            2,
        )
        out = execute(self.db, policy="mapped", count=3)
        self.assertEqual(out["attempts"][0]["start"]["intent"], "contract-check")
        self.assertEqual(verify(self.db, out)["replayed"], 3)
        self.init(services("delaySeconds * 1000"))
        self.assertFalse(overview(self.db)["openChecks"])
        self.assertRaisesRegex(ValueError, "stale", verify, self.db, out)
        self.init(active=False)
        self.assertEqual(build(self.db)["links"], 0)

    def test_ambiguous_or_unknown(self):
        src = services()
        src["other/Timer.java"] = src["timer/Timer.java"]
        self.init(src)
        self.assertFalse(overview(self.db)["openChecks"])
        self.init(active=None)
        out = execute(self.db, policy="mapped", count=1)
        self.assertIn("timer/Timer.java", out["attempts"][0]["packet"]["unknown"])

    def test_nullable(self):
        for guard, expected in (("", 1), ("if (data == null) return 0;", 0)):
            src = services("data", guard=guard)
            src["cli/Client.java"] = src["cli/Client.java"].replace(
                "long delaySeconds", "@Nullable String data"
            )
            src["timer/Timer.java"] = (
                src["timer/Timer.java"]
                .replace("long delayMillis", "@NonNull String delayMillis")
                .replace("job.start(delayMillis)", "job.start(1000)")
            )
            self.init(src)
            self.assertEqual(len(overview(self.db)["openChecks"]), expected)

    def test_parallel_snapshot_and_replay(self):
        self.init()
        metrics, answer = response("clean")

        def trial(root, prompt, *args, **kwargs):
            self.assertIn("one factual sentence", prompt)
            self.assertNotIn("note from prior batch", prompt)
            return dict(metrics), {
                **answer,
                "note": {
                    "does": "note from prior batch",
                    "line": 5,
                    "unknown": "deployed?",
                },
            }

        out = execute(
            self.db,
            policy="mapped",
            count=2,
            workers=2,
            live=True,
            tokens=128000,
            trial=trial,
        )
        self.assertEqual(verify(self.db, out)["replayed"], 2)
        self.assertEqual(cutoff(self.db, self.gen), 2)
        evidence = packet(self.db, "jobs/Job.java", 3, notes_through=2)["knowledge"][
            "map"
        ]
        self.assertEqual(len(evidence["unverifiedNotes"]), 2)
        self.assertNotIn(
            "note from prior batch", json.dumps(out["attempts"][0]["knowledge"])
        )
        self.init(services("delaySeconds * 1000"))
        self.assertEqual(cutoff(self.db, self.gen), 0)
        self.assertFalse(
            overview(self.db, path="jobs/Job.java", line=3)["unverifiedNotes"]
        )

    def test_manual_notes_and_invalid_lines(self):
        config = self.init()
        path = self.dir / "config.json"
        path.write_text(json.dumps({**config, "root": "."}))
        folder = self.dir / "review"
        preview(self.db, path, folder, 1, 1, mapped=True)
        self.assertIn("1000", (folder / "00001.txt").read_text())
        for line, n in ((900, 0), (True, 0), (5, 1), (5, 1)):
            note = {"line": line, "does": "Submits to timer", "unknown": "Time unit?"}
            (folder / "00001.json").write_text(
                json.dumps({**response("uncertain")[1], "note": note})
            )
            review_batch(self.db, folder, False, 1, 64000, 60)
            self.assertEqual(cutoff(self.db, self.gen), n)
        self.assertNotIn("Submits to timer", (folder / "00001.txt").read_text())
        preview(self.db, path, self.dir / "later", 1, 1, mapped=True)
        self.assertIn("Submits to timer", (self.dir / "later/00001.txt").read_text())

        follow = json.loads((self.dir / "later/plan.json").read_text())["rows"][0]
        self.assertEqual(follow["start"]["intent"], "follow-up")
        self.assertNotEqual(follow["start"]["target"], "cli/Client.java")
        listing = notebook(self.db)
        self.assertEqual(listing["unverified"][0]["line"], 5)
        notebook(self.db, retire=1, reason="adapter changes this interpretation")
        self.assertEqual(cutoff(self.db, self.gen), 2)
        self.assertFalse(
            overview(self.db, path="cli/Client.java", line=5)["unverifiedNotes"]
        )
        self.assertRaises(ValueError, notebook, self.db, retire=1, reason="again")
        # A prior preview and its earlier note snapshot still replay exactly.
        review_batch(self.db, self.dir / "later", False, 1, 64000, 60)
        preview(self.db, path, self.dir / "new", 1, 1, mapped=True)
        self.assertNotIn("Submits to timer", (self.dir / "new/00001.txt").read_text())

    def test_flat_reply_and_bad_reference(self):
        excerpts = [{"path": "a/X.java", "start": 10, "text": "a\nb"}]
        reply = {
            "verdict": "bug",
            "summary": "witness",
            "priority": "P3",
            "title": "wrong output",
            "trigger": "x=1",
            "test": "compare x",
            "impact": "cost",
            "behavior": "two vs one",
            "does": "doubles",
            "line": 11,
            "unknown": "",
            "evidence": "E1:11",
        }
        normalized = mapped_answer(reply, excerpts)
        self.assertEqual(
            normalized["findings"][0]["evidence"], [{"path": "a/X.java", "line": 11}]
        )
        self.assertEqual(normalized["note"]["does"], "doubles")
        for ref in ("E1:12", "E1:9", "E0:10", "E1:11,E3:9", ""):
            self.assertIsNone(mapped_answer({**reply, "evidence": ref}, excerpts))
        self.assertIsNone(mapped_answer({**reply, "verdict": "clean"}, excerpts))

    def test_mapped_witness_requires_difference(self):
        excerpts = [{"path": "a/X.java", "start": 10, "text": "a\nb"}]
        reply = {
            "verdict": "bug",
            "summary": "drops the input",
            "priority": "P3",
            "input": 2,
            "expected": 2,
            "actual": 0,
            "impact": "wrong total",
            "does": "returns zero",
            "line": 11,
            "unknown": "",
            "evidence": "E1:11",
        }
        finding = mapped_answer(reply, excerpts)["findings"][0]
        self.assertEqual(finding["behavior"], "Expected 2, observed 0")
        self.assertIn("2", finding["test"])
        for value in (2, "2", 2.0, None, False, "", []):
            self.assertIsNone(mapped_answer({**reply, "actual": value}, excerpts))
        self.assertIsNone(mapped_answer({**reply, "evidence": "E1:45"}, excerpts))
        self.assertIsNone(mapped_answer({**reply, "verdict": "clean"}, excerpts))

    def test_calculation_propagates_only_bounded_calls(self):
        for expression, expected in [
            ("delayMillis", 1),
            ("delayMillis * 1000", 1000),
            ("delayMillis * 10000000", None),
            ("Math.abs(delayMillis)", None),
        ]:
            src = example(True)
            src["schedule/Queue.java"] = src["schedule/Queue.java"].replace(
                "record(delayMillis)", f"record({expression})"
            )
            c = export(self.dir, src, "basic")
            c["profile"] = {"provider": "local", "model": "basic"}
            gen = refresh(self.db, self.dir, c)["generation"]
            snapshot = cutoff(self.db, gen)
            m = packet(self.db, "orders/Order.java", 5, gen, notes_through=snapshot)[
                "knowledge"
            ]["map"]
            t = m.get("conditionalArithmetic")
            if expected is None:
                self.assertIsNone(t)
            else:
                self.assertEqual(
                    t["inputThenEachResult"][1], [1, 1, expected, expected]
                )

    def test_replay_with_retirement_and_replacement(self):
        self.init()
        metrics, _answer = response("clean")
        reply = {
            "verdict": "clean",
            "summary": "valid",
            "does": "passes delay",
            "line": 5,
            "unknown": "",
        }
        trial = Mock(return_value=(metrics, reply))
        initial = execute(self.db, policy="mapped", count=1, live=True, trial=trial)
        self.assertEqual(initial["attempts"][0]["verdict"], "clean")
        later = execute(
            self.db,
            policy="mapped",
            count=1,
            live=True,
            trial=Mock(return_value=response("clean")),
        )
        self.assertEqual(later["parameters"]["notesThrough"], 1)
        self.assertTrue(later["attempts"][0]["knowledge"]["map"]["unverifiedNotes"])
        notebook(self.db, retire=1, reason="invalidated")
        self.assertEqual(verify(self.db, later)["replayed"], 1)
        execute(
            self.db,
            policy="mapped",
            count=1,
            live=True,
            trial=Mock(return_value=(metrics, {**reply, "does": "calls timer"})),
        )
        self.assertEqual(cutoff(self.db, self.gen), 3)

    def test_event_and_repeated_live_review(self):
        refresh(self.db, ROOT, json.loads((ROOT / "inventory.json").read_text()))
        self.assertIn("kilogram", overview(self.db)["openChecks"][0]["question"])
        trial = Mock(return_value=response())
        kw = {"live": True, "policy": "mapped", "memory": True, "trial": trial}
        first = execute(self.db, **kw)
        self.assertEqual(first["attempts"][0]["verdict"], "bug")
        self.assertEqual(verify(self.db, first)["replayed"], 1)
        second = execute(self.db, seed=44, **kw)
        self.assertEqual(verify(self.db, second)["replayed"], 1)
        self.assertEqual(second["duplicatesAvoided"], 1)
        self.assertEqual(trial.call_count, 1)
