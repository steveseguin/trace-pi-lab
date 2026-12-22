"""Development checks for the independent inventory and evaluator."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from lab.enterprise.__main__ import apply
from lab.enterprise.catalog import (
    analyze,
    connect,
    coverage,
    pin,
    refresh,
    rollback,
    validate,
)
from lab.enterprise.evaluate import FAMILIES, measure, paired, schedule, site, transfer
from lab.enterprise.runner import execute, report, verify
from lab.enterprise.search import packet, starts
from lab.enterprise.web import app_for
from lab.v2.slice import commit
from scripts.enterprise_refresh import run

ROOT = Path(__file__).resolve().parents[1] / "examples/enterprise"


def response(verdict="bug", metered=True):
    chosen = {
        "title": "units",
        "trigger": "1000g",
        "behavior": "expected 1 kg, lost 1000",
        "impact": "wrong count",
        "test": "weigh one item",
        "priority": "P2",
        "evidence": [
            {"path": "stock/stock.js", "line": 3},
            {"path": "dispatch/Dispatch.java", "line": 4},
        ],
    }
    return (
        {
            "tokens": 45 if metered else 0,
            "turns": 1,
            "httpResponses": 1,
            "tools": {},
            "status": "ok",
        },
        {
            "summary": "weight",
            "verdict": verdict,
            "findings": [chosen] if verdict == "bug" else [],
        },
    )


class EnterpriseTest(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((ROOT / "inventory.json").read_text())
        self.conn = connect(":memory:")
        self.addCleanup(self.conn.close)
        self.gen = refresh(self.conn, ROOT, self.m)["generation"]

    def test_blind_inputs(self):
        for field in [
            "target",
            "diff",
            "line",
            "cause",
            "label",
            "witness",
            "incident",
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate({**self.m, field: 1})
        with self.assertRaises(ValueError):
            apply(self.conn, "explore", change={})
        for path in [
            "../X.java",
            "/a.java",
            "a/../../q.js",
            "a/.git/b.js",
            "agent.md",
            "AGENTS.md",
            ".secret",
            "private.key",
            "config.env",
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate({"repos": {"x": {"paths": [path], "revision": "a" * 40}}})

    def test_git_approved_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rev = commit(
                root,
                "service",
                {
                    "A.java": "class A {int f(){return 2;}}",
                    "unapproved.txt": "excluded",
                },
            )
            m = {"repos": {"service": {"paths": ["A.java"], "revision": rev}}}
            metrics = refresh(self.conn, root, m)
            self.assertEqual(metrics["excluded"], {"service": ["unapproved.txt"]})
            self.assertEqual(coverage(self.conn)["unknown"], ["service"])
            self.assertEqual(
                packet(self.conn, "service/A.java", 1)["excerpts"][0]["name"], "f"
            )

    def test_reuse_unknown_and_rollback(self):
        bundle = execute(self.conn)
        self.assertEqual(verify(self.conn, bundle)["replayed"], 1)
        self.m["repos"]["dispatch"]["active"] = None
        out = refresh(self.conn, ROOT, self.m)
        self.assertEqual(out["reused"], 2)
        self.assertNotEqual(out["generation"], self.gen)
        self.assertFalse(report(self.conn, bundle["run"])["current"])
        with self.assertRaisesRegex(ValueError, "stale"):
            verify(self.conn, bundle)
        a = execute(self.conn, live=True, trial=Mock(return_value=response()))[
            "attempts"
        ][0]
        self.assertEqual(a["verdict"], "uncertain")
        self.assertEqual(a["findings"][0]["state"], "withheld")
        rollback(self.conn, self.gen)
        self.assertEqual(verify(self.conn, bundle)["verifiedCauses"], 0)

    def test_bad_refresh_preserves_published_snapshot(self):
        self.m["repos"]["stock"]["hashes"]["stock.js"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "digest"):
            refresh(self.conn, ROOT, self.m)
        self.assertEqual(pin(self.conn)[0], self.gen)
        with self.assertRaisesRegex(ValueError, "unknown generation"):
            rollback(self.conn, "made-up")

    def test_assistance(self):
        fact = {
            "kind": "journey",
            "path": "stock/stock.js",
            "line": 2,
            "minutes": 7,
            "statement": "stock is kg",
        }
        self.m["facts"] = [fact]
        refresh(self.conn, ROOT, self.m)
        self.assertEqual(
            packet(self.conn, "dispatch/Dispatch.java", 4)["assertions"], [fact]
        )
        for n in [18, 21]:
            self.m["facts"] = [fact] * n
            with self.assertRaisesRegex(ValueError, "assistance"):
                validate(self.m)
        fact["line"] = 1000
        self.m["facts"] = [fact]
        with self.assertRaisesRegex(ValueError, "unresolvable"):
            refresh(self.conn, ROOT, self.m)

    def test_malformed_facts_never_replace_the_current_snapshot(self):
        fact = {
            "kind": "journey",
            "path": "stock/stock.js",
            "statement": "Stock uses kilograms.",
            "line": 1,
            "minutes": 0.5,
        }
        validate(dict(self.m, facts=[fact]))
        for invalid in (
            None,
            {},
            [None],
            [{}],
            [dict(fact, statement="  ")],
            [dict(fact, minutes="5")],
            [dict(fact, minutes=True)],
            [dict(fact, line=True)],
            [dict(fact, line=2.5)],
            [dict(fact, path="stock/missing.js")],
            [dict(fact, path=[])],
            [fact, dict(fact, line=1000)],
        ):
            with self.subTest(facts=invalid):
                with self.assertRaisesRegex(ValueError, "facts"):
                    refresh(self.conn, ROOT, dict(self.m, facts=invalid))
                self.assertEqual(pin(self.conn)[0], self.gen)

    def test_sampling_and_deployments(self):
        for policy in ("uniform", "targeted"):
            jobs = list(starts(self.conn, self.gen, 128, 10, policy))
            self.assertEqual(jobs, list(starts(self.conn, self.gen, 128, 10, policy)))
            self.assertEqual(len({s["name"] for s in jobs}), 3)
        self.m["repos"]["stock"]["active"] = False
        refresh(self.conn, ROOT, self.m)
        self.assertNotIn(
            "stock/stock.js",
            [
                x["path"]
                for x in packet(self.conn, "dispatch/Dispatch.java", 3)["excerpts"]
            ],
        )
        with self.assertRaisesRegex(ValueError, "eligible"):
            packet(self.conn, "stock/stock.js", 3)

    def test_spring_metadata_and_parse_error(self):
        status, spans = analyze(
            "A.java",
            '@RequestMapping("/v3") class A { @GetMapping("/items/{id}") int read(int id){return store.get(id);} }',
        )
        self.assertEqual(status, "parsed")
        details = spans[0][4]
        self.assertEqual(details["handler"], "GET")
        self.assertIn("/v3/items/{}", details["routes"])
        self.assertIn(("store", "get"), details["calls"])
        self.assertEqual(analyze("A.java", "class A {void f(")[0], "parse-error")

    def test_replay_tamper_and_cross_service_citations(self):
        change = {
            "target": "dispatch/Dispatch.java",
            "line": 4,
            "diff": "weight update",
        }
        trial = Mock(return_value=response())
        out = execute(self.conn, change=change, live=True, trial=trial)
        self.assertTrue(trial.call_args.kwargs["packet_only"])
        self.assertEqual(trial.call_args.kwargs["local_port"], 8000)
        self.assertEqual(out["attempts"][0]["verdict"], "bug")
        self.assertTrue(verify(self.conn, out)["accounted"])
        out["attempts"][0]["findings"][0]["priority"] = "P1"
        with self.assertRaisesRegex(ValueError, "differs"):
            verify(self.conn, out)
        r = response()
        r[1]["findings"][0]["evidence"].pop()
        out = execute(
            self.conn,
            change={**change, "diff": "new"},
            live=True,
            trial=Mock(return_value=r),
        )
        self.assertEqual(out["attempts"][0]["verdict"], "uncertain")

    def test_interruption_cannot_be_retried(self):
        trial = Mock(side_effect=RuntimeError("interrupted"))
        with self.assertRaises(RuntimeError):
            execute(self.conn, live=True, trial=trial)
        with self.assertRaisesRegex(ValueError, "interrupted"):
            execute(self.conn, live=True, trial=trial)
        trial.assert_called_once()

    def test_accounting_and_hosted_consent(self):
        trial = Mock(return_value=response(metered=False))
        self.assertEqual(
            execute(self.conn, tokens=1200, trial=trial, live=True)["stop"], "budget"
        )
        trial.assert_not_called()
        self.assertFalse(execute(self.conn, trial=trial, live=True)["accounted"])
        with self.assertRaisesRegex(ValueError, "unmetered"):
            execute(self.conn, trial=trial, live=True)
        self.m["profile"] = {"provider": "nvidia"}
        refresh(self.conn, ROOT, self.m)
        with self.assertRaisesRegex(ValueError, "hosted"):
            execute(self.conn, trial=trial, live=True)
        trial.assert_called_once()

    def test_pause_resume_and_dry_run(self):
        out = execute(self.conn)
        self.assertFalse(out["accounted"])
        self.assertEqual(out["attempts"][0]["verdict"], "unreviewed")
        self.assertTrue(apply(self.conn, "pause", run=out["run"])["paused"])
        self.assertFalse(apply(self.conn, "resume", run=out["run"])["paused"])
        self.assertEqual(out, execute(self.conn))

    def test_refresh_regression(self):
        self.assertEqual(run(16)["staleDryRunsRejected"], 16)

    def test_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = app_for(
                Path(tmp) / "db", ROOT / "inventory.json", 8777
            ).test_client()
            base = "http://127.0.0.1:8777"
            headers = {"X-Trace": "local", "Origin": base}
            self.assertEqual(client.get("/").status_code, 403)
            self.assertEqual(
                client.post("/api/init", base_url=base, json={}).status_code, 403
            )
            for op in ["doctor", "init", "coverage", "explore"]:
                self.assertEqual(
                    client.post(
                        "/api/" + op, base_url=base, headers=headers, json={}
                    ).status_code,
                    200,
                )
            for body in [{"hosted": True}, {"config": "other.json"}, {"change": {}}]:
                self.assertEqual(
                    client.post(
                        "/api/explore", base_url=base, headers=headers, json=body
                    ).status_code,
                    400,
                )


class EvaluatorTest(unittest.TestCase):
    def test_site_confidence(self):
        rows = [
            {"cluster": i, "graded": True, "outcome": "correct" if i < 20 else "quiet"}
            for i in range(3000)
        ]
        self.assertGreater(site(rows[:1000])["perThousandUpper95"], 1)
        self.assertLess(site(rows)["perThousandUpper95"], 1)
        self.assertGreater(site(rows)["precisionLower95"], 0.8)
        with self.assertRaises(ValueError):
            site(rows + rows)
        self.assertEqual(paired([1, 2, 3, 4, 5])["signP"], 1 / 32)

    def test_complete_design_and_individual_failures(self):
        plan = schedule(
            list(range(280)),
            list("abcde"),
            {m: m + "-pinned" for m in FAMILIES},
            [1, 2, 3],
        )
        self.assertEqual(len(plan["fixed"]), 2800)
        self.assertEqual(plan["transferCeiling"], 375000000)
        labels = {
            s: {
                s + str(i): {"priority": "P2", "historical": True, "cross": True}
                for i in range(20)
            }
            for s in "abcde"
        }
        rows = []
        for assignment in plan["transfer"]:
            s, _model, arm, _seed = assignment
            alerts = [
                {
                    "cause": s + str(i),
                    "priority": "P2",
                    "confirmed": True,
                    "actionable": True,
                    "grader": "B",
                    "witness": "A",
                    "at": 2000,
                    "minutes": 4,
                }
                for i in range(12 if arm == "targeted" else 3)
            ]
            rows.append(
                {
                    "assignment": assignment,
                    "charges": {
                        "setup": 1000,
                        "review": 2000,
                        "verification": 0,
                        "failed": 100,
                    },
                    "seconds": 21,
                    "alerts": alerts,
                    "complete": True,
                    "metered": True,
                }
            )
        from lab.enterprise.objectives import assess
        from lab.v2.index import digest

        observations = [
            {
                "id": "fixture",
                "witness": "a",
                "grader": "b",
                "artifact": "proof",
                "family": "a",
                "causalChain": True,
                "falseRules": 0,
                "strongerCalls": 0,
                "investigations": 1,
                "rulesChecked": 1,
                "repeat": {
                    "baseline": 1000,
                    "current": 300,
                    "duplicates": 10,
                    "avoided": 9,
                    "sameInputs": True,
                    "unchangedOutcome": True,
                },
            }
        ]
        seal = digest([plan["commitment"], labels, rows, observations])
        extra = assess(plan, labels, rows, observations, seal)
        self.assertEqual(len(extra["checks"]), 12)
        self.assertTrue(extra["checks"]["yieldDouble"])
        self.assertTrue(extra["checks"]["savings"])
        self.assertTrue(extra["checks"]["avoidance"])
        self.assertIn("validIntegration", extra["unmeasured"])
        with self.assertRaisesRegex(ValueError, "commitment"):
            assess(plan, labels, rows, observations, "tampered")
        for invalid in ({"familiar": True}, {"family": "absent"}, {"falseRules": 2}):
            bad = [{**observations[0], **invalid}]
            with self.assertRaises(ValueError):
                assess(
                    plan,
                    labels,
                    rows,
                    bad,
                    digest([plan["commitment"], labels, rows, bad]),
                )
        # A self-consistent digest alone cannot establish matched seeds across arms.
        other = [(*plan["transfer"][0][:3], 99), *plan["transfer"][1:]]
        altered = dict(plan, transfer=other, commitment=digest([plan["fixed"], other]))
        with self.assertRaisesRegex(ValueError, "unmatched transfer"):
            transfer(altered, labels, [dict(rows[0], assignment=other[0]), *rows[1:]])
        result = transfer(plan, labels, rows)
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(result["labDecision"], "INCONCLUSIVE")
        with self.assertRaises(ValueError):
            transfer(plan, labels, rows[:-1])
        next(r for r in rows if r["assignment"][2] == "targeted")["alerts"][0][
            "priority"
        ] = "P1"
        self.assertFalse(transfer(plan, labels, rows)["checks"]["falseP1"])
        row = rows[0]
        row["metered"] = False
        with self.assertRaises(ValueError):
            measure(row, labels[row["assignment"][0]])

    def test_diagnostic_separates_families_and_models(self):
        from lab.enterprise.evaluate import diagnostic
        from lab.v2.index import digest
        from tests.test_v2 import synthetic

        cases, labels, reference, original, audit = synthetic()
        index = {(r["id"], r["arm"]): r for r in reference}
        models = {m: m + "-pin" for m in FAMILIES}
        plan = schedule(list(cases), list("abcde"), models, [101, 102, 103])
        rows = []
        grades = {}
        for i, m, a in plan["fixed"]:
            before = index[i, a]
            row = {**before, "model": m}
            rows.append(row)
            grades[digest(row)] = {**original[digest(before)], "hash": digest(row)}
        result = diagnostic(plan, models, cases, labels, rows, grades, audit)
        self.assertTrue(result["portabilityChecks"])
        self.assertEqual(result["familyWins"], 10)
        self.assertEqual(result["labDecision"], "INCONCLUSIVE")
        with self.assertRaisesRegex(ValueError, "reordered"):
            diagnostic(plan, models, cases, labels, rows[::-1], grades, audit)
        audit["independent"] = False
        self.assertFalse(
            diagnostic(plan, models, cases, labels, rows, grades, audit)[
                "portabilityChecks"
            ]
        )


class ConsoleTest(unittest.TestCase):
    def test_operator_console(self):
        import threading

        from werkzeug.serving import make_server

        from scripts.browser_support import (
            CHROMIUM_AVAILABLE,
            launch_chromium,
            sync_playwright,
        )

        if not (CHROMIUM_AVAILABLE and sync_playwright):
            self.skipTest("Chrome and Playwright required")
        with tempfile.TemporaryDirectory() as tmp:
            server = make_server("127.0.0.1", 0, lambda e, s: [])
            server.app = app_for(
                Path(tmp) / "db", ROOT / "inventory.json", server.server_port
            )
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with sync_playwright() as pw:
                    b = launch_chromium(pw)
                    page = b.new_page()
                    page.set_default_timeout(4500)
                    page.goto(f"http://127.0.0.1:{server.server_port}/advanced")
                    page.wait_for_function(
                        "document.querySelector('#state').textContent.startsWith('doctor')"
                    )
                    for op in (
                        "init",
                        "refresh",
                        "coverage",
                        "knowledge",
                        "explore",
                        "report",
                        "verify",
                        "pause",
                        "resume",
                        "rollback",
                        "review",
                    ):
                        if op == "review":
                            page.locator("#change").fill(
                                json.dumps(
                                    {
                                        "target": "dispatch/Dispatch.java",
                                        "line": 4,
                                        "diff": "approved change",
                                    }
                                )
                            )
                        page.locator(f"[data-op={op}]").click()
                        page.wait_for_function(
                            f"document.querySelector('#state').textContent.startsWith('{op} ·')"
                        )
                        if op == "review":
                            self.assertIn(
                                "stock/stock.js", page.locator("#view").inner_text()
                            )
                            self.assertIn(
                                "Dispatch.java", page.locator("#view").inner_text()
                            )
                        if op == "verify":
                            self.assertIn(
                                "1 attempt matched", page.locator("#view").inner_text()
                            )
                    b.close()
            finally:
                server.shutdown()
                worker.join()
                server.server_close()
