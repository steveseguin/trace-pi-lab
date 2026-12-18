"""Read-only hierarchy, shared reviewer observations and investigation ordering."""

import json
import random
from collections import defaultdict

from lab.v2.index import require

from .catalog import pin
from .graph import build, cutoff, key, locate, neighborhood


def remember(db, gen, start, note, excerpts, author, origin):
    """The caller owns the transaction. A line anchor is not proof of a statement."""
    if not isinstance(note, dict) or not excerpts:
        return False
    line = note.get("line")
    statement = note.get("does")
    question = note.get("unknown", "")
    e = excerpts[0]
    if (
        type(line) is not int
        or not isinstance(statement, str)
        or not statement.strip()
        or not isinstance(question, str)
        or len(statement) > 240
        or len(question) > 160
        or any(ord(c) < 32 for c in statement + question)
        or e["active"] is not True
        or e["clipped"]
        or e["status"] != "parsed"
        or e["path"] != start["target"]
        or not e["start"] <= line <= e["end"]
    ):
        return False
    node = locate(db, gen, start["target"], start["line"])
    if not node or not e["text"].splitlines()[line - e["start"]].strip():
        return False
    return bool(
        db.execute(
            """insert or ignore into observations
      (seq,graph,node,author,origin,line,statement,question)
      values(max(coalesce((select max(seq) from observations),0),
        coalesce((select max(stamp) from withdrawals),0))+1,?,?,?,?,?,?,?)""",
            (
                key(gen),
                node[0],
                author,
                origin,
                line,
                statement.strip(),
                question.strip(),
            ),
        ).rowcount
    )


def notes(db, gen, node, snapshot):
    return [
        dict(r)
        for r in db.execute(
            """select seq,author,origin,line,statement as does,question as unknown
        from observations where graph=? and node=? and seq<=?
        and not exists (select 1 from withdrawals where note=seq and stamp<=?)
        order by seq desc limit 2""",
            (key(gen), node, snapshot, snapshot),
        )
    ]


def describe(db, gen, rows, edges, snapshot, short=False):
    _, config = pin(db, gen)
    labels = {r["node"]: f"E{i}" for i, r in enumerate(rows, 1)}
    ops = []
    prior = []
    for row in rows:
        ref = labels[row["node"]]
        d = json.loads(row["details"])
        signature = (d.get("implements") or [row["name"]])[0]
        entry = {"id": ref, "operation": signature, "line": row["start"]}
        if not short:
            entry.update(
                path=row["path"],
                package=row["package"],
                revision=config["repos"][row["repo"]]["revision"],
                active=config["repos"][row["repo"]].get("active"),
                inputs=d.get("parameters", "")[:240],
                returns=d.get("returns", [])[:10],
                specialty=row["specialty"],
                channels=d.get("channels", {}),
            )
        ops.append(entry)
        for note in notes(db, gen, row["node"], snapshot):
            if short:
                if len(prior) >= 3:
                    break
                note = {
                    k: v for k, v in note.items() if k in ("line", "does", "unknown")
                }
            prior.append({"id": ref, **note})
    possible = []
    for edge in edges:
        item = {
            "from": labels[edge["src"]],
            "to": labels[edge["dst"]],
            "via": edge["kind"],
            "line": edge["at"],
            "binding": edge["binding"][:180],
        }
        if edge["question"]:
            item["check"] = edge["question"]
        possible.append(item)
    return {"operations": ops, "possibleLinks": possible, "unverifiedNotes": prior}


def overview(db, repo=None, package=None, path=None, line=None, limit=20, hops=3):
    require(1 <= limit <= 200 and 1 <= hops <= 8, "invalid limit or depth")
    require(not package or repo, "package requires repository")
    require(line is None or path, "line requires path")
    stats = build(db)
    gen = stats["generation"]
    stamp = cutoff(db, gen)
    scope = key(gen)
    result = {
        "index": stats,
        "notesThrough": stamp,
        "status": "Static links and reviewer observations require independent verification.",
    }
    if line is not None:
        rows, edges = neighborhood(db, gen, path, line, hops, limit)
        require(rows, "no mapped operation at this location")
        result.update(describe(db, gen, rows, edges, stamp))
    else:
        group = "f.repo"
        where = ["f.graph=?"]
        args = [scope]
        if repo:
            where.append("f.repo=?")
            args.append(repo)
            group = "f.package"
        if package:
            where.append("f.package=?")
            args.append(package)
            group = "f.path"
        if path:
            where.append("f.path=?")
            args.append(path)
            group = "o.id"
        # Aggregate the outgoing links separately to avoid multiplying methods by fanout.
        clause = " and ".join(where)
        q = f"""select {group} as scope,count(distinct f.id) as files,count(distinct o.id) as operations,
            count(l.src) as outgoing,coalesce(sum(l.external),0) as external,count(l.question) as questions
            {",s.name as method,s.start as line" if path else ""}
            from graph_files f join operations o on o.file=f.id
            {"join spans s on s.id=o.span" if path else ""} left join links l on l.src=o.id
            where {clause}
            group by {group} order by questions desc, external desc,outgoing desc,scope limit ?"""
        result["groups"] = [dict(row) for row in db.execute(q, (*args, limit))]
        if path:
            for row in result["groups"]:
                row["scope"] = path
        result["openChecks"] = [
            dict(r)
            for r in db.execute(
                f"""select f.path as caller,l.at as line,
           b.path as destination,t.line as destinationLine,l.binding,l.question
           from graph_files f join operations o on o.file=f.id join links l on l.src=o.id
           join operations t on t.id=l.dst join graph_files b on t.file=b.id
           where {clause} and l.question is not null order by f.path,l.at,b.path,t.line limit ?""",
                (*args, limit),
            )
        ]
    require(pin(db)[0] == gen, "generation changed")
    return result


def notebook(db, limit=30, retire=None, reason=None):
    gen, c = pin(db)
    require(1 <= limit <= 500, "invalid limit")
    require(
        (retire is None) == (reason is None),
        "retirement requires a reason and note number",
    )
    if retire is not None:
        require(reason.strip() and len(reason) <= 400, "supply a short reason")
        with db:
            db.execute("begin immediate")
            require(pin(db)[0] == gen, "inventory changed")
            changed = db.execute(
                """insert or ignore into withdrawals
                select seq,graph,max(coalesce((select max(seq) from observations),0),
                coalesce((select max(stamp) from withdrawals),0))+1,?
                from observations where graph=? and seq=?""",
                (reason, key(gen), retire),
            )
            require(changed.rowcount == 1, "note absent, stale or already retired")
    rows = []
    for row in db.execute(
        """select n.seq,f.path,n.line,n.statement,n.question,n.author,n.origin,
        w.reason as withdrawnBecause from observations n join operations o on n.node=o.id
        join graph_files f on f.id=o.file left join withdrawals w on w.note=n.seq
        where n.graph=? order by n.seq desc limit ?""",
        (key(gen), limit),
    ):
        rows.append(
            {**dict(row), "revision": c["repos"][row["path"].split("/")[0]]["revision"]}
        )
    return {"generation": gen, "unverified": rows}


def ranked(db, gen, seed, count, snapshot=None):
    """Spend early starts on boundary questions, then rotate across repositories."""
    require(count > 0, "invalid count")
    rng = random.Random(seed)
    pool = defaultdict(lambda: defaultdict(list))
    reviewed = set()
    follow = set()
    if snapshot:
        for node, question in db.execute(
            """select node,question from observations
             where graph=? and seq<=? and not exists
             (select 1 from withdrawals where note=seq and stamp<=?)""",
            (key(gen), snapshot, snapshot),
        ):
            reviewed.add(node)
            if question:
                follow.add(node)
    nearby = set()
    if follow:
        from .graph import adjacent

        for node in sorted(follow):
            for link in adjacent(db, node):
                nearby.update((link["src"], link["dst"]))
    # Use integer IDs rather than loading every source or packet into memory.
    rows = db.execute(
        """select f.repo, o.id, max(case when l.question is not null then 3
        when l.external=1 then 2 when l.src is not null then 1 else 0 end) as priority
        from graph_files f join operations o on o.file=f.id left join links l on l.src=o.id
        where graph=? group by f.id,o.id order by f.path,o.line,o.span""",
        (key(gen),),
    )
    for repo, node, priority in rows:
        if node in reviewed:
            priority = -1
        elif node in nearby and priority < 3:
            priority = 2.5
        pool[priority][repo].append(node)
    seen = set()
    for level in sorted(pool, reverse=True):
        groups = pool[level]
        while groups:
            names = sorted(groups)
            rng.shuffle(names)
            for name in names:
                choices = groups[name]
                i = rng.randrange(len(choices))
                choices[i], choices[-1] = choices[-1], choices[i]
                node = choices.pop()
                if not choices:
                    del groups[name]
                row = db.execute(
                    """select f.path,o.line,s.name,s.specialty from graph_files f
                    join operations o on o.file=f.id join spans s on s.id=o.span where o.id=?""",
                    (node,),
                ).fetchone()
                if (row[0], row[1]) in seen:
                    continue
                seen.add((row[0], row[1]))
                yield {
                    "target": row[0],
                    "line": row[1],
                    "name": row[2],
                    "specialty": row[3],
                    "intent": {
                        -1: "revisit",
                        0: "isolated",
                        1: "internal",
                        2: "boundary",
                        2.5: "follow-up",
                        3: "contract-check",
                    }[level],
                    "fallback": level == 0,
                }
                if len(seen) >= count:
                    return
