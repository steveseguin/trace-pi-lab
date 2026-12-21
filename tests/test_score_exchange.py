"""A score file can travel through Git and manual import without multiplying usage."""

import json
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pi_harness as pi
from lab.enterprise import (
    catalog,
    decisions,
    insights,
    score_exchange as exchange,
    sweep,
    web,
)
from scripts.transfer_cases import export


def seed(db, root, model="trace-model", state="bug", tokens=100, reason="ok"):
    cfg = export(
        root, {"hidden/private.ts": "const secretSource = 'private content';\n"}, model
    )
    cfg["profile"] = {"provider": "local", "model": model, "port": 8099}
    gen = catalog.refresh(db, root, cfg)["generation"]
    plan = sweep.setup(db, gen)
    job = sweep.tasks(db, plan, 1, False)[0]
    sweep.save(
        db,
        job,
        "never share the prompt",
        {
            "verdict": state,
            "summary": "do not share my summary",
            "findings": (
                [{"line": 1, "title": "do not share my findings"}]
                if state == "bug"
                else []
            ),
            "metrics": {
                "tokens": tokens,
                "seconds": 2 if tokens else 70,
                "status": reason,
                "promptHash": "hidden",
            },
            "metered": bool(tokens),
        },
        begin=True,
    )
    ref = dict(generation=gen, plan=plan, job=1, attempt=1, claim=0, version=0)
    if state == "bug":
        decisions.save(db, **ref, status="confirmed", note="never share the evidence")
    return ref


class ExchangeTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.shared = self.root / "checked-in"
        self.enterContext(patch.object(exchange, "SHARED", self.shared))
        self.a = self.enterContext(closing(catalog.connect(self.root / "first.db")))
        self.b = self.enterContext(closing(catalog.connect(self.root / "other.db")))
        self.ref = seed(self.a, self.root)

    def library(self, db):
        return exchange.library(db, insights.snapshot(db)["scorecard"])

    def test_local_projection_and_versioned_decision(self):
        first = exchange.export(self.a)
        self.assertEqual(first, exchange.export(self.a))
        text = exchange.encode(first)
        for needle in (
            "hidden",
            "private",
            "share my",
            "never share",
            "claim",
            "prompt",
            "8099",
            self.ref["generation"],
            "confirmationRate",
            "lastCompletedAt",
        ):
            self.assertNotIn(needle, text)
        self.assertEqual(exchange.receive(self.b, first, preview=True), "add")
        self.assertEqual(self.library(self.b)["peers"], [])
        self.assertEqual(exchange.receive(self.b, first), "add")
        self.assertEqual(exchange.receive(self.b, first), "unchanged")
        with self.assertRaises(ValueError):
            exchange.receive(self.a, first)
        with self.assertRaises(ValueError):
            exchange.export(self.b)
        self.assertEqual(insights.snapshot(self.b)["scorecard"], [])
        decisions.save(
            self.a, **(self.ref | {"version": 1}), status="dismissed", note="rechecked"
        )
        with self.assertRaises(ValueError):
            exchange.export(self.a, publish=True, expected=first)
        self.assertFalse(self.shared.exists())
        second = exchange.export(self.a)
        self.assertEqual(second["revision"], first["revision"] + 1)
        self.assertEqual(exchange.receive(self.b, second), "replace")
        with self.assertRaises(ValueError):
            exchange.receive(self.b, first)
        (row,) = self.library(self.b)["combined"]
        self.assertEqual(
            (row["tokens"], row["confirmed"], row["dismissalRate"]), (100, 0, 1)
        )
        exchange.remove(self.b, first["source"])
        self.assertFalse(self.library(self.b)["combined"])

    def test_checkout_mirrors_and_peer_updates(self):
        first = exchange.export(self.a, publish=True)
        self.assertEqual(self.library(self.a)["published"], 1)
        self.assertEqual(self.library(self.a)["peers"], [])
        seed(self.b, self.root, state="incomplete", tokens=0, reason="idle")
        exchange.receive(self.b, first)
        (row,) = self.library(self.b)["combined"]
        self.assertEqual(
            (row["inventories"], row["attempts"], row["answerRate"], row["timeouts"]),
            (2, 2, 0.5, 1),
        )
        self.assertIsNone(row["tokensPerAnswer"])
        self.assertEqual(exchange.export(self.b)["rows"][0]["tokens"], 0)
        decisions.save(self.a, **(self.ref | {"version": 1}), status="open", note="")
        self.assertTrue(self.library(self.a)["changed"])
        second = exchange.export(self.a, publish=True)
        self.assertEqual(self.library(self.b)["combined"][0]["open"], 1)
        self.assertFalse(self.library(self.a)["changed"])
        conflict = second | {"rows": first["rows"]}
        exchange.receive(self.b, conflict)
        self.assertTrue(self.library(self.b)["issues"])
        self.assertEqual(self.library(self.b)["combined"][0]["attempts"], 1)
        with self.assertRaises(ValueError):
            exchange._publish(first)
        with self.assertRaises(ValueError):
            exchange._publish(conflict)
        self.assertEqual(
            exchange.read(self.shared / (first["source"] + ".json")), second
        )
        clone = self.enterContext(closing(catalog.connect(":memory:")))
        self.a.backup(clone)
        self.assertFalse(self.library(clone)["peers"])

    def test_malformed_files_and_unknown_fields(self):
        doc = exchange.export(self.a)
        row = doc["rows"][0]
        for edit in [
            {"prompt": "bad"},
            {"tokens": -1},
            {"tokens": False},
            {"timed": 30},
            {"confirmed": 2},
            {"falsePositives": 2},
            {"model": "../../private"},
            {"model": "sk-sample"},
            {"seconds": float("inf")},
            {"effort": "hidden note"},
        ]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                exchange.decode(json.dumps(doc | {"rows": [row | edit]}))
        for edit in [
            {"source": "bad"},
            {"revision": -1},
            {"rows": [row, row]},
            {"notes": "bad"},
            {"format": "new"},
        ]:
            with self.assertRaises(ValueError):
                exchange.decode(json.dumps(doc | edit))
        for malformed in ('{"a":1,"a":2}', "[", " " * 1000001):
            with self.assertRaises(ValueError):
                exchange.decode(malformed)
        self.shared.mkdir()
        (self.shared / "bogus.json").write_text("unreadable")
        (self.shared / "link.json").symlink_to(self.root / "first.db")
        self.assertEqual(len(self.library(self.a)["issues"]), 2)
        self.assertEqual(self.library(self.a)["combined"][0]["tokens"], 100)

    def test_loopback_routes_and_file_refresh(self):
        base = "http://127.0.0.1:8760"
        c = web.app_for(
            self.root / "other.db", self.root / "config.json", 8760
        ).test_client()

        def get():
            return c.get("/summary", base_url=base).get_json()

        def post(action, data):
            return c.post(
                "/scores/" + action,
                base_url=base,
                json=data,
                headers={"X-Trace": "local", "Origin": base},
            )

        self.assertFalse(get()["sharing"]["peers"])
        for op in ("export", "publish", "import", "preview", "forget"):
            self.assertEqual(
                c.post("/scores/" + op, base_url=base, json={}).status_code, 403
            )
        self.assertEqual(post("publish", {}).status_code, 400)
        item = exchange.export(self.a, publish=True)
        self.assertEqual(get()["sharing"]["peers"][0]["source"], item["source"])
        path = self.shared / (item["source"] + ".json")
        path.unlink()
        self.assertFalse(get()["sharing"]["peers"])
        self.assertEqual(post("preview", {"text": "[]"}).status_code, 400)
        self.assertEqual(
            post("import", {"text": exchange.encode(item)}).status_code, 200
        )
        self.assertEqual(get()["sharing"]["combined"][0]["attempts"], 1)
        self.assertEqual(post("forget", {"source": item["source"]}).status_code, 200)
        self.assertFalse(get()["sharing"]["peers"])


class ArchiveTest(unittest.TestCase):
    def test_cli_fresh_checkout_and_offline_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db, peer = root / "original.db", root / "other" / "peer.db"

            def cli(path, *options):
                return json.loads(
                    subprocess.check_output(
                        [str(pi.ROOT / "trace"), "--db", path, "scores", *options],
                        cwd=root,
                        timeout=15,
                    )
                )

            self.assertEqual(cli(db, "--all")["issues"], [])
            self.assertFalse(db.exists())
            with closing(catalog.connect(db)) as conn:
                seed(conn, root, model="exchange-test-model")
            path = root / "snapshot.json"
            receipt = cli(db, "--export", path)
            self.assertEqual(cli(peer, "--import", path)["action"], "add")
            self.assertEqual(cli(peer, "--import", path)["action"], "unchanged")
            self.assertFalse(cli(peer)["scorecard"])
            combined = cli(peer, "--all")
            match = [
                r for r in combined["scorecard"] if r["model"] == "exchange-test-model"
            ]
            self.assertEqual(match[0]["attempts"], 1)
            cli(peer, "--forget", receipt["source"])
            self.assertNotIn(receipt["source"], cli(peer, "--all")["sources"])

    def test_shared_files(self):
        for path in exchange.files():
            with self.subTest(path=path):
                self.assertEqual(
                    path.read_text(), exchange.encode(exchange._checked(path))
                )

    def test_reference_matches_receipts(self):
        archive = insights.REFERENCE
        data = json.loads((pi.ROOT / archive["connectedSource"]).read_text())
        for ref, key in zip(
            archive["connected"], ("contracts", "nemotron"), strict=True
        ):
            study = data[key]
            self.assertEqual(study["model"], ref["model"])
            for stage, fields in (
                ("connected", ("targets", "exact", "alerts")),
                ("supported", ("checkedTargets", "checkedExact", "checkedAlerts")),
            ):
                result = study["recovered"][stage]
                self.assertEqual(
                    [result["n"], len(result["exact"]), len(result["alertedControls"])],
                    [ref[k] for k in fields],
                )
            self.assertEqual(study["recovered"]["connected"]["tokens"], ref["tokens"])
            self.assertEqual(study["countercheckUsage"]["tokens"], ref["checkTokens"])
        for ref in archive["interruptions"]:
            path = pi.ROOT / ref["source"]
            files = (
                (path / "tune-0-0.json", path / "tune-1-0.json")
                if path.name == "glm"
                else (path / "glm/0.json", path / "glm-low/0.json")
            )
            for file, seconds in zip(files, ref["idleSeconds"], strict=True):
                record = json.loads(file.read_text())
                self.assertEqual(record["model"], ref["model"])
                metric = (
                    record["metrics"]
                    if "metrics" in record
                    else record["attempt"]["stages"][0]
                )
                self.assertEqual(metric["status"], "idle")
                self.assertEqual(metric["budget"]["idle"], seconds)
                self.assertFalse(record.get("metered", record.get("accounted")))
