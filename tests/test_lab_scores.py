import unittest

from lab.output import parse
from lab.report import compare, rank, sign_test


class TestScores(unittest.TestCase):
    def test_wrappers_cannot_supply_two_verdicts(self):
        txt = '{"verdict":"clean"}'
        self.assertEqual(parse(txt)[0], "strict")
        self.assertEqual(parse("```json\n" + txt + "\n```")[0], "strict")
        self.assertEqual(parse("Final report\n" + txt)[0], "wrapped")
        self.assertIsNone(parse(txt + txt)[1])
        self.assertIsNone(parse('{"verdict":"bug","verdict":"clean"}')[1])
        self.assertIsNone(parse("<think>" + txt + "</think>")[1])
        self.assertIsNone(parse("could not decide")[1])
        self.assertIsNone(parse('{"verdict":"bug"')[1])
        self.assertIsNone(parse('{"verdict":"other"}')[1])

    def test_same_case_and_digest_required(self):
        rows = []
        for i, (a, b) in enumerate([(True, False), (False, True), (True, True), (False, False)]):
            for arm, hit in (("map", a), ("vanilla", b)):
                rows.append(
                    {
                        "flow": str(i),
                        "digest": "one",
                        "rep": 0,
                        "broken": True,
                        "profile": arm,
                        "verified": hit,
                    }
                )
        self.assertEqual(compare(rows, "map"), (1, 1, 2, 0, 1))
        rows[0]["digest"] = "another"
        self.assertEqual(compare(rows, "map")[:4], (0, 1, 2, 2))
        self.assertEqual(sign_test(6, 0), 0.03125)
        self.assertEqual(sign_test(0, 0), 1)
        self.assertEqual(sign_test(5, 0), 0.0625)

    def test_selection_uses_announced_order(self):
        best = {"hits": 5, "false_alarms": 0, "clean": 7, "seconds": 15}
        for worse in [{"hits": 4}, {"false_alarms": 1}, {"clean": 5}, {"seconds": 16}]:
            self.assertLess(rank(best), rank(best | worse))
