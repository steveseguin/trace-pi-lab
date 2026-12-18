"""Immutable, allowlisted Git snapshots and incremental static evidence."""

import hashlib
import io
import json
import os
import random
import re
import sqlite3
import subprocess
import time
from collections import defaultdict
from pathlib import Path

from dashboard.indexer import GRAMMARS, Index
from review_packet import route


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def git(repo, *args, payload=None):
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-C", repo, *args],
        input=payload,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
    )


def decode_source(raw, path):
    try:
        return raw.decode()
    except UnicodeDecodeError as error:
        raise ValueError(
            f"{path} is not UTF-8 at byte {error.start}. "
            "Review the inventory and exclude it or pin a UTF-8 text version."
        ) from None


def snapshot(root, case, local=False, *, workflows=False):
    files = {}
    for name, meta in case["repos"].items():
        if local and name != case["target"].split("/")[0]:
            continue
        require(re.fullmatch(r"[A-Za-z0-9][\w.-]*", name), "invalid repo")
        repo = root / name
        rev = meta["revision"]
        require(
            not repo.is_symlink() and re.fullmatch("[0-9a-f]{40}", rev),
            "invalid revision",
        )
        require(
            git(repo, "rev-parse", "--verify", rev + "^{commit}").decode().strip()
            == rev,
            "expected commit",
        )
        tree = {}
        for record in git(repo, "ls-tree", "-rzl", rev).split(b"\0"):
            if not record:
                continue
            props, path = record.split(b"\t", 1)
            mode, kind, obj, size = props.split()
            if (
                mode in (b"100644", b"100755")
                and kind == b"blob"
                and int(size) <= 1_000_000
            ):
                tree[path] = (obj, int(size))
        selected = []
        for path in meta["paths"]:
            require(
                re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*", path)
                and all(
                    not x.startswith(".")
                    for x in (
                        path.removeprefix(".github/workflows/") if workflows else path
                    ).split("/")
                )
                and path.encode() in tree,
                "invalid allowlist or oversize file",
            )
            selected.append(tree[path.encode()])
        data = io.BytesIO(
            git(
                repo,
                "cat-file",
                "--batch",
                payload=b"".join(obj + b"\n" for obj, _ in selected),
            )
        )
        for path, (obj, size) in zip(meta["paths"], selected, strict=True):
            require(
                data.readline().split() == [obj, b"blob", str(size).encode()],
                "wrong Git object",
            )
            key = name + "/" + path
            files[key] = decode_source(data.read(size), key)
            require(data.read(1) == b"\n", "truncated Git object")
    require(case["target"] in files, "no target")
    return files


def mount(files, root):
    for path, body in files.items():
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body)


def base_index(root, files):
    return Index(
        root, approved=sorted(root / p for p in files if Path(p).suffix in GRAMMARS)
    )


def target(idx, case):
    hits = [
        f["id"]
        for f in idx.functions
        if f["path"] == case["target"] and f["start"] <= case["line"] <= f["end"]
    ]
    require(len(hits) == 1, "ambiguous or absent starting method")
    return hits[0]


def tokens(body):
    return set(re.findall(r"[A-Za-z_]\w{3,}", body)) - {
        "public",
        "return",
        "String",
        "private",
        "static",
        "class",
        "function",
        "final",
    }


def facts(body):
    # Literal matches are candidates only. The evidence retains original spelling.
    strings = re.findall(r"""["']([^"'\n]{1,160})["']""", body)
    return {
        "routes": sorted({route(x) for x in strings if x.startswith("/")}),
        "verbs": sorted(
            set(
                re.findall(
                    r"\b(GET|POST|PUT|DELETE|PATCH|get|post|put|delete|patch)(?:Mapping|\b)",
                    body,
                    re.IGNORECASE,
                )
            )
        ),
        "fields": sorted(set(strings)),
        "topics": sorted(
            set(
                re.findall(
                    r"""(?:publish|send|subscribe|topic\s*=|KafkaListener)\s*\(?\s*["']([^"']+)""",
                    body,
                )
            )
        ),
        "units": sorted(
            set(
                re.findall(
                    r"cents|dollars|millis|seconds|minutes|kilograms|grams",
                    body,
                    re.IGNORECASE,
                )
            )
        ),
        "transitions": re.findall(
            r"""(?:status|state)\s*(?:=+|\.)\s*["']?(\w+)""", body, re.IGNORECASE
        ),
        "schema": sorted(set(re.findall(r"\bv\d+\b", body))),
        "symbols": sorted(tokens(body)),
    }


def classify(body):
    for key, pattern in [
        ("contracts", r'["\']/|topic|publish|subscribe|Mapping'),
        ("money", "price|total|amount|cents|tax|currency|seconds"),
        ("failure", "retry|catch|timeout|rollback"),
        ("state", "status|state|transition"),
        ("inconsistent", "override|variant|fallback"),
    ]:
        if re.search(pattern, body, re.IGNORECASE):
            return key
    return "invariants"


class Graph:
    """Content-addressed method facts. A new deployment creates a new packet namespace."""

    def __init__(self, db, case, files):
        self.case = case
        self.conn = sqlite3.connect(db)
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS units(key TEXT PRIMARY KEY,body TEXT);
        CREATE TABLE IF NOT EXISTS packets(key TEXT PRIMARY KEY,body TEXT);
        CREATE TABLE IF NOT EXISTS links(scope TEXT,src TEXT,dst TEXT,reason TEXT,PRIMARY KEY(scope,src,dst));
        CREATE TABLE IF NOT EXISTS decisions(key TEXT PRIMARY KEY,body TEXT);
        """)
        self.key = digest([case, files, 5])
        self.stats = {"parsed": 0, "cached": 0}
        start = time.perf_counter()
        self.items = []
        for path, body in sorted(files.items()):
            repo = path.split("/")[0]
            rev = case["repos"][repo]["revision"]
            key = digest([path, rev, body, 5])
            rows = self.get("units", key)
            if rows is None:
                self.stats["parsed"] += 1
                rows = []
                methods = {}
                if Path(path).suffix in GRAMMARS:
                    import tempfile

                    with tempfile.TemporaryDirectory() as tmp:
                        mount({path: body}, Path(tmp))
                        idx = base_index(Path(tmp), {path: body})
                        for f, (endpoints, verb, calls, urls) in zip(
                            idx.functions, idx.refs, strict=True
                        ):
                            methods[f["start"], f["end"]] = {
                                "endpoints": sorted(endpoints),
                                "verb": verb,
                                "calls": sorted([list(t) for t in calls]),
                                "requests": sorted([list(t) for t in urls]),
                            }
                        spans = [
                            (f["name"], f["start"], f["end"]) for f in idx.functions
                        ]
                        covered = {n for _, a, b in spans for n in range(a, b + 1)}
                        spans.extend(
                            ("declaration", i, i)
                            for i, l in enumerate(body.splitlines(), 1)
                            if i not in covered
                            and ('"' in l or "record " in l or "@" in l)
                        )
                else:
                    spans = [
                        ("contract", i, min(i + 19, len(body.splitlines())))
                        for i in range(1, len(body.splitlines()) + 1, 20)
                    ]
                for symbol, a, b in spans:
                    method_start = a
                    links = methods.get((a, b), {})
                    text = "\n".join(body.splitlines()[a - 1 : b])
                    if symbol not in ("declaration", "contract"):
                        lines = body.splitlines()
                        while a > 1 and lines[a - 2].strip().startswith("//"):
                            a -= 1
                        text = "\n".join(lines[a - 1 : b])
                    rows.append(
                        dict(
                            id=digest([key, a, b])[:20],
                            revision=rev,
                            path=path,
                            start=a,
                            methodStart=method_start,
                            end=b,
                            symbol=symbol,
                            text=text,
                            bindings=links,
                            **facts(text),
                        )
                    )
                for item in rows:
                    links = item["bindings"]
                    item["symbols"] = sorted(
                        set(item["symbols"])
                        | {Path(path).stem}
                        | {call[1] for call in links.get("calls", [])}
                    )
                    item["routes"] = sorted(
                        set(item["routes"])
                        | set(links.get("endpoints", []))
                        | {pair[0] for pair in links.get("requests", [])}
                    )
                self.put("units", key, rows)
            else:
                self.stats["cached"] += 1
            self.items.extend(
                {**r, "active": case["repos"][repo].get("active")} for r in rows
            )
        self.stats["indexMs"] = round(1000 * (time.perf_counter() - start), 3)
        self.conn.commit()

    def get(self, table, key):
        row = self.conn.execute(
            f"SELECT body FROM {table} WHERE key=?", (key,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, table, key, val):
        self.conn.execute(
            f"INSERT OR REPLACE INTO {table} VALUES (?,?)", (key, json.dumps(val))
        )

    def packet(self):
        prior = self.get("packets", self.key)
        if prior is not None:
            return prior
        c = self.case
        seeds = [
            x
            for x in self.items
            if x["path"] == c["target"] and x["start"] <= c["line"] <= x["end"]
        ]
        require(len(seeds) == 1, "expected one target")
        seed = seeds[0]
        postings = defaultdict(list)
        for x in self.items:
            for k in ("routes", "topics", "fields", "symbols"):
                for value in x[k]:
                    postings[k, value].append(x)
            postings["symbols", x["symbol"]].append(x)
        seen = set()
        queue = {seed["id"]: (1000, seed, "PR target", 0)}
        result = []
        while queue and len(result) < 10:
            _score, x, why, depth = max(
                queue.values(), key=lambda t: (t[0], t[1]["id"])
            )
            del queue[x["id"]]
            seen.add(x["id"])
            repo = x["path"].split("/")[0]
            deployment = c["repos"][repo].get("active")
            if deployment is False and x != seed:
                continue
            row = dict(x, reason=why, active=deployment, depth=depth)
            lines = x["text"].splitlines()
            offset = max(0, c["line"] - x["start"] - 8) if x == seed else 0
            row.update(
                start=x["start"] + offset,
                text="\n".join(lines[offset : offset + 32])[:2200],
            )
            row["end"] = row["start"] + len(row["text"].splitlines()) - 1
            result.append(row)
            for kind, weight in (
                ("routes", 100),
                ("topics", 100),
                ("fields", 55),
                ("symbols", 15),
            ):
                for val in sorted(
                    set(x[kind] + ([x["symbol"]] if kind == "symbols" else []))
                ):
                    matches = postings[kind, val]
                    if kind == "symbols" and len(matches) > 30:
                        continue
                    for y in matches:
                        if y["id"] in seen:
                            continue
                        rank = (
                            weight - depth * 9 + 5 * (repo != y["path"].split("/")[0])
                        )
                        reason = f"possible {kind} link {val} from {x['id']}"
                        if rank > queue.get(y["id"], (-999,))[0]:
                            queue[y["id"]] = (rank, y, reason, depth + 1)
                            self.conn.execute(
                                "INSERT OR REPLACE INTO links VALUES(?,?,?,?)",
                                (self.key, x["id"], y["id"], reason),
                            )
        self.put("packets", self.key, result)
        self.conn.commit()
        return result

    def close(self):
        self.conn.close()


def sample(items, n, seed, weighted, changed=()):
    rng = random.Random(seed)
    pool = {
        x["id"]: x
        for x in items
        if x["symbol"] not in ("declaration", "contract")
        and x.get("active") is not False
    }
    out = []
    while pool and len(out) < n:
        category = (
            rng.choices(
                ["contracts", "state", "inconsistent", "history", "uniform"],
                [30, 25, 20, 15, 10],
            )[0]
            if weighted
            else "uniform"
        )
        ids = sorted(
            i
            for i, x in pool.items()
            if (
                x["path"] in changed
                if category == "history"
                else classify(x["text"]) == category
            )
        )
        if not ids:
            category = "uniform"
        services = defaultdict(list)
        for i in ids or sorted(pool):
            services[pool[i]["path"].split("/")[0]].append(i)
        chosen = rng.choice(services[rng.choice(sorted(services))])
        out.append((category, pool.pop(chosen)))
    return out
