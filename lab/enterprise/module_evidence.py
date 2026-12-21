"""Optional static JS/TS call sites and test examples from the pinned inventory."""

import posixpath
import re
from collections import Counter
from pathlib import PurePosixPath

from tree_sitter import Language, Parser

from dashboard.indexer import nodes
from lab.v2.index import require

from . import doc_index
from .catalog import pin

EXTS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".mts", ".cjs")
TEST = re.compile(
    r"(?:^|/)(?:__tests__|tests?)/|\.(?:test|spec)\.[^.]+$", re.IGNORECASE
)
SCHEMA = """
create table if not exists module_builds(gen text primary key);
create table if not exists module_calls(
 gen text, caller text, at int, target text, symbol text,
 primary key(gen,caller,at,target,symbol)) without rowid;
create index if not exists module_inbound on module_calls(gen,target,caller,at);
"""


def resolve(path, spec, paths):
    if not spec.startswith(("./", "../")) or "\\" in spec:
        return None
    repo, rel = path.split("/", 1)
    base = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
    if base == ".." or base.startswith("../"):
        return None
    base = repo + "/" + base
    suffix = PurePosixPath(base).suffix
    if suffix == ".js":
        choices = [base, base[:-3] + ".ts", base[:-3] + ".tsx"]
    elif suffix == ".mjs":
        choices = [base, base[:-4] + ".mts"]
    elif suffix in EXTS:
        choices = [base]
    else:
        choices = [stem + ext for stem in (base, base + "/index") for ext in EXTS]
    matches = [p for p in choices if p in paths and p != path]
    return matches[0] if len(matches) == 1 else None


def calls(path, source, paths):
    factory = doc_index.GRAMMAR[PurePosixPath(path).suffix]
    tree = Parser(Language(factory())).parse(source.encode())
    imports = {}
    for statement in tree.root_node.named_children:
        if statement.type != "import_statement" or statement.has_error:
            continue
        spec = statement.child_by_field_name("source")
        if not spec or any(c.type == "type" for c in statement.children):
            continue
        target = resolve(path, spec.text.decode()[1:-1], paths)
        if not target:
            continue
        for item in nodes(statement):
            if item.type != "import_specifier" or any(
                c.type == "type" for c in item.children
            ):
                continue
            name = item.child_by_field_name("name")
            alias = item.child_by_field_name("alias") or name
            imports[alias.text] = (target, name.text.decode())
    if imports:
        for item in nodes(tree.root_node):
            if item.type not in ("call_expression", "new_expression"):
                continue
            fn = item.child_by_field_name(
                "function" if item.type == "call_expression" else "constructor"
            )
            if fn and fn.type == "identifier" and fn.text in imports:
                yield path, fn.start_point.row + 1, *imports[fn.text]


def prepare(db, gen):
    db.executescript(SCHEMA)
    with db:
        db.execute("begin immediate")
        require(pin(db)[0] == gen, "Stale module evidence")
        if db.execute("select 1 from module_builds where gen=?", (gen,)).fetchone():
            return
        paths = {
            p
            for (p,) in db.execute(
                "select path from files where gen=? and active=1", (gen,)
            )
            if p.endswith(EXTS)
        }
        for path in sorted(paths):
            source = db.execute(
                "select source from files join blobs using(blob) where gen=? and path=?",
                (gen, path),
            ).fetchone()[0]
            db.executemany(
                "insert or ignore into module_calls values(?,?,?,?,?)",
                ((gen, *call) for call in calls(path, source, paths)),
            )
        db.execute("insert into module_builds values(?)", (gen,))


def terms(lines):
    return set(re.findall(r"\b[A-Za-z_$][\w$]{4,}\b", "\n".join(lines)))


def examples(lines):
    # Rank test blocks by overlapping identifiers. A partial test is context, never proof.
    starts = [
        i for i, line in enumerate(lines, 1) if re.match(r"\s*(?:it|test)\s*\(", line)
    ]
    if not starts and lines:
        starts = [1]
    for start, stop in zip(starts, starts[1:] + [len(lines) + 1]):
        yield start, min(stop - 1, start + 45)


def candidates(db, gen, path, first, last, lines):
    from .neighbors import Span

    if not path.endswith(EXTS):
        return
    require(
        db.execute("select 1 from module_builds where gen=?", (gen,)).fetchone(),
        "Prepare module evidence first",
    )
    # Only lines() can supply excerpts. It enforces generation and active=1.
    for parent in PurePosixPath(path).parents:
        if parent == PurePosixPath("."):
            break
        for name in ("manifest.json", "package.json"):
            config = str(parent / name)
            for i, line in enumerate(lines(config), 1):
                if re.search(r'"(?:Nodejs|engines)"\s*:', line, re.IGNORECASE):
                    yield (
                        Span(
                            config,
                            i,
                            min(i + 3, len(lines(config))),
                            i,
                            "possible runtime declaration",
                        ),
                        480,
                    )
                    break
            else:
                continue
            break
        else:
            continue
        break

    def incoming(target):
        return db.execute(
            """select caller,at,symbol from module_calls
            where gen=? and target=? order by caller,at,symbol limit 48""",
            (gen, target),
        )

    tests = set()
    parents = set()
    seen = set()
    for other, at, symbol in incoming(path):
        if TEST.search(other):
            tests.add(other)
        elif other not in seen and len(seen) < 2:
            seen.add(other)
            parents.add(other)
            yield (
                Span(other, max(1, at - 8), at + 8, at, f"possible caller of {symbol}"),
                990,
            )

    for other, symbol in db.execute(
        """select target,symbol from module_calls where gen=?
            and caller=? and at between ? and ? order by at,target,symbol limit 48""",
        (gen, path, first, last),
    ):
        if other in seen:
            continue
        blob = db.execute(
            "select blob from files where gen=? and path=? and active=1", (gen, other)
        ).fetchone()
        if not blob:
            continue
        _, outline = doc_index.get(db, other, blob[0])
        matches = [s for s in outline if s["name"] == symbol]
        if len(matches) == 1:
            s = matches[0]
            yield (
                Span(
                    other, s["start"], s["end"], s["start"], f"possible callee {symbol}"
                ),
                1100,
            )
            seen.add(other)
        if len(seen) >= 4:
            break

    for parent in sorted(parents):
        tests.update(p for p, _, _ in incoming(parent) if TEST.search(p))
    stem = path.rsplit(".", 1)[0]
    for suffix in (".test", ".spec"):
        for ext in EXTS:
            other = stem + suffix + ext
            if lines(other):
                tests.add(other)
    scope = terms(lines(path)[first - 1 : last])
    matches = []
    frequency = Counter()
    for other in sorted(tests - {path})[:12]:
        body = lines(other)
        for lo, hi in examples(body):
            shared = scope & terms(body[lo - 1 : hi])
            matches.append((shared, other, lo, hi))
            frequency.update(shared)
    # A distinctive field in a single example is more useful than common syntax.
    ranked = [
        (-sum(1 / frequency[word] for word in sorted(shared)), other, lo, hi)
        for shared, other, lo, hi in matches
    ]
    for _, other, lo, hi in sorted(ranked)[:2]:
        yield Span(other, lo, hi, (lo + hi) // 2, "possible related test"), 1450
