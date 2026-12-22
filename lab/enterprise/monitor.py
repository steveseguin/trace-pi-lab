"""Read the six-queue ledger without provisioning plans or scheduling model work."""

import json
import sqlite3
import threading
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from flask import Blueprint, abort, request, send_from_directory

from . import insights, score_exchange

ROOT = Path(__file__).parent


@contextmanager
def reader(db):
    with closing(
        sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("begin")
        yield conn


def pages(db, *, example=False):
    """The optional LAN example gets only its own public study database."""
    bp = Blueprint("monitor", __name__)
    lock = threading.Lock()
    cached = {}

    @bp.get("/")
    def overview():
        return (ROOT / "console.html").read_text()

    @bp.get("/console.<ext>")
    def asset(ext):
        if ext not in ("css", "js"):
            abort(404)
        return send_from_directory(ROOT, "console." + ext)

    @bp.get("/explorer.js")
    def explorer():
        return send_from_directory(ROOT, "explorer.js")

    @bp.get("/scores.js")
    def scores():
        return send_from_directory(ROOT, "scores.js")

    @bp.get("/guide.js")
    def guide():
        return send_from_directory(ROOT, "guide.js")

    @bp.get("/leads.js")
    def leads():
        return send_from_directory(ROOT, "leads.js")

    @bp.get("/summary")
    def summary():
        # Cache unchanged results, including across polls from multiple tabs.
        # A WAL write, checkpoint or database replacement invalidates the entry.
        with lock:
            stamps = [datetime.now(UTC).date()]
            shared = [] if example else score_exchange.files()
            for file in (Path(db), Path(str(db) + "-wal"), *shared):
                try:
                    info = file.lstat()
                    stamps.append(
                        (file.name, info.st_ino, info.st_mtime_ns, info.st_size)
                    )
                except OSError:
                    stamps.append(None)
            if stamps != cached.get("stamp"):
                with reader(db) as conn:
                    data = insights.snapshot(conn)
                    if not example:
                        data["sharing"] = score_exchange.library(
                            conn, data["scorecard"]
                        )
                cached.update(stamp=stamps, data={**data, "example": example})
            return cached["data"]

    @bp.get("/records")
    def records():
        with reader(db) as conn:
            page = insights.records(
                conn,
                kind=request.args.get("kind", "findings"),
                plan=request.args.get("plan") or None,
                count=25,
                after=int(request.args.get("after", "0")),
                generation=request.args.get("generation") or None,
                search=request.args.get("search", ""),
                by=request.args.get("by", ""),
                checker=request.args.get("checker", ""),
                effort=request.args.get("effort", ""),
            )
            if example:
                for item in page["items"]:
                    item["decisions"] = {}
                    item.pop("control", None)
            return page

    @bp.get("/excerpt")
    def excerpt():
        path = request.args.get("path", "")
        line = int(request.args.get("line", "1"))
        with reader(db) as conn:
            archived = not example and request.args.get("archive") == "1"
            source = conn.execute(
                """select source from files join blobs using(blob) where gen=? and path=?
                   and (? or gen=(select gen from live))""",
                (request.args.get("generation"), path, archived),
            ).fetchone()
            if not source:
                raise ValueError(
                    "Source unavailable for this revision. Refresh the dashboard."
                )
            lines = source[0].splitlines()
            if not 1 <= line <= len(lines):
                raise ValueError("Line is outside this file")
            first = max(1, line - 8)
            return {
                "first": first,
                "lines": [s[:1200] for s in lines[first - 1 : line + 8]],
            }

    @bp.get("/inventory")
    def inventory():
        with reader(db) as conn:
            row = conn.execute(
                "select manifest,metrics from live join builds on gen=id"
            ).fetchone()
            if not row:
                return {"items": []}
            manifest, metrics = map(json.loads, row)
            excluded = metrics["excluded"]
            return {
                "items": [
                    {
                        "name": name,
                        "revision": r["revision"],
                        "active": r.get("active"),
                        "files": len(r["paths"]),
                        "excluded": len(excluded.get(name, [])),
                    }
                    for name, r in sorted(manifest["repos"].items())
                ]
            }

    return bp
