import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.onsite import eligible, prepare, preview, review_batch
from lab.v2.slice import commit
from tests.test_enterprise import ROOT, response


class OnsiteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.folder = self.root / "preview"
        self.config = self.root / "inventory.json"
        for name, path in [("dispatch", "Dispatch.java"), ("stock", "stock.js")]:
            rev = commit(
                self.root,
                name,
                {
                    path: (ROOT / name / path).read_text(),
                    "IgnoreTest.java": "class IgnoreTest {}",
                    "unused.json": "{}",
                },
            )
            subprocess.run(
                ["git", "-C", self.root / name, "update-ref", "HEAD", rev], check=True
            )
            (self.root / name / path).write_text("uncommitted change")
        (self.root / "link").symlink_to(self.root / "stock")

    def stage(self, model=None):
        summary = prepare(self.root, self.config, None, model, 8000)
        self.assertEqual(summary["files"], 2)
        stats = preview(self.db, self.config, self.folder, 1, 40721)
        self.assertEqual(stats["providerCalls"], 0)
        self.assertEqual(stats["multiRepositoryPackets"], 1)
        text = (self.folder / "00001.txt").read_text()
        self.assertNotIn("uncommitted change", text)
        self.assertIn("stock/stock.js", text)
        self.assertIn("dispatch/Dispatch.java", text)

    def collect(self, live=False):
        return review_batch(self.db, self.folder, live, 1, 64000, 120)

    def test_manual_preview_and_collection_without_a_model_profile(self):
        config = json.loads((ROOT / "inventory.json").read_text())
        config["root"] = str(ROOT)
        del config["profile"]
        self.config.write_text(json.dumps(config))
        preview(self.db, self.config, self.folder, 1, 40721)
        self.assertEqual(self.collect()["verdicts"], {"pending": 1})
        with self.assertRaisesRegex(ValueError, "model ID"):
            self.collect(True)

    def test_manual(self):
        with patch("lab.enterprise.onsite.execute", side_effect=AssertionError):
            self.stage()
            self.assertEqual(self.collect()["processed"], 0)
            path = self.folder / "00001.json"
            path.write_text("bad json")
            self.assertEqual(self.collect()["verdicts"], {"incomplete": 1})
            _, reply = response()
            path.write_text(json.dumps(reply))
            out = self.collect()
            self.assertEqual(out["candidates"], {"P2": 1})
            self.assertFalse(out["accounted"])
            self.assertIsNone(out["tokens"])
            self.assertEqual(out["verifiedCauses"], 0)
            reply["findings"][0]["evidence"] = [{"path": "oops", "line": 1}]
            path.write_text(json.dumps(reply))
            self.assertEqual(self.collect()["verdicts"], {"uncertain": 1})
            with self.assertRaisesRegex(ValueError, "model ID"):
                self.collect(True)

    def test_changed_or_hosted(self):
        config = json.loads((ROOT / "inventory.json").read_text())
        config["root"] = str(ROOT)
        config["profile"]["provider"] = "nvidia"
        self.config.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, "local profile"):
            preview(self.db, self.config, self.folder, 10, 1)
        self.config.unlink()
        self.stage("basic")
        with patch("lab.enterprise.onsite.execute", side_effect=AssertionError):
            (self.folder / "00001.txt").write_text("modified")
            with self.assertRaisesRegex(ValueError, "packet changed"):
                self.collect(True)
            refresh(self.db, ROOT, config)
            with self.assertRaisesRegex(ValueError, "stale"):
                self.collect(True)

    def test_filter(self):
        for name in (
            "docs/assets/search-data.js",
            "project/src/main/resources/archetype-resources/src/main/java/Job.java",
            "build/generated/src/main/java/Rule.java",
            "target/generated-sources/Rule.java",
            "src/test/java/Example.java",
            "node_modules/x.js",
            "generated/X.go",
            "src/test_billing.py",
            ".private/a.py",
            "../x.py",
            "foo.sql",
            "x.spec.js",
        ):
            self.assertFalse(eligible(name))
        self.assertTrue(eligible("server/src/main/java/payments/Rule.java"))
        for package in ("generated", "build", "out", "target"):
            self.assertTrue(
                eligible(f"server/src/main/java/payments/{package}/Rule.java")
            )
        summary = prepare(self.root, self.config, ["stock"], None, 8000)
        self.assertEqual(summary["repositories"], 1)
        with self.assertRaises(FileExistsError):
            prepare(self.root, self.config, ["stock"], None, 8000)
        with self.assertRaises(ValueError):
            prepare(self.root, self.config, ["link"], None, 8000)
