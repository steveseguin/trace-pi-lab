import argparse
import csv
import tempfile
import unittest
from pathlib import Path

from lab.enterprise import challenge, decisions, insights, sweep, triage
from lab.enterprise.catalog import connect, pin, refresh, rollback
from scripts.transfer_cases import export
from tests.test_probes import services


class TriageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.gen = self.index("v")
        self.out = self.root / "report.csv"

    def index(self, code):
        config = export(self.root, services(code), "unused")
        return refresh(self.db, self.root, config)["generation"]

    def report(self, output=None):
        parser = argparse.ArgumentParser()
        triage.configure(parser.add_subparsers())
        path = output or self.out
        args = parser.parse_args(["triage", "--csv", str(path)])
        result = triage.apply(self.db, **vars(args))
        with path.open(newline="") as src:
            rows = list(csv.DictReader(src))
        self.assertEqual(result["candidates"], len(rows))
        return result, rows

    def seed(self, name="general", links=False, lines=(5,)):
        plan = sweep.setup(self.db, self.gen, links, name)
        job = dict(sweep.tasks(self.db, plan, 1, False)[0])
        findings = [
            {
                "priority": "P2",
                "line": line,
                "title": " =1",
                "trigger": "\tuser",
                "expected": "+60",
                "actual": "-1",
                "impact": 'é,"other"\nsecond line',
            }
            for line in lines
        ]
        answer = sweep.validate(
            {"verdict": "bug", "findings": findings, "summary": "xx", "line": lines[0]},
            job,
        )
        self.assertEqual(answer["verdict"], "bug")
        sweep.save(self.db, job, "prompt", {"verdict": "incomplete"}, begin=True)
        job["tries"] = 1
        sweep.save(self.db, job, "prompt", answer, begin=True)
        return job

    def test_preserves_claims_and_challenges(self):
        job = self.seed(lines=(6, 5, 5))
        challenge.save(
            self.db, {**job, "checks": 0}, "q", {"verdict": "interrupted"}, begin=True
        )
        checks = [
            {"verdict": v, "reason": s}
            for v, s in [
                ("bug", "survives"),
                ("clean", "@adapter"),
                ("uncertain", "unclear"),
            ]
        ]
        challenge.save(
            self.db,
            {**job, "checks": 1},
            "q",
            {"verdict": "bug", "checks": checks},
            begin=True,
        )
        for links in (False, True):
            for name in sweep.PASSES:
                if links or name != "general":
                    self.seed(name, links)
        report, rows = self.report()
        self.assertEqual((report["plans"], len(rows)), (6, 8))
        self.assertEqual([r["line"] for r in rows], ["5"] * 7 + ["6"])
        self.assertEqual([r["distinct_passes"] for r in rows], ["3"] * 7 + ["1"])
        self.assertEqual({r["attempt"] for r in rows}, {"2"})
        self.assertEqual({r["status"] for r in rows}, {"candidate"})
        config = pin(self.db)[1]["repos"]
        for row in rows:
            self.assertEqual(row["revision"], config["bridge"]["revision"])
            if row["scope"] == "links":
                self.assertEqual(row["link_path"], "receiver/Final.java")
                self.assertEqual(row["link_revision"], config["receiver"]["revision"])
            else:
                self.assertEqual(row["link_path"], "")
        checked = [r for r in rows if r["challenge_verdict"] != "unchecked"]
        self.assertEqual(
            [
                (r["claim"], r["challenge_verdict"], r["challenge_reason"])
                for r in checked
            ],
            [
                ("2", "clean", "'@adapter"),
                ("3", "uncertain", "unclear"),
                ("1", "bug", "survives"),
            ],
        )
        self.assertEqual({r["challenge_attempt"] for r in checked}, {"2"})
        self.assertEqual(
            [rows[0][k] for k in ("title", "trigger", "expected", "actual", "impact")],
            ["' =1", "'\tuser", "'+60", "'-1", 'é,"other"\nsecond line'],
        )

    def test_empty_generation_and_no_overwrite(self):
        self.seed()
        gen2 = self.index("v * 60")
        result, rows = self.report()
        self.assertEqual((result["plans"], result["generation"], rows), (0, gen2, []))
        before = self.out.read_bytes()
        rollback(self.db, self.gen)
        with self.assertRaises(FileExistsError):
            self.report()
        self.assertEqual(self.out.read_bytes(), before)
        report, rows = self.report(self.root / "other.csv")
        self.assertEqual((report["plans"], len(rows)), (1, 1))

    def test_decision_filters_and_confirmed_lines(self):
        job = self.seed(lines=(5, 5, 6))
        for index in (0, 1):
            decisions.save(
                self.db,
                generation=self.gen,
                plan=job["plan"],
                job=job["job"],
                attempt=2,
                claim=index,
                version=0,
                status="confirmed",
                note="=control",
            )
        model = insights.snapshot(self.db)["models"][0]
        self.assertEqual((model["confirmed"], model["confirmedLocations"]), (2, 1))
        for status in ("open", "confirmed"):
            rows = insights.records(self.db, status, search="bridge/", by="model")[
                "items"
            ]
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(rows[0]["findings"]), 3)
        self.assertEqual(
            insights.records(self.db, "confirmed", by="manual")["items"], []
        )
        self.assertEqual(insights.records(self.db, "dismissed")["items"], [])
        _, rows = self.report()
        self.assertEqual(rows[0]["operator_note"], "'=control")
        self.assertEqual(rows[1]["operator_status"], "confirmed")
        self.assertEqual(rows[2]["operator_status"], "open")
        self.assertEqual(rows[0]["model"], "unused")

    def test_unplanned_and_incomplete(self):
        result, rows = self.report()
        self.assertEqual((result["plans"], rows), (0, []))
        job = self.seed()
        challenge.save(
            self.db, {**job, "checks": 0}, "", {"verdict": "incomplete"}, begin=True
        )
        _, rows = self.report(self.root / "second.csv")
        self.assertEqual(rows[0]["challenge_verdict"], "incomplete")
