"""Deterministic, generation-limited additional evidence for functional review."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from lab.enterprise import catalog, neighbors, sweep
from lab.enterprise.catalog import connect, refresh, rollback
from tests.test_probes import services


class NeighborsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.connection()

    def connection(self):
        db = connect(":memory:")
        self.addCleanup(db.close)
        return db

    def project(self, src, active=None, db=None, links=False):
        db = db or self.db
        repos = {}
        for path, source in src.items():
            repo, rel = path.split("/", 1)
            pin = repos.setdefault(
                repo,
                {
                    "revision": "a" * 40,
                    "active": (active or {}).get(repo, True),
                    "paths": [],
                    "hashes": {},
                },
            )
            pin["paths"].append(rel)
            pin["hashes"][rel] = hashlib.sha256(source.encode()).hexdigest()
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.encode())
        gen = refresh(db, self.root, {"repos": repos})["generation"]
        neighbors.prepare(db, gen)
        plan = sweep.setup(db, gen, links)
        return gen, {
            row["path"]: row
            for row in db.execute(
                "select * from sweep_jobs where plan=? order by job", (plan,)
            )
        }

    def test_boolean_evidence_for_active_source_only(self):
        db = self.db
        source = (
            "const show = true;\n"
            + "// context padding\n" * 119
            + "if (show) showPanel();\n"
        )
        gen, jobs = self.project({"repo/view.js": source})
        self.assertNotIn("const show", neighbors.render(db, gen, jobs["repo/view.js"]))
        manifest = catalog.pin(db)[1]
        for invalid in (False, True, 0, 2):
            with self.assertRaisesRegex(ValueError, "boolean"):
                catalog.validate(dict(manifest, booleanEvidence=invalid))
        for active in (True, None):
            manifest["repos"]["repo"]["active"] = active
            updated = catalog.refresh(
                db, self.root, dict(manifest, booleanEvidence=1)
            )["generation"]
            self.assertNotEqual(gen, updated)
            plan = sweep.setup(db, updated, False, "behavior")
            job = db.execute(
                "select * from sweep_jobs where plan=? and first=121", (plan,)
            ).fetchone()
            result = neighbors.render(db, updated, job)
            self.assertEqual("1|const show = true" in result, bool(active))
            self.assertLessEqual(len(result), neighbors.MAX_CHARS)

    def test_two_hops_both_directions(self):
        gen, jobs = self.project(services())
        sender = neighbors.render(self.db, gen, jobs["sender/Rate.java"])
        self.assertIn("possible callee via call bridge.Unit.translate/1", sender)
        self.assertIn("receiver/Final.java", sender)
        self.assertIn("4|        return s;", sender)
        self.assertNotIn("sender/Rate.java", sender)
        receiver = neighbors.render(self.db, gen, jobs["receiver/Final.java"])
        self.assertIn("possible caller", receiver)
        self.assertIn("6|        return Unit.translate(x);", receiver)
        bridge = neighbors.render(self.db, gen, dict(jobs["bridge/Unit.java"]))
        self.assertIn("receiver/Final.java", bridge)
        self.assertIn("sender/Rate.java", bridge)

    def test_link_queue_starts_from_both_endpoints(self):
        gen, jobs = self.project(services(), links=True)
        self.assertIn(
            "receiver/Final.java",
            neighbors.render(self.db, gen, jobs["sender/Rate.java"]),
        )
        self.assertIn(
            "sender/Rate.java", neighbors.render(self.db, gen, jobs["bridge/Unit.java"])
        )
        with self.assertRaisesRegex(ValueError, "missing proposed link"):
            neighbors.render(self.db, gen, dict(jobs["bridge/Unit.java"], job=0))

    def test_exact_symbol_for_test_and_contract(self):
        src = {
            **services(),
            "sender/src/test/RateTest.java": "class RateTest { void simple() { assert Rate.charge(5) == 5; } }",
            "schemas/receipt.proto": "message Rate {\n  int32 value = 1;\n}",
            "more/notes.md": "Rate internal notes",
            "sender/src/test/OtherTest.java": "class OtherTest { void simple() { ensure(charge(1)); } }",
            "archive/old.proto": "message Rate { string stale = 1; }",
        }
        gen, jobs = self.project(src, {"archive": False})
        result = neighbors.render(self.db, gen, jobs["sender/Rate.java"])
        self.assertIn("RateTest.java", result)
        self.assertIn("schema/config", result)
        self.assertIn("2|  int32 value = 1;", result)
        self.assertNotIn("notes.md", result)
        self.assertNotIn("OtherTest", result)
        self.assertNotIn("archive", result)

    def test_ambiguous_and_unknown_targets(self):
        src = services()
        gen, jobs = self.project({**src, "copy/Unit.java": src["bridge/Unit.java"]})
        self.assertNotIn(
            "Unit.java", neighbors.render(self.db, gen, jobs["sender/Rate.java"])
        )
        for state in (None, False):
            gen, jobs = self.project(src, {"bridge": state})
            self.assertEqual(
                "", neighbors.render(self.db, gen, jobs["sender/Rate.java"])
            )
            self.assertEqual(
                "", neighbors.render(self.db, gen, jobs["bridge/Unit.java"])
            )

    def test_replay_generation_without_answers_or_notes(self):
        src = services()
        gen, jobs = self.project(src)
        job = jobs["sender/Rate.java"]
        expected = neighbors.render(self.db, gen, job)
        with self.db:
            self.db.execute(
                "insert into observations values(1,'sentinel',1,'a','b',1,'prior opinion','hint')"
            )
            self.db.execute(
                "insert into sweep_results values(?,1,1,'a','prior opinion')",
                (job["plan"],),
            )
        self.assertEqual(expected, neighbors.render(self.db, gen, job))
        other = self.connection()
        self.project({"other/Start.java": "class Start { void run() {} }"}, db=other)
        repeat, again = self.project(src, db=other)
        self.assertEqual(gen, repeat)
        self.assertEqual(expected, neighbors.render(other, repeat, again[job["path"]]))
        current, _ = self.project(services("v * 60"))
        with self.assertRaisesRegex(ValueError, "stale"):
            neighbors.render(self.db, gen, job)
        with self.assertRaisesRegex(ValueError, "stale"):
            neighbors.prepare(self.db, gen)
        self.assertNotEqual(gen, current)
        rollback(self.db, gen)
        self.assertEqual(expected, neighbors.render(self.db, gen, job))

    def test_bounded_unicode_and_unknown_adjacent(self):
        source = "".join(f"let value{i} = '🦊';\n" for i in range(300))
        gen, jobs = self.project({"app/example.ts": source}, {"app": None})
        result = neighbors.render(self.db, gen, jobs["app/example.ts"])
        self.assertIn("240|let value239 = '🦊';", result)
        self.assertLessEqual(len(result), neighbors.MAX_CHARS)
        gen, jobs = self.project(
            {"repo/bad.java": "class Invalid {\n" + "a" * 10000 + "\n" + "} // fine\n"}
        )
        for job in jobs.values():
            self.assertLessEqual(
                len(neighbors.render(self.db, gen, job)), neighbors.MAX_CHARS
            )
