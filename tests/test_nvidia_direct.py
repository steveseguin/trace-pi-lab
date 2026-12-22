"""NVIDIA direct transport, receipt validation and provider boundaries."""

import json
import time
import unittest
from unittest.mock import MagicMock, patch

from lab import engine
from lab.enterprise import campaign, catalog, direct, nvidia, runtime, sweep
from tests.test_guide import ROOT

MODEL = nvidia.INKLING[0]
PROFILE = {"provider": "nvidia", "model": MODEL, "effort": "low"}


def envelope():
    return {
        "model": MODEL,
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "reasoning_content": "hidden reasoning",
                    "content": '{"verdict":"clean","summary":"checked stock","line":2,"findings":[]}',
                },
            }
        ],
        "usage": {
            "prompt_tokens": 120,
            "completion_tokens": 50,
            "total_tokens": 170,
            "prompt_tokens_details": {"cached_tokens": 15},
            "completion_tokens_details": {"reasoning_tokens": 12},
        },
    }


class NvidiaDirectTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(engine, "openai_key", side_effect=AssertionError)
        )
        self.enterContext(patch.object(nvidia, "key", return_value="private-key"))
        self.enterContext(
            patch.object(runtime, "inspect_runtime", side_effect=AssertionError)
        )

    def call(self, data, status=200):
        connection = MagicMock()
        response = connection.getresponse.return_value.__enter__.return_value
        response.status = status
        response.read.return_value = json.dumps(data).encode()
        response.getheader.return_value = "14"
        with patch("http.client.HTTPSConnection", return_value=connection) as make:
            record = sweep.call(
                direct.trial,
                PROFILE,
                "private prompt",
                {"first": 1, "last": 4},
                time.time() + 30,
                output_tokens=2048,
            )
        self.assertEqual(make.call_count, 1)
        self.assertEqual(make.call_args.args[0], "integrate.api.nvidia.com")
        self.assertEqual(connection.request.call_count, 1)
        verb, path, body, headers = connection.request.call_args.args
        self.assertEqual((verb, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer private-key")
        payload = json.loads(body)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["max_tokens"], 2048)
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual(
            payload["messages"][1], {"role": "user", "content": "private prompt"}
        )
        self.assertNotIn("tools", payload)
        self.assertNotIn("private", json.dumps(record))
        self.assertNotIn("hidden reasoning", json.dumps(record))
        return record

    def test_counters_and_complete_answer(self):
        result = self.call(envelope())
        self.assertEqual(result["verdict"], "clean")
        self.assertTrue(result["metered"])
        m = result["metrics"]
        self.assertEqual(
            [
                m[k]
                for k in (
                    "worker",
                    "inputTokens",
                    "cached",
                    "outputTokens",
                    "reasoningTokens",
                    "tokens",
                )
            ],
            ["direct", 105, 15, 50, 12, 170],
        )
        self.assertIsNone(m["estimatedNanoUsd"])

    def test_invalid_and_partial_replies_never_score(self):
        for kind in (
            "no usage",
            "mismatched usage",
            "wrong model",
            "partial",
            "tool",
            "refusal",
            "two choices",
            "echo",
        ):
            with self.subTest(kind):
                data = envelope()
                choice = data["choices"][0]
                if kind == "no usage":
                    del data["usage"]
                if kind == "mismatched usage":
                    data["usage"]["total_tokens"] = 1
                if kind == "wrong model":
                    data["model"] = "other/model"
                if kind == "partial":
                    choice["finish_reason"] = "length"
                if kind == "tool":
                    choice["message"]["tool_calls"] = [{}]
                if kind == "refusal":
                    choice["message"]["refusal"] = "cannot"
                if kind == "two choices":
                    data["choices"].append(choice)
                if kind == "echo":
                    choice["message"]["content"] = choice["message"]["content"].replace(
                        "checked stock", "private-key"
                    )
                record = self.call(data)
                self.assertEqual(record["verdict"], "incomplete")
                self.assertEqual(
                    record["metered"], kind not in ("no usage", "mismatched usage")
                )
                if kind == "partial":
                    self.assertEqual(record["metrics"]["status"], "length")

    def test_no_redirect_or_retry(self):
        for status in (302, 429, 500):
            record = self.call({"error": "private error"}, status)
            self.assertFalse(record["metered"])
            self.assertEqual(record["metrics"]["lastStatus"], status)
            self.assertEqual(record["metrics"]["retryAfter"], 14)

    def test_only_approved_settings(self):
        for params in (
            None,
            {},
            {"max_tokens": 100000},
            {"tools": []},
            {"model": "other/model"},
        ):
            with self.assertRaises(ValueError):
                nvidia.request_body(MODEL, "test", 1000, params)
        runtime.require_worker("nvidia", direct.trial)
        runtime.require_worker("local", direct.trial)
        with self.assertRaises(ValueError):
            runtime.require_worker("unknown", direct.trial)
        db = catalog.connect(":memory:")
        self.addCleanup(db.close)
        config = json.loads((ROOT / "inventory.json").read_text())
        catalog.refresh(db, ROOT, dict(config, profile=PROFILE))
        self.assertTrue(campaign.apply(db, direct_worker=True)["states"])
        with self.assertRaisesRegex(ValueError, "hosted"):
            campaign.apply(db, direct_worker=True, live=True, count=1)
        with self.assertRaisesRegex(ValueError, "OpenAI"):
            campaign.apply(
                db,
                direct_worker=True,
                count=2,
                check_count=1,
                check_model="gpt-6-luna",
                check_effort="low",
            )
