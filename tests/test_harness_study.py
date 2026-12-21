"""Exercise the matched comparison and evidence retrieval without paid calls."""

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.enterprise import catalog, direct, module_evidence, neighbors, sweep
from scripts import harness_study as study


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db_path = self.root / "test.sqlite"
        self.db = catalog.connect(self.db_path)
        self.addCleanup(self.db.close)
        self.profile = {"provider": "openai", "model": "gpt-6-luna", "effort": "low"}
        source = {
            "src/convert.ts": "export function convert(x: number) { return x*2; }\n",
            "src/main.ts": 'import {convert as run} from "./convert.js";\n// Return twice this value\nexport function main(x: number) { return run(x); }',
            "src/main.spec.ts": 'import {main} from "./main";\nit("tracks the contract",()=>expect(main(4)).toBe(8));',
            "src/convert.test.ts": 'it("works",()=>expect(convert(8)).toBe(16));',
            "src/type.ts": 'import type {convert} from "./convert";\nconvert(99);',
            "src/misleading.ts": '// import {convert} from "./convert";\nconvert(22);',
            "package.json": '{"engines":{"node":">=20"}}',
        }
        for path, data in source.items():
            target = self.root / "tool" / path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_text(data)
        meta = {
            "revision": "a" * 40,
            "active": True,
            "paths": list(source),
            "hashes": {
                p: hashlib.sha256(v.encode()).hexdigest() for p, v in source.items()
            },
        }
        self.config = {
            "repos": {"tool": meta},
            "profile": self.profile,
            "moduleEvidence": 1,
        }
        self.path = "tool/src/convert.ts"

    def pin(self):
        gen = catalog.refresh(self.db, self.root, self.config)["generation"]
        plan = sweep.setup(self.db, gen, review_pass="connected")
        job = self.db.execute(
            "select * from sweep_jobs where plan=? and path=?", (plan, self.path)
        ).fetchone()
        return gen, job

    def test_scoped_static_calls_and_stable_prompts(self):
        gen, job = self.pin()
        text = neighbors.render(self.db, gen, job)
        for phrase in (
            "run(x)",
            "convert.test.ts",
            "main.spec.ts",
            "engines",
            "possible caller",
        ):
            self.assertIn(phrase, text)
        self.assertNotIn("misleading.ts", text)
        self.assertNotIn("type.ts", text)
        self.assertLessEqual(len(text), neighbors.MAX_CHARS)
        target = self.db.execute(
            "select * from sweep_jobs where plan=? and path=?",
            (job["plan"], "tool/src/main.ts"),
        ).fetchone()
        self.assertIn("possible callee convert", neighbors.render(self.db, gen, target))
        plain = sweep.render(self.db, gen, job, fresh=True, include_modules=False)
        with self.assertRaises(ValueError):
            sweep.render(self.db, gen, job, include_modules=False)
        self.config.pop("moduleEvidence")
        old, other = self.pin()
        self.assertEqual(sweep.render(self.db, old, other, fresh=True), plain)
        self.assertNotEqual(gen, old)
        with self.assertRaises(ValueError):
            neighbors.render(self.db, gen, job)
        self.config["moduleEvidence"] = 1
        gen, job = self.pin()
        self.assertEqual(text, neighbors.render(self.db, gen, job))

    def test_ambiguous_or_inactive(self):
        self.assertIsNone(
            module_evidence.resolve(
                self.path, "./foo.js", {"tool/src/foo.js", "tool/src/foo.ts"}
            )
        )
        self.assertIsNone(
            module_evidence.resolve(self.path, "../../tool/main", {"tool/main.js"})
        )
        self.assertIsNone(
            module_evidence.resolve(self.path, "library", {"tool/src/library.ts"})
        )
        for state in (False, None):
            self.config["repos"]["tool"]["active"] = state
            gen, job = self.pin()
            self.assertFalse(neighbors.render(self.db, gen, job))
        self.config["moduleEvidence"] = True
        with self.assertRaises(ValueError):
            self.pin()

    def test_blind_schedule_and_meter_tampering(self):
        self.pin()
        for mode in (None, [self.path]):
            with study.snapshot(self.db_path) as db:
                plan, packets, jobs = study.prepare(
                    db, [self.profile], 3, 3, 123, 1700, mode
                )
            folder = self.root / ("plain" if mode is None else "modules")
            folder.mkdir()
            (folder / "plan.json").write_text(json.dumps(plan))
            study_run = study.Study(folder, plan["profiles"], packets)
            for job in jobs:
                prompt = study_run.render(None, None, job)
                data = direct.request_body(self.profile["model"], "low", prompt, 1700)
                metrics = {
                    "promptHash": hashlib.sha256(prompt.encode()).hexdigest(),
                    "requestHash": hashlib.sha256(data).hexdigest(),
                    "seconds": 1,
                    "tokens": 8,
                    "estimatedNanoUsd": 800,
                    "status": "ok",
                    "httpResponses": 1,
                    "turns": 1,
                    "budget": {"output": 1700},
                }
                result = {"verdict": "clean", "metered": True, "metrics": metrics}
                study_run.save(None, job, prompt, {}, True)
                study_run.save(None, job, prompt, result)
            self.assertEqual(study.audit(folder, self.db_path)[0], plan)
            rows = study.audit(folder, self.db_path)[1]
            counts = study.summarize(study.observations(plan, rows, []))
            self.assertTrue(all(r["attempts"] == len(packets) * 3 for r in counts))
            row = next(
                r for r in rows if plan["profiles"][r["arm"]]["worker"] == "direct"
            )
            row["result"]["metrics"]["requestHash"] = "modified"
            (folder / f"{row['sequence']:06}.json").write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, "Different request body"):
                study.audit(folder, self.db_path)

    def test_no_live_or_hosted_approval(self):
        self.pin()
        args = unittest.mock.Mock(
            db=self.db_path,
            config=[],
            limit=1,
            repeats=1,
            seed=412,
            output_tokens=1200,
            module_target=None,
            live=False,
            allow_hosted=False,
        )
        with patch.object(sweep, "dispatch", side_effect=AssertionError):
            self.assertEqual(study.run(args)["calls"], 3)
            args.live = True
            with self.assertRaisesRegex(ValueError, "allow-hosted"):
                study.run(args)


class PublishedComparisonTests(unittest.TestCase):
    def test_html_reconciles_with_receipts_and_paired_units(self):
        from scripts import harness_report

        rows = harness_report.read()
        self.assertEqual(len(rows), 666)
        self.assertEqual(sum(r["tokens"] for r in rows), 798566)
        data = harness_report.report(rows)
        self.assertEqual(data["timing"]["fixed"]["pairs"], 174)
        self.assertEqual(data["timing"]["fixed"]["directFaster"], 141)
        html = (harness_report.FOLDER / "index.html").read_text()
        embedded = json.loads(html.split("const report=", 1)[1].split(";\n", 1)[0])
        self.assertEqual(embedded, data)
        enriched = next(
            g
            for g in data["groups"]
            if g["study"] == "ts-evidence"
            and g["model"] == "luna"
            and g["worker"] == "modules"
        )
        self.assertEqual(
            (enriched["detected"], enriched["faults"], enriched["flags"]), (10, 12, 0)
        )

    def test_campaign_pilot_pairs_and_costs(self):
        from scripts import harness_report

        with (harness_report.FOLDER / "campaign.csv").open() as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 98)
        self.assertEqual(sum(int(r["tokens"]) for r in rows), 83125)
        self.assertEqual(sum(int(r["nanoUsd"]) for r in rows), 15476050)
        for model, found, flags in (("luna", 12, 0), ("mini", 5, 9)):
            group = [r for r in rows if r["discovery"] == model]
            scans = [r for r in group if r["stage"] == "discovery"]
            self.assertEqual(len(scans), 24)
            self.assertEqual(sum(r["decision"] == "confirmed" for r in scans), found)
            self.assertEqual(
                sum(r["expected"] == "clean" and r["verdict"] == "bug" for r in scans),
                flags,
            )
            cases = {r["case"]: r["decision"] for r in scans if r["verdict"] == "bug"}
            for checker in ["luna", "mini"] if model == "mini" else ["luna"]:
                checks = [
                    r for r in group if r["stage"] == "check" and r["model"] == checker
                ]
                self.assertEqual(len(checks), len(cases))
                self.assertEqual({r["case"]: r["decision"] for r in checks}, cases)
                backed = [r for r in checks if r["verdict"] == "bug"]
                self.assertEqual(
                    sum(r["expected"] == "clean" for r in backed),
                    5 if checker == "mini" else 0,
                )
                self.assertEqual(
                    sum(r["decision"] == "confirmed" for r in backed),
                    3 if model == "mini" else 9,
                )

    def test_module_controls_exercise_both_halves(self):
        import shutil

        from scripts import module_controls

        if not shutil.which("node"):
            self.skipTest("Install Node for generated control execution")
        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cases"
        self.assertEqual(module_controls.create(root)["cases"], 24)
        targets = json.loads((root / "targets.json").read_text())
        with study.snapshot(root / "study.sqlite") as db:
            p = catalog.pin(db)[1]["profile"]
            _plan, packets, jobs = study.prepare(db, [p], 24, 1, 9127, 1700, targets)
            self.assertEqual(len(jobs), 48)
            for job, full, plain in packets.values():
                self.assertIn("endpoint.ts", full)
                self.assertIn("calculate.spec.ts", full)
                self.assertNotIn("endpoint.ts", plain)
                self.assertNotIn("calculate.spec.ts", plain)
                self.assertNotIn("truth.json", full)
                self.assertFalse(
                    any(
                        path.split("/")[0] + "/" in full
                        for path in targets
                        if path != job["path"]
                    )
                )
