"""Native macOS packet-only Pi launcher.

Pi is a trusted local process running as the operator. Use a fresh working
directory and settings, and disable all model tools and ambient extensions.
This does not provide Linux Bubblewrap filesystem isolation.
"""

import os
import tempfile
from pathlib import Path

import pi_harness as pi

from .catalog import validate_local_model
from .node_runtime import mac_node

PROVIDER = "trace-local"


def agent_dir(work):
    # The enclosing Pi trial owns and removes the temporary workspace.
    return Path(tempfile.mkdtemp(dir=work)).resolve()


def launch(control, folder, model, prompt, interval_ms, credential, *, openai_effort=None, system=None, fixed_system=False, nvidia_packet=False):
    node = mac_node(os.environ.get("PATH", ""))
    cli = pi.PI / "dist/bundle/cli.js"
    if not cli.is_file():
        raise ValueError("Run ./install.sh to install Pi for macOS reviews")
    validate_local_model(model)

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
        "nvidia" if nvidia_packet else PROVIDER if openai_effort is None else "trace-luna",
        "--model",
        model,
        "--print",
        "--mode",
        "json",
    ]
    if system:
        cmd.extend(["--system-prompt", system])
    if fixed_system:
        env["TRACE_FIXED_SYSTEM"] = system
    if openai_effort is None:
        env["NVIDIA_API_KEY"] = credential  # Dummy value for the loopback provider.
    else:
        env["OPENAI_API_KEY"] = credential
        cmd.extend(["--thinking", "off" if openai_effort == "default" else openai_effort])
    if interval_ms:
        env["TRACE_REQUEST_INTERVAL_MS"] = str(interval_ms)
        cmd.extend(["--extension", str(pi.ROOT / "pi/extensions/pace.ts")])

    # Neither the prompt nor source excerpts belong in the process arguments.
    with tempfile.TemporaryFile(dir=scratch) as stream:
        stream.write(prompt.encode())
        stream.seek(0)
        return control.launch(cmd, env, cwd=cwd, stdin=stream)
