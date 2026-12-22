"""Exercise the extracted work kit with a synthetic, unauthenticated loopback model."""

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from tests.test_local_direct import local_endpoint, response
from tests.test_spot import MODEL


def check(kit):
    build = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    assert (kit / "REVISION").read_text().strip() == build
    with tempfile.TemporaryDirectory(prefix="Trace trial ") as folder:
        scratch = Path(folder)
        env = {"PATH": os.defpath, "HOME": folder}

        def run(*args):
            result = subprocess.run(
                [kit / "trace", "--db", "trial.db", *args],
                cwd=scratch,
                check=False,
                env=env,
                text=True,
                capture_output=True,
                timeout=60,
            )
            if result.returncode:
                raise RuntimeError(
                    (result.returncode, result.stdout[-240:], result.stderr[-500:])
                )
            return json.loads(result.stdout)

        with local_endpoint() as server:
            port = str(server.server_port)
            preview = run("local-screen", "--port", port)
            assert preview["served"] == [MODEL]
            assert not (scratch / "trial.db").exists()
            server.response = response({"verdict": "clean"})
            result = run("local-screen", "--port", port, "--model", MODEL, "--live")
            assert (
                result["exactWitnesses"] == 0
                and result["correctClean"] == 4
                and result["meteredTokens"] == 1040
                and len(result["calls"]) == 8
            )
            print(
                "Always-clean test server correctly scored zero of four bugs and four of four controls"
            )
            assert not (scratch / "trial.db").exists()
            source = kit / "examples/enterprise"
            cfg = json.loads((source / "inventory.json").read_text())
            cfg.update(
                root=str(source),
                profile={
                    "provider": "local",
                    "model": MODEL,
                    "port": server.server_port,
                },
            )
            (scratch / "local.json").write_text(json.dumps(cfg))
            run("init", "--config", "local.json")
            server.response = response(
                {
                    "verdict": "clean",
                    "summary": "Checked values at line 2.",
                    "findings": [],
                    "line": 2,
                }
            )
            got = run(
                "campaign",
                "--pass",
                "behavior",
                "--direct",
                "--live",
                "--count",
                "1",
                "--workers",
                "1",
            )
            assert got["batch"]["tokens"] == 130
            (scratch / "claims.csv").write_text(
                "id,file,line,title\n1,stock.js,3,Test claim\n"
            )
            assert run("leads", "import", "claims.csv")["ready"] == 1
            server.response = response(
                {
                    "verdict": "clean",
                    "checks": [{"verdict": "clean", "reason": "Guard at line 2"}],
                }
            )
            assert (
                run(
                    "leads",
                    "run",
                    "--direct",
                    "--mode",
                    "verify",
                    "--live",
                    "--count",
                    "1",
                )["batchResult"]["tokens"]
                == 130
            )
            assert run("leads", "status")["scores"][0]["profile"]["worker"] == "direct"
            assert all(
                "Authorization" not in h
                and path in ("/v1/models", "/v1/chat/completions")
                for path, h, body in server.calls
            )
            print(
                "Extracted package ran local-screen, campaign and claim verification with a synthetic direct endpoint."
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    check(parser.parse_args().kit.resolve())
