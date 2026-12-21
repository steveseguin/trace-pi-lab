import csv
import tempfile
import unittest
from pathlib import Path

from lab import cases, run
from studies import check_routes, routes
from tests.prerequisites import requires_jdk


class RoutedWorkflows(unittest.TestCase):
    def test_paced_study_is_disjoint(self):
        path = Path(__file__).resolve().parents[1] / "results/routes01/trials.csv"
        with path.open() as f:
            seen = {r["flow"] for r in csv.DictReader(f)}
        self.assertEqual({f.name for f in routes.ROUTES} - seen, {f.name for f in routes.PACED})
        self.assertEqual(len(routes.PACED), 8)

    def test_retrieval_audit_and_single_causal_edit(self):
        path = Path(__file__).resolve().parents[1] / "results/route-retrieval.csv"
        with path.open() as f:
            records = {(r["flow"], bool(int(r["broken"]))): r for r in csv.DictReader(f)}
        self.assertEqual(len(records), len(routes.ROUTES) * 2)
        for flow in routes.ROUTES:
            correct = routes.files(flow, False)
            for broken in (True, False):
                prod = routes.files(flow, broken)
                count = sum(
                    x != y
                    for key in prod
                    for x, y in zip(prod[key].splitlines(), correct[key].splitlines(), strict=True)
                )
                self.assertEqual(count, int(broken))
                audit = records[flow.name, broken]
                self.assertEqual(cases.fingerprint(prod), audit["digest"])
                self.assertEqual(int(audit["disagreements"]) > 0, broken)
                self.assertEqual(
                    [audit[s] for s in ("classCaller", "classHandler", "routeCaller", "routeHandler")],
                    ["1", "0", "1", "1"],
                )

    @requires_jdk
    def test_wiring_and_discovery(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            flow = routes.ROUTES[0]
            src = root / "src"
            cases.distractors(src, 12)
            prod = routes.build(src, flow, True)
            self.assertEqual(check_routes.coverage(src, prod), [1, 0, 1, 1])
            out = routes.compile_case(root, flow, prod)
            self.assertEqual(cases.observe(out, [[2, 3, 10]]), [0])
            self.assertEqual(flow.expected(2, 3, 10), 60)

    def test_all_remaining_packets_once(self):
        path = Path(__file__).resolve().parents[1] / "results/paced01/trials.csv"
        with path.open() as fp:
            done = {
                (r["flow"], r["broken"] == "True")
                for r in csv.DictReader(fp)
                if r["profile"] == "packet"
            }
        self.assertEqual(routes.PRIOR_PACKETS, done)
        tasks = list(run.planned("remainder", ["packet"], 28711, 1))
        todo = {(f.name, b) for rep, f, b, arms in tasks}
        self.assertEqual(len(todo), 12)
        self.assertFalse(todo & done)
        self.assertEqual(todo | done, {(f.name, b) for f in routes.PACED for b in (False, True)})
        self.assertEqual(
            run.assignment("paced", "packet", "path", "SOURCE"),
            run.assignment("remainder", "packet", "path", "SOURCE"),
        )
