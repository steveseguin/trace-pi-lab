"""Exercise installer platform selection in a private PATH with no registries."""

import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallerPlatformTest(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = folder / "Trace clone"
        self.tools = folder / "Tool directory"
        self.tools.mkdir()
        for name in ("dirname", "cat", "mkdir", "mktemp", "mv", "rm", "ln"):
            (self.tools / name).symlink_to(shutil.which(name))
        self.stub("uname", 'echo "$HOST_PLATFORM"')
        self.stub("git", 'test "$1" = --version')
        self.stub(
            "python3.12",
            """
            if [ "$1" = -m ] && [ "$2" = venv ]; then
                mkdir -p .venv/bin
                ln -sf "$PATH/python3.12" .venv/bin/python
            elif [ "$1" = -m ] && [ "$2" = lab.enterprise.selfcheck ]; then
                test -f runtime/pi/dist/bundle/cli.js
            fi
            """,
        )
        target = Path("packaging/enterprise/install.sh")
        (self.project / target.parent).mkdir(parents=True)
        shutil.copy(ROOT / target, self.project / target)
        self.install = self.project / "install.sh"
        self.install.symlink_to(target)

    def stub(self, name, body):
        path = self.tools / name
        path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
        path.chmod(0o700)

    def invoke(self, *args, host="Darwin arm64", ok=True):
        result = subprocess.run(
            [self.install, *args],
            check=False,
            cwd=self.project.parent,
            env={
                "PATH": str(self.tools),
                "HOME": str(self.project.parent),
                "TMPDIR": str(self.tools),
                "HOST_PLATFORM": host,
            },
            text=True,
            capture_output=True,
            timeout=20,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, ok, output)
        return output

    def test_manual_skips_node_and_automatic_requires_node_on_path(self):
        for host in ("Darwin arm64", "Darwin x86_64", "Linux x86_64"):
            self.assertIn(
                "Prerequisites found", self.invoke("--manual", "--check", host=host)
            )
        self.assertIn("Node 22.19+ on PATH", self.invoke("--check", ok=False))
        self.assertIn(
            "Bubblewrap", self.invoke("--check", host="Linux x86_64", ok=False)
        )
        self.assertIn(
            "Unsupported",
            self.invoke("--manual", "--check", host="Linux arm64", ok=False),
        )
        self.assertFalse((self.project / ".venv").exists())

    def test_mac_installs_and_reuses_local_pi_without_fd(self):
        self.stub("node", 'if [ "$1" = -p ]; then test -f "$3"; echo 1.10.0; fi')
        self.assertIn("Install npm", self.invoke("--check", ok=False))
        self.stub("npm", "exit 1")
        self.assertIn("Pi installation failed", self.invoke(ok=False))
        self.assertFalse((self.project / "runtime").exists())
        self.stub(
            "npm",
            """
            test "$3" = --prefix
            test "$8" = @earendil-works/pi-coding-agent@1.10.0
            pi="$4/lib/node_modules/@earendil-works/pi-coding-agent"
            mkdir -p "$pi/dist/bundle"
            echo '{}' > "$pi/package.json"
            : > "$pi/dist/bundle/cli.js"
            """,
        )
        self.assertIn("Pi passed", self.invoke())
        self.assertFalse((self.project / "runtime/fd").exists())
        (self.tools / "npm").unlink()
        self.assertIn("Pi 1.10.0 in runtime/", self.invoke("--check"))
        (self.project / "runtime/pi/package.json").unlink()
        self.assertIn("Expected Pi 1.10.0", self.invoke("--check", ok=False))

    def make_kit(self, target=None):
        self.install.unlink()
        shutil.copy(ROOT / "install.sh", self.install)
        (self.project / "wheels").mkdir()
        files = {"REVISION": "sample"}
        if target:
            files["PLATFORM"] = target + "\n"
        with (self.project / "SHA256SUMS").open("w") as checksums:
            for name, text in files.items():
                (self.project / name).write_text(text)
                print(
                    hashlib.sha256(text.encode()).hexdigest(),
                    " " + name,
                    file=checksums,
                )

    @unittest.skipUnless(shutil.which("shasum"), "requires shasum")
    def test_mac_kit_checks_integrity_and_architecture_before_installing(self):
        (self.tools / "shasum").symlink_to(shutil.which("shasum"))
        self.make_kit("Darwin arm64")
        args = ("--manual", "--check")
        self.assertIn("Prerequisites found", self.invoke(*args))
        self.assertIn(
            "targets Darwin arm64", self.invoke(*args, host="Darwin x86_64", ok=False)
        )
        (self.project / "PLATFORM").write_text("Darwin x86_64\n")
        self.assertIn("checksum mismatch", self.invoke(*args, ok=False))

    @unittest.skipUnless(shutil.which("sha256sum"), "requires sha256sum")
    def test_legacy_kit_without_platform_still_works_on_linux(self):
        (self.tools / "sha256sum").symlink_to(shutil.which("sha256sum"))
        self.make_kit()
        output = self.invoke("--manual", "--check", host="Linux x86_64")
        self.assertIn("Prerequisites found", output)
