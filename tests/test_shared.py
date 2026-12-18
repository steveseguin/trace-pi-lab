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
from lab.enterprise.shared import overview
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
            self.assertIn('top-level field "note"', prompt)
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
