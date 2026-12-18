import json
import math
import tempfile
import unittest
from pathlib import Path

from lab.enterprise.backlog import draw, interval, plan, score


class Audit(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name) / "audit"
        self.rows = [
            {"id": f"alert-{i}", "priority": "P3", "title": "PRIVATE"}
            for i in range(3000)
        ]

    def review(self, fn):
        for name in ("first", "second"):
            file = self.folder / (name + ".json")
            sheet = json.loads(file.read_text())
            sheet["reviewer"] = name
            for i, grade in enumerate(sheet["grades"].values()):
                grade.update(
                    outcome="rejected", minutes=5, evidence=f"local-{name}-{i}"
                )
                fn(name, i, grade)
            file.write_text(json.dumps(sheet))

    def test_volume(self):
        info = draw(self.rows, self.folder, "P3", 360, "fixed")
        self.assertEqual(info["counts"], {"P3": 3000})
        self.assertNotIn("PRIVATE", (self.folder / "manifest.json").read_text())
        self.assertNotIn("alert-", (self.folder / "first.json").read_text())
        with self.assertRaises(FileExistsError):
            draw(self.rows, self.folder, "P3", 360, "other")

        def grade(name, i, g):
            if i < 180:
                g.update(
                    outcome="confirmed",
                    cause=f"fix-{i // 3}",
                    severity="P2" if i < 6 else "P3",
                    actionable=i < 150,
                )

        self.review(grade)
        result = score(self.rows[::-1], self.folder)
        self.assertEqual(result["status"], "AUDITED")
        self.assertEqual(result["confirmedAlertTotal95"], [1351, 1649])
        self.assertEqual(result["observedCauses"], 60)
        self.assertEqual(result["observedActionableCauses"], 50)
        self.assertEqual(result["repeatedCauseRows"], 120)
        self.assertEqual(result["upgradedP1P2Alerts"], 6)
        self.assertEqual(result["observedSeverity"], {"P2": 2, "P3": 58})
        self.assertEqual(result["minutesPerObservedActionableCause"], 72)
        self.rows[0]["title"] = "changed"
        with self.assertRaisesRegex(ValueError, "changed export"):
            score(self.rows, self.folder)

    def test_clean_and_exclusions(self):
        report = {
            "current": True,
            "parameters": {"live": True},
            "attempts": [
                {"verdict": "clean", "findings": []},
                {
                    "verdict": "uncertain",
                    "findings": [{"priority": "P3", "state": "withheld"}],
                },
                {"verdict": "duplicate"},
                {
                    "verdict": "bug",
                    "findings": [{"priority": "P3", "state": "candidate"}] * 2,
                },
            ],
        }
        info = draw(report, self.folder, "clean", 1, "fixed")
        self.assertEqual(info["counts"], {"clean": 1, "P3": 2})
        self.assertEqual(info["decisions"]["excludedFindings"], 1)
        self.review(
            lambda name, i, g: g.update(
                outcome="confirmed", cause="broken", severity="P1", actionable=True
            )
        )
        result = score(report, self.folder)
        self.assertEqual(result["missedP1P2Starts"], 1)
        self.assertEqual(result["missedStartTotal95"], [1, 1])
        self.assertNotIn("confirmedAlerts", result)
        report["current"] = False
        with self.assertRaises(ValueError):
            plan(report, "P3", 1, "fixed")

    def test_uncertainty_keeps_full_denominator(self):
        rows = self.rows[:4]
        draw(rows, self.folder, "P3", 4, "fixed")

        def grade(name, i, g):
            if i == 0 or (i == 1 and name == "second"):
                g.update(
                    outcome="confirmed", cause="fix", severity="P3", actionable=True
                )
            if i == 2:
                g.update(outcome="pending", minutes=0)

        self.review(grade)
        result = score(rows, self.folder)
        self.assertEqual(result["status"], "INCONCLUSIVE")
        self.assertEqual(result["confirmedAlertTotal95"], [1, 3])
        self.assertEqual(result["unresolved"], 2)
        self.assertEqual(result["disagreements"], 1)
        self.assertEqual(result["reviewerMinutes"], 30)

    def test_malformed_or_foreign_reviews(self):
        with self.assertRaises(ValueError):
            plan(self.rows[:1] * 2, "P3", 1, "fixed")
        draw(self.rows, self.folder, "P3", 2, "fixed")
        self.review(
            lambda name, i, g: g.update(
                outcome="confirmed", cause="fix", severity="P3", actionable=bool(i)
            )
        )
        with self.assertRaisesRegex(ValueError, "conflicting"):
            score(self.rows, self.folder)
        for field, value in (
            ("grades", {}),
            ("reviewer", "FIRST"),
            ("commitment", "other"),
        ):
            self.review(lambda *args: None)
            path = self.folder / "second.json"
            sheet = json.loads(path.read_text())
            sheet[field] = value
            path.write_text(json.dumps(sheet))
            with self.assertRaises(ValueError):
                score(self.rows, self.folder)

    def test_exact_coverage(self):
        # Independently enumerate each possible finite population and draw size.
        for N in range(1, 18):
            for n in range(1, N + 1):
                limits = [interval(N, n, k, 0) for k in range(n + 1)]
                for defects in range(N + 1):
                    covered = sum(
                        math.comb(defects, k) * math.comb(N - defects, n - k)
                        for k, (lo, hi) in enumerate(limits)
                        if lo <= defects <= hi
                    )
                    self.assertGreaterEqual(covered * 20, 19 * math.comb(N, n))
