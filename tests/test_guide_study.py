"""Regression checks for blinded, independent comparisons of the same regions."""

import hashlib
import json
import shutil
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

from lab.enterprise import catalog, doc_notes, sweep
from scripts import guide_controls, guide_study as study
from tests.test_guide import ROOT, NOTE, PATH


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db_path = self.folder / "base.sqlite"
        self.db = catalog.connect(self.db_path)
        self.addCleanup(self.db.close)
        self.cfg = json.loads((ROOT / "inventory.json").read_text())
        gen = catalog.refresh(self.db, ROOT, self.cfg)["generation"]
        plan = sweep.setup(self.db, gen, review_pass="connected")
        job = self.db.execute(
            "select * from sweep_jobs where plan=? and path=?", (plan, PATH)
        ).fetchone()
        with self.db:
            note = doc_notes.record(
                self.db, gen, job, "fixture", NOTE, "fill", self.cfg["profile"]
            )
            self.db.execute(
                "insert into doc_prompts values(?,?,1,?)",
                (plan, job["job"], "archived only"),
            )
        doc_notes.decide(
            self.db,
            generation=gen,
            note=note,
            version=0,
            state="approved",
            reason="Checked",
        )
        self.args = Namespace(
            db=self.db_path,
            config=[],
            limit=2,
            repeats=2,
            max_calls=4,
            seed=3,
            live=True,
            workers=1,
            tokens=256000,
            seconds=60,
            allow_hosted=False,
            output_tokens=1200,
            output=self.folder / "comparison",
            starts_per_minute=0,
        )
        self.prompts = []
        self.grades = self.folder / "labels.json"

    def trial(self, work, prompt, deadline, budget, **kwargs):
        self.prompts.append(prompt)
        finding = dict(
            line=3,
            priority="P2",
            title="Unit mismatch",
            trigger="1000 grams",
            expected="1 kg",
            actual="1000 kg",
            impact="Wrong stock",
        )
        return dict(
            status="ok",
            turns=1,
            httpResponses=1,
            tokens=123,
            seconds=1.5,
            promptHash=hashlib.sha256(prompt.encode()).hexdigest(),
        ), dict(verdict="bug", summary="Reviewed units", line=3, findings=[finding])

    def test_same_prompts_blind_labels_deduplication_and_audit(self):
        a = self.args
        result = study.run(a, self.trial)
        self.assertEqual(result["batch"]["attempted"], 4)
        self.assertEqual(
            self.db.execute("select count(*) from sweep_results").fetchone()[0], 0
        )
        self.assertEqual(
            self.db.execute("select suffix from doc_prompts").fetchone()[0],
            "archived only",
        )
        short, long = sorted(set(self.prompts), key=len)
        self.assertTrue(long.startswith(short))
        self.assertNotIn("archived only", long)
        self.assertNotIn(NOTE["observed"], short)
        self.assertIn(NOTE["observed"], long)
        self.assertNotIn(NOTE["assumptions"][0], long)
        self.assertEqual(study.audit(a.output, self.db_path)["workerHashes"], 4)
        self.assertEqual(self.prompts[0], self.prompts[3])
        self.assertEqual(self.prompts[1], self.prompts[2])
        study.blind(a.output, self.grades)
        labels = json.loads(self.grades.read_text())
        for row in labels:
            self.assertFalse(
                set(row) & {"guide", "profile", "arm", "sequence", "repeat"}
            )
            row.update(state="confirmed", cause="grams", evidence="Reproduced")
        self.grades.write_text(json.dumps(labels))
        for row in study.score(a.output, self.grades)["rows"]:
            self.assertEqual(row["uniqueCauses"], ["grams"])
            self.assertEqual(row["claims"]["confirmed"], 2)
            self.assertEqual(row["paired"], 2)
            self.assertEqual(row["meteredTokens"], 246)
            self.assertIsNone(row["uniquePerDollar"])
        labels[0]["actual"] = "changed"
        self.grades.write_text(json.dumps(labels))
        with self.assertRaisesRegex(ValueError, "altered claim"):
            study.score(a.output, self.grades)
        file = a.output / "000001.json"
        receipt = json.loads(file.read_text())
        receipt["result"]["metrics"]["promptHash"] = "tampered"
        file.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "different prompt"):
            study.audit(a.output, self.db_path)

    def test_limits_and_interrupted_pair(self):
        a = self.args
        a.live = False
        self.assertEqual(study.run(a, self.trial)["calls"], 4)
        self.assertFalse(a.output.exists())
        a.live = True
        a.max_calls = 3
        with self.assertRaisesRegex(ValueError, "max-calls"):
            study.run(a, self.trial)
        self.assertEqual(self.prompts, [])
        a.max_calls = 4
        a.tokens = 64000
        result = study.run(a, self.trial)
        self.assertEqual(result["batch"]["attempted"], 1)
        study.blind(a.output, self.grades)
        rows = study.score(a.output, self.grades)["rows"]
        self.assertEqual(sum(r["paired"] for r in rows), 0)
        self.assertTrue(all(r["uniquePerDollar"] is None for r in rows))
        with self.assertRaises(FileExistsError):
            study.run(a, self.trial)
        self.assertEqual(len(self.prompts), 1)

    @unittest.skipUnless(shutil.which("node"), "Control generator requires Node")
    def test_control_oracles_and_dry_run(self):
        root = self.folder / "controls"
        self.assertEqual(
            guide_controls.create(root), dict(cases=24, checked=1430, providerCalls=0)
        )
        truth = json.loads((root / "truth.json").read_text())
        self.assertEqual(sum(r["expected"] == "clean" for r in truth.values()), 12)
        args = self.args
        args.live = False
        args.db = root / "study.sqlite"
        args.config = [root / (k + ".json") for k in guide_controls.PROFILES]
        args.limit = 24
        args.repeats = 1
        self.assertEqual(study.run(args, self.trial)["calls"], 192)
        self.assertFalse(self.prompts)

    def test_copied_example_rejected_on_new_admissions(self):
        job = {"first": 1, "last": 7}
        example = json.loads(sweep.format_hint(job).splitlines()[-1])
        self.assertEqual(sweep.validate(example, job, archived=True)["verdict"], "bug")
        self.assertEqual(sweep.validate(example, job)["verdict"], "incomplete")
        self.assertEqual(
            sweep.validate(dict(example, summary="Checked quantities."), job)[
                "verdict"
            ],
            "incomplete",
        )
        self.assertEqual(
            sweep.validate(dict(example, verdict="clean", findings=[]), job)["verdict"],
            "incomplete",
        )
        self.assertEqual(
            sweep.validate(
                dict(
                    example, verdict="clean", findings=[], summary="Checked quantities."
                ),
                job,
            )["verdict"],
            "clean",
        )
