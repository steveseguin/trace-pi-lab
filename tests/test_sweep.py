import json
import random
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from lab.enterprise import sweep
from lab.enterprise.catalog import connect, refresh, rollback
from lab.enterprise.onsite import inventory
from scripts.transfer_cases import export
from tests.test_probes import services


def reply(line=1, verdict="clean"):
    return {
        "line": line,
        "summary": "checked behavior",
        "verdict": verdict,
        "findings": [],
    }


class SweepTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.prompts = []

    def project(self, src=None, hosted=False):
        c = export(self.root, src or services(), "test/model")
        if not hosted:
            c["profile"] = {"provider": "local", "port": 8000, "model": "basic"}
        gen = refresh(self.db, self.root, c)["generation"]
        return gen, sweep.setup(self.db, gen)

    def trial(self, path, prompt, *args, **kwargs):
        self.prompts.append(prompt)
        line = int(re.search(r"(?m)^(\d+)\|", prompt)[1])
        return {"tokens": 150, "turns": 1, "httpResponses": 1, "status": "ok"}, reply(
            line
        )

    def batch(self, gen, plan, **kwargs):
        opts = {
            "gen": gen,
            "plan": plan,
            "live": True,
            "workers": 2,
            "count": 20,
            "seconds": 60,
            "tokens": 500000,
            "retry": False,
            "hosted": False,
            "trial": self.trial,
        }
        return sweep.run(self.db, **{**opts, **kwargs})

    def test_partition(self):
        rng = random.Random(9)
        for src in [
            "",
            "\r\n",
            "a\n" * 120,
            "☃" * 17000 + "\r\n\nhello",
            "x" * 5999 + "\r\ny",
            "x" * 6000 + "\n",
            "".join(rng.choices("A\n\r\tb🙂", k=50000)),
        ]:
            parts = list(sweep.ranges(src))
            self.assertEqual("".join(src[a:b] for a, b, _, _ in parts), src)
            for a, b, l, r in parts:
                self.assertTrue(0 < b - a <= 6000)
                self.assertTrue(0 < r - l + 1 <= 120)
            self.assertEqual(
                {i for _, _, l, r in parts for i in range(l, r + 1)},
                set(range(1, len(src.splitlines()) + 1)),
            )

    def test_every_file_and_line(self):
        gen, plan = self.project(
            {
                "r0/A.java": "class X { nonsense\n",
                "r1/Empty.java": "",
                "r2/main.ts": "x\n" * 125,
                "r3/schema.xml": "<a/>",
                "r4/Y.java": "class X { nonsense\n",
            }
        )
        self.assertEqual(sweep.audit(self.db, gen, plan)["files"], 5)
        stats = sweep.summary(self.db, gen, plan)
        self.assertEqual((stats["emptyFiles"], stats["parserFailuresIncluded"]), (1, 2))
        self.assertEqual(stats["lines"], 128)
        self.batch(gen, plan)
        self.assertTrue(sweep.summary(self.db, gen, plan)["allRegionsAnswered"])
        self.assertEqual(len(self.prompts), 5)
        self.assertEqual(self.batch(gen, plan)["attempted"], 0)
        self.assertEqual(sweep.audit(self.db, gen, plan)["promptHashesChecked"], 5)

    def test_long_line_no_partial_credit(self):
        g, p = self.project({"r/B.ts": "z" * 13000})
        self.batch(g, p, count=2)
        self.assertEqual(sweep.summary(self.db, g, p)["linesWithValidReviews"], 0)
        self.batch(g, p)
        self.assertEqual(sweep.summary(self.db, g, p)["linesWithValidReviews"], 1)

    def test_retry_is_separate_and_ordered(self):
        g, p = self.project()

        def bad(*args, **kw):
            m, _ = self.trial(*args, **kw)
            return m, reply(9999)

        self.batch(g, p, count=1, trial=bad)
        self.batch(g, p, count=1, retry=True)
        self.assertEqual(sweep.summary(self.db, g, p)["states"]["incomplete"], 1)
        self.batch(g, p)
        self.assertEqual(self.batch(g, p, retry=True)["attempted"], 1)
        self.assertIn("Only JSON", self.prompts[-1])
        self.assertEqual(sweep.audit(self.db, g, p)["promptHashesChecked"], 4)
        with self.db:
            self.db.execute("update sweep_results set prompt='changed' where attempt=1")
        self.assertRaises(ValueError, sweep.audit, self.db, g, p)

    def test_invalid_and_incomplete(self):
        job = {"first": 4, "last": 7}
        for r in [
            reply(8),
            reply(True),
            reply(5, "bug"),
            {**reply(5), "summary": ""},
            None,
        ]:
            self.assertEqual(sweep.validate(r, job)["verdict"], "incomplete")
        self.assertEqual(
            sweep.validate(reply(4, "uncertain"), job)["verdict"], "uncertain"
        )

    def test_count_limit_takes_precedence_over_an_unused_next_reservation(self):
        gen, plan = self.project()
        one = self.batch(gen, plan, count=1, tokens=sweep.RESERVE)
        self.assertEqual(one, {"stop": "count", "attempted": 1, "tokens": 150})
        limited = self.batch(gen, plan, count=2, tokens=sweep.RESERVE)
        self.assertEqual(limited, {"stop": "budget", "attempted": 1, "tokens": 150})
        last = self.batch(gen, plan, count=1)
        self.assertEqual(last["stop"], "count")
        self.assertEqual(self.batch(gen, plan)["stop"], "batch exhausted")

    def test_transmission_and_meter(self):
        g, p = self.project(hosted=True)
        self.assertRaisesRegex(ValueError, "hosted", self.batch, g, p)

        def bad(*args, **kw):
            return {
                "tokens": 0,
                "turns": 1,
                "httpResponses": 1,
                "status": "ok",
            }, reply()

        result = self.batch(g, p, count=1, workers=1, trial=bad, hosted=True)
        self.assertEqual(result["stop"], "incomplete accounting")
        self.assertEqual(result["attempted"], 1)
        self.assertEqual(sweep.summary(self.db, g, p)["linesWithValidReviews"], 0)

    def test_live_interrupt_and_resume(self):
        g, p = self.project()

        def fault(*args, **kw):
            raise TimeoutError()

        self.batch(g, p, workers=1, trial=fault)
        self.assertEqual(sweep.summary(self.db, g, p)["states"]["interrupted"], 1)
        self.batch(g, p, retry=True)
        self.assertEqual(sweep.audit(self.db, g, p)["promptHashesChecked"], 4)

    def test_manual_generation_and_modified_preview(self):
        g, p = self.project()
        folder = self.root / "manual"
        sweep.export_batch(self.db, g, p, folder, 2, False)
        (folder / "1.json").write_text(json.dumps(reply()))
        self.assertEqual(sweep.collect(self.db, g, p, folder)["received"], 1)
        self.assertEqual(sweep.collect(self.db, g, p, folder)["received"], 0)
        (folder / "2.txt").write_text("edit")
        self.assertRaisesRegex(
            ValueError, "modified", sweep.collect, self.db, g, p, folder
        )
        g2, p2 = self.project(services("v*60"))
        self.assertRaisesRegex(
            ValueError, "stale", sweep.collect, self.db, g2, p2, folder
        )
        self.assertEqual(sweep.summary(self.db, g2, p2)["attempts"], 0)
        rollback(self.db, g)
        self.assertEqual(sweep.audit(self.db, g, p)["promptHashesChecked"], 1)

    def test_boundary_queue_is_independent(self):
        g, p = self.project()
        edge = sweep.setup(self.db, g, True)
        self.assertEqual(sweep.audit_links(self.db, g, edge)["proposedLinks"], 2)
        self.batch(g, edge)
        self.assertEqual(sweep.audit_links(self.db, g, edge)["promptHashesChecked"], 2)
        self.assertEqual(sweep.summary(self.db, g, p)["attempts"], 0)
        self.assertIn("Connected code", self.prompts[0])
        self.assertEqual(len(sweep.records(self.db, g, edge, "ledger", 0, 10)), 2)

    def test_git_whole_scope(self):
        files = {
            "src/A.java": "class A {}",
            "scripts/one.sh": "echo on",
            "test/TTest.java": "class T {}",
            "scripts/Dep.ts": "export default 3",
            ".github/workflows/test.yml": "jobs: {}",
            "README.md": "text",
            ".env": "ignore",
            "test.json": "{}",
        }
        repo = self.root / "g"
        repo.mkdir()
        for name, body in files.items():
            dest = repo / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_text(body)
        for args in (
            ["init", "-q"],
            ["add", "-f", "."],
            [
                "-c",
                "user.name=Tester",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "scope",
            ],
        ):
            subprocess.run(["git", "-C", repo, *args], check=True)
        c, _ = inventory(self.root, None, "basic", 8000, True)
        stats = refresh(self.db, self.root, c)
        self.assertEqual(stats["files"], 6)
        self.assertEqual(set(stats["excluded"]["g"]), {".env", "README.md"})
        self.assertEqual(
            len(inventory(self.root, None, "basic", 8000)[0]["repos"]["g"]["paths"]), 1
        )

    def test_uncertain_needs_new_context(self):
        g, p = self.project()

        def missing(*args, **kw):
            metrics, reply = self.trial(*args, **kw)
            reply["verdict"] = "uncertain"
            return metrics, reply

        self.batch(g, p, trial=missing)
        self.assertEqual(self.batch(g, p, retry=True)["attempted"], 0)
        refs = {"1": [{"path": "outside/No.java", "first": 1, "last": 3}]}
        self.assertRaises(ValueError, self.batch, g, p, context=refs)
        refs["1"][0]["path"] = "receiver/Final.java"
        self.assertEqual(self.batch(g, p, context=refs)["attempted"], 1)
        self.assertIn("receiver/Final.java", self.prompts[-1])
        self.assertEqual(sweep.audit(self.db, g, p)["promptHashesChecked"], 4)
        self.assertRaises(ValueError, self.batch, g, p, context=refs)

    def test_challenge_separate_ledger(self):
        from lab.enterprise.challenge import audit

        g, p = self.project()

        def bug(*args, **kw):
            m, r = self.trial(*args, **kw)
            r["verdict"] = "bug"
            r["findings"] = [
                {
                    "title": "units",
                    "line": r["line"],
                    "priority": "P2",
                    "trigger": "1",
                    "expected": "60",
                    "actual": "1",
                    "impact": "delay",
                }
            ]
            return m, r

        def dispute(*args, **kw):
            m, _ = self.trial(*args, **kw)
            return m, {
                "verdict": "clean",
                "checks": [{"verdict": "clean", "reason": "correcting adapter"}],
            }

        self.batch(g, p, trial=bug)
        self.assertEqual(
            self.batch(g, p, trial=dispute, countercheck=True)["attempted"], 3
        )
        self.assertEqual(self.batch(g, p, countercheck=True)["attempted"], 0)
        self.assertEqual(audit(self.db, g, p), 3)
        rows = sweep.records(self.db, g, p, "findings", 0, 3)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["challenges"][0]["checks"][0]["verdict"], "clean")
        self.assertEqual(rows[0]["result"]["verdict"], "bug")
