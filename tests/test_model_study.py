"""Offline comparison, arithmetic and model routing controls. No network or API keys."""

import json
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from lab import engine
from lab.enterprise.calculation import calculate, numeric_evidence
from lab.enterprise.catalog import connect, refresh
from lab.enterprise.search import linked_starts, packet, starts
from scripts.model_cases import CALIBRATE, COMPARE, grade, materialize
from scripts.model_rules import FRESH, compare, inputs
from scripts.model_study import select
from scripts.transfer_cases import SPEC, export, scenario
from tests.test_enterprise import ROOT


class ModelChecks(unittest.TestCase):
    def test_score_requires_actual_counterexample(self):
        self.assertFalse({x[0] for x in CALIBRATE} & {x[0] for x in COMPARE})
        for name, bad in CALIBRATE + COMPARE:
            _, _, truth = materialize(name, bad)
            self.assertEqual(
                grade({"verdict": "clean"}, truth), "miss" if bad else "correctClean"
            )
            if bad:
                x = next(x for x, (a, b) in truth.items() if a != b)
                a, b = truth[x]
                answer = {"verdict": "bug", "x": x, "expected": a, "actual": b}
                self.assertEqual(grade(answer, truth), "witness")
                self.assertEqual(grade({**answer, "actual": a}, truth), "wrongWitness")
                self.assertEqual(grade({**answer, "x": True}, truth), "wrongWitness")

    def test_blind_tables(self):
        self.assertEqual(len(FRESH), 6)
        for name in SPEC:
            _, domain, *_, rule = SPEC[name]
            answer = [rule(x) for x in inputs(domain)]
            r = compare(name, answer)
            self.assertTrue(r["witness"])
            self.assertFalse(r["cleanAlarm"])
            self.assertEqual(compare(name, answer[:-1])["outcome"], "incomplete")
            answer[0] += 1
            self.assertTrue(compare(name, answer)["cleanAlarm"])

    def test_selector_blocks_missing_usage(self):
        good = {"accounted": True, "metrics": {"tokens": 150}, "outcome": "witness"}
        cheap = {**good, "metrics": {"tokens": 100}}
        self.assertEqual(select([[good] * 4, [cheap] * 4]), 1)
        self.assertEqual(select([[good] * 4, [cheap] * 3]), 0)
        self.assertIsNone(select([[], [{**cheap, "accounted": False}] * 4]))

    def test_operator_conditioned_trace_and_refresh(self):
        with tempfile.TemporaryDirectory() as tmp, closing(connect(":memory:")) as db:
            root = Path(tmp)
            config = export(root, scenario("returns", True), "mock")
            flow = {
                "inputs": [1, 2, 3],
                "steps": [
                    {"path": path, "variable": v, "line": line}
                    for path, v, line in [
                        ("origin/Origin.java", "x", 6),
                        ("adapter/convert.js", "v", 3),
                        ("client/display.js", "y", 3),
                    ]
                ],
            }
            config["numericFlows"] = [flow]
            refresh(db, root, config)
            p = packet(db, "origin/Origin.java", 4)
            evidence = p["knowledge"]["calculations"][0]
            self.assertEqual(evidence["inputThenStepValues"][1], [2, 80, 74, 74])
            self.assertEqual(numeric_evidence(p["excerpts"][:2], [flow]), [])
            config["repos"]["adapter"]["active"] = None
            refresh(db, root, config)
            self.assertEqual(
                packet(db, "origin/Origin.java", 4)["knowledge"]["calculations"], []
            )
            flow["steps"][0]["path"] = "absent/Extra.java"
            with self.assertRaises(ValueError):
                refresh(db, root, config)

    def test_language_semantics(self):
        def run(expr, language="java-int", x=-7):
            return calculate(
                [{"language": language, "expression": expr, "variable": "n"}], [x]
            )[0][-1]

        self.assertEqual(run("n/2"), -3)
        self.assertEqual(run("n/2", "js"), -3.5)
        self.assertEqual(run("n%2"), -1)
        self.assertEqual(run("Math.floor(n/2)", "js"), -4)
        for expr in [
            "n/0",
            "++n",
            "n**2",
            "other",
            "n//2",
            "unknown(n)",
            "Math.max(n, 0) + 2147483648",
        ]:
            with self.assertRaises(ValueError):
                run(expr)

    def test_event_role_and_retirement(self):
        m = json.loads((ROOT / "inventory.json").read_text())
        with closing(connect(":memory:")) as db:
            gen = refresh(db, ROOT, m)["generation"]
            self.assertEqual(linked_starts(db, gen), {("dispatch/Dispatch.java", 3)})
            orders = list(starts(db, gen, 40721, 10, "linked"))
            self.assertTrue(
                any(x["intent"] == "linked" and not x["fallback"] for x in orders)
            )
            m["repos"]["stock"]["active"] = False
            gen = refresh(db, ROOT, m)["generation"]
            self.assertFalse(linked_starts(db, gen))

    @patch.object(engine, "DARWIN", False)  # Inspect Linux arguments without launching Pi.
    def test_luna_exclusively_routes_single_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            with (
                patch.object(engine.pi, "ROOT", root),
                patch.dict(engine.os.environ, TRACE_OPENAI_KEY_FILE=str(root / ".secret")),
                patch.object(engine.pi, "load_key", side_effect=AssertionError),
            ):
                with self.assertRaises(ValueError):
                    engine.trial(
                        root,
                        "test",
                        time.time() + 10,
                        model="gpt-6-luna",
                        luna_effort="low",
                    )
                key = root / ".secret"
                key.write_text("sk-" + "proj-" + "fixture")
                key.chmod(0o600)
                with (
                    patch.object(
                        engine.ReviewStop, "launch", side_effect=RuntimeError("offline")
                    ) as launch,
                    self.assertRaisesRegex(RuntimeError, "offline"),
                ):
                    engine.trial(
                        root,
                        "test",
                        time.time() + 10,
                        model="gpt-6-luna",
                        luna_effort="medium",
                        packet_only=True,
                    )
                cmd, env = launch.call_args.args
                self.assertIn("--no-tools", cmd)
                self.assertNotIn("NVIDIA_API_KEY", env)
                self.assertIn("OPENAI_API_KEY", env)
                text = (root / "pi/models.json").read_text()
                self.assertNotIn(key.read_text(), text)
                provider = json.loads(text)["providers"]["trace-luna"]
                self.assertEqual(provider["baseUrl"], "https://api.openai.com/v1")
                self.assertEqual(
                    provider["models"][0]["samplingParams"]["reasoning"]["effort"],
                    "medium",
                )


class EvidenceTests(unittest.TestCase):
    def test_reconstruct_published_evidence(self):
        from scripts.model_report import report
        from scripts.model_study import OUT

        data = report()
        self.assertEqual(data, json.loads((OUT / "summary.json").read_text()))
        for family, v in data["models"].items():
            folder = OUT / family
            receipts = list(folder.glob("*-started.json"))
            for sub in OUT.glob(family + "-*"):
                receipts.extend(sub.glob("*-started.json"))
            for sub in OUT.glob("rules-" + family + "*"):
                receipts.extend(
                    f
                    for f in sub.glob("*.json")
                    if "metrics" in json.loads(f.read_text())
                )
            self.assertEqual(
                v["total"]["attempts"], len(receipts) + int(family == "luna")
            )

    def test_reject_altered_meter_or_grade(self):
        import shutil

        from scripts.model_report import audit_direct
        from scripts.model_study import OUT

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "luna"
            shutil.copytree(OUT / "luna", folder)
            file = folder / "test-1.json"
            row = json.loads(file.read_text())
            for field, value in (
                ("accounted", False),
                ("outcome", "miss"),
                ("profile", 0),
            ):
                file.write_text(json.dumps({**row, field: value}))
                with self.assertRaises(ValueError):
                    audit_direct(Path(tmp), "luna", "luna")
