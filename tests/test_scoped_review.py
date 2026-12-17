import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import scoped_review as scoped
from review_packet import JavaSnapshot


class ScopedReviewTest(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(scoped, "PRIVATE", base / "private"))
        root = base / "project"
        root.mkdir()
        (root / "Charge.java").write_text(
            "class Charge {\n  int quote(int cents){\n    return cents + 10;\n  }\n}"
        )
        (root / "ignore.txt").write_text("must not mount")
        self.idx = JavaSnapshot(root)
        self.target = self.idx.target("Charge.java", 3)
        self.answer = {
            "verdict": "bug",
            "where": "Charge.java:3",
            "quote": "return cents + 10;",
            "input": "20",
            "expected": "20",
            "actual": "30",
            "reason": "Flat fee added",
            "priority": "P2",
            "impact": "Customer overcharged",
        }

    def test_candidate_stays_unverified(self):
        valid = scoped.assess(self.idx, self.answer)
        self.assertEqual(valid["outcome"], "candidate")
        self.assertFalse(valid["verified"])
        for change in (
            {"where": "Charge.java:2"},
            {"quote": "wrong"},
            {"priority": "P0"},
            {"where": "../Charge.java:3"},
            {"actual": "20"},
            {"input": None},
        ):
            self.assertEqual(scoped.assess(self.idx, self.answer | change)["outcome"], "incomplete")
        self.assertFalse(scoped.assess(self.idx, {"verdict": "clean"})["verified"])

    def test_mount_sends_only_indexed_sources(self):
        for mode in ("guided", "packet", "vanilla"):

            def run(work, prompt, until, budget, packet_only, mode=mode):
                self.assertEqual(packet_only, mode == "packet")
                if mode == "packet":
                    self.assertFalse(list((work / "src").iterdir()))
                else:
                    self.assertEqual([p.name for p in (work / "src").iterdir()], ["Charge.java"])
                self.assertEqual("return cents" in prompt, mode != "vanilla")
                return {"status": "ok"}, self.answer

            with patch.object(scoped, "trial", run):
                result = scoped.review(self.idx, self.target, mode, time.time() + 10)
                self.assertEqual(result["outcome"], "candidate")
        with patch.object(scoped, "trial") as runner:
            result = scoped.review(self.idx, self.target, "guided", time.time() - 10)
            self.assertEqual(result["outcome"], "incomplete")
            runner.assert_not_called()
