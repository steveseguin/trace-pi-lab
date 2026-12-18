"""Check that aggregate workflow scoring cannot hide errors or inflate repeated hits."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import expand_report as report


class ExpandReport(unittest.TestCase):
    def test_control_states_and_causal_credit(self):
        where = report.OUT
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(report, "write_csv") as export,
        ):
            for kind in ("contracts", "nemotron", "history", "relations"):
                result = report.measure(kind, False)
                cases = {
                    m["project"] + m["number"]
                    for m in report.load(where / f"{kind}-plan.json")["items"]
                }
                for scores in (result["primary"], result["recovered"]):
                    union = set()
                    for name, entry in scores.items():
                        self.assertEqual(
                            set(entry["hits"]) | set(entry["missed"]), cases
                        )
                        self.assertEqual(entry["n"] + len(entry["missed"]), len(cases))
                        self.assertEqual(
                            entry["allClearControls"]
                            + len(entry["alertedControls"])
                            + len(entry["openControlsWithoutAlert"]),
                            len(cases),
                        )
                        if name not in ("union", "supported"):
                            union.update(entry["hits"])
                    self.assertEqual(sorted(union), scores["union"]["hits"])
                if "supported" in result["recovered"]:
                    scores = result["recovered"]
                    self.assertTrue(
                        set(scores["supported"]["hits"])
                        <= set(scores["connected"]["hits"])
                    )
                    self.assertLessEqual(
                        len(scores["supported"]["alertedControls"]),
                        len(scores["connected"]["alertedControls"]),
                    )
                rows = export.call_args.args[1]
                self.assertTrue(rows)
                self.assertTrue(all(x["state"] in ("buggy", "fixed") for x in rows))
                report.write(Path(tmp) / "report.json", result)
                self.assertEqual(
                    json.loads((Path(tmp) / "report.json").read_text()), result
                )

    def test_reject_changed_event(self):
        raw = report.ledger("contracts", False)
        event, *rest = raw.splitlines()
        row = json.loads(event)
        row["prompt"] = "0" * 64
        with patch.object(
            report, "ledger", return_value=b"\n".join([json.dumps(row).encode(), *rest])
        ):
            self.assertRaisesRegex(
                ValueError, "unexpected job", report.measure, "contracts", False
            )

    def test_reject_empty_public_ledger(self):
        with patch.object(report, "ledger", return_value=b""):
            self.assertRaisesRegex(ValueError, "missing queue", report.public)
