"""Native macOS packet-only Pi launcher.

Pi is a trusted local process running as the operator. Use a fresh working
directory and settings, and disable all model tools and ambient extensions.
This does not provide Linux Bubblewrap filesystem isolation.
"""

import re
import shutil
import tempfile
from pathlib import Path

import pi_harness as pi

PROVIDER = "trace-local"


def agent_dir(work):
    # The enclosing Pi trial owns and removes the temporary workspace.
    return Path(tempfile.mkdtemp(dir=work)).resolve()


def launch(control, folder, model, prompt, interval_ms, credential):
    node = shutil.which("node")
    cli = pi.PI / "dist/bundle/cli.js"
    if not node or not cli.is_file():
        raise ValueError("Install Node and Pi for local macOS reviews")
    if not isinstance(model, str) or not re.fullmatch(
        r"[\w./][\w./:@+-]{0,199}", model
    ):
        raise ValueError("Invalid local model ID")

    cwd = folder / "review"
    home = folder / "home"
    scratch = folder / "tmp"
    for path in (cwd, home, scratch):
        path.mkdir(mode=0o700)
    env = {
        "HOME": str(home),
        "TMPDIR": str(scratch),
        "PATH": "/usr/bin:/bin",
        "LANG": "en_US.UTF-8",
        "PI_CODING_AGENT_DIR": str(folder),
        "NVIDIA_API_KEY": credential,  # Dummy value for the loopback-only provider.
    }
    cmd = [
        str(Path(node).resolve()),
        str(cli),
        "--offline",
        "--no-approve",
        "--no-session",
        "--no-context-files",
        "--no-extensions",
        "--no-skills",
        "--no-prompt-templates",
        "--no-mcp",
        "--no-themes",
        "--no-tools",
        "--provider",
        PROVIDER,
        "--model",
        model,
        "--print",
        "--mode",
        "json",
    ]
    if interval_ms:
        env["TRACE_REQUEST_INTERVAL_MS"] = str(interval_ms)
        cmd.extend(["--extension", str(pi.ROOT / "pi/extensions/pace.ts")])

    # Neither the prompt nor source excerpts belong in the process arguments.
    with tempfile.TemporaryFile(dir=scratch) as stream:
        stream.write(prompt.encode())
        stream.seek(0)
        return control.launch(cmd, env, cwd=cwd, stdin=stream)
