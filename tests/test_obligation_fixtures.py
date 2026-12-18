"""Ensure the JUnit obligations, static traces and isolated JDK runs agree."""

import hashlib
import json
import shutil
import tempfile
import unittest
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from lab.enterprise import catalog, graph, probes
from scripts.obligation_fixtures import cases, verify
from scripts.transfer_cases import export


class ObligationFixtures(unittest.TestCase):
    def test_paired_tests_are_unchanged(self):
        pairs = defaultdict(list)
        for case in cases():
            pairs[case["name"]].append(case)
        self.assertGreaterEqual(len(pairs), 12)
        for name, pair in pairs.items():
            with self.subTest(name=name):
                valid, faulty = sorted(pair, key=lambda c: c["broken"])
                self.assertFalse(valid["broken"])
                self.assertTrue(faulty["broken"])
                self.assertEqual(valid["actual"], valid["expected"])
                self.assertNotEqual(faulty["actual"], faulty["expected"])
                self.assertNotEqual(valid["arguments"], valid["control_arguments"])
                self.assertEqual(
                    {
                        **valid,
                        "broken": True,
                        "actual": faulty["actual"],
                        "files": faulty["files"],
                    },
                    faulty,
                )
                a, b = valid["files"], faulty["files"]
                self.assertEqual(a.keys(), b.keys())
                self.assertEqual(len(a), 4)
                self.assertEqual(len({p.split("/")[0] for p in a}), 4)
                (changed,) = (path for path in a if a[path] != b[path])
                self.assertIn("/src/main/", changed)
                (test,) = (a[p] for p in a if "/src/test/" in p)
                self.assertEqual(test.count("@Test"), 2)
                self.assertEqual(test.count("assertEquals("), 2)
                cls = Path(valid["entry"]).stem
                self.assertIn(f"import {cls.lower()}.{cls};", test)
                for prefix in ("", "control_"):
                    args = ", ".join(map(str, valid[prefix + "arguments"]))
                    value = valid[prefix + "expected"]
                    self.assertIn(
                        f"assertEquals({value}, {cls}.{valid['method']}({args}));", test
                    )

    def test_graph_and_interpreter_support_the_transactions(self):
        for case in cases():
            with (
                self.subTest(name=case["name"], broken=case["broken"]),
                tempfile.TemporaryDirectory() as folder,
                closing(catalog.connect(":memory:")) as db,
            ):
                root = Path(folder)
                config = export(root, case["files"], "local")
                self.assertTrue(all(r["active"] for r in config["repos"].values()))
                catalog.refresh(db, root, config)
                self.assertEqual(graph.build(db)["crossRepository"], 4)
                examples = [
                    {"input": case[p + "arguments"], "expected": case[p + "expected"]}
                    for p in ("", "control_")
                ]
                result = probes.inspect(
                    db, case["entry"], case["line"], examples=examples
                )
                (check,) = result["checks"]
                self.assertEqual(
                    check["status"], "counterexample" if case["broken"] else "sampled"
                )
                self.assertEqual(check["evaluated"], 2)
                self.assertEqual(check["differences"], int(case["broken"]))
                if case["broken"]:
                    failure = check["firstDifference"]
                    self.assertEqual(failure["actual"], case["actual"])
                    self.assertEqual(failure["expected"], case["expected"])
                    # A changed guard may skip the last service.
                    self.assertIn(len(failure["returns"]), (2, 3))

    @unittest.skipUnless(
        shutil.which("javac") and shutil.which("java"), "requires JDK 17"
    )
    def test_jvm_driver_matches_targets_and_controls(self):
        receipts = json.loads(json.dumps(verify()))
        index = {(r["name"], r["broken"]): r for r in receipts}
        self.assertEqual(len(receipts), len(index))
        self.assertEqual(len(receipts), len(list(cases())))
        for case in cases():
            receipt = index[case["name"], case["broken"]]
            self.assertEqual(receipt["actual"], case["actual"])
            self.assertEqual(receipt["control_actual"], case["control_expected"])
            sources = json.dumps(case["files"], sort_keys=True).encode()
            self.assertEqual(receipt["sources"], hashlib.sha256(sources).hexdigest())
