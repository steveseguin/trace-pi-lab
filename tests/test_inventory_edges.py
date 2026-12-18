"""Onboarding regressions for mixed Git repositories and offline inventories."""

import json
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from lab.enterprise import catalog, onsite, runner
from tests.test_enterprise import ROOT, response


class InventoryEdges(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = self.enterContext(closing(catalog.connect(":memory:")))
        self.sample = json.loads((ROOT / "inventory.json").read_text())

    def git(self, *args, data=b""):
        return subprocess.check_output(
            [
                "git",
                "-C",
                self.root / "service",
                "-c",
                "user.name=Trace",
                "-c",
                "user.email=fixture@example.invalid",
                *args,
            ],
            input=data,
        ).strip()

    def commit(self, files):
        (self.root / "service").mkdir(exist_ok=True)
        self.git("init", "-q", "--object-format=sha1")
        # Build Git objects directly so the test also works on filesystems
        # that cannot represent an arbitrary byte sequence as a filename.
        tree = b""
        for name, contents in files.items():
            obj = self.git("hash-object", "-w", "--stdin", data=contents)
            tree += b"100644 blob " + obj + b"\t" + name + b"\0"
        rev = self.git(
            "commit-tree", self.git("mktree", "-z", data=tree), "-m", "sample"
        )
        self.git("update-ref", "HEAD", rev)
        return onsite.inventory(self.root, [], None, 8000, all_source=True)[0]

    def test_unsupported_path_is_counted_without_blocking_eligible_source(self):
        config = self.commit(
            {b"Task.java": b"class Task {}", b"old-\xff.js": b"legacy"}
        )
        self.assertEqual(config["repos"]["service"]["paths"], ["Task.java"])
        result = catalog.refresh(self.db, self.root, config)
        self.assertEqual(result["files"], 1)
        self.assertEqual(result["excluded"], {"service": [r"old-\xff.js"]})

    def test_bad_source_names_file_and_preserves_previous_index(self):
        previous = catalog.refresh(self.db, ROOT, self.sample)["generation"]
        for raw, reason in [(b"cost=\xa3", "UTF-8"), (b"a\0b", "Binary")]:
            config = self.commit(
                {b"Task.java": b"class Task {}", b"old.properties": raw}
            )
            with self.subTest(reason=reason), self.assertRaises(ValueError) as error:
                catalog.refresh(self.db, self.root, config)
            self.assertIn("service/old.properties", str(error.exception))
            self.assertIn(reason, str(error.exception))
            self.assertEqual(catalog.pin(self.db)[0], previous)

    def test_no_implicit_live_model_for_manual_inventory(self):
        self.sample["profile"].pop("model")
        catalog.refresh(self.db, ROOT, self.sample)
        trial = Mock(return_value=response())
        preview = runner.execute(self.db, trial=trial)
        self.assertIsNone(preview["parameters"]["model"])
        with self.assertRaisesRegex(ValueError, "local model ID"):
            runner.execute(self.db, trial=trial, live=True)
        trial.assert_not_called()
        self.assertEqual(self.db.execute("select count(*) from runs").fetchone()[0], 1)

    def test_local_settings_match_native_worker(self):
        for model in ["--test", "id with space", "x" * 201, False]:
            with (
                self.subTest(model=model),
                self.assertRaisesRegex(ValueError, "model ID"),
            ):
                catalog.validate(
                    {**self.sample, "profile": {"provider": "local", "model": model}}
                )
        for model in ["org/model:variant", "vendor/model-8B@v2", "/path/to/model"]:
            catalog.validate(
                {**self.sample, "profile": {"provider": "local", "model": model}}
            )
