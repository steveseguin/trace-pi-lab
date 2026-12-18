"""Exercise recovered business examples independently of reviewer responses."""

import json
import tempfile
import unittest
from pathlib import Path

from lab.enterprise import catalog, challenge, contracts, sweep
from scripts.obligation_fixtures import cases
from scripts.transfer_cases import export


def files(rate="x", expected="10", doc="", extra=""):
    return {
        "client/src/test/java/check/FeeSpec.java": """package check;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;
import prices.Fee;
public class FeeSpec {
    @Test void standard(){ assertEquals("""
        + expected
        + """, Fee.cost(5)); }
}""",
        "prices/src/main/java/prices/Fee.java": """package prices;
import adjust.Rule;
public class Fee {
    """
        + doc
        + """
    public static int cost(int x) {
        return Rule.apply(x);
    }
    """
        + extra
        + """
}""",
        "adjust/src/main/java/adjust/Rule.java": """package adjust;
public class Rule {
    public static int apply(int x) {
        return """
        + rate
        + """;
    }
}""",
    }


class ContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = catalog.connect(":memory:")
        self.addCleanup(self.db.close)

    def load(self, source, *, enabled=True, activity=None):
        c = export(self.root, source, "basic")
        if enabled:
            c["contractEvidence"] = 1
        for name, state in (activity or {}).items():
            c["repos"][name]["active"] = state
        return catalog.refresh(self.db, self.root, c)["generation"]

    def test_replay_paired_jvm_controls(self):
        for case in cases():
            self.load(case["files"])
            report = contracts.apply(self.db, audit=True)
            self.assertEqual(report["examples"], 2)
            cases_by_input = {tuple(r["input"]): r for r in report["records"]}
            row = cases_by_input[tuple(case["arguments"])]
            self.assertEqual(
                row["status"], "difference" if case["broken"] else "matches"
            )
            self.assertEqual(row["actual"], case["actual"])
            self.assertEqual(row["expected"], case["expected"])
            self.assertEqual(row["trace"][-1]["value"], case["actual"])
            trace = [v["method"] for v in row["trace"]]
            self.assertEqual(trace, list(range(len(trace) - 1, -1, -1)))
            self.assertIn(len(trace), (2, 3))
            if len(trace) == 2:
                run = contracts.key(report["generation"])
                unseen = row["methods"][2]["path"]
                self.assertIsNone(
                    self.db.execute(
                        "select 1 from contract_sites where run=? and path=? and id=?",
                        (run, unseen, row["id"]),
                    ).fetchone()
                )
            self.assertEqual(
                cases_by_input[tuple(case["control_arguments"])]["status"], "matches"
            )

    def test_duplicate_and_conflicting_promises(self):
        src = files(doc="/** cost(5) = 10 */")
        self.load(src)
        r = contracts.apply(self.db)
        self.assertEqual(r["states"], {"difference": 1})
        self.assertEqual(r["citations"], 2)
        self.load(files(doc="/** cost(5) = 5 */"))
        r = contracts.apply(self.db, audit=True)
        self.assertEqual(r["states"], {"conflict": 1})
        row = r["records"][0]
        self.assertEqual(len(row["expectations"]), 2)
        self.assertNotIn("actual", row)
        self.assertNotIn("expected", row)

    def test_binding_and_scope(self):
        self.load(files(), activity={"client": False})
        self.assertEqual(contracts.apply(self.db)["examples"], 0)
        for state in [None, False]:
            self.load(files(), activity={"adjust": state})
            self.assertEqual(contracts.apply(self.db)["states"], {"unsupported": 1})
        src = files()
        src["copy/Rule.java"] = src["adjust/src/main/java/adjust/Rule.java"]
        self.load(src)
        self.assertEqual(
            contracts.apply(self.db)["records"][0]["reason"], "ambiguous owner"
        )
        self.load(files(rate="x / 0"))
        self.assertEqual(contracts.apply(self.db)["states"], {"unsupported": 1})
        self.load(files(extra="public static int cost(long x) { return 10; }"))
        self.assertEqual(contracts.apply(self.db)["states"], {"difference": 1})

    def test_changed_dependency_invalidates_discrepancy(self):
        before = self.load(files())
        first = contracts.apply(self.db)
        self.assertEqual(first["states"], {"difference": 1})
        self.load(files(rate="x*2"))
        now = contracts.apply(self.db, state="difference")
        self.assertEqual(now["records"], [])
        self.assertEqual(now["states"], {"matches": 1})
        self.assertNotEqual(first["ledger"], now["ledger"])
        catalog.rollback(self.db, before)
        self.assertEqual(contracts.apply(self.db), first)
        with self.db:
            self.db.execute(
                "delete from contract_sites where run=?", (contracts.key(before),)
            )
        self.assertRaisesRegex(
            ValueError, "anchor mismatch", contracts.apply, self.db, audit=True
        )

    def test_opt_in_all_scopes_and_countercheck(self):
        for enabled in [False, True]:
            g = self.load(files(), enabled=enabled)
            for name in sweep.PASSES:
                for links in [False, True]:
                    plan = sweep.setup(self.db, g, links, name)
                    job = self.db.execute(
                        "select * from sweep_jobs where plan=? and path like 'prices/%'",
                        (plan,),
                    ).fetchone()
                    self.assertIsNotNone(job)
                    expected = enabled and name != "general"
                    for prompt in [
                        sweep.render(self.db, g, job),
                        challenge.render(
                            self.db, g, dict(job, claims=json.dumps({"findings": []}))
                        ),
                    ]:
                        self.assertEqual("Pinned contract evidence" in prompt, expected)
                        if expected:
                            self.assertIn('"status":"difference"', prompt)
                            self.assertIn("FeeSpec.java", prompt)
                            self.assertIn('"actual":5', prompt)
                            self.assertIn('"expected":10', prompt)

    def test_pages_and_types(self):
        self.load(files(doc="/** cost(7) = 14 */"))
        r = contracts.apply(self.db, count=1)
        self.assertTrue(r["more"])
        page = contracts.apply(self.db, count=1, after=r["records"][0]["id"])
        self.assertFalse(page["more"])
        self.assertEqual(page["records"][0]["id"], 2)
        self.assertRaises(ValueError, contracts.apply, self.db, count=0)
        self.load(files(expected="true"))
        self.assertEqual(contracts.apply(self.db)["states"], {"unsupported": 1})

    def test_adjacent_obligations_only(self):
        src = files()
        src["client/src/test/java/check/FeeSpec.java"] = """package check;
import static org.junit.jupiter.api.Assertions.assertEquals;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import prices.Fee;
class FeeSpec {
    @ParameterizedTest
    @CsvSource({"4,10","5,10","6,15","8,50"})
    void tiers(int quantity, int amount) {
        assertEquals(amount, Fee.cost(quantity));
    }
}"""
        self.load(src)
        view = contracts.apply(self.db, boundaries=True)
        self.assertEqual(view["examples"], 4)
        (change,) = view["records"]
        self.assertEqual(change["argument"], 1)
        self.assertEqual([p["input"] for p in change["points"]], [[5], [6]])
        self.assertEqual(
            [p["expectations"][0]["sources"][0]["row"] for p in change["points"]],
            [2, 3],
        )
        self.assertEqual(
            contracts.apply(self.db, boundaries=True, after=1)["records"], []
        )
        self.assertRaises(
            ValueError, contracts.apply, self.db, boundaries=True, state="difference"
        )
