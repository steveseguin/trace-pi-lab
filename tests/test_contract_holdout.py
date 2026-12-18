"""Guard the separation between review material and JVM grading."""

import hashlib
import json
import shutil
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from lab.enterprise import catalog, graph
from scripts.contract_holdout import cases, verify
from scripts.transfer_cases import export


class ContractHoldout(unittest.TestCase):
    def test_paired_inventories(self):
        grouped = defaultdict(list)
        for case in cases():
            grouped[case["name"]].append(case)
        self.assertGreaterEqual(len(grouped), 12)
        for name, pair in grouped.items():
            with self.subTest(name=name):
                self.assertEqual(len(pair), 2)
                valid, faulty = sorted(pair, key=lambda c: c["broken"])
                self.assertFalse(valid["broken"])
                self.assertTrue(faulty["broken"])
                for key in ("entry", "line", "contract", "expected"):
                    self.assertEqual(valid[key], faulty[key])
                self.assertEqual(valid["expected"], valid["actual"])
                self.assertNotEqual(faulty["expected"], faulty["actual"])
                entry = valid["entry"]
                a, b = valid["files"], faulty["files"]
                self.assertEqual(set(a), set(b))
                self.assertEqual(len({k.split("/")[0] for k in a}), 3)
                self.assertEqual(a[entry], b[entry])
                self.assertEqual(sum(a[k] != b[k] for k in a), 1)
                self.assertIn(valid["contract"], a[entry])
                for path, body in a.items():
                    self.assertTrue(path.endswith(".java"))
                    self.assertNotIn("System.out", body)
                    self.assertNotIn("System.out", b[path])

    def test_all_implementations_are_reachable_without_labels(self):
        for case in cases():
            with (
                self.subTest(name=case["name"], broken=case["broken"]),
                tempfile.TemporaryDirectory() as tmp,
            ):
                root = Path(tmp)
                config = export(root, case["files"], "unused")
                db = catalog.connect(":memory:")
                try:
                    gen = catalog.refresh(db, root, config)["generation"]
                    self.assertEqual(graph.build(db)["crossRepository"], 2)
                    entry = graph.locate(db, gen, case["entry"], case["line"])
                    self.assertIsNotNone(entry)
                    node = entry[0]
                    self.assertIn(
                        "String submit()",
                        case["files"][case["entry"]].splitlines()[case["line"] - 1],
                    )
                    chain = []
                    for _ in range(3):
                        path = db.execute(
                            "select path from graph_files f join operations o on o.file=f.id where o.id=?",
                            (node,),
                        ).fetchone()[0]
                        chain.append(path)
                        edges = [
                            r for r in graph.adjacent(db, node) if r["src"] == node
                        ]
                        if not edges:
                            break
                        self.assertEqual(len(edges), 1)
                        node = edges[0]["dst"]
                    self.assertEqual(chain[0], case["entry"])
                    self.assertEqual(set(chain), set(case["files"]))
                finally:
                    db.close()

    @unittest.skipUnless(
        shutil.which("java") and shutil.which("javac"), "JDK 17 required"
    )
    def test_jvm_matches_python_oracles(self):
        records = verify()
        observed = {(r["name"], r["broken"]): r for r in records}
        self.assertEqual(len(records), len(list(cases())))
        for case in cases():
            with self.subTest(name=case["name"], broken=case["broken"]):
                row = observed[case["name"], case["broken"]]
                self.assertEqual(row["expected"], case["expected"])
                self.assertEqual(row["actual"], case["actual"])
                self.assertEqual(
                    row["sources"],
                    hashlib.sha256(
                        json.dumps(case["files"], sort_keys=True).encode()
                    ).hexdigest(),
                )
