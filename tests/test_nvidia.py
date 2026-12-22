"""NVIDIA packet gates and offline grading. Never use a real account here."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab import engine
from lab.enterprise import campaign, catalog, insights, nvidia, runner, sweep
from scripts import nvidia_study as study

MODEL = nvidia.INKLING[0]


class NvidiaTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "secret"
        self.enterContext(patch.dict(os.environ, TRACE_NVIDIA_KEY_FILE=str(self.path)))
        self.key = "t" * 40

    def test_key_access_without_shell_or_ambient_credentials(self):
        self.path.write_text(
            f"echo ignored\nexport NVIDIA_API_KEY='{self.key}'\nOPENAI_API_KEY=ignored\n"
        )
        self.path.chmod(0o600)
        self.assertEqual(nvidia.key(), self.key)
        self.path.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "owner-only"):
            nvidia.key()
        self.path.chmod(0o600)
        link = self.root / "link"
        link.symlink_to(self.path)
        with (
            patch.dict(os.environ, TRACE_NVIDIA_KEY_FILE=str(link)),
            self.assertRaises(ValueError),
        ):
            nvidia.key()
        self.path.write_text(self.path.read_text() * 2)
        with self.assertRaises(ValueError):
            nvidia.key()

    def test_fixed_provider_and_limits(self):
        p = nvidia.provider(MODEL)
        self.assertEqual(p["baseUrl"], "https://integrate.api.nvidia.com/v1")
        self.assertEqual(p["apiKey"], "${NVIDIA_API_KEY}")
        self.assertEqual(nvidia.sampling(MODEL)["reasoning_effort"], "low")
        self.assertEqual(
            nvidia.options(MODEL, "high")["sampling"]["reasoning_effort"], "high"
        )
        self.assertEqual(nvidia.sampling("other/model"), {})
        self.assertNotIn("reasoning_budget", nvidia.sampling(pi.GLM_FLASH))
        for model in (
            "",
            "http://external.test",
            "something",
            "nvapi-abc/model",
            "x/y/z",
        ):
            with self.assertRaises(ValueError):
                nvidia.validate(model)
        with self.assertRaises(ValueError):
            nvidia.options(pi.DEFAULT, "high")
        with self.assertRaises(ValueError):
            sweep.validate_profile(
                {"provider": "nvidia", "model": MODEL, "baseUrl": "unused"}, True
            )

    def test_no_reservation_before_consent_and_key(self):
        root = pi.ROOT / "examples/enterprise"
        cfg = json.loads((root / "inventory.json").read_text())
        cfg["profile"] = {"provider": "nvidia", "model": MODEL, "effort": "low"}
        db = catalog.connect(":memory:")
        self.addCleanup(db.close)
        catalog.refresh(db, root, cfg)
        with (
            patch(
                "lab.enterprise.runtime.inspect_runtime",
                return_value={"available": True},
            ),
            patch.object(engine.ReviewStop, "launch", side_effect=AssertionError),
        ):
            for op in (campaign.apply, runner.execute):
                with self.assertRaisesRegex(ValueError, "hosted"):
                    op(db, live=True, count=1)
                with self.assertRaisesRegex(ValueError, "NVIDIA_API_KEY"):
                    op(db, live=True, hosted=True, count=1)
            self.assertEqual(campaign.apply(db)["states"], {"pending": 9})
            self.assertEqual(db.execute("select count(*) from runs").fetchone()[0], 0)

    def test_unmetered_answer_gets_no_credit(self):
        metrics = {
            "status": "ok",
            "tokens": 0,
            "turns": 1,
            "httpResponses": 1,
            "seconds": 1,
            "lastStatus": 200,
            "inputTokens": 0,
            "outputTokens": 0,
            "cached": 0,
            "cacheWriteTokens": 0,
            "reasoningTokens": 0,
            "promptHash": "",
            "completedAt": "",
        }
        with patch.object(
            engine,
            "trial",
            return_value=(metrics, {"verdict": "clean", "summary": "ignored"}),
        ):
            row = study.evaluate(MODEL, ("cursor", False))
        self.assertEqual(row["outcome"], "incomplete")
        self.assertNotIn("ignored", json.dumps(row))

    def test_aborts_on_rate_limit(self):
        with (
            patch.object(study, "require_worker"),
            patch.object(nvidia, "models", return_value=[MODEL]),
            patch.object(
                study,
                "evaluate",
                return_value={
                    "outcome": "incomplete",
                    "status": "rate",
                    "lastStatus": 429,
                    "metered": False,
                    "seconds": 0.1,
                    "tokens": 0,
                },
            ) as trial,
        ):
            study.run([MODEL], self.root / "run")
            self.assertEqual(trial.call_count, 1)

    def test_published_study_accounting(self):
        directory = pi.ROOT / "results/nvidia-study"
        runs = json.loads((directory / "receipts.json").read_text())
        published = {name: study.summarize(data) for name, data in runs.items()}
        self.assertEqual(published, insights.REFERENCE["nvidia"])
        claims = json.loads((directory / "controls.json").read_text())
        self.assertEqual(len(claims), 24)
        self.assertEqual(sum(r["tokens"] for r in claims), 38078)
        self.assertEqual(sum(r["checked"] for r in claims), 1430)
        self.assertEqual(
            sum("confirmed" in r["claims"] for r in claims if r["fault"]), 11
        )
        self.assertEqual(sum(r["claims"].count("dismissed") for r in claims), 1)
        self.assertEqual(
            sum(r["verdict"] == "clean" for r in claims if not r["fault"]), 11
        )
        self.assertFalse(any(r["verdict"] == "bug" for r in claims if not r["fault"]))
        for r in claims:
            self.assertEqual(
                r["tokens"],
                sum(
                    r[k]
                    for k in (
                        "inputTokens",
                        "cached",
                        "cacheWriteTokens",
                        "outputTokens",
                    )
                ),
            )
        runs["screen"]["attempts"][0]["tokens"] += 1
        with self.assertRaisesRegex(ValueError, "token totals"):
            study.summarize(runs["screen"])
