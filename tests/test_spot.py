"""Local validator admission, request isolation and claim-level attribution."""

import csv
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from lab.enterprise import (
    catalog,
    challenge,
    decisions,
    insights,
    local_chat,
    score_exchange,
    spot,
    sweep,
    triage,
)
from scripts.transfer_cases import export

MODEL = "local/checker-v1"
USAGE = {
    "prompt_tokens": 100,
    "completion_tokens": 30,
    "total_tokens": 130,
    "prompt_tokens_details": {"cached_tokens": 20},
    "completion_tokens_details": {"reasoning_tokens": 10},
}


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, code=200):
        self.send_response(code)
        if code == 307:
            self.send_header("Location", "/unexpected")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        self.server.calls.append((self.path, self.headers, None))
        self.reply({"data": [{"id": MODEL}]})

    def do_POST(self):
        self.server.calls.append(
            (
                self.path,
                self.headers,
                self.rfile.read(int(self.headers["Content-Length"])),
            )
        )
        self.reply(self.server.response, self.server.status_code)


def finding(priority="P1", title="Wrong result", line=15):
    return {
        "priority": priority,
        "line": line,
        "title": title,
        "trigger": "quantity 3",
        "actual": "0",
        "expected": "3",
        "impact": "skipped payment",
    }


def inventory(root, db, count=300):
    text = "// OUTSIDE\n" + "// row\n" * 13 + "let x = 0;\n" + "// row\n" * 14
    cfg = export(root, {f"private{i:03}/sample.js": text for i in range(count)}, "test")
    cfg["profile"] = {"provider": "openai", "model": "gpt-6-luna", "effort": "low"}
    return catalog.refresh(db, root, cfg)["generation"]


def populate(db, gen, count=100, claims=None, review_pass="general"):
    plan = sweep.setup(db, gen, False, review_pass)
    for job in sweep.tasks(db, plan, count, False):
        findings = (claims or {}).get(job["job"], [])
        answer = {
            "verdict": "bug" if findings else "clean",
            "summary": "example",
            "line": 15,
            "findings": findings,
        }
        result = {
            **sweep.validate(answer, job),
            "metered": True,
            "metrics": {"tokens": 100},
        }
        sweep.save(db, job, sweep.render(db, gen, job, 1), result, begin=True)
    return plan


class SpotTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = catalog.connect(self.root / "test.sqlite")
        self.addCleanup(self.db.close)
        self.gen = inventory(self.root, self.db)
        self.server = HTTPServer(("127.0.0.1", 0), Server)
        self.server.calls = []
        self.server.status_code = 200
        self.server.response = {
            "model": MODEL,
            "usage": USAGE,
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": '{"verdict":"clean","reason":"A guard handles that case."}',
                    },
                }
            ],
        }
        thread = threading.Thread(
            target=self.server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.params = {"model": MODEL, "port": self.server.server_port}

    def live(self):
        return spot.apply(self.db, live=True, **self.params)

    def test_one_vote_belongs_to_second_claim(self):
        db = self.db
        plan = populate(db, self.gen, claims={1: [finding("P3", "SIBLING"), finding()]})
        self.assertEqual(
            spot.apply(db, list_models=True, port=self.server.server_port)["models"],
            [MODEL],
        )
        self.assertEqual(self.server.calls.pop()[0], "/v1/models")
        before = spot.apply(db, preview=True, **self.params)
        self.assertEqual(self.server.calls, [])
        self.assertEqual(before["available"], 1)
        self.assertEqual(before["next"]["lines"], 15)
        result = self.live()
        self.assertEqual(result["verdict"], "clean")
        self.assertEqual(self.live()["attempted"], 0)
        ((path, headers, body),) = self.server.calls
        self.assertEqual(path, "/v1/chat/completions")
        self.assertNotIn("Authorization", headers)
        self.assertLessEqual(len(body), 3072)
        self.assertEqual(len(body), before["next"]["requestBytes"])
        self.assertEqual(json.loads(body), before["request"])
        self.assertEqual(json.loads(body)["max_tokens"], 512)
        self.assertIn(b"15|let x", body)
        for marker in (b"OUTSIDE", b"SIBLING", b"private", b"P1", b"gpt-", b"tools"):
            self.assertNotIn(marker, body)
        self.assertEqual(challenge.audit(db, self.gen, plan), 1)
        self.assertEqual(sweep.audit(db, self.gen, plan)["promptHashesChecked"], 100)
        self.assertEqual(insights.snapshot(db)["totals"]["answered"], 100)
        for idx, status in enumerate(["dismissed", "confirmed"]):
            decisions.save(
                db,
                generation=self.gen,
                plan=plan,
                job=1,
                attempt=1,
                claim=idx,
                version=0,
                status=status,
                note="independent",
            )
        card = next(
            row
            for row in insights.snapshot(db)["workerScorecard"]
            if row["model"] == MODEL
        )
        self.assertEqual(
            (card["checks"], card["rejectedConfirmed"], card["rejectedDismissed"]),
            (1, 1, 0),
        )
        self.assertEqual(
            (
                card["worker"],
                card["tokens"],
                card["inputTokens"],
                card["cached"],
                card["reasoningTokens"],
            ),
            ("direct", 130, 80, 20, 10),
        )
        self.assertIsNone(card["estimatedUsd"])
        self.assertEqual(len(score_exchange.export(db)["rows"]), 2)
        (item,) = insights.records(db, "rejected", by="direct-check", checker=MODEL)[
            "items"
        ]
        self.assertEqual(
            item["checks"][0]["checks"],
            [None, {"verdict": "clean", "reason": "A guard handles that case."}],
        )
        self.assertEqual(len(insights.records(db, "unchecked")["items"]), 1)
        triage.apply(db, self.root / "triage.csv")
        with (self.root / "triage.csv").open() as f:
            self.assertEqual(
                [r["challenge_verdict"] for r in csv.DictReader(f)],
                ["unchecked", "clean"],
            )
        with db:
            db.execute(
                "update sweep_checks set result=json_set(result,'$.focus.claim',0)"
            )
        with self.assertRaisesRegex(ValueError, "prompt mismatch"):
            challenge.audit(db, self.gen, plan)

    def test_distinct_regions_dedup_across_passes_and_daily_cap(self):
        db = self.db
        claims = {j: [finding("P2")] for j in range(1, 5)}
        claims[2] = [finding("P2"), finding("P2")]
        claims[3] = [finding()]
        populate(db, self.gen, 99, claims)
        populate(
            db, self.gen, 99, {1: claims[1], 3: claims[3], 4: claims[4]}, "connected"
        )
        self.assertEqual(self.live()["reviewedRegions"], 99)
        self.assertEqual(self.server.calls, [])
        populate(db, self.gen, 201)
        one = self.live()
        self.assertEqual(one["checked"]["path"], "private002/sample.js")
        self.assertEqual(one["checked"]["passes"], 2)
        two = self.live()
        self.assertEqual(two["checked"]["path"], "private000/sample.js")
        self.assertEqual(self.live()["stop"], "Daily limit reached.")
        self.assertEqual(len(self.server.calls), 2)
        with db:
            db.execute(
                "update sweep_checks set result=json_set(result,'$.focus.day','2025-01-01')"
            )
        self.assertEqual(self.live()["checked"]["path"], "private003/sample.js")
        self.assertEqual(self.live()["attempted"], 0)
        self.assertEqual(len(self.server.calls), 3)

    def test_skip_manual_closed_single_pass_and_oversized(self):
        db = self.db
        plan = populate(
            db,
            self.gen,
            105,
            {
                1: [finding()],
                2: [finding()],
                3: [finding("P2"), finding("P2")],
                4: [finding("P1", "😀" * 900)],
                5: [finding("P4")],
                6: [finding()],
            },
        )
        decisions.save(
            db,
            generation=self.gen,
            plan=plan,
            job=2,
            attempt=1,
            claim=0,
            version=0,
            status="dismissed",
            note="false",
        )
        with db:
            db.execute(
                "update sweep_results set result=json_set(result,'$.manual',1) where job=1"
            )
            db.execute(
                "update sweep_results set result=json_set(result,'$.metered',0) where job=6"
            )
        plan = spot.apply(db, **self.params)
        self.assertEqual((plan["reviewedRegions"], plan["oversizedSkipped"]), (103, 1))
        self.assertEqual(self.live()["attempted"], 0)
        self.assertEqual(self.server.calls, [])

    def test_lost_usage_and_redirect_block_further_calls(self):
        populate(self.db, self.gen, 200, {1: [finding()], 2: [finding()]})
        self.server.status_code = 307
        result = self.live()
        self.assertFalse(result["metered"])
        self.assertEqual(result["verdict"], "incomplete")
        self.assertEqual(self.live()["unmeteredToday"], 1)
        self.assertEqual(len(self.server.calls), 1)

    def test_offline_server_does_not_spend_a_slot(self):
        populate(self.db, self.gen, claims={1: [finding()]})
        with (
            patch(
                "http.client.HTTPConnection.connect", side_effect=ConnectionRefusedError
            ),
            self.assertRaises(ConnectionRefusedError),
        ):
            self.live()
        self.assertEqual(spot.apply(self.db)["available"], 1)
        self.assertEqual(self.live()["verdict"], "clean")
        self.assertEqual(len(self.server.calls), 1)

    def test_crash_reserves_before_request(self):
        plan = populate(self.db, self.gen, 200, {1: [finding()], 2: [finding()]})
        with (
            patch.object(local_chat, "trial", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.live()
        self.assertEqual(challenge.audit(self.db, self.gen, plan), 1)
        self.assertEqual(len(challenge.tasks(self.db, plan, 5, True)), 1)
        self.assertEqual(self.live()["attempted"], 0)
        self.assertEqual(self.server.calls, [])

    def test_invalid_model_and_meter(self):
        populate(self.db, self.gen, 200, {1: [finding()], 2: [finding()]})
        for values in [
            {"port": 8000},
            {"model": MODEL},
            {"model": "http://external", "port": 8000},
        ]:
            with self.assertRaises(ValueError):
                spot.apply(self.db, live=True, **values)
        self.assertEqual(self.server.calls, [])
        self.server.response["model"] = "wrong"
        result = self.live()
        self.assertEqual(result["metrics"]["status"], "model_mismatch")
        self.assertEqual(result["verdict"], "incomplete")
        self.server.response.update(model=MODEL, usage=dict(USAGE, total_tokens=1))
        self.assertFalse(self.live()["metered"])
        self.assertEqual(len(self.server.calls), 2)
