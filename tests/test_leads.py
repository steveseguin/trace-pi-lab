"""Regression checks for replay cost, scope, source mapping and independent labels."""

import json
import tempfile
import unittest
from pathlib import Path

from lab.enterprise import catalog, insights, lead_report, leads, replay, sweep, web
from lab.v2.index import digest

ROOT = Path(__file__).resolve().parents[1] / "examples" / "enterprise"
ROW = {
    "file": "stock.js",
    "line": 3,
    "description": "An external allegation",
    "id": "private-A",
    "model": "scanner-A",
}
PRIORITY = {"priority": "P3"}


class LeadsTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.folder / "sample.sqlite"
        self.db = catalog.connect(self.path)
        self.addCleanup(self.db.close)
        self.cfg = json.loads((ROOT / "inventory.json").read_text())
        self.gen = catalog.refresh(self.db, ROOT, self.cfg)["generation"]
        self.arms = [
            dict(self.cfg, profile={"provider": "local", "model": model, "port": 8099})
            for model in ("small", "large")
        ]
        self.queries = []

    def add(self, *rows, **opts):
        return leads.ingest(
            self.db, name="sample.json", text=json.dumps(rows or [ROW]), **opts
        )

    def trial(self, work, prompt, until, budget, **kwargs):
        self.queries.append((prompt, kwargs))
        self.assertTrue(kwargs["packet_only"])
        self.assertEqual(budget.tools, 0)
        verdict = "bug" if kwargs["model"] == "small" else "clean"
        if "checks" in prompt:
            answer = {
                "verdict": verdict,
                "checks": [{"verdict": verdict, "reason": "View the output."}],
            }
        else:
            answer = {
                "verdict": verdict,
                "line": 3,
                "summary": "Checked units.",
                "findings": (
                    [
                        dict(
                            line=3,
                            priority="P2",
                            title="Gram mismatch",
                            trigger="send 10g",
                            expected="0.01",
                            actual="10",
                            impact="stock lost",
                        )
                    ]
                    if verdict == "bug"
                    else []
                ),
            }
        return {
            "tokens": 101,
            "turns": 1,
            "httpResponses": 1,
            "status": "ok",
            "seconds": 0.5,
        }, answer

    def test_import_requires_a_matching_preview_when_requested(self):
        import argparse

        from lab.enterprise import lead_cli

        parser = argparse.ArgumentParser()
        lead_cli.configure(parser.add_subparsers())
        report = self.folder / "claims.json"

        def run(*flags):
            args = parser.parse_args(["leads", "import", str(report), *flags])
            return lead_cli.apply(self.db, **vars(args))

        report.write_text(json.dumps([ROW]))
        batch = run("--preview")["batch"]
        report.write_text(json.dumps([dict(ROW, line=2)]))
        with self.assertRaisesRegex(ValueError, "report changed"):
            run("--expect-batch", batch)
        self.assertEqual(
            self.db.execute("select count(*) from lead_batches").fetchone()[0], 0
        )
        report.write_text(json.dumps([ROW]))
        self.assertFalse(run("--expect-batch", batch)["existing"])
        self.assertTrue(run("--expect-batch", batch)["existing"])

    def test_same_seed_pairs_the_same_report_across_evidence_settings(self):
        rows = [dict(ROW, id=str(n), description=f"Claim {n}") for n in range(100)]
        self.add(*rows)
        before = leads.load(self.db, sample=25)
        context = dict(
            self.cfg,
            facts=[
                {
                    "kind": "terminology",
                    "path": "stock/stock.js",
                    "line": 1,
                    "minutes": 1,
                    "statement": "Stock uses kilograms.",
                }
            ],
            factEvidence=1,
        )
        catalog.refresh(self.db, ROOT, context)
        self.add(*reversed(rows))
        after = leads.load(self.db, sample=25)
        self.assertNotEqual(before["scope"], after["scope"])
        self.assertNotEqual(before["batch"], after["batch"])
        self.assertEqual(
            [i["claim"] for i in before["items"]], [i["claim"] for i in after["items"]]
        )
        self.assertFalse(
            {i["id"] for i in before["items"]} & {i["id"] for i in after["items"]}
        )
        self.assertEqual(before["selection"], after["selection"])
        self.assertEqual(
            before["selection"], replay.run(self.db, sample=25)["selection"]
        )
        all_cases = leads.load(self.db)["items"]
        historic = sorted(all_cases, key=lambda i: digest(["pilot", i["id"]]))[:25]
        old = lead_report.report(self.db, sample=25, legacy_sample=True)
        self.assertEqual([i["id"] for i in historic], [i["id"] for i in old["items"]])
        self.assertEqual(
            old["selection"],
            replay.run(self.db, sample=25, legacy_sample=True)["selection"],
        )

    def test_failed_verification_does_not_trigger_paid_dispute(self):
        self.add()

        def capped(*args, **kwargs):
            return {
                "tokens": 100,
                "httpResponses": 1,
                "turns": 1,
                "status": "length",
            }, None

        options = {"mode": "verify", "live": True}
        replay.run(self.db, configs=self.arms[1:], trial=self.trial, **options)
        replay.run(self.db, configs=self.arms[:1], trial=capped, **options)
        counts = lead_report.report(self.db)["counts"]
        self.assertEqual(counts.get("disputed", 0), 0)
        self.assertEqual(counts["incomplete"], 1)
        self.assertEqual(
            replay.run(self.db, mode="challenge", disputed=True)["targets"], 0
        )
        replay.run(
            self.db, configs=self.arms[:1], trial=self.trial, retry=True, **options
        )
        self.assertEqual(
            replay.run(self.db, mode="challenge", disputed=True)["targets"], 1
        )

    def test_valid_uncertainty_still_qualifies_for_challenge(self):
        self.add()

        def unresolved(*args, **kwargs):
            return {"tokens": 100, "httpResponses": 1, "turns": 1, "status": "ok"}, {
                "verdict": "uncertain",
                "checks": [{"verdict": "uncertain", "reason": "Unknown deployment"}],
            }

        replay.run(self.db, mode="verify", live=True, trial=unresolved)
        self.assertEqual(replay.run(self.db, mode="challenge", disputed=True)["targets"], 1)

    def test_large_repeated_report_and_sample(self):
        rows = [
            dict(ROW, id=str(n), description=f"Case {n % 2000}") for n in range(3000)
        ]
        preview = self.add(*rows, preview=True)
        self.assertEqual(leads.load(self.db)["items"], [])
        with self.assertRaises(ValueError):
            self.add(expected=preview["batch"])
        receipt = self.add(*rows, expected=preview["batch"])
        self.assertEqual(
            (receipt["rows"], receipt["unique"], receipt["regions"]), (3000, 2000, 1)
        )
        self.assertTrue(self.add(*rows)["existing"])
        chosen = leads.load(self.db, sample=100)
        self.assertEqual(len(chosen["items"]), 100)
        self.assertEqual(chosen, leads.load(self.db, sample=100))
        self.assertNotEqual(chosen, leads.load(self.db, sample=100, seed="different"))
        report = lead_report.report(self.db, offset=1960)
        self.assertEqual((report["counts"]["rows"], len(report["items"])), (3000, 40))
        self.assertEqual(report["blindRegions"], 1)
        filtered = lead_report.report(self.db, sample=100, search="no such claim")
        self.assertEqual(
            (filtered["blindRegions"], filtered["counts"]["ready"], filtered["total"]),
            (1, 100, 0),
        )
        self.assertEqual(
            replay.run(self.db, configs=self.arms, sample=100)["remaining"], 2
        )
        self.assertEqual(
            replay.run(self.db, configs=self.arms, sample=100, mode="verify")[
                "remaining"
            ],
            200,
        )
        self.assertFalse(self.queries)

    def test_source_anchors_move_or_remain_unresolved(self):
        snippet = (ROOT / "stock/stock.js").read_text().splitlines()[2]
        rows = [
            dict(ROW, revision="0" * 40),
            dict(ROW, line=120),
            dict(ROW, snippet="not here"),
            dict(ROW, file="../../some/file"),
            dict(ROW, file="stock/stock.js", line=2, snippet=snippet),
        ]
        r = self.add(*rows)
        self.assertEqual(
            r["mapping"], {"stale": 2, "out of range": 1, "missing": 1, "relocated": 1}
        )
        self.assertEqual(leads.load(self.db, sample=5)["items"][0]["first"], 3)
        self.assertEqual(lead_report.report(self.db, kind="unmapped")["total"], 4)
        for bad in (dict(ROW, line=0), dict(ROW, line="x"), dict(ROW, endLine=2), {}):
            with self.assertRaises(ValueError):
                self.add(bad)
        self.assertEqual(len(leads.load(self.db)["batches"]), 1)

    def test_tsv_keeps_empty_fields_and_ignores_trailing_blank_rows(self):
        for extra in ("\n\t\t\t\n", "\r\n  \r\n", "\n\t\t\t\t\n\n"):
            with self.subTest(extra=extra):
                text = "\ufeff\t\t\t\r\nfile\tline\ttitle\tmodel\r\nstock.js\t3\tunits\t" + extra
                rows = leads.parse("report.tsv", text)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["model"], "")
        with self.assertRaisesRegex(ValueError, "columns"):
            leads.parse("report.tsv", "file\tline\ttitle\nstock.js\t3\n")

    def test_local_formats(self):
        sarif = {
            "runs": [
                {
                    "results": [
                        {
                            "message": {"text": "units"},
                            "locations": [
                                {
                                    "physicalLocation": {
                                        "artifactLocation": {"uri": "stock%2Fstock.js"},
                                        "region": {"startLine": 3},
                                    }
                                }
                            ],
                        }
                    ]
                }
            ]
        }
        for name, text in (
            (
                "a.md",
                "| File | Line | Title |\n|---|---|---|\n| stock.js | 3 | units |",
            ),
            ("blank.tsv", "file\tline\tdescription\tmodel\nstock.js\t3\tunits\t\n"),
            ("a.tsv", "file\tline\tdescription\nstock.js\t3\tunits"),
            ("a.csv", 'path,title\n"stock/stock.js:3","units, grams"'),
            ("a.sarif", json.dumps(sarif)),
            ("a.jsonl", json.dumps(ROW)),
            ("a.json", json.dumps({"issues": [ROW]})),
        ):
            with self.subTest(name=name):
                self.assertEqual(
                    leads.ingest(self.db, name=name, text=text)["ready"], 1
                )

    def test_blind_masking_cost_and_decisions(self):
        batch = self.add(ROW, dict(ROW, description="Another lead"))["batch"]
        args = dict(
            configs=self.arms,
            count=6,
            workers=2,
            tokens=128000,
            live=True,
            trial=self.trial,
        )
        result = replay.run(self.db, **args)
        self.assertEqual(result["batchResult"]["tokens"], 202)
        self.assertEqual(len(self.queries), 2)
        self.assertEqual(self.queries[0][0], self.queries[1][0])
        for text in ("external allegation", "Another lead", "private-A", "scanner-A"):
            self.assertNotIn(text, self.queries[0][0])
        self.assertEqual(replay.run(self.db, **args)["batchResult"]["attempted"], 0)
        self.assertFalse(insights.snapshot(self.db)["scorecard"])
        self.assertEqual(
            self.db.execute("select count(*) from sweep_results").fetchone()[0], 0
        )
        data = lead_report.report(self.db)
        self.assertEqual(data["counts"]["match"], 2)
        first, second = data["items"]
        info = lead_report.detail(self.db, batch, first["id"])
        receipt = next(str(c["id"]) for c in info["reviews"] if c["verdict"] == "bug")
        grade = dict(
            batch=batch,
            issue=first["id"],
            version=0,
            status="confirmed",
            note="Fixture output",
            cause="units",
        )
        with self.assertRaises(ValueError):
            lead_report.grade(self.db, **grade, matches={"999": "same"})
        lead_report.grade(self.db, **grade, matches={receipt: "same"})
        with self.assertRaises(ValueError):
            lead_report.grade(self.db, **grade)
        lead_report.grade(
            self.db,
            **dict(grade, issue=second["id"], status="rejected"),
            matches={receipt: "different"},
        )
        data = lead_report.report(self.db)
        self.assertEqual(data["namedCauses"], 1)
        self.assertEqual(sum(s["tokens"] for s in data["scores"]), 202)
        self.assertEqual(sorted(s["hitRate"] for s in data["scores"]), [0.0, 1.0])
        self.assertEqual(data["pairs"][0]["both"], 1)
        self.assertEqual(data["counts"].get("disputed", 0), 0)

    def test_paired_verification_dispute_and_resume(self):
        self.add()
        args = dict(
            configs=self.arms, mode="verify", live=True, trial=self.trial, count=2
        )
        self.assertEqual(replay.run(self.db, **args)["remaining"], 1)
        self.assertEqual(replay.run(self.db, **args)["remaining"], 0)
        self.assertIn("An external allegation", self.queries[0][0])
        self.assertNotIn("scanner-A", self.queries[0][0])
        self.assertEqual(lead_report.report(self.db)["counts"]["disputed"], 1)
        replay.run(
            self.db, live=True, trial=self.trial, mode="challenge", disputed=True
        )
        self.assertIn("Countercheck", self.queries[-1][0])
        self.assertNotIn("View the output", self.queries[-1][0])
        self.assertEqual(lead_report.report(self.db)["counts"]["open"], 1)

    def test_unmetered_loss_and_explicit_retry(self):
        self.add(ROW, dict(ROW, description="different"))

        def broken(*args, **kwargs):
            return {"tokens": 0, "httpResponses": 0, "turns": 0, "status": "idle"}, None

        args = dict(live=True, mode="verify", count=5, tokens=200000)
        result = replay.run(self.db, trial=broken, **args)
        self.assertEqual(result["batchResult"]["stop"], "incomplete accounting")
        self.assertEqual(result["batchResult"]["attempted"], 1)
        pending = lead_report.report(self.db, kind="incomplete")
        self.assertEqual(pending["total"], 1)
        self.assertEqual(pending["scores"][0]["failures"], {"Idle timeout": 1})
        self.assertEqual(
            replay.run(self.db, trial=self.trial, **args)["batchResult"]["attempted"], 1
        )
        self.assertEqual(
            replay.run(self.db, trial=self.trial, retry=True, **args)["batchResult"][
                "attempted"
            ],
            1,
        )
        score = lead_report.report(self.db)["scores"][0]
        self.assertEqual(lead_report.report(self.db, kind="incomplete")["total"], 0)
        self.assertEqual(score["failedAttempts"], 1)
        self.assertEqual(
            (score["seen"], score["attempts"], score["unmetered"], score["tokens"]),
            (2, 3, 1, 202),
        )

    def test_reuse_requires_exact_receipt_and_does_not_rebill(self):
        self.add()
        plan = sweep.setup(self.db, self.gen, False, "behavior")
        job = next(
            j
            for j in sweep.tasks(self.db, plan, 8, False)
            if j["path"] == "stock/stock.js"
        )
        prompt = sweep.render(self.db, self.gen, job)
        sweep.save(
            self.db,
            job,
            prompt,
            {"verdict": "clean", "metered": True, "metrics": {"tokens": 90}},
            begin=True,
        )
        self.db.execute("update sweep_results set prompt='different'")
        self.db.commit()
        self.assertEqual(replay.run(self.db, reuse_only=True)["reused"], 0)
        self.db.execute("update sweep_results set prompt=?", (digest(prompt),))
        self.db.commit()
        self.assertEqual(replay.run(self.db, reuse_only=True)["reused"], 1)
        self.assertEqual(lead_report.report(self.db)["scores"][0]["tokens"], 0)
        self.assertEqual(
            replay.run(self.db, trial=self.trial, live=True)["batchResult"][
                "attempted"
            ],
            0,
        )

    def test_no_automatic_hosted_submission_or_generation_mix(self):
        self.add()
        hosted = dict(
            self.cfg, profile=dict(provider="openai", model="gpt-6-luna", effort="low")
        )
        for c in (
            [hosted],
            [dict(self.cfg, environment="different")],
            self.arms[:1] * 2,
        ):
            with self.assertRaises(ValueError):
                replay.run(self.db, live=True, configs=c, trial=self.trial)
        self.assertFalse(self.queries)
        self.assertEqual(leads.load(self.db)["items"][0]["mapping"], "location")
        catalog.refresh(self.db, ROOT, self.arms[0])
        self.assertEqual(len(leads.load(self.db)["items"]), 1)
        catalog.refresh(self.db, ROOT, dict(self.cfg, environment="different"))
        self.assertFalse(leads.load(self.db)["items"])

    def test_http_rejects_unapproved_uploads_and_hosted_overrides(self):
        app = web.app_for(self.path, ROOT / "inventory.json", 8732).test_client()
        base = "http://127.0.0.1:8732"
        data = dict(name="a.json", text=json.dumps([ROW]), generation=self.gen)

        def post(path, data):
            return app.post(
                path,
                json=data,
                base_url=base,
                headers={"Origin": base, "X-Trace": "local"},
            )

        self.assertEqual(
            app.post("/leads/preview", json=data, base_url=base).status_code, 403
        )
        self.assertEqual(post("/leads/import", data).status_code, 400)
        batch = post("/leads/preview", data).get_json()["batch"]
        self.assertEqual(
            post("/leads/import", dict(data, expected=batch)).status_code, 200
        )
        self.assertEqual(
            post(
                "/control/leads",
                dict(
                    batch=batch,
                    mode="blind",
                    live=True,
                    generation=self.gen,
                    hosted=True,
                ),
            ).status_code,
            400,
        )

    def test_pinned_outline_has_line_anchors_without_report_hints(self):
        from lab.enterprise import outline

        self.add()
        sweep.setup(self.db, self.gen, False, "behavior")
        output = self.folder / "agent.md"
        outline.write(self.db, output)
        text = output.read_text()
        self.assertIn("stock/stock.js", text)
        self.assertIn("L2–4", text)
        self.assertIn("subtractKilograms", text)
        self.assertIn(self.cfg["repos"]["dispatch"]["revision"], text)
        self.assertNotIn("external allegation", text)
        with self.assertRaises(FileExistsError):
            outline.write(self.db, output)
        app = web.app_for(self.path, ROOT / "inventory.json", 8732).test_client()
        res = app.get(
            "/outline?generation=" + self.gen, base_url="http://127.0.0.1:8732"
        )
        self.assertEqual(res.get_data(as_text=True), text)
        self.assertIn("attachment", res.headers["Content-Disposition"])

    def test_failure_cutoff_survives_alternating_success_and_uncertainty(self):
        self.add(*(dict(ROW, description=str(i)) for i in range(6)))

        def partial(work, prompt, until, budget, **kwargs):
            metrics, answer = self.trial(work, prompt, until, budget, **kwargs)
            if kwargs["model"] == "small":
                return dict(metrics, status="length"), None
            return metrics, answer

        result = replay.run(
            self.db,
            configs=self.arms,
            mode="verify",
            live=True,
            trial=partial,
            count=12,
            max_failures=2,
            tokens=100000,
        )
        self.assertEqual(
            result["batchResult"],
            {"attempted": 3, "stop": "failure limit", "tokens": 303},
        )
        self.assertEqual(result["remaining"], 9)
        report = lead_report.report(self.db, kind="incomplete")
        self.assertEqual(report["total"], 2)
        counts = {s["profile"]["model"]: s["failures"] for s in report["scores"]}
        self.assertEqual(counts, {"small": {"Output cap": 2}, "large": {}})
