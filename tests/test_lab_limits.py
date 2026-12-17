import unittest

from lab.limits import retained


class TestLimits(unittest.TestCase):
    def test_hard_cutoff_excludes_late_hits_and_controls(self):
        rows = [
            {
                "seconds": "60",
                "turns": "5",
                "verified": "True",
                "cleanControl": "False",
                "falseAlarm": "False",
                "status": "ok",
            },
            {
                "seconds": "90",
                "turns": "2",
                "verified": "False",
                "cleanControl": "True",
                "falseAlarm": "False",
                "status": "ok",
            },
            {
                "seconds": "30",
                "turns": "8",
                "verified": "False",
                "cleanControl": "False",
                "falseAlarm": "False",
                "status": "token_cap",
            },
        ]
        self.assertEqual(
            retained(rows, seconds=60),
            {"verified": 1, "controls": 0, "lost": 1, "alarms": 0, "saved": 30.0},
        )
        self.assertEqual(
            retained(rows, turns=3), {"verified": 0, "controls": 1, "lost": 1, "alarms": 0, "saved": "—"}
        )
        with self.assertRaises(ValueError):
            retained(rows, turns=5, seconds=60)
