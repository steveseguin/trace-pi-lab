"""Negative and positive controls for the enterprise transfer experiments."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from lab.enterprise.catalog import analyze, connect, refresh
from lab.enterprise.knowledge import channel_terms, specialist
from lab.enterprise.lineage import compare, shapes
from lab.enterprise.registry import registry
from lab.enterprise.runner import execute, verify
from lab.enterprise.search import imported_boundaries, packet, starts
from lab.enterprise.study import ARMS, run
from lab.v2.slice import commit
from scripts.transfer_cases import design, export, scalar, scenario, witness
from tests.test_enterprise import ROOT, response


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = json.loads((ROOT / "inventory.json").read_text())
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        refresh(self.db, ROOT, self.config)

    def test_annotated_varargs_preserve_evidence(self):
        code = """class Labels {
    // café
    void print(String @example.Optional ... labels) {
        String pattern = "@Ignored...";
    }
}"""
        status, spans = analyze("Labels.java", code)
        self.assertEqual(status, "parsed")
        self.assertEqual(spans[0][:3], (3, 5, "print"))
        info = spans[0][4]
        self.assertEqual(info["parameters"], "(String @example.Optional ... labels)")
        self.assertEqual(info["parserRecovery"], "annotated-varargs")
        self.assertIn("@Ignored...", info["fields"])
        bad = code.replace("void print", "void ! print")
        self.assertEqual(analyze("Labels.java", bad)[0], "parse-error")
        config = export(self.dir, {"labels/Labels.java": code}, "demo")
        refresh(self.db, self.dir, config)
        p = packet(self.db, "labels/Labels.java", 3)
        self.assertIn("String @example.Optional ... labels", p["excerpts"][0]["text"])

    def test_channel_boundaries(self):
        self.assertFalse(
            channel_terms('throw new IllegalArgumentException("missing");', {})
        )
        self.assertFalse(channel_terms('resend("one"); obj.connection("two");', {}))
        self.assertEqual(
            channel_terms('bus.on("one", reader); send("two");', {}),
            {"one": ["reader"], "two": ["sender"]},
        )

    def test_focused_review(self):
        task = {"target": "dispatch/Dispatch.java", "line": 4, "diff": ""}
        a = execute(self.db, change=task, focused=True, compact=True)
        p = a["attempts"][0]["packet"]
        self.assertTrue(p["focused"])
        self.assertEqual(
            {x["path"] for x in p["excerpts"]},
            {"dispatch/Dispatch.java", "stock/stock.js"},
        )
        self.assertEqual(verify(self.db, a)["replayed"], 1)
        self.assertNotEqual(
            a["run"], execute(self.db, change=task, compact=True)["run"]
        )
        files = {
            "svc/Calc.java": """class Calc {
    int convert(int input) {
        if (input < 0) throw new IllegalArgumentException("unsupported");
        return input + 1;
    }
    int unrelated(int input) {
        if (input < 0) throw new IllegalArgumentException("unsupported");
        return input - 1;
    }
}"""
        }
        config = export(self.dir, files, "example")
        refresh(self.db, self.dir, config)
        p = packet(self.db, "svc/Calc.java", 2, focused=True)
        self.assertEqual([x["name"] for x in p["excerpts"]], ["convert"])

    def test_receiver_resolution_and_unknown_claims(self):
        sources = {
            "client": (
                "Order.java",
                """package store;
import sales.Quote;
class Order {
    Quote service;
    // Quote must never be below the stated minimum.
    int total(Quote quote){
        return service.compute(quote);
    }
}""",
            ),
            "api": (
                "Quote.java",
                "package sales; interface Quote {int compute(Quote q);}",
            ),
            "impl": (
                "Price.java",
                """package rates;
import sales.Quote;
class Price implements Quote {
    public int compute(Quote q) { return 1; }
    public int compute() { return 2; }
}""",
            ),
        }
        m = {"repos": {}}
        for repo, (name, content) in sources.items():
            m["repos"][repo] = {
                "paths": [name],
                "active": True,
                "revision": commit(self.dir, repo, {name: content}),
            }
        gen = refresh(self.db, self.dir, m)["generation"]
        self.assertIn(("client/Order.java", 6), imported_boundaries(self.db, gen))
        p = packet(self.db, "client/Order.java", 7)
        edge = p["knowledge"]["possibleCalls"][0]
        self.assertEqual(edge["member"], "Quote.compute/1")
        self.assertEqual(edge["line"], 7)
        self.assertEqual(edge["possibleTargets"], ["E2"])
        self.assertEqual(p["excerpts"][1]["start"], 4)
        self.assertEqual(p["knowledge"]["claims"][0]["status"], "unverified")
        self.assertEqual(p["knowledge"]["claims"][0]["line"], 5)
        evidence = registry(self.db, "minimum")
        self.assertEqual(evidence["totalIndexed"], 1)
        self.assertEqual(
            evidence["claims"][0]["revision"], m["repos"]["client"]["revision"]
        )
        self.assertEqual(evidence["claims"][0]["status"], "unverified")
        self.assertEqual(registry(self.db, "MINIMUM"), evidence)
        self.assertEqual(registry(self.db, "other")["claims"], [])
        jobs = list(starts(self.db, gen, 40721, 30, "imports"))
        self.assertEqual(len(jobs), len({(j["target"], j["line"]) for j in jobs}))
        self.assertTrue(
            any(j["intent"] == "imports" and not j["fallback"] for j in jobs)
        )

    def test_memory_scope_and_corruption(self):
        trial = Mock(return_value=response("clean"))
        common = {
            "live": True,
            "trial": trial,
            "memory": True,
            "change": {"target": "dispatch/Dispatch.java", "line": 4, "diff": "edited"},
        }
        first = execute(self.db, **common)
        repeat = execute(self.db, **common, seed=2)
        self.assertEqual(repeat["priorTokens"], first["tokens"])
        self.assertEqual(repeat["duplicatesAvoided"], 1)
        self.assertEqual(repeat["tokens"], 0)
        self.assertEqual(repeat["attempts"][0]["findings"], [])
        self.assertEqual(verify(self.db, repeat)["replayed"], 1)
        self.assertEqual(trial.call_count, 1)
        execute(self.db, **common, policy="uniform")
        execute(self.db, **common, challenge=True)
        self.assertEqual(trial.call_count, 3)
        self.db.execute("update memory set proof='altered'")
        with self.assertRaisesRegex(ValueError, "memory"):
            verify(self.db, repeat)
        self.config["environment"] = "other"
        refresh(self.db, ROOT, self.config)
        self.assertEqual(execute(self.db, **common)["duplicatesAvoided"], 0)

    def test_unknown_and_failed_results_never_reused(self):
        recall = Mock(return_value=response("uncertain"))
        for seed in (1, 2):
            out = execute(self.db, live=True, memory=True, trial=recall, seed=seed)
            self.assertFalse(out["duplicatesAvoided"])
        self.assertEqual(recall.call_count, 2)
        with self.assertRaises(ValueError):
            execute(self.db, memory=True)

    def test_replay_disputed_controls(self):
        root = Path(__file__).resolve().parents[1] / "results/transfer/challenged"
        for i in (1, 2):
            record = json.loads((root / f"{i}.json").read_text())
            name, broken, signature = design()[i]
            self.assertEqual(signature, record["signature"])
            self.assertEqual(record["attempt"]["verdict"], "clean")
            src = scenario(name, broken)
            refresh(self.db, self.dir, export(self.dir, src, record["model"]))
            dispute = record["attempt"]["counterevidence"]
            review, check = response(), response("clean")
            review[1].update(summary=dispute["summary"], findings=dispute["initial"])
            check[1].update(dispute["response"])
            trial = Mock(side_effect=[review, check])
            result = execute(
                self.db, live=True, hosted=True, trial=trial, challenge=True
            )
            a = result["attempts"][0]
            self.assertEqual(a["verdict"], "uncertain")
            self.assertEqual(a["counterevidence"]["response"], dispute["response"])
            self.assertEqual(trial.call_count, 2)

    def test_counterevidence(self):
        for i, (verdict, expected, actual, final) in enumerate(
            [
                ("clean", "100", "100", "uncertain"),
                ("bug", "100", "100", "uncertain"),
                ("clean", "100", "101", "uncertain"),
                ("bug", "1", "1000", "bug"),
                ("bug", "", "", "uncertain"),
            ]
        ):
            review = response()
            check = response("clean")
            check[1].update(
                {
                    "expected": expected,
                    "actual": actual,
                    "verdict": verdict,
                    "trigger": "legal weight",
                }
            )
            trial = Mock(side_effect=[review, check])
            result = execute(self.db, live=True, trial=trial, seed=i, challenge=True)
            a = result["attempts"][0]
            self.assertEqual(a["verdict"], final)
            self.assertEqual(a["stages"][1]["stage"], "counterevidence")
            self.assertEqual(result["tokens"], 90)
            self.assertEqual(trial.call_count, 2)
            self.assertTrue(a["counterevidence"]["initial"])
            self.assertEqual(verify(self.db, result)["verifiedCauses"], 0)

    def test_isolated_study_and_starts(self):
        runs = {}
        for arm in ARMS:
            args = (
                ROOT,
                self.config,
                self.dir / arm,
                arm,
                40721,
                3,
                64000,
                60,
                False,
                False,
            )
            r = run(*args)
            self.assertEqual(r["result"]["tokens"], 0)
            runs[arm] = [a["start"] for a in r["result"]["attempts"]]
            self.assertEqual(len(runs[arm]), 3)
            with self.assertRaises(FileExistsError):
                run(*args)
        self.assertEqual(runs["uniform"], runs["vanilla"])
        self.assertEqual(runs["uniform"], runs["v1"])
        self.assertTrue(all(x["fallback"] for x in runs["on-demand"]))

    def test_study_local_and_hosted(self):
        for arm in ARMS:
            trial = Mock(return_value=response("clean"))
            r = run(
                ROOT,
                self.config,
                self.dir / arm,
                arm,
                40721,
                1,
                64000,
                30,
                True,
                False,
                trial,
            )
            self.assertEqual(r["result"]["tokens"], 45)
            self.assertEqual(trial.call_args.kwargs["local_port"], 8000)
        self.config["profile"]["provider"] = "nvidia"
        with self.assertRaisesRegex(ValueError, "hosted"):
            run(
                ROOT,
                self.config,
                self.dir / "extra",
                "v1",
                40721,
                1,
                64000,
                30,
                True,
                False,
            )

    def test_clone_quarantine(self):
        def fingerprint(s):
            return list(shapes("A.java", s))

        a = fingerprint("class A{int old(int x){if(x>5)return x+1;return 0;}}")
        b = fingerprint(
            "class B{int renamed(int n){/* noise */ if(n>5)return n+1;return 0;}}"
        )
        self.assertTrue(a)
        self.assertEqual(a, b)

        def entry(i, split, family, structure):
            return {
                "id": i,
                "family": family,
                "split": split,
                "signatures": {
                    "revision": [str(i)],
                    "content": [str(i)],
                    "structure": structure,
                },
            }

        left = entry(1, "development", "a", a)
        right = entry(2, "confirmation", "b", b)
        self.assertEqual(compare([left, right])["status"], "QUARANTINE")
        right["signatures"]["structure"] = []
        self.assertEqual(compare([left, right])["status"], "MANUAL REVIEW REQUIRED")
        right["family"] = "a"
        self.assertEqual(compare([left, right])["status"], "QUARANTINE")

    def test_no_arbitrary_interpretation(self):
        for expr in ("name()", "__import__('os')", "x.attr", "x**12", "(lambda:1)()"):
            with self.assertRaises(ValueError):
                scalar(expr, "x", 2)
        for name, broken, _ in design():
            with self.subTest(name=name, broken=broken):
                proof = witness(name, scenario(name, broken))
                self.assertEqual(bool(proof["differences"]), broken)
                for i in range(1, 6):
                    self.assertEqual(witness(name, scenario(name, broken, i)), proof)

    def test_investigators(self):
        for token, role in zip(
            [
                "localDate",
                "retry",
                "synchronized",
                "alias",
                "price",
                "transition",
                "override",
                "convert",
                "publish",
                "ordinary",
            ],
            (
                "temporal",
                "recovery",
                "concurrency",
                "migration",
                "financial",
                "state",
                "consistency",
                "data flow",
                "contract",
                "journey",
            ),
            strict=True,
        ):
            self.assertEqual(specialist([{"text": token}])[0], role)

    def test_event_roles(self):
        _, spans = analyze("index.js", 'function emit(bus){bus.publish("sales",1);}')
        self.assertIn("sender", spans[0][4]["channels"]["sales"])
