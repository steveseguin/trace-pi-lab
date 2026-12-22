"""Native packet worker tests. The launcher path can be exercised on either OS."""

import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab import engine
from lab.enterprise import campaign, catalog, mac_worker, runner, selfcheck


class MacWorkerTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(engine, "DARWIN", True))
        self.enterContext(
            patch.object(pi, "prepare", side_effect=AssertionError("hosted setup"))
        )
        self.enterContext(
            patch.object(pi, "command", side_effect=AssertionError("Linux command"))
        )
        self.enterContext(
            patch.object(
                pi, "load_key", side_effect=AssertionError("hosted credential")
            )
        )
        self.work = Path(
            self.enterContext(tempfile.TemporaryDirectory(prefix="Trace project "))
        )

    def test_requires_dedicated_tool_free_packet(self):
        for options in (
            {},
            {"packet_only": True},
            {"local_port": 8000},
            {"local_port": 8000, "packet_only": True, "mount_skill": True},
            {"local_port": 8000, "packet_only": True, "luna_effort": "medium"},
            {"local_port": 0, "packet_only": True},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                engine.trial(self.work, "test packet", time.time() + 10, **options)

    def test_unavailable_worker_leaves_reviews_pending(self):
        root = pi.ROOT / "examples/enterprise"
        config = json.loads((root / "inventory.json").read_text())
        db = catalog.connect(":memory:")
        self.addCleanup(db.close)
        self.enterContext(patch.object(pi, "PI", self.work / "missing"))
        for provider in ("local", "nvidia"):
            config["profile"] = {"provider": provider, "model": pi.DEFAULT}
            catalog.refresh(db, root, config)
            for run in (campaign.apply, runner.execute):
                with (
                    self.subTest(run=run.__name__, provider=provider),
                    self.assertRaisesRegex(ValueError, "Pi 1.10.0"),
                ):
                    run(db, live=True, hosted=True, count=1)
            self.assertEqual(campaign.apply(db)["states"], {"pending": 9})
            self.assertEqual(db.execute("select count(*) from runs").fetchone()[0], 0)

    def test_private_stdin_and_fresh_session(self):
        homes = set()

        def examine(cmd, env, *, cwd, stdin):
            self.assertEqual(stdin.read(), b"test packet")
            self.assertNotIn("test packet", cmd)
            self.assertEqual(cmd[0], str(Path("/example/node").resolve()))
            self.assertEqual(cmd[cmd.index("--provider") + 1], mac_worker.PROVIDER)
            self.assertEqual(cmd.count("--extension"), 1)
            self.assertEqual(
                cmd[cmd.index("--extension") + 1],
                str(pi.ROOT / "pi/extensions/pace.ts"),
            )
            for flag in (
                "--no-tools",
                "--no-session",
                "--no-context-files",
                "--no-extensions",
                "--no-mcp",
                "--no-skills",
                "--offline",
            ):
                self.assertIn(flag, cmd)
            self.assertNotIn("DUMMY_HOST_VARIABLE", env)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertEqual(env["NVIDIA_API_KEY"], "trace-local-no-credential")
            agent = Path(env["PI_CODING_AGENT_DIR"])
            config = json.loads((agent / "models.json").read_text())
            self.assertEqual(set(config["providers"]), {mac_worker.PROVIDER})
            self.assertEqual(
                config["providers"][mac_worker.PROVIDER]["baseUrl"],
                "http://127.0.0.1:8134/v1",
            )
            for path in (cwd, Path(env["HOME"]), Path(env["TMPDIR"])):
                self.assertTrue(path.is_relative_to(agent))
                self.assertEqual(list(path.iterdir()), [])
            self.assertTrue(agent.is_relative_to(self.work.resolve()))
            self.assertNotIn(env["HOME"], homes)
            homes.add(env["HOME"])
            raise RuntimeError("launch examined")

        with (
            patch.dict(os.environ, DUMMY_HOST_VARIABLE="do not pass", OPENAI_API_KEY="unused"),
            patch.object(engine, "openai_key", side_effect=AssertionError("key access")),
            patch.object(mac_worker, "mac_node", return_value="/example/node"),
            patch.object(pi, "PI", self.work),
            patch.object(engine.ReviewStop, "launch", side_effect=examine),
        ):
            cli = pi.PI / "dist/bundle/cli.js"
            cli.parent.mkdir(parents=True)
            cli.touch()
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "launch examined"):
                    engine.trial(
                        self.work,
                        "test packet",
                        time.time() + 10,
                        engine.Budget(interval_ms=1),
                        packet_only=True,
                        local_port=8134,
                    )
        self.assertEqual(len(homes), 2)

    def test_openai_requires_explicit_approval_and_private_key_before_admission(self):
        root = pi.ROOT / "examples/enterprise"
        config = json.loads((root / "inventory.json").read_text())
        config["profile"] = {
            "provider": "openai", "model": "gpt-4.1-mini-2025-04-14", "effort": "default"
        }
        db = catalog.connect(":memory:")
        self.addCleanup(db.close)
        catalog.refresh(db, root, config)
        path = self.work / "missing"
        with (
            patch.dict(os.environ, TRACE_OPENAI_KEY_FILE=str(path)),
            patch("lab.enterprise.runtime.inspect_runtime", return_value={"available": True}),
            patch.object(engine.ReviewStop, "launch", side_effect=AssertionError),
        ):
            for run in (campaign.apply, runner.execute):
                with self.assertRaisesRegex(ValueError, "hosted"):
                    run(db, live=True, count=1)
                with self.assertRaisesRegex(ValueError, "TRACE_OPENAI_KEY_FILE"):
                    run(db, live=True, hosted=True, count=1)
            self.assertEqual(campaign.apply(db)["states"], {"pending": 9})
            self.assertEqual(db.execute("select count(*) from runs").fetchone()[0], 0)

    def test_openai_worker_keeps_key_out_of_files_and_arguments(self):
        secret = self.work / "api settings"
        key = "sk-" + "proj-" + "fixture"
        cli = self.work / "dist/bundle/cli.js"
        cli.parent.mkdir(parents=True)
        cli.touch()
        with (
            patch.dict(os.environ, TRACE_OPENAI_KEY_FILE=str(secret)),
            patch.object(pi, "PI", self.work),
            patch.object(mac_worker, "mac_node", return_value="/example/node"),
            patch.object(engine.ReviewStop, "launch", side_effect=RuntimeError("offline")) as run,
        ):
            for model, effort, thinking, name in (
                ("gpt-4.1-mini-2025-04-14", "default", "off", "OPEN_API_KEY"),
                ("gpt-6.1-terra", "low", "low", "OPENAI_API_KEY"),
            ):
                secret.write_text(f"OTHER=ignored\nexport {name}='{key}'\n")
                secret.chmod(0o600)
                with self.assertRaisesRegex(RuntimeError, "offline"):
                    engine.trial(
                        self.work, "sample", time.time() + 10, model=model,
                        packet_only=True, luna_effort=effort,
                    )
                cmd, env = run.call_args.args
                self.assertEqual(cmd[cmd.index("--thinking") + 1], thinking)
                self.assertEqual(cmd[cmd.index("--provider") + 1], "trace-luna")
                self.assertIn("--no-tools", cmd)
                self.assertNotIn(key, str(cmd))
                self.assertEqual(env["OPENAI_API_KEY"], key)
                self.assertNotIn("NVIDIA_API_KEY", env)
                self.assertNotIn("OTHER", env)
                raw = (Path(env["PI_CODING_AGENT_DIR"]) / "models.json").read_text()
                self.assertNotIn(key, raw)
                provider = json.loads(raw)["providers"]["trace-luna"]
                self.assertEqual(provider["baseUrl"], "https://api.openai.com/v1")
                self.assertIs(provider["models"][0]["samplingParams"]["store"], False)
            secret.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "owner-only"):
                engine.openai_key()
            secret.chmod(0o600)
            secret.write_text(f"OPEN_API_KEY={key}\nOPENAI_API_KEY={key}")
            with self.assertRaisesRegex(ValueError, "one OpenAI"):
                engine.openai_key()
            link = self.work / "linked"
            link.symlink_to(secret)
            with (
                patch.dict(os.environ, TRACE_OPENAI_KEY_FILE=str(link)),
                self.assertRaisesRegex(ValueError, "TRACE_OPENAI_KEY_FILE"),
            ):
                engine.openai_key()

    @unittest.skipUnless(
        (pi.PI / "dist/bundle/cli.js").is_file() and shutil.which("node"),
        "Requires installed Pi and Node",
    )
    def test_installed_worker_against_synthetic_endpoint(self):
        result = selfcheck.check()
        self.assertEqual(result["loopback"], "ok")
        self.assertTrue(result["audit"]["accounted"])
        self.assertEqual(result["audit"]["replayed"], 1)
