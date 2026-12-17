"""A single sequential queue. Never resume network work automatically on restart."""

import json
import secrets
import sqlite3
import threading
import time

from . import reviewer


class QueueChanged(ValueError):
    """The shared queue changed since the user opened the dialog."""


class Queue:
    def __init__(self, db, index, runner=reviewer.review, *, revision=None):
        self.index, self.runner = index, runner
        self.revision = revision
        self.lock = threading.RLock()
        self.db = sqlite3.connect(db, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(
                id INTEGER PRIMARY KEY, snapshot TEXT, fid INTEGER, model TEXT, state TEXT,
                created INTEGER, started INTEGER, finished INTEGER, activity TEXT DEFAULT '[]',
                result TEXT DEFAULT '{}', error TEXT DEFAULT '', revision TEXT, input_digest TEXT
            );
            UPDATE jobs SET state='interrupted',error='Service restarted',finished=unixepoch()
              WHERE state='running';
        """)
        # Preserve reports from older databases. Their original revision is unknown.
        columns = {r["name"] for r in self.db.execute("PRAGMA table_info(jobs)")}
        for column in ("revision", "input_digest"):
            if column not in columns:
                self.db.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
        self.db.execute(
            """UPDATE jobs SET state='interrupted',finished=unixepoch(),
               error='Review inputs changed. Queue this function again for the current version.'
               WHERE snapshot=? AND state='queued' AND input_digest IS NOT ?""",
            (index.digest, index.input_digest),
        )
        self.running = False
        self.current = None
        self.stop = reviewer.ReviewStop()
        self.version = secrets.randbits(40)

    def rows(self):
        return self.db.execute(
            "SELECT * FROM jobs WHERE snapshot=? ORDER BY id DESC", (self.index.digest,)
        ).fetchall()

    def snapshot(self):
        with self.lock:
            jobs = []
            for row in self.rows():
                j = dict(row)
                j.pop("snapshot")
                j["previousInputs"] = j.pop("input_digest") != self.index.input_digest
                result = json.loads(j.pop("result"))
                j["findings"] = result.get("findings", [])
                activity = json.loads(j["activity"])
                if j["state"] == "running":
                    j["opened"] = list(
                        dict.fromkeys(
                            event["label"]
                            for event in activity
                            if event["action"] == "read" and event["label"] in self.index.files
                        )
                    )
                j["activity"] = activity[-6:]
                jobs.append(j)
            return {"jobs": jobs, "active": self.running, "version": self.version}

    def detail(self, jid):
        with self.lock:
            row = self.db.execute(
                "SELECT * FROM jobs WHERE snapshot=? AND id=?", (self.index.digest, jid)
            ).fetchone()
            if not row:
                raise ValueError("Review not found.")
            job = dict(row)
            job["activity"] = json.loads(job["activity"])
            job.update(json.loads(job.pop("result")))
            job.setdefault("findings", [])
            return job

    def random(self, model, exclude=None):
        with self.lock:
            used = {
                row["fid"]
                for row in self.db.execute(
                    """SELECT fid FROM jobs
                  WHERE snapshot=? AND input_digest=?
                  AND (state IN ('queued','running') OR (state='done' AND model=?))""",
                    (self.index.digest, self.index.input_digest, model),
                )
            }
            options = [
                [i for i in c["ids"] if i not in used and i != exclude]
                for c in self.index.clusters.values()
            ]
            eligible = [c for c in options if c]
            if not eligible:
                if exclude is not None and exclude not in used:
                    return exclude
                raise ValueError("All targets are reviewed or queued for this model.")
            return secrets.choice(secrets.choice(eligible))

    def add(self, model, fid, count, *, intent="hold"):
        with self.lock:
            # Check the action offered to the user, not the most recent browser poll.
            if intent not in ("hold", "join", "start"):
                raise ValueError("Unknown queue action.")
            if intent == "hold" and self.running:
                raise QueueChanged(
                    "The queue has started. Nothing was added. Reopen New review to join it."
                )
            if intent == "join" and not self.running:
                raise QueueChanged(
                    "The queue has stopped. Nothing was added. Reopen New review to continue."
                )
            rows = self.rows()
            queued = {r["fid"] for r in rows if r["state"] in ("queued", "running")}
            if fid in queued:
                raise ValueError("Already in the queue.")
            if len(queued) + count > 100:
                raise ValueError("Queue limit is 100 targets.")
            self.db.execute("BEGIN")
            try:
                for _ in range(count):
                    target = self.random(model) if fid is None else fid
                    self.db.execute(
                        """INSERT INTO jobs(snapshot,fid,model,state,created,revision,input_digest)
                           VALUES(?,?,?,'queued',unixepoch(),?,?)""",
                        (self.index.digest, target, model, self.revision, self.index.input_digest),
                    )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
            self.version += 1
            if intent == "start":
                self.start()

    def start(self):
        with self.lock:
            if self.running:
                return
            if not reviewer.configured():
                raise ValueError("NVIDIA key required on the host. Your queue is saved.")
            if not any(r["state"] == "queued" for r in self.rows()):
                raise ValueError("The queue is empty.")
            self.running = True
            self.version += 1
            threading.Thread(target=self.work, daemon=True).start()

    def pause(self):
        with self.lock:
            self.running = False
            self.version += 1

    def cancel(self, jid):
        with self.lock:
            if self.current == jid:
                self.stop.set()
            changed = self.db.execute(
                """UPDATE jobs SET state='cancelled', finished=unixepoch()
                WHERE snapshot=? AND id=? AND state IN ('queued','running')""",
                (self.index.digest, jid),
            )
            if not changed.rowcount:
                raise ValueError("Review is no longer pending.")
            self.version += 1

    def work(self):
        while True:
            with self.lock:
                if not self.running or self.current is not None:
                    return
                row = self.db.execute(
                    """SELECT * FROM jobs WHERE snapshot=? AND state='queued'
                                        ORDER BY id LIMIT 1""",
                    (self.index.digest,),
                ).fetchone()
                if not row:
                    self.pause()
                    return
                self.stop = reviewer.ReviewStop()
                self.current = row["id"]
                self.db.execute(
                    "UPDATE jobs SET state='running',started=unixepoch() WHERE id=?", (self.current,)
                )
                self.version += 1
            activity = []

            def notify(action, label, activity=activity, job_id=row["id"]):
                with self.lock:
                    if self.stop.is_set() or self.current != job_id:
                        return
                    activity.append({"action": action, "label": label, "at": int(time.time())})
                    self.db.execute(
                        "UPDATE jobs SET activity=? WHERE id=?", (json.dumps(activity), job_id)
                    )
                    self.version += 1

            # Always release ownership, even if a CLI helper exits or persistence fails.
            result, error = "{}", "Pi stopped before finishing the review."
            try:
                result = json.dumps(self.runner(self.index, row["fid"], row["model"], self.stop, notify))
                error = ""
            except reviewer.ReviewError as exc:
                error = str(exc) or error
            except (Exception, SystemExit):  # noqa: BLE001 - keep provider exceptions out of the UI
                error = "Pi could not complete this review. Check the host setup."
            finally:
                with self.lock:
                    try:
                        if not self.stop.is_set():
                            if error:
                                self.running = False
                            self.db.execute(
                                """UPDATE jobs SET state=?, result=?, error=?, finished=unixepoch()
                                   WHERE id=?""",
                                ("failed" if error else "done", result, error, self.current),
                            )
                    except sqlite3.Error:
                        self.running = False
                        raise
                    finally:
                        self.current = None
                        self.version += 1
