"""Offline transport, accounting and admission checks for the direct worker."""

import hashlib
import json
import time
import unittest
from io import BytesIO
from unittest.mock import patch

from lab import engine
from lab.enterprise import catalog, direct, sweep
from tests.test_guide import ROOT

MODEL = "gpt-6-luna"
PROFILE = {"provider": "openai", "model": MODEL, "effort": "low"}


def response(text='{"verdict":"clean","summary":"checked","line":1,"findings":[]}'):
    return {
        "status": "completed",
        "usage": {
            "input_tokens": 100,
            "output_tokens": 20,
            "input_tokens_details": {"cached_tokens": 30, "cache_write_tokens": 10},
            "output_tokens_details": {"reasoning_tokens": 5},
            "total_tokens": 120,
        },
        "output": [
            {"type": "reasoning", "summary": "private"},
            {
                "type": "message",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": text}],
            },
        ],
    }


class DirectTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(engine, "openai_key", return_value="private-credential")
        )

    def send(self, data):
        def exchange(body, key, deadline, idle, metrics):
            metrics.update(httpResponses=1, turns=1, lastStatus=200)
            return data

        with patch.object(direct, "exchange", side_effect=exchange) as send:
            result = sweep.call(
                direct.trial,
                PROFILE,
                "private prompt",
                {"first": 1, "last": 10},
                time.time() + 5,
            )
        self.assertEqual(send.call_count, 1)
        for marker in ("private", "secret"):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def test_pinned_wire_hashes_from_pi_loopback(self):
        for model, effort, sha in [
            (
                MODEL,
                "low",
                "0b05db2cc95d7c305b1313ad7a918036dce9d58c8cbc3416e27690d35771c8e4",
            ),
            (
                "gpt-4o-mini-2024-07-18",
                "default",
                "f8ef4055e28d7526be975660366b8f0de1604d16b5c1c184842f47ff5adae21c",
            ),
        ]:
            data = direct.request_body(model, effort, "test message", 1700)
            self.assertEqual(hashlib.sha256(data).hexdigest(), sha)
            self.assertIs(json.loads(data)["store"], False)
        with self.assertRaises(ValueError):
            direct.request_body("unknown", "low", "p", 1)

    def test_single_meter_splits_cache_read_and_write(self):
        result = self.send(response())
        self.assertEqual(result["verdict"], "clean")
        m = result["metrics"]
        self.assertEqual(
            (
                m["inputTokens"],
                m["cached"],
                m["cacheWriteTokens"],
                m["reasoningTokens"],
            ),
            (60, 30, 10, 5),
        )
        self.assertEqual(
            m["estimatedNanoUsd"], 60 * 100 + 30 * 10 + 10 * 125 + 20 * 500
        )
        self.assertTrue(result["metered"])

    def test_reject_truncation_calls_and_credentials_keep_usage(self):
        truncated = dict(
            response(),
            status="incomplete",
            incomplete_details={"reason": "max_output_tokens"},
        )
        for data in [
            truncated,
            dict(response(), output=[{"type": "function_call"}]),
            response('{"verdict":"clean","text":"private-credential"}'),
            response("secret raw reply"),
        ]:
            result = self.send(data)
            self.assertEqual(result["verdict"], "incomplete")
            self.assertTrue(result["metered"])
        self.assertEqual(self.send(truncated)["metrics"]["status"], "length")

    def test_reject_bad_meter_and_provider_errors(self):
        for bad in [
            None,
            dict(response()["usage"], total_tokens=121),
            dict(response()["usage"], input_tokens_details={"cache_write_tokens": -1}),
        ]:
            r = self.send(dict(response(), usage=bad))
            self.assertFalse(r["metered"])
            self.assertEqual(r["verdict"], "incomplete")
        r = self.send(
            {"status": "failed", "error": "400 context_length_exceeded secret"}
        )
        self.assertEqual(r["metrics"]["contextLimitHits"], 1)
        self.assertFalse(r["metered"])

    def test_stream_requires_terminal_event_and_deadline(self):
        stream = b'data: {"type":"response.output_text.delta","delta":"not final"}\n\n'
        with self.assertRaises(ValueError):
            direct.terminal(BytesIO(stream), time.monotonic() + 10)
        stream += (
            b"data: "
            + json.dumps(
                {"type": "response.completed", "response": response()}
            ).encode()
            + b"\n"
        )
        self.assertEqual(
            direct.terminal(BytesIO(stream), time.monotonic() + 10), response()
        )
        with self.assertRaises(TimeoutError):
            direct.terminal(BytesIO(stream), 0)

    def test_no_unapproved_or_incompatible_calls(self):
        db = catalog.connect(":memory:")
        self.addCleanup(db.close)
        cfg = json.loads((ROOT / "inventory.json").read_text())
        for profile, hosted in [
            ({"provider": "unknown", "model": MODEL}, True),
            (PROFILE, False),
        ]:
            cfg["profile"] = profile
            catalog.refresh(db, ROOT, cfg)
            with (
                patch.object(direct, "exchange", side_effect=AssertionError),
                self.assertRaises(ValueError),
            ):
                sweep.apply(
                    db,
                    "run",
                    None,
                    1,
                    False,
                    0,
                    live=True,
                    workers=1,
                    seconds=10,
                    tokens=64000,
                    hosted=hosted,
                    direct_worker=True,
                )
            self.assertEqual(
                db.execute("select count(*) from sweep_results").fetchone()[0], 0
            )

    def test_cli_ledger_and_audit_without_pi(self):
        db = catalog.connect(":memory:")
        self.addCleanup(db.close)
        cfg = json.loads((ROOT / "inventory.json").read_text())
        cfg["profile"] = PROFILE
        gen = catalog.refresh(db, ROOT, cfg)["generation"]

        def exchange(body, key, deadline, idle, metrics):
            metrics.update(httpResponses=1, turns=1, lastStatus=200)
            return response()

        with (
            patch.object(direct, "exchange", side_effect=exchange),
            patch("lab.enterprise.runtime.inspect_runtime", side_effect=AssertionError),
        ):
            summary = sweep.apply(
                db,
                "run",
                None,
                1,
                False,
                0,
                live=True,
                workers=1,
                seconds=10,
                tokens=64000,
                hosted=True,
                direct_worker=True,
                review_pass="connected",
            )
        self.assertEqual(summary["batch"]["tokens"], 120)
        self.assertEqual(
            sweep.audit(db, gen, sweep.setup(db, gen, review_pass="connected"))[
                "promptHashesChecked"
            ],
            1,
        )
        record = json.loads(
            db.execute("select result from sweep_results").fetchone()[0]
        )
        self.assertEqual(record["metrics"]["worker"], "direct")
