"""Private external reports. Resolve references exclusively against the pinned catalog."""

import csv
import io
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from urllib.parse import unquote

from lab.v2.index import digest, require

from . import sweep
from .catalog import VERSION, pin

SCHEMA = """
create table if not exists lead_batches(
 id text primary key, scope text, name text, created text default current_timestamp, items text);
create index if not exists lead_scope on lead_batches(scope);
create table if not exists lead_grades(
 issue text, version integer, grade text, reviewed text default current_timestamp,
 primary key(issue,version)) without rowid;
create table if not exists lead_calls(
 id integer primary key, scope text, task text, mode text, profile text,
 attempt integer, prompt text, result text, reused integer, started text default current_timestamp,
 unique(task,profile,attempt));
create index if not exists lead_history on lead_calls(scope,mode);
"""
LIMIT = 24_000_000
READY = {"pinned", "relocated", "location"}
MODES = ("blind", "verify", "challenge")


def inventory(manifest):
    return digest(
        [VERSION, {k: v for k, v in manifest.items() if k not in ("root", "profile")}]
    )


def sarif(data):
    for run in data["runs"]:
        for finding in run.get("results", []):
            locations = finding.get("locations", [])
            loc = locations[0].get("physicalLocation", {}) if locations else {}
            region = loc.get("region", {})
            yield {
                "file": unquote(loc.get("artifactLocation", {}).get("uri", "")),
                "startLine": region.get("startLine"),
                "endLine": region.get("endLine"),
                "snippet": region.get("snippet", {}).get("text", ""),
                "description": finding["message"].get("text")
                or finding["message"].get("markdown"),
                "rule": finding.get("ruleId"),
                "original": finding,
            }


def parse(name, text):
    require(
        isinstance(text, str) and 0 < len(text.encode("utf-8")) <= LIMIT,
        "Use a nonempty UTF-8 report up to 24 MB.",
    )
    ext = name.lower().split(".")[-1]
    text = text.lstrip("\ufeff")
    if ext == "tsv":
        # Stop at the newline after the last nonblank record. Preserve tabs
        # on that record, since they represent empty optional cells.
        text = text.lstrip()
        end = text.find("\n", len(text.rstrip()))
        text = (text if end < 0 else text[:end]).strip("\r\n")
    else:
        text = text.strip()
    try:
        if ext in ("jsonl", "ndjson"):
            rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        elif ext in ("csv", "tsv", "md", "markdown"):
            if ext in ("md", "markdown"):
                lines = [
                    s.strip()[1:-1]
                    for s in text.splitlines()
                    if s.strip().startswith("|") and s.strip().endswith("|")
                ]
                require(
                    len(lines) > 2 and re.fullmatch(r"[ |:-]+", lines[1]),
                    "Use a Markdown table with a header, divider and outer pipes.",
                )
                text = "\n".join([lines[0], *lines[2:]])
            reader = csv.DictReader(
                io.StringIO(text),
                delimiter={"csv": ",", "tsv": "\t"}.get(ext, "|"),
                strict=True,
            )
            require(
                reader.fieldnames
                and len(set(reader.fieldnames)) == len(reader.fieldnames),
                "Use a single header with unique column names.",
            )
            rows = list(reader)
            require(
                all(None not in r and None not in r.values() for r in rows),
                "Check report columns and quote embedded delimiters.",
            )
        else:
            rows = json.loads(text)
            if isinstance(rows, dict):
                rows = (
                    list(sarif(rows))
                    if "runs" in rows
                    else rows.get("findings", rows.get("issues"))
                )
        require(
            isinstance(rows, list)
            and 0 < len(rows) <= 20000
            and all(isinstance(r, dict) for r in rows),
            "Use an array of 1–20,000 finding objects.",
        )
        json.dumps(rows, allow_nan=False).encode("utf-8")
        return rows
    except (
        csv.Error,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        RecursionError,
        json.JSONDecodeError,
    ) as exc:
        raise ValueError(
            "Check the report format. Use JSON, JSONL, CSV, TSV, a Markdown table or SARIF."
        ) from exc


def normalize(row, pos):
    fields = {re.sub("[^a-z0-9]", "", k.lower()): v for k, v in row.items()}

    def get(*names):
        for name in names:
            value = fields.get(name)
            if value is not None and str(value).strip():
                require(
                    type(value) in (str, int),
                    f"Row {pos}: expected text or an integer for {name}.",
                )
                return str(value).strip()
        return ""

    path = (
        get("file", "path", "filepath", "filename", "location")
        .replace("\\", "/")
        .removeprefix("./")
    )
    repo = get("repo", "repository", "project")
    first = get("startline", "line", "linestart", "lines", "linenumber", "first")
    last = get("endline", "lineend", "last")
    suffix = re.fullmatch(r"(.+?)(?::|#L)([0-9]+)(?:-L?([0-9]+))?", path)
    if suffix:
        path = suffix[1]
        first = first or suffix[2]
        last = last or suffix[3] or ""
    if "-" in first and not last:
        first, last = first.split("-", 1)
    for n in (first, last):
        require(
            not n or re.fullmatch(r"[1-9][0-9]{0,8}", n),
            f"Row {pos}: use positive 1-based line numbers.",
        )
    require(
        not last or (first and int(last) >= int(first)),
        f"Row {pos}: invalid line range.",
    )
    title = get("title", "summary")
    desc = get(
        "description",
        "report",
        "message",
        "finding",
        "issue",
        "details",
        "bug",
        "claim",
    )
    if title and desc.isdecimal() and "claim" in fields:
        desc = ""  # Trace CSV uses claim for the occurrence number.
    claim = "\n".join(dict.fromkeys(v for v in [title, desc] if v))
    for key in ("trigger", "expected", "actual", "impact"):
        if get(key):
            claim += f"\n{key.title()} — {get(key)}"
    require(
        claim.strip() and len(claim) <= 12000,
        f"Row {pos}: supply a description or title up to 12,000 characters.",
    )
    if repo and path and not path.startswith(repo + "/"):
        path = repo + "/" + path
    return dict(
        path=path,
        first=int(first or 0),
        last=int(last or first or 0),
        repo=repo,
        claim=claim,
        snippet=get("snippet", "code", "excerpt", "source").replace("\r\n", "\n"),
        revision=get("revision", "commit", "sha", "commitsha"),
        reference=get("id", "key", "issueid") or str(pos),
        priority=get("priority", "severity").upper() or "Unrated",
        origin=get("model", "scanner", "tool"),
    )


def mapper(db, gen, manifest):
    paths = {
        r[0]: r[1]
        for r in db.execute("select path,active from files where gen=?", (gen,))
    }
    relative = defaultdict(list)
    for path in paths:
        relative[path.split("/", 1)[1]].append(path)

    @lru_cache(maxsize=12)
    def source(path):
        body = sweep.source(db, gen, path)[0]
        return [line.strip() for line in body.splitlines()], list(sweep.ranges(body))

    def resolve(item):
        path = item["path"]
        options = (
            [path]
            if path in paths
            else relative.get(path, []) if not item["repo"] else []
        )
        if len(options) != 1:
            return "ambiguous" if options else "missing"
        path = item["path"] = options[0]
        if paths[path] == 0:
            return "inactive"
        lines, regions = source(path)
        revision = manifest["repos"][path.split("/", 1)[0]]["revision"]
        provided = item["revision"].lower()
        stale = bool(
            provided and (len(provided) < 7 or not revision.startswith(provided))
        )
        first, last = item["first"], item["last"]
        state = "pinned" if provided else "location"
        if item["snippet"]:
            needle = [s.strip() for s in item["snippet"].splitlines()]
            length = len(needle)
            if first and lines[first - 1 : first - 1 + length] == needle and not stale:
                last = max(last, first + length - 1)
                state = "pinned"
            else:
                hits = [
                    i + 1
                    for i, s in enumerate(lines)
                    if s == needle[0] and lines[i : i + length] == needle
                ]
                if len(hits) != 1:
                    return "ambiguous" if hits else "stale"
                first = hits[0]
                last = first + max(length - 1, item["last"] - item["first"])
                state = "relocated"
        elif stale:
            return "stale"
        if not 1 <= first <= last <= len(lines):
            return "out of range"
        matches = [r for r in regions if r[2] <= first and r[3] >= last]
        if len(matches) != 1 or any(
            (r[3] == first or r[2] == last) and r != matches[0] for r in regions
        ):
            return "split"
        item.update(first=first, last=last, region=matches[0])
        return state

    return resolve


def ingest(db, *, name, text, preview=False, generation=None, expected=None):
    require(isinstance(name, str) and 0 < len(name) <= 255, "Use a report filename.")
    gen, manifest = pin(db)
    require(generation in (None, gen), "Inventory changed. Refresh before importing.")
    scope = inventory(manifest)
    rows = parse(name, text)
    resolve = mapper(db, gen, manifest)
    groups = {}
    for pos, row in enumerate(rows, 1):
        item = normalize(row, pos)
        state = resolve(item)
        occurrence = {k: item.pop(k) for k in ("reference", "priority", "origin")}
        occurrence.update(row=pos, raw=row)
        item.pop("snippet")
        key = digest(
            [
                scope,
                item["path"],
                item["first"],
                item["last"],
                item["claim"],
                None if state in READY else [state, row],
            ]
        )
        if key not in groups:
            groups[key] = {**item, "mapping": state, "id": key, "occurrences": []}
        groups[key]["occurrences"].append(occurrence)
    items = list(groups.values())
    batch = digest([scope, items])
    require(expected in (None, batch), "The report changed. Preview the new import.")
    known = db.execute("select 1 from lead_batches where id=?", (batch,)).fetchone()
    if not preview and not known:
        with db:
            db.execute("begin immediate")
            require(pin(db)[0] == gen, "Inventory changed during import.")
            db.execute(
                "insert or ignore into lead_batches(id,scope,name,items) values(?,?,?,?)",
                (batch, scope, name, json.dumps(items, ensure_ascii=False)),
            )
    ready = [i for i in items if i["mapping"] in READY]
    return dict(
        batch=batch,
        existing=bool(known),
        rows=len(rows),
        unique=len(items),
        ready=len(ready),
        regions=len({(i["path"], tuple(i["region"])) for i in ready}),
        mapping=dict(Counter(i["mapping"] for i in items)),
        examples=[
            {k: i[k] for k in ("path", "first", "last", "mapping", "claim")}
            for i in items[:3]
        ],
    )


def task(item, mode):
    if mode == "blind":
        return item["blind"]
    return digest([mode, item["id"], 1])


def sample_key(item):
    # Keep evidence settings out of paired draws. Storage and review receipts
    # still use the full scoped case ID so labels never cross inventories.
    return [item["path"], item["first"], item["last"], item["claim"]]


def load(db, batch=None, sample=0, seed="pilot", *, legacy_sample=False):
    require(
        type(sample) is int
        and 0 <= sample <= 20000
        and isinstance(seed, str)
        and 0 < len(seed) <= 100,
        "Invalid sample or seed.",
    )
    gen, manifest = pin(db)
    scope = inventory(manifest)
    batches = [
        dict(r)
        for r in db.execute(
            "select id,name,created from lead_batches where scope=? order by rowid desc",
            (scope,),
        )
    ]
    if not batches and not batch:
        return {
            "batches": [],
            "items": [],
            "scope": scope,
            "generation": gen,
            "batch": None,
            "selection": None,
        }
    batch = batch or batches[0]["id"]
    row = db.execute(
        "select items from lead_batches where id=? and scope=?", (batch, scope)
    ).fetchone()
    require(
        row, "Unknown report for this inventory. Select its original source snapshot."
    )
    items = json.loads(row[0])
    for item in items:
        if item["mapping"] in READY:
            item["blind"] = digest(
                [scope, item["path"], item["region"], sweep.PASS_VERSION, "blind"]
            )
    selection = None
    if sample:

        def rank(item):
            key = item["id"] if legacy_sample else sample_key(item)
            return digest([seed, key])

        items = sorted((i for i in items if "blind" in i), key=rank)[:sample]
        # Compare like-for-like even when the two inputs have different rows
        # or a stale line drops a member of one arm from the eligible pool.
        selection = {
            "version": 1 if legacy_sample else 2,
            "requested": sample,
            "seed": seed,
            "id": digest(
                [
                    [
                        manifest["repos"][i["path"].split("/", 1)[0]]["revision"],
                        sample_key(i),
                    ]
                    for i in items
                ]
            ),
        }
    return {
        "batches": batches,
        "items": items,
        "scope": scope,
        "generation": gen,
        "batch": batch,
        "selection": selection,
    }
