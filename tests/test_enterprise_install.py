"""Check setup entry points without installing software or contacting a model."""

import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EnterpriseInstallTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.kit = self.folder / "Trace package"
        shutil.copytree(ROOT / "packaging/enterprise", self.kit)

    def command(self, *args, ok=True):
        result = subprocess.run(
            args,
            check=False,
            cwd=self.folder,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_clone_help_from_outside_the_project(self):
        for name in ("setup.sh", "install.sh"):
            self.assertIn("manual", self.command(ROOT / name, "--help"))
        self.assertIn("install.sh", self.command(self.kit / "trace", ok=False))

    def test_damaged_archive_never_falls_back_to_registry(self):
        install = self.kit / "install.sh"
        self.assertIn("Incomplete kit", self.command(install, "--check", ok=False))
        (self.kit / "wheels").mkdir()
        (self.kit / "REVISION").write_text("demo")
        (self.kit / "SHA256SUMS").write_text("0" * 64 + "  trace\n")
        result = self.command(install, "--manual", "--check", ok=False)
        self.assertIn("checksum mismatch", result)
        self.assertFalse((self.kit / ".venv").exists())

    def test_setup_rejects_custom_config_before_installing(self):
        for option in ("--config", "--confi", "--conf"):
            for suffix in ([option, "other.json"], [option + "=other.json"]):
                result = self.command(self.kit / "setup.sh", ".", *suffix, ok=False)
                self.assertIn("Use ./trace prepare", result)
                self.assertNotIn("Incomplete kit", result)
        self.assertFalse((self.kit / "other.json").exists())

    def test_direct_setup_serves_only_after_successful_draft(self):
        (self.kit / "install.sh").write_text('#!/bin/sh\n[ "$1" = "--manual" ]\n')
        (self.kit / "requirements.txt").touch()
        (self.kit / "trace").write_text(
            '#!/bin/sh\necho "$*" >>commands\n'
            'if [ "$1" = prepare ]; then [ -d "$2" ] && mkdir -p private && touch private/site.json; fi\n'
        )
        project = self.folder / "work project"
        project.mkdir()
        args = [self.kit / "setup.sh", "--direct", project, "--port", "18001"]
        self.assertIn("Inspect the draft", self.command(*args))
        self.assertIn(
            "already exists. Resume with ./trace serve --direct",
            self.command(*args, ok=False),
        )
        self.assertEqual(
            (self.kit / "commands").read_text().splitlines(),
            [f"prepare {project.resolve()} --port 18001", "serve --direct"],
        )
        (self.kit / "private/site.json").unlink()
        output = self.command(*args, "--dashboard-port", "8877", "--all-source")
        self.assertIn("./trace serve --direct --port 8877", output)
        self.assertEqual(
            (self.kit / "commands").read_text().splitlines()[-2:],
            [
                f"prepare {project.resolve()} --port 18001 --all-source",
                "serve --direct --port 8877",
            ],
        )

    def test_invalid_dashboard_ports_stop_before_installation(self):
        for args in (
            [],
            ["--port"],
            ["0"],
            ["-1"],
            ["65536"],
            ["1", "--dashboard-port", "2"],
        ):
            with self.subTest(args=args):
                output = self.command(
                    self.kit / "setup.sh",
                    "--direct",
                    ".",
                    "--dashboard-port",
                    *args,
                    ok=False,
                )
                self.assertIn("Usage:", output)
                self.assertFalse((self.kit / "private").exists())

    def test_setup_scopes_draft_without_indexing_or_overwriting(self):
        # Reuse the active test interpreter. Test real prepare against local Git
        # and isolate the installer from pip, npm and network access.
        (self.kit / "install.sh").write_text('#!/bin/sh\n[ "$1" = "--manual" ]\n')
        (self.kit / "requirements.txt").touch()
        for name in ("lab", "dashboard", "pi_harness.py", "review_packet.py"):
            (self.kit / name).symlink_to(ROOT / name)
        (self.kit / ".venv/bin").mkdir(parents=True)
        python = self.kit / ".venv/bin/python"
        python.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n')
        python.chmod(0o700)
        repo = self.folder / "work repos" / "sender"
        repo.mkdir(parents=True)
        (repo / "Task.java").write_text("class Task {}")
        self.command("git", "-C", repo, "init", "-q", "--object-format=sha1")
        self.command("git", "-C", repo, "add", "Task.java")
        self.command(
            "git",
            "-C",
            repo,
            "-c",
            "user.name=Trace",
            "-c",
            "user.email=lab@example.invalid",
            "commit",
            "-qm",
            "sample",
        )
        args = [
            self.kit / "setup.sh",
            "--manual",
            "work repos",
            "--repo",
            "sender",
            "--all-source",
            "--contracts",
        ]
        self.assertIn("127.0.0.1:8732", self.command(*args))
        config = self.kit / "private/site.json"
        draft = config.read_bytes()
        self.assertEqual(json.loads(draft)["repos"]["sender"]["paths"], ["Task.java"])
        self.assertEqual(json.loads(draft)["contractEvidence"], 1)
        self.assertFalse((self.kit / "private/enterprise/trace.sqlite").exists())
        doctor = json.loads(
            self.command(self.kit / "trace", "doctor", "--config", config)
        )
        self.assertTrue(doctor["workers"]["direct"]["dependenciesAvailable"])
        self.assertEqual(
            doctor["workers"]["pi"]["dependenciesAvailable"], doctor["available"]
        )
        self.assertFalse(doctor["endpointChecked"])
        self.assertFalse(doctor["modelConfigured"])
        self.assertFalse((self.kit / "private/enterprise/trace.sqlite").exists())
        self.assertFalse((self.folder / "private").exists())
        self.assertIn("already exists", self.command(*args, ok=False))
        self.assertEqual(config.read_bytes(), draft)
