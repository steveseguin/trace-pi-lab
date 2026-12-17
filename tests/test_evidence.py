import unittest

from lab import cases
from scripts import evidence


class TestEvidence(unittest.TestCase):
    def test_whitelist_bounded_fields_only(self):
        answer = {
            "input": [3, 20, 5],
            "expected": 45,
            "actual": 55,
            "where": "unknown/String.java:1",
            "priority": "out-of-schema",
            "reason": "arbitrary marker",
            "explanation": "private",
        }
        row = evidence.validated("0-Checkout-1-map", answer, cases.DEV[0], cases)
        self.assertEqual(row["file"], "")
        self.assertEqual(row["priority"], "")
        self.assertEqual(row["hasReason"], 1)
        self.assertNotIn("marker", str(row))
        self.assertNotIn("private", str(row))
        for change in ({"input": [True, 0, 1]}, {"actual": "a"}, {"expected": None}):
            with self.assertRaises(ValueError):
                evidence.validated("0-Checkout-1-map", answer | change, cases.DEV[0], cases)

    def test_all_verified_rows_have_replay_evidence(self):
        for name in ("dev01", "dev02", "confirm01", "skills01", "routes01"):
            folder, _, __, witnesses = evidence.dataset(name)
            rows = evidence.read_csv(folder / "witnesses.csv")
            self.assertEqual(set(witnesses), {e["id"] for e in rows})
            scores = evidence.read_csv(folder / "trials.csv")
            self.assertTrue(all(r["id"] in witnesses for r in scores if r["verified"] == "True"))
