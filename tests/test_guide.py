"""Source documentation is isolated from review coverage and blind comparisons."""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from lab.enterprise import (
    campaign,
    catalog,
    doc_index,
    doc_notes,
    guide,
    monitor,
    outline,
    sweep,
    web,
)

ROOT = Path(__file__).resolve().parents[1] / "examples/enterprise"
PATH = "stock/stock.js"
NOTE = dict(
    observed="The receiver subscribes to dispatch.",
    line=3,
    steps=["Subscribe once."],
    intent={"text": "Stock is in kilograms.", "line": 1},
    assumptions=["Assume one warehouse."],
)


class GuideTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.folder / "sample.sqlite"
        self.db = catalog.connect(self.path)
        self.addCleanup(self.db.close)
        self.cfg = json.loads((ROOT / "inventory.json").read_text())
        self.gen = catalog.refresh(self.db, ROOT, self.cfg)["generation"]
        self.prompts = []
        self.note = NOTE

    def trial(self, work, prompt, until, budget, **kwargs):
        self.prompts.append(prompt)
        return dict(tokens=111, turns=1, httpResponses=1, status="ok"), dict(
            verdict="clean",
            line=1,
            summary="Reviewed",
            findings=[],
            documentation=self.note,
        )

    def run_pass(self, name="general", **kwargs):
        self.prompts.clear()
        plan = sweep.setup(self.db, self.gen, review_pass=name)
        result = sweep.run(
            self.db,
            gen=self.gen,
            plan=plan,
            count=2,
            workers=1,
            seconds=30,
            tokens=200000,
            retry=False,
            live=True,
            hosted=False,
            trial=self.trial,
            **kwargs
        )
        self.assertEqual(result["attempted"], 2)
        return plan

    def test_cached_static_source_functions_and_legacy_upgrade(self):
        s = guide.summary(self.db, search="ReCeIvE")
        self.assertEqual([f["path"] for f in s["files"]], [PATH])
        self.assertEqual(s["counts"]["functions"], 3)
        with patch.object(doc_index, "extract", side_effect=AssertionError):
            catalog.refresh(self.db, ROOT, self.cfg)
            self.assertEqual(doc_index.build(self.db, self.gen), 0)
        with self.db:
            self.db.execute("delete from doc_index")
        self.assertEqual(guide.summary(self.db)["counts"]["indexed"], 0)
        self.assertIn("CALL bus.subscribe", "\n".join(outline.lines(self.db)))
        self.assertEqual(doc_index.build(self.db, self.gen), 2)
        self.assertEqual(
            guide.page(self.db, self.gen, PATH)["symbols"][0]["steps"][0][0], 3
        )
        campaign.apply(self.db)
        link = guide.page(self.db, self.gen, PATH)["links"][0]
        self.assertEqual(link["path"], "dispatch/Dispatch.java")
        self.assertIsNotNone(
            guide.excerpt(self.db, self.gen, link["path"], link["line"])["job"]
        )

    def test_language_steps_and_limits(self):
        state, defs = doc_index.extract(
            "a.ts",
            "class A { f(x:number){ if(x){ return x; } else { throw Error(); } } }",
        )
        self.assertEqual((state, defs[0]["name"]), ("parsed", "A.f"))
        self.assertEqual(
            [(s[1], s[2]) for s in defs[0]["steps"]],
            [(0, "IF"), (1, "RETURN"), (0, "ELSE"), (1, "THROW")],
        )
        code = "def f(x):\n if x:\n  return 1\n elif y:\n  return 2\n else:\n  return 3"
        self.assertEqual(
            [s[2] for s in doc_index.extract("x.py", code)[1][0]["steps"]],
            ["IF", "RETURN", "ELSE IF", "RETURN", "ELSE", "RETURN"],
        )
        self.assertEqual(doc_index.extract("a.ts", "function f( {")[0], "partial")
        self.assertEqual(doc_index.extract("a.txt", "words"), ("lines", []))
        _, defs = doc_index.extract("a.tsx", "const view = (x:number) => <p>{x}</p>;")
        self.assertEqual(defs[0]["steps"][0][2], "RETURN")
        _, defs = doc_index.extract("a.js", "function f(){\n" + "ping();\n" * 54 + "}")
        self.assertTrue(defs[0]["truncated"])
        self.assertEqual(len(defs[0]["steps"]), 48)

    def test_approval_export_and_prompt_history(self):
        general = self.run_pass()
        self.assertTrue(all(doc_notes.ASK in p for p in self.prompts))
        self.assertNotIn(NOTE["observed"], "\n".join(outline.lines(self.db)))
        row = doc_notes.notes(self.db, self.gen, PATH)[0]
        self.assertEqual(row["origin"], "review")
        args = dict(
            generation=self.gen,
            note=row["id"],
            version=0,
            state="approved",
            reason="Read source L1–3",
        )
        doc_notes.decide(self.db, **args)
        with self.assertRaisesRegex(ValueError, "changed"):
            doc_notes.decide(self.db, **args)
        markdown = "\n".join(outline.lines(self.db))
        self.assertIn(NOTE["observed"], markdown)
        self.assertIn("Unverified assumption", markdown)
        connected = self.run_pass("connected", use_docs=True)
        self.assertIn(NOTE["observed"], self.prompts[-1])
        self.assertNotIn("warehouse", self.prompts[-1])
        self.run_pass("behavior", use_docs=True)
        self.assertNotIn(NOTE["observed"], "".join(self.prompts))
        doc_notes.decide(self.db, **dict(args, version=1, state="retired"))
        self.assertNotIn(NOTE["observed"], "\n".join(outline.lines(self.db)))
        for plan in (general, connected):
            self.assertEqual(
                sweep.audit(self.db, self.gen, plan)["promptHashesChecked"], 2
            )

    def test_malformed_note_does_not_lose_a_review(self):
        for fields in [
            dict(line=True),
            dict(line=15),
            dict(steps=[]),
            dict(intent={"text": "bad", "line": 0}),
            dict(observed="\ud800"),
            dict(steps=["a"] * 6),
        ]:
            self.assertIsNone(
                doc_notes.validate(dict(NOTE, **fields), dict(first=1, last=4))
            )
        self.note = dict(NOTE, line=100)
        plan = self.run_pass()
        self.assertEqual(guide.summary(self.db)["counts"]["drafts"], 0)
        self.assertEqual(sweep.audit(self.db, self.gen, plan)["promptHashesChecked"], 2)
        answers = [
            json.loads(row[0])
            for row in self.db.execute("select result from sweep_results")
        ]
        self.assertTrue(
            all(
                a["verdict"] == "clean" and a.get("documentationSkipped")
                for a in answers
            )
        )

    def test_compatible_snapshot_and_invalidation(self):
        guide.fill(self.db, live=True, path=PATH, trial=self.trial)
        row = doc_notes.notes(self.db, self.gen, PATH)[0]
        other = dict(self.cfg, profile=dict(self.cfg["profile"], model="second"))
        gen = catalog.refresh(self.db, ROOT, other)["generation"]
        self.assertEqual(guide.fill(self.db, path=PATH)["planned"], 0)
        self.assertEqual(doc_notes.notes(self.db, gen, PATH)[0]["id"], row["id"])
        self.assertEqual(guide.summary(self.db)["usage"]["attempts"], 0)
        shutil.copytree(ROOT, self.folder / "new")
        changed = self.folder / "new" / PATH
        changed.write_text(changed.read_text() + "\n// changed\n")
        other["repos"]["stock"]["hashes"]["stock.js"] = hashlib.sha256(
            changed.read_bytes()
        ).hexdigest()
        new = catalog.refresh(self.db, self.folder / "new", other)["generation"]
        self.assertEqual(doc_notes.notes(self.db, new, PATH), [])
        self.assertEqual(guide.fill(self.db, path=PATH)["planned"], 1)
        for generation in (gen, new):
            with self.assertRaisesRegex(ValueError, "inventory changed"):
                doc_notes.decide(
                    self.db,
                    generation=generation,
                    note=row["id"],
                    version=0,
                    state="approved",
                    reason="Checked",
                )

    def test_fill_missing_retry_and_accounting(self):
        initial = campaign.apply(self.db)
        self.assertEqual(guide.fill(self.db, trial=self.trial)["planned"], 1)
        self.assertFalse(self.prompts)
        self.note = {}
        opts = dict(live=True, trial=self.trial, path=PATH)
        self.assertEqual(guide.fill(self.db, **opts)["usage"]["incomplete"], 1)
        self.assertEqual(guide.fill(self.db, **opts)["planned"], 0)
        self.note = NOTE
        summary = guide.fill(self.db, retry=True, **opts)
        self.assertEqual(summary["usage"]["tokens"], 222)
        self.assertEqual(guide.fill(self.db, retry=True, **opts)["planned"], 0)
        self.assertEqual(len(self.prompts), 2)
        self.assertEqual(guide.summary(self.db, kind="missing")["total"], 1)
        self.assertEqual(campaign.apply(self.db)["states"], initial["states"])
        self.assertEqual(
            self.db.execute("select count(*) from sweep_results").fetchone()[0], 0
        )
        observer = doc_notes.DraftOutput()
        self.assertEqual(
            observer.parse(json.dumps(dict(documentation=NOTE)))[0], "strict"
        )
        for raw in (
            "{}",
            '{"documentation":{},"documentation":{}}',
            '{"documentation":{},"verdict":"clean"}',
        ):
            self.assertEqual(observer.parse(raw)[0], "invalid")

    def test_no_docs_and_tight_budget(self):
        campaign.apply(
            self.db, live=True, trial=self.trial, collect_docs=False, count=10
        )
        self.assertTrue(self.prompts)
        self.assertTrue(all(doc_notes.ASK not in p for p in self.prompts))
        self.assertEqual(guide.summary(self.db)["counts"]["drafts"], 0)
        job = self.db.execute(
            "select * from sweep_jobs where plan=? limit 1",
            (sweep.plan_id(self.gen, False, "general"),),
        ).fetchone()
        self.assertEqual(
            doc_notes.supplement(self.db, self.gen, job, True, True, 900), ""
        )

    def test_manual_preview_without_model(self):
        catalog.refresh(self.db, ROOT, dict(self.cfg, profile={"provider": "local"}))
        result = guide.fill(self.db, path=PATH, trial=self.trial)
        self.assertEqual(result["preview"], [dict(path=PATH, first=1, last=4)])
        with self.assertRaisesRegex(ValueError, "local model"):
            guide.fill(self.db, path=PATH, trial=self.trial, live=True)
        self.assertFalse(self.prompts)

    def test_private_routes(self):
        app = Flask(__name__)
        app.register_blueprint(monitor.pages(self.path, example=True))
        self.assertEqual(app.test_client().get("/guide").status_code, 404)
        client = web.app_for(self.path, ROOT / "inventory.json", 8911).test_client()
        base = "http://127.0.0.1:8911"
        self.assertEqual(
            client.post("/guide/build", base_url=base, json={}).status_code, 403
        )
        self.assertEqual(
            client.get(
                "/guide?path=stock/stock.js&line=4000", base_url=base
            ).status_code,
            400,
        )
        self.assertEqual(
            client.get("/guide?path=../fake", base_url=base).status_code, 400
        )
        self.assertEqual(client.get("/guide", base_url=base).json["counts"]["files"], 2)
