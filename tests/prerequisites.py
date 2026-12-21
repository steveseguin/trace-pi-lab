"""Platform-specific integration tests. Keep portable checks enabled everywhere."""

import shutil
import subprocess
import sys
import unittest

requires_linux_worker = unittest.skipUnless(
    sys.platform == "linux", "Requires the Linux Bubblewrap worker and Pi tools"
)


def has_jdk():
    if not shutil.which("java") or not shutil.which("javac"):
        return False
    # macOS ships launcher stubs even when there is no JVM. Avoid opening
    # the system Java installation prompt during test discovery.
    if sys.platform == "darwin" and shutil.which("javac") == "/usr/bin/javac":
        return subprocess.run(
            ["/usr/libexec/java_home", "-F"], capture_output=True, check=False
        ).returncode == 0
    return True


requires_jdk = unittest.skipUnless(has_jdk(), "Requires a JDK (tested with JDK 17)")
