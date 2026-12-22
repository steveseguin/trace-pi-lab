"""Pinned static inventory. Only the operator's explicit file list is eligible."""

import hashlib
import json
import re
import sqlite3
import time
from pathlib import Path

from tree_sitter import Language, Parser

from dashboard.indexer import (
    DEFS,
    GRAMMARS,
    func_name,
    invocation,
    nodes,
    spring_endpoints,
)
from lab.v2.index import classify, decode_source, digest, facts, git, require, snapshot
from review_packet import route

from . import doc_index
from .calculation import validate_flows
from .graph_schema import GRAPH_SCHEMA
from .knowledge import augment, java_types

VERSION = 4
DOCS = {
    ".gradle",
    ".md",
    ".xml",
    ".proto",
    ".sql",
    ".yaml",
    ".yml",
    ".json",
    ".avsc",
    ".graphql",
}
# These sources have a line-based review path even without a structural parser.
EXTRA_SOURCE = {
    ".ts",
    ".tsx",
    ".jsx",
    ".kt",
    ".kts",
    ".scala",
    ".cs",
    ".fs",
    ".vb",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cc",
    ".rs",
    ".rb",
    ".php",
    ".swift",
    ".m",
    ".mm",
    ".groovy",
    ".gradle",
    ".lua",
    ".r",
    ".R",
    ".dart",
    ".clj",
    ".ex",
    ".exs",
    ".erl",
    ".hs",
    ".pl",
    ".pm",
    ".sh",
    ".bash",
    ".zsh",
    ".bat",
    ".cmd",
    ".ps1",
    ".dcl",
    ".cgi",
    ".vue",
    ".svelte",
    ".html",
    ".css",
    ".scss",
    ".jsp",
    ".vm",
    ".ftl",
    ".graphqls",
    ".properties",
    ".toml",
    ".ini",
    ".tf",
    ".hcl",
    ".thrift",
    ".xsd",
    ".wsdl",
    ".cjs",
    ".mjs",
    ".mts",
    ".bzl",
    ".mk",
    ".cmake",
    ".sol",
    ".sql",
}
BUILD_FILES = {
    "Makefile",
    "Dockerfile",
    "Jenkinsfile",
    "Gemfile",
    "Rakefile",
    "CMakeLists.txt",
    "BUILD",
    "WORKSPACE",
    "Procfile",
}


def reviewable(path):
    p = Path(path)
    return bool(
        re.fullmatch(r"(?:\.github/workflows/)?[\w-][\w.-]*(?:/[\w-][\w.-]*)*", path)
        and (p.suffix in DOCS | set(GRAMMARS) | EXTRA_SOURCE or p.name in BUILD_FILES)
        and p.name.lower() not in ("agent.md", "agents.md")
    )


PARSERS = {
    ext: Parser(Language(grammar.language())) for ext, grammar in GRAMMARS.items()
}
SCHEMA = """
create table if not exists builds(id text primary key, manifest text, metrics text);
create table if not exists live(singleton integer primary key check(singleton=1), gen text);
create table if not exists files(gen text,path text,repo text,active integer,blob text,primary key(gen,path));
create index if not exists copies on files(gen,blob);
create table if not exists blobs(blob text primary key,source text,status text,lines int);
create table if not exists spans(id integer primary key,blob text,start int,end int,name text,specialty text,details text);
create index if not exists locations on spans(blob,start);
create table if not exists terms(term text,id int,primary key(term,id)) without rowid;
create index if not exists lookup on terms(id);
create table if not exists memory(key text primary key,gen text,run text,position int,proof text);
create table if not exists attempts(run text,gen text,position int,result text,primary key(run,position));
create table if not exists runs(run text primary key,gen text,parameters text,started real,paused int);
create table if not exists finding_decisions(
 plan text, job integer, attempt integer, claim integer, version integer,
 status text not null, note text not null, reviewed text not null default current_timestamp,
 primary key(plan,job,attempt,claim,version)) without rowid;
create table if not exists review_controls(
 prompt text, blob text, path text, version integer, status text not null, note text not null,
 reviewed text not null default current_timestamp,
 primary key(prompt,blob,path,version)) without rowid;
create table if not exists score_origin(
 singleton integer primary key check(singleton=1), source text not null,
 revision integer not null default 0, previous text);
create table if not exists score_imports(source text primary key, snapshot text not null);
"""


class Catalog(sqlite3.Connection):
    cached_generation = None
    cached_inventory = None


def connect(db):
    conn = sqlite3.connect(db, timeout=30, factory=Catalog)
    conn.row_factory = sqlite3.Row
    conn.execute("pragma journal_mode=wal")
    from .leads import SCHEMA as LEAD_SCHEMA

    conn.executescript(SCHEMA + GRAPH_SCHEMA + LEAD_SCHEMA + doc_index.SCHEMA)
    # Copies and restores of an initialized database keep their identity.
    if not conn.execute("select 1 from score_origin").fetchone():
        with conn:
            conn.execute("insert or ignore into score_origin(singleton,source) values(1,lower(hex(randomblob(16))))")
    return conn


def validate_local_model(model):
    require(
        isinstance(model, str)
        and "://" not in model
        and re.fullmatch(r"[\w./][\w./:@+-]{0,199}", model),
        "Set the exact local model ID in Setup & Pi or with --model before live review.",
    )


def validate(config):
    require(
        set(config)
        <= {
            "repos",
            "environment",
            "deployment",
            "profile",
            "root",
            "facts",
            "factEvidence",
            "numericFlows",
            "contractEvidence",
            "moduleEvidence",
            "booleanEvidence",
        }
        and config.get("repos"),
        "inventory only, no review hints",
    )
    profile = config.get("profile", {})
    require(isinstance(profile, dict), "expected a model profile object")
    if profile.get("provider", "local") == "local":
        window = profile.get("contextWindow", 128000)
        require(type(window) is int and 1024 <= window <= 10000000, "invalid local context window")
        port = profile.get("port", 8000)
        require(type(port) is int and 1 <= port <= 65535, "invalid local port")
        if "model" in profile:
            validate_local_model(profile["model"])
    for name, r in config["repos"].items():
        require(
            re.fullmatch(r"[A-Za-z0-9][\w.-]*", name)
            and re.fullmatch("[0-9a-f]{40}", r["revision"]),
            "invalid pin",
        )
        require(
            set(r)
            <= {"revision", "paths", "active", "hashes", "version", "reason", "history"}
            and (type(r.get("active")) is bool or r.get("active") is None),
            "invalid repository metadata",
        )
        paths = r["paths"]
        require(
            isinstance(paths, list) and paths and len(set(paths)) == len(paths),
            "explicit unique paths required",
        )
        if "history" in r:
            history = r["history"]
            require(
                set(history) == {"cutoff", "changes"}
                and history["cutoff"] == r["revision"]
                and set(history["changes"]) == set(paths)
                and all(type(n) is int and n >= 0 for n in history["changes"].values()),
                "history requires full pre-cutoff counts",
            )
        if "hashes" in r:
            require(
                set(r["hashes"]) == set(paths),
                "offline digests required for every path",
            )
        for p in paths:
            require(
                reviewable(p),
                "unapproved file path",
            )
    if "booleanEvidence" in config:
        require(
            type(config["booleanEvidence"]) is int and config["booleanEvidence"] == 1,
            "unsupported boolean evidence version",
        )
    if "moduleEvidence" in config:
        require(type(config["moduleEvidence"]) is int and config["moduleEvidence"] == 1,
                "unsupported module evidence version")
    if "contractEvidence" in config:
        require(
            type(config["contractEvidence"]) is int and config["contractEvidence"] == 1,
            "unsupported contract evidence version",
        )
    validate_flows(config)
    questions = config.get("facts", [])
    require(isinstance(questions, list), "facts must be a list of operator assertions")
    if "factEvidence" in config:
        require(
            type(config["factEvidence"]) is int and config["factEvidence"] == 1
            and questions,
            "factEvidence requires version 1 and a non-empty facts list",
        )
    require(len(questions) <= 20, "assistance limit of 20 operator assertions")
    minutes = 0
    for position, f in enumerate(questions, 1):
        require(
            isinstance(f, dict)
            and set(f) == {"kind", "minutes", "statement", "path", "line"}
            and f["kind"] in ("terminology", "journey", "deployment")
            and type(f["minutes"]) in (int, float)
            and 0 <= f["minutes"] <= 120
            and isinstance(f["statement"], str)
            and f["statement"].strip()
            and len(f["statement"]) <= 500
            and isinstance(f["path"], str)
            and type(f["line"]) is int
            and f["line"] >= 1,
            f"invalid assertion at facts entry {position}. Check kind, minutes, statement, path and 1-based line.",
        )
        repo, _, relative = f["path"].partition("/")
        require(
            relative in config["repos"].get(repo, {}).get("paths", ()),
            f"unresolvable assertion at facts entry {position}. Use an approved repo/file path.",
        )
        minutes += f["minutes"]
    require(minutes <= 120, "assistance limit of 120 minutes")


def recover_varargs(tree, source):
    """Handle Java type-use markers before ... while preserving byte offsets."""
    spans = []
    for match in re.finditer(
        rb"@[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*(?=\s*\.\.\.)", source
    ):
        node = tree.root_node.descendant_for_byte_range(*match.span())
        while node and node.type != "formal_parameters":
            if node.type in ("string_literal", "block_comment", "line_comment"):
                break
            node = node.parent
        if node and node.type == "formal_parameters" and node.has_error:
            spans.append(match.span())
    if not spans:
        return tree
    masked = bytearray(source)
    for start, end in spans:
        masked[start:end] = b" " * (end - start)
    retry = PARSERS[".java"].parse(bytes(masked))
    if retry.root_node.has_error:
        return tree
    for start, end in spans:
        node = retry.root_node.descendant_for_byte_range(start, end)
        if node.type != "spread_parameter":
            return tree
    return retry


def analyze(path, body):
    ext = Path(path).suffix
    if ext not in PARSERS:
        return "document", [
            (
                i + 1,
                i + len(chunk),
                Path(path).suffix,
                "document",
                {},
                {"symbol:" + w for w in re.findall(r"\b\w{4,64}\b", "\n".join(chunk))},
            )
            for i, chunk in pages(body)
        ]
    source = body.encode()
    tree = PARSERS[ext].parse(source)
    recovered = False
    if ext == ".java" and tree.root_node.has_error:
        tree = recover_varargs(tree, source)
        recovered = not tree.root_node.has_error
    types = java_types(tree) if ext == ".java" else {}
    spans = []
    for n in nodes(tree.root_node):
        if n.type not in DEFS or not (name := func_name(n)):
            continue
        text = source[n.start_byte : n.end_byte].decode()
        data = facts(text)
        paths, verb = spring_endpoints(n)
        data["routes"] = sorted(set(data["routes"]) | {route(x) for x in paths})
        data["handler"] = verb
        parameters = n.child_by_field_name("parameters")
        data["parameters"] = (
            source[parameters.start_byte : parameters.end_byte].decode()
            if parameters
            else ""
        )
        if recovered:
            data["parserRecovery"] = "annotated-varargs"
        data["calls"] = sorted(
            {
                (obj, method)
                for c in nodes(n)
                for obj, method in [invocation(c)]
                if method
            }
        )
        data["topics"] = sorted(
            set(data["topics"])
            | set(re.findall(r"""topics?\s*=\s*["']([^"']+)""", text))
        )
        terms = {"symbol:" + name}
        augment(n, text, data, types, terms)
        for kind in ("routes", "topics", "fields", "symbols"):
            terms.update(
                ("symbol" if kind == "symbols" else kind) + ":" + s
                for s in data[kind]
                if s and len(s) <= 160
            )
        terms.update("symbol:" + method for _, method in data["calls"])
        spans.append(
            (
                n.start_point.row + 1,
                n.end_point.row + 1,
                name,
                classify(text),
                data,
                terms,
            )
        )
    if not spans and body.strip():
        for i, chunk in pages(body):
            spans.append(
                (
                    i + 1,
                    i + len(chunk),
                    ext,
                    "declaration",
                    {},
                    {
                        "symbol:" + w
                        for w in re.findall(r"\b\w{4,64}\b", "\n".join(chunk))
                    },
                )
            )
    return ("parse-error" if tree.root_node.has_error else "parsed"), spans


def pages(body):
    lines = body.splitlines()
    for i in range(0, len(lines), 40):
        yield i, lines[i : i + 40]


def pin(conn, gen=None):
    if gen is None:
        row = conn.execute("select gen from live").fetchone()
        require(row, "no published index")
        gen = row[0]
    if isinstance(conn, Catalog) and conn.cached_generation == gen:
        return gen, conn.cached_inventory
    build = conn.execute("select * from builds where id=?", (gen,)).fetchone()
    require(build, "unknown generation")
    config = json.loads(build["manifest"])
    require(gen == digest([VERSION, config]), "incompatible analyzer or manifest")
    if isinstance(conn, Catalog):
        conn.cached_generation, conn.cached_inventory = gen, config
    return gen, config


def rollback(conn, gen):
    pin(conn, gen)
    with conn:
        conn.execute("replace into live values(1,?)", (gen,))


def collect(root, name, meta):
    if "hashes" in meta:
        repo = root / name
        for path in meta["paths"]:
            f = repo / path
            require(
                f.resolve() == f and f.is_file() and f.stat().st_size <= 1_000_000,
                "invalid exported file",
            )
            raw = f.read_bytes()
            require(
                hashlib.sha256(raw).hexdigest() == meta["hashes"][path],
                "export digest mismatch",
            )
            yield path, decode_source(raw, name + "/" + path)
    else:
        case = {"repos": {name: meta}, "target": name + "/" + meta["paths"][0]}
        for path, body in snapshot(root, case, workflows=True).items():
            yield path.split("/", 1)[1], body


def refresh(conn, root, config):
    validate(config)
    t = time.monotonic()
    manifest = {k: v for k, v in config.items() if k != "root"}
    gen = digest([VERSION, manifest])
    metrics = {
        "files": 0,
        "lines": 0,
        "parsedBlobs": 0,
        "reused": 0,
        "setupTokens": 0,
        "readSeconds": 0,
        "parseSeconds": 0,
        "writeSeconds": 0,
        "excluded": {},
        "failures": [],
    }
    entries = []
    for name, meta in sorted(manifest["repos"].items()):
        then = time.monotonic()
        if "hashes" not in meta:
            require(not (root / name).is_symlink(), "invalid repository root")
            names = git(root / name, "ls-tree", "-rz", "--name-only", meta["revision"])
            approved = {path.encode() for path in meta["paths"]}
            metrics["excluded"][name] = sorted(
                path.decode(errors="backslashreplace")
                for path in names.split(b"\0")
                if path and path not in approved
            )
        items = list(collect(root.resolve(), name, meta))
        metrics["readSeconds"] += time.monotonic() - then
        # Checkpoint successful parses independently. Only the final transaction changes visibility.
        with conn:
            for rel, body in items:
                path = name + "/" + rel
                require(
                    "\0" not in body,
                    f"Binary content in {path}. Review the inventory and exclude it or pin a UTF-8 text version.",
                )
                key = digest([VERSION, Path(rel).suffix, body])
                row = conn.execute(
                    "select status,lines from blobs where blob=?", (key,)
                ).fetchone()
                if row:
                    metrics["reused"] += 1
                    status, lines = row
                else:
                    then = time.monotonic()
                    status, spans = analyze(rel, body)
                    metrics["parseSeconds"] += time.monotonic() - then
                    then = time.monotonic()
                    lines = len(body.splitlines())
                    conn.execute(
                        "insert into blobs values(?,?,?,?)", (key, body, status, lines)
                    )
                    for start, end, symbol, specialty, data, terms in spans:
                        uid = conn.execute(
                            "insert into spans values(null,?,?,?,?,?,?)",
                            (key, start, end, symbol, specialty, json.dumps(data)),
                        ).lastrowid
                        conn.executemany(
                            "insert into terms values(?,?)",
                            ((s, uid) for s in sorted(terms)),
                        )
                    metrics["writeSeconds"] += time.monotonic() - then
                    metrics["parsedBlobs"] += 1
                doc_index.ensure(conn, path, key, body)
                if status == "parse-error":
                    metrics["failures"].append(path)
                entries.append((gen, path, name, meta.get("active"), key))
                metrics["files"] += 1
                metrics["lines"] += lines
    with conn:
        conn.executemany("insert or ignore into files values(?,?,?,?,?)", entries)
        for position, fact in enumerate(manifest.get("facts", []), 1):
            row = conn.execute(
                "select lines from files join blobs using(blob) where gen=? and path=?",
                (gen, fact["path"]),
            ).fetchone()
            require(
                row and 1 <= fact["line"] <= row[0],
                f"unresolvable assertion at facts entry {position}. Check the line in the pinned file.",
            )
        metrics["seconds"] = time.monotonic() - t
        conn.execute(
            "insert or ignore into builds values(?,?,?)",
            (gen, json.dumps(manifest, sort_keys=True), json.dumps(metrics)),
        )
        conn.execute("replace into live values(1,?)", (gen,))
    return {"generation": gen, **metrics}


def coverage(conn, gen=None):
    gen, c = pin(conn, gen)
    metrics = json.loads(
        conn.execute("select metrics from builds where id=?", (gen,)).fetchone()[0]
    )
    return {
        "generation": gen,
        "build": metrics,
        "environment": c.get("environment"),
        "facts": c.get("facts", []),
        "repositories": {
            name: {k: v for k, v in repo.items() if k not in ("paths", "hashes")}
            for name, repo in c["repos"].items()
        },
        "unknown": [n for n, r in c["repos"].items() if r.get("active") is None],
        "generations": [
            r[0] for r in conn.execute("select id from builds order by rowid")
        ],
        "specialties": dict(
            conn.execute(
                "select specialty,count(*) from files join spans using(blob) where gen=? group by specialty",
                (gen,),
            )
        ),
    }
