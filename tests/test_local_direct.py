"""Exercise local-only model selection, paired scoring and review receipts."""

import json
import threading
import time
import unittest
from contextlib import contextmanager
from http.server import HTTPServer
from unittest.mock import patch

from lab import engine
from lab.enterprise import (
    campaign,
    catalog,
    direct,
    insights,
    lead_report,
    leads,
    local_screen,
    nvidia,
    replay,
    sweep,
)
from scripts.swarm_cases import SCREEN, case_data
from scripts.swarm_models import request
from tests.test_leads import ROOT, ROW
from tests.test_spot import MODEL, USAGE, Server


class Fixture(Server):
    def do_POST(self):
        if self.server.queue:
            self.server.response = self.server.queue.pop(0)
        super().do_POST()


def response(content, model=MODEL):
    return {
        "model": model,
        "usage": USAGE,
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": json.dumps(content),
                    "reasoning_content": "never retain this text",
                },
            }
        ],
    }


@contextmanager
def local_endpoint():
    with HTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.calls, server.queue = [], []
        server.status_code = 200
        server.response = response(
            {"verdict": "clean", "summary": "Checked inputs", "line": 2, "findings": []}
        )
        loop = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        loop.start()
        try:
            yield server
        finally:
            server.shutdown()
            loop.join(5)


class LocalDirectTests(unittest.TestCase):
    def setUp(self):
        self.server = self.enterContext(local_endpoint())
        self.port = self.server.server_port
        self.profile = {
            "provider": "local",
            "model": MODEL,
            "port": self.port,
            "contextWindow": 8192,
        }
        self.enterContext(
            patch.object(engine, "openai_key", side_effect=AssertionError)
        )
        self.enterContext(patch.object(nvidia, "key", side_effect=AssertionError))
        self.enterContext(
            patch("http.client.HTTPSConnection", side_effect=AssertionError)
        )
        self.enterContext(
            patch("lab.enterprise.runtime.inspect_runtime", side_effect=AssertionError)
        )

    def db(self):
        db = catalog.connect(":memory:")
        self.addCleanup(db.close)
        config = json.loads((ROOT / "inventory.json").read_text())
        catalog.refresh(db, ROOT, dict(config, profile=self.profile))
        return db

    def call(self):
        return sweep.call(
            direct.trial,
            self.profile,
            "local-only prompt",
            {"first": 1, "last": 4},
            time.time() + 15,
        )

    def test_local_wire_and_cost_do_not_depend_on_the_model_name(self):
        self.profile["model"] = self.server.response["model"] = "gpt-6-luna"
        result = self.call()
        self.assertEqual(result["verdict"], "clean")
        self.assertNotIn("never retain", str(result))
        m = result["metrics"]
        self.assertEqual(m["budget"]["idle"], m["budget"]["seconds"])
        self.assertIsNone(m["estimatedNanoUsd"])
        self.assertNotIn("pricingAsOf", m)
        self.assertEqual(
            (m["contextWindow"], m["tokens"], m["inputTokens"], m["cached"]),
            (8192, 130, 80, 20),
        )
        [(path, headers, data)] = self.server.calls
        self.assertEqual(path, "/v1/chat/completions")
        self.assertNotIn("Authorization", headers)
        body = json.loads(data)
        self.assertEqual(set(body), {"messages", "model", "max_tokens", "stream"})
        self.assertFalse(body["stream"])
        self.assertEqual(body["messages"][1]["content"], "local-only prompt")

    def test_rejection_overflow_and_redirect_never_earn_credit(self):
        for status, payload, reason in [
            (
                400,
                {
                    "error": "Encoded prompt has 9200 tokens, leaving no generation room in this replica's effective context of 8192 tokens."
                },
                "context_limit",
            ),
            (307, {}, "provider"),
            (200, dict(self.server.response, usage=None), "unmetered"),
            (200, dict(self.server.response, model="stale"), "model_mismatch"),
            (
                200,
                dict(
                    self.server.response,
                    usage={
                        "prompt_tokens": 9000,
                        "completion_tokens": 2,
                        "total_tokens": 9002,
                    },
                ),
                "context_limit",
            ),
            (
                200,
                dict(
                    self.server.response,
                    usage={
                        "prompt_tokens": 100,
                        "completion_tokens": 4097,
                        "total_tokens": 4197,
                    },
                ),
                "length",
            ),
        ]:
            with self.subTest(status=status, reason=reason):
                self.server.status_code = status
                self.server.response = payload
                result = self.call()
                self.assertEqual(result["verdict"], "incomplete")
                self.assertEqual(result["metrics"]["status"], reason)
                self.assertEqual(
                    result["metrics"]["contextLimitHits"],
                    int(reason == "context_limit"),
                )
        self.assertEqual(len(self.server.calls), 6)

    def test_provider_conflicts_do_not_open_connections(self):
        for kwargs in [
            {"local_port": 0},
            {"local_port": True},
            {"local_port": self.port, "luna_effort": "low"},
            {"local_port": self.port, "nvidia_packet": True},
        ]:
            with self.assertRaises(ValueError):
                direct.trial(
                    None,
                    "p",
                    time.time() + 1,
                    engine.Budget(tools=0, turns=1),
                    packet_only=True,
                    model=MODEL,
                    **kwargs,
                )
        self.assertFalse(self.server.calls)

    def test_changed_model_stops_and_does_not_fill_coverage(self):
        db = self.db()
        self.server.response["model"] = "another"
        result = campaign.apply(
            db,
            live=True,
            direct_worker=True,
            count=4,
            workers=1,
            tokens=256000,
            max_failures=0,
        )
        self.assertEqual(result["batch"]["attempted"], 1)
        self.assertEqual(result["batch"]["stop"], "model mismatch")
        self.assertEqual(len(self.server.calls), 1)
        self.assertEqual(insights.snapshot(db)["totals"]["answered"], 0)

    def test_campaign_and_claim_replay_use_local_direct_worker(self):
        db = self.db()
        live = campaign.apply(db, live=True, direct_worker=True, count=1)
        self.assertEqual(live["batch"]["tokens"], 130)
        self.assertEqual(
            insights.snapshot(db)["workerScorecard"][0]["worker"], "direct"
        )
        leads.ingest(db, name="input.json", text=json.dumps([ROW]))
        self.server.response = response(
            {
                "verdict": "clean",
                "checks": [{"verdict": "clean", "reason": "Guard at L2"}],
            }
        )
        result = replay.run(db, mode="verify", direct_worker=True, live=True)
        self.assertEqual(result["batchResult"]["tokens"], 130)
        [s] = lead_report.report(db)["scores"]
        self.assertEqual(s["profile"], dict(self.profile, worker="direct"))
        self.assertEqual(
            (s["attempts"], s["failedAttempts"], s["estimatedUsd"]), (1, 0, None)
        )
        self.assertEqual(
            replay.run(db, mode="verify", direct_worker=True)["remaining"], 0
        )
        self.assertEqual(replay.run(db, mode="verify")["remaining"], 1)
        self.assertEqual(len(self.server.calls), 2)

    def test_local_screen_uses_the_same_eight_prompts_and_grades_exact_examples(self):
        preview = local_screen.screen(port=self.port)
        self.assertEqual(preview["served"], [MODEL])
        with self.assertRaises(ValueError):
            local_screen.screen(port=self.port, model="not-loaded", live=True)
        self.assertTrue(all(path == "/v1/models" for path, _, _ in self.server.calls))
        for case in SCREEN:
            answer = {"verdict": "clean"}
            if case[1]:
                x, (expected, actual) = next(
                    (x, v) for x, v in case_data(case)[2].items() if v[0] != v[1]
                )
                answer = {
                    "verdict": "bug",
                    "x": x,
                    "actual": actual,
                    "expected": expected,
                }
            self.server.queue.append(response(answer))
        stats = local_screen.screen(port=self.port, model=MODEL, live=True)
        self.assertEqual(
            (
                stats["attempted"],
                stats["exactWitnesses"],
                stats["correctClean"],
                stats["falseAlarms"],
            ),
            (8, 4, 4, 0),
        )
        self.assertEqual(stats["meteredTokens"], 1040)
        self.assertEqual(stats["screen"], preview["screen"])
        self.assertEqual(
            [
                json.loads(b)["messages"][1]["content"]
                for _, _, b in self.server.calls
                if b
            ],
            [request(c, 1) for c in SCREEN],
        )

    def test_screen_never_ranks_missing_usage_or_false_witnesses_as_success(self):
        self.server.queue = [
            response({"verdict": "bug", "x": 1, "actual": 1, "expected": 1}),
            response({"verdict": "bug"}),
            dict(response({"verdict": "clean"}), usage=None),
        ]
        stats = local_screen.screen(port=self.port, model=MODEL, live=True)
        self.assertEqual(
            (
                stats["attempted"],
                stats["exactWitnesses"],
                stats["falseAlarms"],
                stats["unmetered"],
            ),
            (3, 0, 1, 1),
        )
        self.assertEqual(stats["stop"], "unmetered")
