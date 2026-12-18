"""Service-first starts and bounded dependency traversal. No labels or PR inputs."""

import json
import random
from collections import defaultdict

from lab.v2.index import require

from .catalog import pin
from .knowledge import guidance, specialist


def starts(conn, gen, seed, count, policy):
    require(
        policy in ("uniform", "targeted") and count > 0, "invalid sampling parameters"
    )
    rng = random.Random(seed)
    services = defaultdict(list)
    _, config = pin(conn, gen)
    buckets = defaultdict(lambda: defaultdict(list))
    hot = set()
    for repo, meta in config["repos"].items():
        counts = meta.get("history", {}).get("changes", {})
        if counts:
            threshold = sorted(counts.values())[len(counts) * 3 // 4]
            hot.update(
                repo + "/" + p for p, n in counts.items() if n > 0 and n >= threshold
            )
    rows = conn.execute(
        """select repo,path,start,name,specialty from files join spans using(blob)
        join blobs using(blob) where gen=? and active is not 0 and status='parsed'
        and specialty!='declaration' order by repo,path,start,name""",
        (gen,),
    )
    for repo, path, line, name, kind in rows:
        item = (path, line, name, kind)
        services[repo].append(item)
        buckets[kind][repo].append(item)
        if path in hot:
            buckets["history"][repo].append(item)
    for i in range(count):
        if not services:
            break
        intent = (
            rng.choices(
                ["contracts", "state", "inconsistent", "history", "uniform"],
                [30, 25, 20, 15, 10],
            )[0]
            if policy == "targeted"
            else "uniform"
        )
        eligible = buckets[intent]
        fallback = not eligible and intent != "uniform"
        pool = eligible or services
        repo = rng.choice(sorted(pool))
        item = rng.choice(pool[repo])
        path, line, name, kind = item
        for group in [services, buckets[kind]] + (
            [buckets["history"]] if path in hot else []
        ):
            group[repo].remove(item)
            if not group[repo]:
                del group[repo]
        yield {
            "target": path,
            "line": line,
            "name": name,
            "specialty": kind,
            "intent": intent,
            "fallback": fallback,
        }


def neighbors(conn, gen, uid):
    for (term,) in conn.execute(
        "select term from terms where id=? order by term", (uid,)
    ):
        kind, value = term.split(":", 1)
        weight = {
            "member": 180,
            "channel": 150,
            "routes": 100,
            "topics": 100,
            "fields": 25,
            "symbol": 5,
        }[kind]
        if weight <= 5 and len(value) < 4:
            continue
        rows = conn.execute(
            """select f.path,s.id,s.start,s.end,s.name,s.specialty,f.active
            from terms t join spans s on s.id=t.id join files f on f.blob=s.blob
            where t.term=? and t.id!=? and f.gen=? and f.active is not 0 limit 65""",
            (term, uid, gen),
        ).fetchall()
        if len(rows) > 64:
            continue
        for row in rows:
            yield row, weight, term


def packet(conn, path, line, gen=None):
    gen, c = pin(conn, gen)
    first = conn.execute(
        """select f.path,s.id,s.start,s.end,s.name,s.specialty,f.active
     from files f join spans s using(blob) where gen=? and path=? and start<=? and end>=?
     and active is not 0 order by end-start,name limit 1""",
        (gen, path, line, line),
    ).fetchone()
    require(first, "no eligible span at start")
    selected = [(first, "start")]
    scored = {}
    used = {(path, first["id"])}
    for depth in range(2):
        for parent, _ in selected[:4] if depth else selected:
            if depth and parent == first:
                continue
            for row, weight, term in neighbors(conn, gen, parent["id"]):
                key = row["path"], row["id"]
                if key in used:
                    continue
                score = weight * (1 if depth == 0 else 0.65)
                if row["path"].split("/")[0] != path.split("/")[0]:
                    score *= 1.2
                if row["active"] is None:
                    score *= 0.9
                if key not in scored:
                    scored[key] = [0, row, []]
                scored[key][0] += score
                scored[key][2].append((weight, term, parent["name"]))
        for score, row, reasons in sorted(
            scored.values(),
            key=lambda v: (-v[0], v[1]["path"], v[1]["start"], v[1]["name"]),
        ):
            key = row["path"], row["id"]
            if key in used:
                continue
            if len(selected) >= (4 if depth == 0 else 10):
                break
            used.add(key)
            selected.append(
                (
                    row,
                    ", ".join(
                        f"{term} via {name}"
                        for w, term, name in sorted(reasons, reverse=True)[:3]
                    ),
                )
            )
    excerpts = []
    for row, reason in selected:
        p = row["path"]
        repo = c["repos"][p.split("/")[0]]
        source, status, details = conn.execute(
            "select source,status,details from spans join blobs using(blob) where id=?",
            (row["id"],),
        ).fetchone()
        lines = source.splitlines()
        start = row["start"]
        while (
            start > 1
            and row["start"] - start < 4
            and lines[start - 2].strip().startswith(("//", "#", "*", "/*"))
        ):
            start -= 1
        end = min(row["end"], start + 99)
        text = "\n".join(lines[start - 1 : end])
        clipped = end < row["end"] or len(text) > 4800
        excerpts.append(
            {
                "id": f"E{len(excerpts) + 1}",
                "path": p,
                "revision": repo["revision"],
                "start": start,
                "end": end,
                "text": text[:4800],
                "clipped": clipped,
                "active": repo.get("active"),
                "reason": reason,
                "status": status,
                "name": row["name"],
                "details": json.loads(details),
            }
        )
    role, hint = specialist(excerpts)
    return {
        "knowledge": guidance(excerpts, c),
        "investigator": role,
        "check": hint,
        "generation": gen,
        "excerpts": excerpts,
        "omitted": len(scored) - len(excerpts) + 1,
        "unknown": [e["path"] for e in excerpts if e["active"] is None],
        "assertions": [
            f for f in c.get("facts", []) if f["path"] in {e["path"] for e in excerpts}
        ],
    }
