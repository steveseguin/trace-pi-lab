"""Versioned local score snapshots. No source, prompts, decisions, notes or paths."""

import json
import math
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path

from lab.v2.index import require

from . import insights
from .catalog import connect

SHARED = Path(__file__).resolve().parents[2] / "results" / "scorecards"
FORMAT = "trace-scores/v1"
MAX_BYTES = 1_000_000
IDENTITY = ("provider", "model", "effort")
# Only additive measurements cross the boundary. Recompute all rates locally.
FIELDS = ("inventories", *insights.SCORE_FIELDS)
OPTIONAL = {
    "inputTokens",
    "outputTokens",
    "cached",
    "cacheWriteTokens",
    "reasoningTokens",
    "contextLimitHits",
    "compactions",
    "compactionFailures",
    "compactPackets",
    "compactionTokens",
    "outputLimits",
}
DURATIONS = {"seconds", "outputSeconds"}


def _source(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{32}", value)


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key in score file.")
    return obj


def _check_row(row):
    require(
        type(row) is dict and row.keys() == set(IDENTITY + FIELDS),
        "Unexpected or missing score fields.",
    )
    model = row["model"]
    require(
        row["provider"] in ("openai", "local", "nvidia")
        and row["effort"] in (None, "default", "low", "medium", "high")
        and isinstance(model, str)
        and re.fullmatch(r"[\w][\w.:-]*(?:/[\w][\w.:-]*)?", model, re.ASCII)
        and len(model) <= 200
        and not re.search(r"sk-|nvapi-|ghp_|github_pat_|://", model, re.IGNORECASE),
        "Check the provider, effort and model ID. Share only public model names.",
    )
    for name in FIELDS:
        value = row[name]
        if value is None and name in OPTIONAL:
            continue
        require(
            (type(value) is int or name in DURATIONS and type(value) is float)
            and 0 <= value < 2**53
            and math.isfinite(value),
            f"Invalid score measurement {name}.",
        )
    n = row["attempts"]
    require(
        0 < row["inventories"] <= n
        and row["answered"] + row["uncertain"] + row["checks"] <= n
        and row["flagged"] <= min(row["answered"], row["candidates"])
        and row["confirmed"] + row["dismissed"] <= row["candidates"]
        and row["controls"] + row["faults"] <= row["answered"]
        and row["falsePositives"] <= row["controls"]
        and row["flaggedFaults"] <= row["faults"]
        and row["falsePositives"] + row["flaggedFaults"] <= row["flagged"]
        and row["abstentions"] <= row["uncertain"]
        and row["timed"] <= n
        and row["contextMeasured"] <= n
        and row["outputSeconds"] <= row["seconds"]
        and row["priced"] + row["unmetered"] <= n
        and all(
            row[k] <= n - row["checks"]
            for k in ("timeouts", "rateLimits", "contextStops", "invalidReplies")
        )
        and (row["priced"] or not row["estimatedNanoUsd"])
        and row["timedOutput"] <= (row["outputTokens"] or 0)
        and (row["reasoningTokens"] or 0) <= (row["outputTokens"] or 0),
        "Inconsistent review counts, timing or usage.",
    )


def decode(raw):
    require(
        isinstance(raw, (str, bytes)) and len(raw) <= MAX_BYTES,
        "Use a score file up to 1 MB.",
    )
    try:
        doc = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError("Invalid score JSON or duplicate keys.") from None
    require(
        type(doc) is dict
        and doc.keys() == {"format", "source", "revision", "updated", "rows"}
        and doc["format"] == FORMAT
        and _source(doc["source"])
        and type(doc["revision"]) is int
        and 0 < doc["revision"] < 2**53
        and isinstance(doc["updated"], str)
        and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", doc["updated"])
        and type(doc["rows"]) is list
        and 0 < len(doc["rows"]) <= 500,
        "Use a Trace score snapshot from Share scores. Summary exports are for local analysis.",
    )
    date.fromisoformat(doc["updated"])
    seen = set()
    for row in doc["rows"]:
        _check_row(row)
        key = tuple(row[k] for k in IDENTITY)
        require(key not in seen, "Duplicate model profile in score file.")
        seen.add(key)
    return doc


def encode(doc):
    text = json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"
    require(len(text) <= MAX_BYTES, "Score snapshot exceeds 1 MB.")
    return text


def read(path):
    require(path.is_file() and not path.is_symlink(), "Expected a regular score file.")
    with path.open("rb") as stream:
        return decode(stream.read(MAX_BYTES + 1))


def _project(rows):
    # Never forward arbitrary fields added to a dashboard summary in the future.
    output = []
    for row in rows:
        item = {k: row.get(k) for k in IDENTITY + FIELDS}
        for k in DURATIONS:
            item[k] = round(item[k], 6)
        _check_row(item)
        output.append(item)
    return sorted(output, key=lambda r: (r["provider"], r["model"], r["effort"] or ""))


def export(conn, *, publish=False, expected=None):
    """Serialize revision allocation with any concurrent local export or review."""
    with conn:
        conn.execute("begin immediate")
        source, rev, previous = conn.execute(
            "select source,revision,previous from score_origin"
        ).fetchone()
        rows = _project(insights.snapshot(conn)["scorecard"])
        require(rows, "There are no automatic review scores to share.")
        doc = decode(previous) if previous else None
        require(
            not doc or (doc["source"] == source and doc["revision"] == rev),
            "Stored score revision does not match this workspace.",
        )
        if not doc or doc["rows"] != rows:
            doc = {
                "format": FORMAT,
                "source": source,
                "revision": rev + 1,
                "updated": datetime.now(UTC).date().isoformat(),
                "rows": rows,
            }
            doc = decode(encode(doc))
            conn.execute(
                "update score_origin set revision=?,previous=?", (rev + 1, encode(doc))
            )
        if publish:
            require(
                expected is None or expected == doc,
                "Scores changed. Reopen Share scores and review the new snapshot.",
            )
            _publish(doc)
        return doc


def _publish(doc):
    require(
        not SHARED.is_symlink() and not SHARED.parent.is_symlink(),
        "Use a regular results/scorecards folder.",
    )
    SHARED.mkdir(parents=True, exist_ok=True)
    path = SHARED / (doc["source"] + ".json")
    if path.exists() or path.is_symlink():
        current = read(path)
        if current == doc:
            return
        require(
            current["source"] == doc["source"]
            and current["revision"] < doc["revision"],
            "The checkout contains a newer or conflicting snapshot. Check the source database.",
        )
    with tempfile.TemporaryDirectory(dir=SHARED) as folder:
        stage = Path(folder) / "scores"
        stage.write_text(encode(doc), encoding="utf-8")
        os.replace(stage, path)


def receive(conn, doc, *, preview=False):
    """Only one complete snapshot per peer. Local scores never round-trip."""
    doc = decode(encode(doc))
    with conn:
        conn.execute("begin immediate")
        source = doc["source"]
        own = conn.execute("select source from score_origin").fetchone()[0]
        require(source != own, "These scores already belong to this workspace.")
        old = conn.execute(
            "select snapshot from score_imports where source=?", (source,)
        ).fetchone()
        previous = decode(old[0]) if old else None
        if previous == doc:
            return "unchanged"
        require(
            not previous or previous["revision"] < doc["revision"],
            "An imported snapshot with this revision or a newer one already exists.",
        )
        if not preview:
            conn.execute(
                "insert or replace into score_imports values(?,?)",
                (source, encode(doc)),
            )
        return "replace" if previous else "add"


def remove(conn, source):
    require(_source(source), "Select an imported score source.")
    with conn:
        changed = conn.execute("delete from score_imports where source=?", (source,))
        require(changed.rowcount == 1, "Imported score source not found.")
    return {"removed": source}


def files():
    if not SHARED.is_dir() or SHARED.is_symlink() or SHARED.parent.is_symlink():
        return []
    return sorted(SHARED.glob("*.json"))


def _checked(path):
    doc = read(path)
    require(
        path.name == doc["source"] + ".json",
        "File name must match the score source ID.",
    )
    return doc


def library(conn, local):
    """Overlay checkout and imported summaries, without writing on page load."""
    tables = {
        r[0] for r in conn.execute("select name from sqlite_master where type='table'")
    }
    origin = (
        conn.execute("select source,revision from score_origin").fetchone()
        if "score_origin" in tables
        else None
    )
    own, revision = origin or (None, 0)
    issues = []
    peers = {}
    imported = []
    if "score_imports" in tables:
        for source, raw in conn.execute(
            "select source,snapshot from score_imports order by source"
        ):
            try:
                doc = decode(raw)
                require(
                    source == doc["source"] and source != own,
                    "Invalid imported identity.",
                )
                peers[source] = (doc, "import")
                imported.append(source)
            except ValueError:
                issues.append("Skipped an invalid imported snapshot.")
    published = None
    changed = False
    for path in files():
        try:
            doc = _checked(path)
        except (ValueError, OSError):
            issues.append("Skipped invalid checkout file " + path.name + ".")
            continue
        source = doc["source"]
        if source == own:
            published = doc["revision"]
            try:
                changed = _project(local) != doc["rows"]
            except ValueError:
                changed = True
            if published > revision:
                issues.append(
                    "Another copy of this workspace has a newer revision. Using local scores."
                )
            continue
        if source in peers:
            prior = peers[source][0]
            if prior["revision"] > doc["revision"]:
                continue
            if prior["revision"] == doc["revision"] and prior != doc:
                issues.append(
                    "Conflicting copies of "
                    + source[:10]
                    + ". Excluded until resolved."
                )
                del peers[source]
                continue
        peers[source] = (doc, "checkout")
    others = []
    for doc, location in peers.values():
        others.append(
            {
                "source": doc["source"],
                "revision": doc["revision"],
                "updated": doc["updated"],
                "location": location,
                "scorecard": insights._scorecard(doc["rows"]),
            }
        )
    return {
        "source": own,
        "published": published,
        "changed": changed,
        "revision": revision,
        "issues": issues,
        "imports": imported,
        "peers": others,
        "combined": insights._scorecard(
            [*local, *(row for peer in others for row in peer["scorecard"])]
        ),
    }


def command(db, *, all_sources, export_file, import_file, publish, forget, check):
    from .monitor import reader

    if check:
        verified = []
        for path in files():
            try:
                verified.append(_checked(path)["source"])
            except ValueError as error:
                raise ValueError(f"Check {path.name}. {error}") from None
        return {"validated": verified}
    if all_sources or not any((export_file, import_file, publish, forget)):
        # A new checkout can read committed snapshots before initializing an inventory.
        empty = all_sources and not db.exists()
        with closing(sqlite3.connect(":memory:")) if empty else reader(db) as conn:
            data = insights.snapshot(conn)
            result = {k: data[k] for k in ("pricingAsOf", "scorecard")}
            if not all_sources:
                result["workerScorecard"] = data["workerScorecard"]
            if all_sources:
                sharing = library(conn, data["scorecard"])
                result.update(
                    scorecard=sharing["combined"],
                    issues=sharing["issues"],
                    workspace=sharing["source"],
                    sources=[p["source"] for p in sharing["peers"]],
                )
            return result
    if import_file:
        doc = read(import_file)
        db.parent.mkdir(parents=True, exist_ok=True)
    else:
        require(db.is_file(), "Use a review database with recorded scores.")
    with closing(connect(db)) as conn:
        if import_file:
            return {
                "source": doc["source"],
                "revision": doc["revision"],
                "action": receive(conn, doc),
            }
        if forget:
            return remove(conn, forget)
        doc = export(conn, publish=publish)
        if export_file:
            with export_file.open("x", encoding="utf-8") as out:
                out.write(encode(doc))
        return {
            "source": doc["source"],
            "revision": doc["revision"],
            "file": str(export_file or SHARED / (doc["source"] + ".json")),
        }
