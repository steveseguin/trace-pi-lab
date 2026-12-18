"""Functional evidence must stay independent of the model and of runtime execution."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.java_values import MAX, MIN, Machine, Unsupported
from lab.enterprise.onsite import preview, review_batch
from lab.enterprise.probes import inspect, probe
from lab.enterprise.runner import execute, verify
from scripts.transfer_cases import export
from tests.test_enterprise import response


def sample(body, params="int a, int b", ret="int", doc=""):
    code = f"{doc}\nstatic {ret} apply({params}) {{ {body} }}"
    return {
        "id": "E1",
        "path": "unit/Price.java",
        "name": "apply",
        "text": code,
        "active": True,
        "clipped": False,
        "start": 6,
        "status": "parsed",
    }


def services(expression="v"):
    return {
        "sender/Rate.java": """package sender;
import bridge.Unit;
public class Rate {
    /** Converts minutes to seconds. */
    public static int charge(int x) {
        return Unit.translate(x);
    }
}
""",
        "bridge/Unit.java": """package bridge;
import receiver.Final;
public class Unit {
    public static int translate(int v) {
        if (v < 0) { throw new IllegalArgumentException(); }
        return Final.record("""
        + expression
        + """);
    }
}
""",
        "receiver/Final.java": """package receiver;
public class Final {
    public static int record(int s) {
        return s;
    }
}
""",
    }


class MachineTest(unittest.TestCase):
    def test_boundaries(self):
        for op, a, b, want in [
            ("+", MAX, 1, MIN),
            ("-", MIN, 1, MAX),
            ("*", MIN, 2, 0),
            ("/", MIN, -1, MIN),
            ("/", -7, 3, -2),
            ("%", -7, 3, -1),
            (">>>", -1, 33, MAX),
            ("<<", 1, 32, 1),
            (">>", -9, 1, -5),
        ]:
            vm = Machine([sample(f"return a {op} b;")], [])
            self.assertEqual(vm.run([a, b])[0], want)
        vm = Machine([sample("return Math.abs(a);")], [])
        self.assertEqual(vm.run([MIN, 2])[0], MIN)

    def test_scopes_loops_and_short_circuit(self):
        vm = Machine([sample("int s=0; while(a>0) { int t=a--; s+=t; } return s;")], [])
        self.assertRaises(Unsupported, vm.run, [3, 0])
        vm = Machine(
            [sample("int s=0; do { int t=a; a--; s+=t; } while(a>0); return s;")], []
        )
        self.assertEqual(vm.run([3, 1])[0], 6)
        vm = Machine([sample("return a==0 || b/a>2;", ret="boolean")], [])
        self.assertTrue(vm.run([0, 1])[0])

    def test_unknown_work_is_unresolved(self):
        for body in (
            "return Remote.next(a);",
            "while(true){}",
            "return a/0;",
            "return (int) Math.random();",
            "throw new Exception();",
        ):
            report = probe([sample(body)], {"possibleLinks": []}, rule="maximum")
            self.assertEqual(report["status"], "unsupported")
        for patch in (
            {"active": None},
            {"active": False},
            {"clipped": True},
            {"status": "parse-error"},
        ):
            self.assertRaises(
                Unsupported, Machine([{**sample("return a;"), **patch}], []).run, [1, 2]
            )

    def test_ordering_compares_sign(self):
        for expr, expected in [
            ("a-b", "counterexample"),
            ("Integer.compare(a,b)*3", "sampled"),
        ]:
            e = sample(
                f"return {expr};", doc="/** Compares two integers numerically. */"
            )
            self.assertEqual(probe([e], {"possibleLinks": []})["status"], expected)

    def test_calendar(self):
        base = "return a.get(Calendar.HOUR)==b.get(Calendar.HOUR)"
        for clause, status in [
            ("", "counterexample"),
            (" && a.get(Calendar.ERA)==b.get(Calendar.ERA)", "counterexample"),
        ]:
            e = sample(
                base + clause + ";",
                "Calendar a,Calendar b",
                "boolean",
                "// same local time",
            )
            self.assertEqual(probe([e], {"possibleLinks": []})["status"], status)
        e = sample(
            "return a.get(Calendar.HOUR_OF_DAY)==b.get(Calendar.HOUR_OF_DAY);",
            "Calendar a, Calendar b",
            "boolean",
        )
        rows = [
            {
                "input": ["2025-04-02T02:00:00.000", "2025-04-02T14:00:00.000"],
                "expected": False,
            }
        ]
        self.assertEqual(probe([e], {"possibleLinks": []}, rows)["status"], "sampled")

    def test_documented_examples_are_typed_and_local(self):
        e = sample(
            "return a+b;",
            doc="/** other(4,3) = 4\n * apply(1,2) = 3\n * apply(9,2) = 10\n */",
        )
        result = probe([e], {"possibleLinks": []})
        self.assertEqual(
            (result["evaluated"], result["differences"], result["commentLine"]),
            (2, 1, 8),
        )
        self.assertIsNone(
            probe(
                [sample("return a+b;", doc="// other(2,3) = 0")], {"possibleLinks": []}
            )
        )
        self.assertIsNone(
            probe(
                [sample("return a+b;", doc="// apply(2,3) = 0.5")],
                {"possibleLinks": []},
            )
        )
        for bad in (
            [],
            [{"input": [1, True], "expected": 0}],
            [{"input": [1, 2], "expected": False}],
            [{"input": [2, 1], "expected": 2}] * 65,
        ):
            self.assertRaises(ValueError, probe, [e], {"possibleLinks": []}, bad)


class ProbeIntegration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def init(self, expr="v", active=True):
        config = export(self.folder, services(expr), "model")
        config["repos"]["bridge"]["active"] = active
        config["profile"] = {"provider": "local", "model": "basic"}
        config["root"] = "."
        path = self.folder / "site.json"
        path.write_text(json.dumps(config))
        refresh(self.db, self.folder, config)
        return path

    def test_cross_project_and_correcting_adapter(self):
        self.init()
        result = inspect(self.db)
        self.assertEqual(result["counterexamples"], 1)
        diff = result["checks"][0]["firstDifference"]
        self.assertEqual((diff["actual"], diff["expected"]), (1, 60))
        self.assertEqual([r[0] for r in diff["returns"]], ["E3", "E2", "E1"])
        self.init("v * 60")
        self.assertEqual(inspect(self.db)["checks"][0]["status"], "sampled")
        self.init("v * 60", None)
        self.assertEqual(inspect(self.db)["checks"][0]["status"], "unsupported")

    def test_assigned_examples_and_partial_paths(self):
        self.init()
        result = inspect(
            self.db,
            "sender/Rate.java",
            5,
            examples=[{"input": [1], "expected": 1}, {"input": [-1], "expected": 0}],
        )
        self.assertEqual(result["checks"][0]["status"], "partial")
        self.assertRaises(ValueError, inspect, self.db, rule="minimum")
        self.assertRaises(
            ValueError, inspect, self.db, "sender/Rate.java", 5, "minimum", []
        )

    def test_model_cannot_clear_disagreement(self):
        self.init()
        out = execute(
            self.db,
            mapped=True,
            live=True,
            change={"target": "sender/Rate.java", "line": 5, "diff": ""},
            trial=Mock(return_value=response("clean")),
        )
        a = out["attempts"][0]
        self.assertEqual((a["modelVerdict"], a["verdict"]), ("clean", "uncertain"))
        self.assertEqual(verify(self.db, out)["verifiedCauses"], 0)
        self.assertEqual(out["verified"], 0)
        a["knowledge"]["map"]["behaviorCheck"]["differences"] = 0
        self.assertRaises(ValueError, verify, self.db, out)

    def test_manual_workflow(self):
        folder = self.folder / "pilot"
        preview(self.db, self.init(), folder, 3, 1, mapped=True)
        report = json.loads((folder / "probes.json").read_text())
        self.assertEqual(len(report["checks"]), 1)
        row = report["checks"][0]
        prompt = (folder / (row["packet"] + ".txt")).read_text()
        self.assertIn("firstDifference", prompt)
        (folder / (row["packet"] + ".json")).write_text(
            json.dumps(response("clean")[1])
        )
        report = review_batch(self.db, folder, False, 1, 64000, 60)
        self.assertEqual(report["verdicts"]["uncertain"], 1)
        self.assertEqual(report["verifiedCauses"], 0)
