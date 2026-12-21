"""Test the interactive editor in a temporary directory without any network calls."""

import io
import secrets
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from tests.project import SyntheticProject


class SetupTests(SyntheticProject):
    def test_save_and_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "agent.env"
            path.write_text("# keep\nNVIDIA_API_KEY=''\nexport NVIDIA_API_KEY=''\nOTHER=kept\n")
            value = secrets.token_hex(32)
            log = io.StringIO()
            with (
                patch.object(pi, "SECRET", path),
                patch.object(pi.sys, "argv", ["pi-review", "setup"]),
                patch.object(pi.sys.stdin, "isatty", return_value=True),
                patch.object(pi.getpass, "getpass", return_value=value),
                patch.object(pi.os, "umask"),
                patch.object(pi.subprocess, "run") as run,
                redirect_stdout(log),
            ):
                run.return_value.returncode = 0
                run.return_value.stdout = "READY"
                pi.main()
                self.assertTrue(pi.load_key() == value)
                self.assertTrue(run.call_args.kwargs["env"]["NVIDIA_API_KEY"] == value)
                self.assertTrue(value not in str(run.call_args.args))
                self.assertIn("--no-tools", run.call_args.args[0])
            self.assertTrue(value not in log.getvalue())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertTrue(path.read_text().startswith("# keep\nOTHER=kept\n"))

    def test_blank_keeps_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "agent.env"
            path.write_text("# keep")
            with (
                patch.object(pi, "SECRET", path),
                patch.object(pi.sys.stdin, "isatty", return_value=True),
                patch.object(pi.getpass, "getpass", return_value=""),
                redirect_stdout(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                pi.edit_key()
            self.assertEqual(path.read_text(), "# keep")
