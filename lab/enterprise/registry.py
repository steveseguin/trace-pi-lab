"""Local searchable rule evidence. Extraction never establishes business intent."""

import re

from lab.v2.index import require

from .catalog import pin

PROMISE = re.compile(
    r"\b(must|shall|never|required|always|only|at least|at most|cannot|maximum|minimum)\b",
    re.IGNORECASE,
)


def registry(conn, term="", limit=50):
    require(
        isinstance(term, str)
        and len(term) <= 200
        and type(limit) is int
        and 0 < limit <= 500,
        "invalid knowledge query",
    )
    gen, c = pin(conn)
    # Populate a new generation in a single transaction. Leave prior generations intact.
    conn.execute(
        "create table if not exists rule_index(gen text primary key,n integer)"
    )
    conn.execute(
        "create table if not exists claims(gen text,path text,line integer,origin text,statement text)"
    )
    conn.execute("create index if not exists claims_gen on claims(gen,path,line)")
    if conn.execute("select 1 from rule_index where gen=?", (gen,)).fetchone() is None:
        with conn:
            conn.execute("begin immediate")
            if not conn.execute(
                "select 1 from rule_index where gen=?", (gen,)
            ).fetchone():
                n = 0
                for path, source in conn.execute(
                    """select path,source from files join blobs using(blob) where gen=? and active is not 0 order by path""",
                    (gen,),
                ):
                    doc = path.endswith(".md")
                    items = []
                    for line, text in enumerate(source.splitlines(), 1):
                        text = text.strip()
                        if not doc and not text.startswith(
                            ("//", "/*", "*", "#", "--")
                        ):
                            continue
                        if PROMISE.search(text):
                            items.append(
                                (
                                    gen,
                                    path,
                                    line,
                                    "documentation" if doc else "comment",
                                    text[:500],
                                )
                            )
                    conn.executemany("insert into claims values (?,?,?,?,?)", items)
                    n += len(items)
                for fact in c.get("facts", []):
                    if c["repos"][fact["path"].split("/")[0]].get("active") is False:
                        continue
                    conn.execute(
                        "insert into claims values(?,?,?,?,?)",
                        (
                            gen,
                            fact["path"],
                            fact["line"],
                            "operator",
                            fact["statement"],
                        ),
                    )
                    n += 1
                conn.execute("insert into rule_index values(?,?)", (gen, n))
    rows = []
    for path, line, origin, statement in conn.execute(
        """select path,line,origin,statement from claims
        where gen=? and instr(lower(statement),lower(?))>0 order by path,line,origin limit ?""",
        (gen, term, limit),
    ):
        r = c["repos"][path.split("/")[0]]
        rows.append(
            {
                "path": path,
                "line": line,
                "revision": r["revision"],
                "active": r.get("active"),
                "origin": origin,
                "statement": statement,
                "status": "unverified",
            }
        )
    require(pin(conn)[0] == gen, "index changed during lookup")
    return {
        "generation": gen,
        "environment": c.get("environment"),
        "claims": rows,
        "totalIndexed": conn.execute(
            "select n from rule_index where gen=?", (gen,)
        ).fetchone()[0],
        "setupTokens": 0,
    }
