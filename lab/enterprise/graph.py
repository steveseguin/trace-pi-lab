"""Generation-scoped static relationships. All graph edges are proposed links."""

import json
import re
import time
from collections import deque
from pathlib import PurePosixPath

from lab.v2.index import require

from .catalog import pin
from .flow import argument, channel_signal, compare, parameter, signal

VERSION = 1
PACKAGE = re.compile(r"(?m)^\s*package\s+([\w.]+)\s*;")
IMPORT = re.compile(r"(?m)^\s*import\s+([\w.]+)\s*;")


def key(gen):
    return f"{VERSION}/{gen}"


def ports(detail, package, imports, start, lines, end):
    params = detail.get("parameters", "")
    for decl in detail.get("implements", [])[:1]:
        if package:
            info = (
                signal(parameter(params), params, True) if decl.endswith("/1") else None
            )
            yield ("receive", "call", package + "." + decl, start, info)
    for ref, at in detail.get("invokes", []):
        owner, _, method = ref.partition(".")
        if owner in imports:
            target = imports[owner]
        elif package:
            target = package + "." + owner
        else:
            continue
        if not target:
            continue
        info = None
        if ref.endswith("/1") and start <= at <= end:
            text = lines[at - 1]
            if re.search(
                r"null\b|[Nn]ullable|CheckForNull|[Ss]econds?|[Mm]illis|[Cc]ents?|[Dd]ollars?|[Gg]rams?|[Bb]ytes?|[Mm]inutes?|[Mm]s\b|[Kk]g\b|[Kk]i[Bb]\b",
                text + " " + params,
            ):
                info = argument(
                    "\n".join(lines[start - 1 : end]), method.split("/")[0], params
                )
        yield ("send", "call", target + "." + method, at, info)
    for name, roles in detail.get("channels", {}).items():
        is_route = name in detail.get("routes", [])
        kind = "route" if is_route else "event"
        for side, enabled in (
            ("send", "sender" in roles or is_route and "reference" in roles),
            ("receive", "reader" in roles or "handler" in roles),
        ):
            if enabled:
                body = lines[start - 1 : end]
                at = next(
                    (i for i, line in enumerate(body, start) if name in line), start
                )
                info = (
                    channel_signal(name, side, "\n".join(body))
                    if not is_route
                    else None
                )
                yield side, kind, name, at, info


def index_files(db, gen):
    files = db.execute(
        """select path,repo,blob,source from files join blobs using(blob)
        where gen=? and active is not 0 and status='parsed' order by path""",
        (gen,),
    )
    for path, repo, blob, source in files:
        match = PACKAGE.search(source) if path.endswith(".java") else None
        package = match[1] if match else ""
        imports = {}
        for name in IMPORT.findall(source) if match else ():
            short = name.rsplit(".", 1)[-1]
            imports[short] = name if imports.get(short, name) == name else None
        file = db.execute(
            "insert into graph_files(graph,path,repo,package) values(?,?,?,?)",
            (key(gen), path, repo, package or str(PurePosixPath(path).parent)),
        ).lastrowid
        lines = source.splitlines()
        entries = []
        for span, start, end, raw in db.execute(
            """select id,start,end,details from spans where blob=?
        and specialty!='declaration' order by start,end,id""",
            (blob,),
        ):
            node = db.execute(
                "insert into operations(file,span,line) values(?,?,?)",
                (file, span, start),
            ).lastrowid
            for side, kind, name, at, info in ports(
                json.loads(raw), package, imports, start, lines, end
            ):
                entries.append((side, kind, name, node, at, info))
        db.executemany("insert or ignore into sockets values(?,?,?,?,?,?)", entries)


def build(db):
    gen, _ = pin(db)
    graph = key(gen)
    row = db.execute(
        "select stats from graph_builds where graph=?", (graph,)
    ).fetchone()
    if row:
        return {**json.loads(row[0]), "cached": True}
    started = time.monotonic()
    # All readers see either a complete map or no map. Readers use the live generation.
    with db:
        db.execute("begin immediate")
        require(pin(db)[0] == gen, "inventory changed before graph build")
        row = db.execute(
            "select stats from graph_builds where graph=?", (graph,)
        ).fetchone()
        if row:
            return {**json.loads(row[0]), "cached": True}
        db.execute("""create temp table sockets(side text,kind text,binding text,node int,at int,info text,
            primary key(side,kind,binding,node,at)) without rowid""")
        index_files(db, gen)
        # Same-arity overloads and duplicate class definitions have no unique call target.
        db.create_function("handoff", 2, compare, deterministic=True)
        db.execute("""with destinations as materialized (
          select kind,binding from sockets where side='receive' group by kind,binding
          having count(*)<=case kind when 'call' then 1 else 16 end)
          insert or ignore into links
          select s.node,d.node,s.at,s.kind,s.binding,handoff(s.info,d.info),a.repo!=b.repo
          from destinations k join sockets s on s.side='send' and s.kind=k.kind and s.binding=k.binding
          join sockets d on d.side='receive' and d.kind=k.kind and d.binding=k.binding
          join operations x on x.id=s.node join operations y on y.id=d.node
          join graph_files a on x.file=a.id join graph_files b on y.file=b.id
          where s.node!=d.node""")
        db.execute("drop table sockets")
        count = db.execute(
            """select count(*) from graph_files f join operations o on f.id=o.file
                           where graph=?""",
            (graph,),
        ).fetchone()[0]
        edges = db.execute(
            """select count(*),coalesce(sum(external),0),count(question) from graph_files f
            join operations o on f.id=o.file join links l on l.src=o.id where graph=?""",
            (graph,),
        ).fetchone()
        stats = {
            "generation": gen,
            "version": VERSION,
            "operations": count,
            "links": edges[0],
            "crossRepository": edges[1],
            "possibleContradictions": edges[2],
            "buildSeconds": round(time.monotonic() - started, 3),
            "setupTokens": 0,
        }
        db.execute("insert into graph_builds values(?,?)", (graph, json.dumps(stats)))
    return {**stats, "cached": False}


def cutoff(db, gen):
    require(build(db)["generation"] == gen, "stale map")
    return db.execute(
        """select max(coalesce((select max(seq) from observations where graph=?),0),
        coalesce((select max(stamp) from withdrawals where graph=?),0))""",
        (key(gen), key(gen)),
    ).fetchone()[0]


def locate(db, gen, path, line):
    return db.execute(
        """select o.id from graph_files f join operations o on o.file=f.id
       join spans s on o.span=s.id where graph=? and path=? and start<=? and end>=?
       order by end-start,name,s.id limit 1""",
        (key(gen), path, line, line),
    ).fetchone()


def adjacent(db, node):
    return db.execute(
        """select * from (select * from links where src=? union all select * from links where dst=?)
        order by question is not null desc, external desc, src=? desc,kind,binding,src,dst,at limit 24""",
        (node, node, node),
    )


def walk(db, node, hops=3, limit=8):
    seen = {node}
    queue = deque([(node, 0)])
    edges = []
    while queue and len(seen) < limit:
        here, depth = queue.popleft()
        if depth >= hops:
            continue
        for link in adjacent(db, here):
            other = link["dst"] if here == link["src"] else link["src"]
            if other in seen:
                continue
            seen.add(other)
            edges.append(dict(link))
            queue.append((other, depth + 1))
            if len(seen) >= limit:
                break
    return edges


def vertex(db, node):
    return db.execute(
        """select o.id as node,f.path,o.span as id,s.name,s.start,s.end,s.specialty,
           f.package,f.repo,s.details from graph_files f join operations o on o.file=f.id
           join spans s on s.id=o.span where o.id=?""",
        (node,),
    ).fetchone()


def neighborhood(db, gen, path, line, hops=3, limit=8):
    node = locate(db, gen, path, line)
    if not node:
        return [], []
    edges = walk(db, node[0], hops, limit)
    ids = dict.fromkeys([node[0]] + [i for e in edges for i in (e["src"], e["dst"])])
    rows = [dict(vertex(db, i)) for i in ids]
    return rows, edges
