"""Guard checkout labels, public API, single-statement edits and map coverage."""

import csv
import tempfile
import unittest
from pathlib import Path

from lab import cases, engine, journeys
from tests.prerequisites import requires_jdk


class JourneysTest(unittest.TestCase):
    def test_single_difference_and_exhaustive_evidence(self):
        with (journeys.SOURCE.parents[1] / "results/checkout-oracle.csv").open() as f:
            audit = {(row["case"], bool(int(row["broken"]))): row for row in csv.DictReader(f)}
        hashes = set()
        for flow in journeys.JOURNEYS:
            correct, broken = journeys.files(flow, False), journeys.files(flow, True)
            changes = [
                p
                for p in broken
                for a, b in zip(correct[p].splitlines(), broken[p].splitlines(), strict=True)
                if a != b
            ]
            self.assertEqual([Path(p).stem for p in changes], [flow.file])
            for faulty, source in enumerate([correct, broken]):
                entry = audit[flow.name, bool(faulty)]
                self.assertEqual(int(entry["combinations"]), 160320)
                self.assertEqual(int(entry["disagreements"]) > 0, bool(faulty))
                self.assertEqual(entry["digest"], cases.fingerprint(source))
                hashes.add(entry["digest"])
        self.assertEqual(len(hashes), len(journeys.JOURNEYS) * 2)

    @requires_jdk
    def test_lifecycle(self):
        f = journeys.JOURNEYS[0]
        self.assertEqual(f.expected(3, 100, 2), 235)
        self.assertEqual(f.expected(3, 100, 3), 0)
        self.assertEqual(f.expected(0, 100, 0), 0)
        self.assertEqual(f.expected(2, 250, 30), 250)
        self.assertFalse(f.valid([0, 20, 32]))
        self.assertTrue(f.valid([0, 20, 31]))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = journeys.build(root / "src", f, True)
            target = next(k for k in src if k.endswith("Workflow.java"))
            packet = engine.JavaMap(root / "src").packet(target, limit=10000)
            self.assertTrue(all(k in packet for k in src))
            self.assertNotIn("[truncated", packet)
            oracle = journeys.compile_case(root, src)
            self.assertEqual(cases.observe(oracle, [[1, 100, 0], [1, 100, 4]]), [135, 270])
