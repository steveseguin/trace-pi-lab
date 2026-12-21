"""Exercise scheduling with a fake transport, including interrupted assignments."""

import json
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path

from lab.enterprise.__main__ import apply
from lab.enterprise.catalog import connect, refresh
from lab.enterprise.runner import execute, status, verify
from lab.enterprise.search import packet, starts
from scripts.swarm_challenge import validate as check_extension
from scripts.swarm_scale import inventory
from tests.test_enterprise import ROOT, response


class WorkerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "local.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.config = json.loads((ROOT / "inventory.json").read_text())
        self.gen = refresh(self.db, ROOT, self.config)["generation"]

    def test_order_and_timing(self):
        gate = threading.Barrier(3, timeout=3)

        def trial(*args, **kwargs):
            i = gate.wait()
            time.sleep(0.02 * (2 - i))
            stats, reply = response("clean")
            stats.update(seconds=2, contextLimitHits=1, compactions=1)
            stats["resources"] = {
                "cpuSeconds": 0.125,
                "peakPssMiB": 100 + i,
                "peakRssMiB": 150 + i,
            }
            return stats, reply

        r = execute(self.db, workers=3, count=3, tokens=192000, live=True, trial=trial)
        self.assertEqual(r["tokens"], 135)
        self.assertEqual(verify(self.db, r)["replayed"], 3)
        self.assertEqual(
            [a["start"] for a in r["attempts"]],
            list(starts(self.db, self.gen, 40721, 3, "targeted")),
        )
        s = apply(self.db, "status", run=r["run"])
        self.assertEqual(s["maxWorkerPssMiB"], 102)
        self.assertEqual(s["maxWorkerRssMiB"], 152)
        self.assertEqual(s["sampledCpuSeconds"], 0.375)
        self.assertEqual(
            (s["contextLimitHits"], s["compactions"], s["meanStageSeconds"]), (3, 3, 2)
        )
        self.assertIsNone(s["estimatedUsd"])
        self.assertEqual(s["outcomes"], {"clean": 3})
        self.assertNotIn("excerpts", json.dumps(s))

    def test_reservations_and_estimated_memory_cap(self):
        for tokens, pool in ((65000, 2048), (192000, 256)):
            active = peak = 0
            lock = threading.Lock()

            def trial(*args, lock=lock, **kwargs):
                nonlocal active, peak
                with lock:
                    active += 1
                    peak = max(active, peak)
                time.sleep(0.015)
                with lock:
                    active -= 1
                return response("clean")

            out = execute(
                self.db,
                count=3,
                workers=3,
                live=True,
                tokens=tokens,
                pool_mib=pool,
                trial=trial,
            )
            self.assertEqual(peak, 1)
            self.assertEqual(len(out["attempts"]), 3)
        for bad in (0, True, 33, 1.5):
            with self.assertRaises(ValueError):
                execute(self.db, workers=bad)

    def test_pause_concurrent_owner_and_resume(self):
        seen = []

        def trial(*args, **kwargs):
            with closing(connect(self.path)) as other:
                run = other.execute("select run from runs").fetchone()[0]
                seen.append(status(other, run))
                with self.assertRaisesRegex(ValueError, "coordinator"):
                    execute(other, live=True)
                apply(other, "pause", run=run)
            return response("clean")

        args = {
            "live": True,
            "count": 3,
            "tokens": 192000,
            "workers": 3,
            "starts_per_minute": 300,
        }
        out = execute(self.db, **args, trial=trial)
        self.assertEqual(out["stop"], "paused")
        self.assertEqual(seen[0]["reservedTokens"], 64000)
        self.assertEqual(len(seen), 1)
        apply(self.db, "resume", run=out["run"])
        times = []

        def resume(*a, **kw):
            times.append(time.monotonic())
            return response("clean")

        final = execute(self.db, **args, trial=resume)
        self.assertEqual(len(times), 2)
        self.assertGreaterEqual(times[1] - times[0], 0.18)
        self.assertEqual(verify(self.db, final)["replayed"], 3)

    def test_meter_loss_drains_outstanding(self):
        gate = threading.Barrier(2, timeout=2)

        def trial(*args, **kwargs):
            rank = gate.wait()
            if rank:
                time.sleep(0.06)
            return response("clean", metered=bool(rank))

        args = {
            "live": True,
            "count": 3,
            "workers": 2,
            "tokens": 192000,
            "trial": trial,
        }
        r = execute(self.db, **args)
        self.assertEqual(len(r["attempts"]), 2)
        self.assertEqual(r["tokens"], 45)
        self.assertEqual(r["stop"], "incomplete accounting")
        with self.assertRaisesRegex(ValueError, "interrupted"):
            execute(self.db, **args)

    def test_pinned_refresh(self):
        def trial(*a, **kw):
            self.config["environment"] = "replacement"
            with closing(connect(self.path)) as other:
                refresh(other, ROOT, self.config)
            return response("clean")

        r = execute(self.db, count=3, workers=3, live=True, tokens=65000, trial=trial)
        self.assertEqual(r["stop"], "generation changed")
        self.assertFalse(r["current"])

    def test_names_do_not_displace_real_event_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gen = refresh(self.db, root, inventory(root, 8000))["generation"]
            for task in starts(self.db, gen, 40721, 100, "linked"):
                p = packet(self.db, task["target"], task["line"], gen, directional=True)
                first, next_path = [e["path"].split("/")[0] for e in p["excerpts"][:2]]
                self.assertNotEqual(first[0], next_path[0])
                self.assertEqual(first[1:], next_path[1:])

    def test_extension_reference(self):
        check_extension()

    def test_explicit_packet_profile(self):
        self.config["profile"] = {
            "model": "gpt-6.1-terra",
            "provider": "openai",
            "effort": "high",
        }
        refresh(self.db, ROOT, self.config)
        with self.assertRaisesRegex(ValueError, "hosted"):
            execute(self.db, live=True, workers=2)

        def trial(*args, **kw):
            self.assertTrue(kw["packet_only"])
            self.assertEqual(kw["model"], "gpt-6.1-terra")
            self.assertEqual(kw["luna_effort"], "high")
            self.assertIsNone(kw["local_port"])
            return response("clean")

        out = execute(
            self.db,
            live=True,
            hosted=True,
            trial=trial,
            workers=2,
            count=2,
            tokens=128000,
        )
        self.assertTrue(verify(self.db, out)["accounted"])
        self.config["profile"]["effort"] = "unknown"
        refresh(self.db, ROOT, self.config)
        with self.assertRaisesRegex(ValueError, "effort"):
            execute(self.db, live=True, hosted=True, trial=trial)

    def test_primary_reference(self):
        # Only the static, lab-authored example strings are executable in this test.
        import subprocess

        from scripts.swarm_cases import EXTRA

        for upper in EXTRA.values():
            _, domain, source, choices, _, actual = upper
            for bad in (False, True):
                code = (
                    source.replace("$", choices[int(bad)])
                    + "\nconsole.log(JSON.stringify("
                    + json.dumps(list(domain))
                    + ".map(read)))"
                )
                self.assertEqual(
                    json.loads(
                        subprocess.check_output(
                            ["node", "-e", code], timeout=5
                        )
                    ),
                    [actual(x, bad) for x in domain],
                )

    def test_replay_telemetry_and_selection(self):
        from scripts.swarm_models import OUT
        from scripts.swarm_report import report
        from scripts.swarm_view import render

        data = report()
        self.assertEqual(data, json.loads((OUT / "summary.json").read_text()))
        self.assertEqual(render(data), (OUT / "index.html").read_text())
        self.assertEqual(data["allHosted"]["calls"], 6 + 6 * 28 + 3 * 8 + 64 + 4)
        self.assertEqual(data["allHosted"]["missing"], 1)
