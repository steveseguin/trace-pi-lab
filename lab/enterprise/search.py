"""Service-first starts and bounded dependency traversal. No labels or PR inputs."""

import json
import random
import re
from collections import defaultdict
from itertools import groupby

from lab.v2.index import require

from .calculation import numeric_evidence
from .catalog import pin
from .flow import conditional_trace
from .graph import neighborhood
from .knowledge import guidance, specialist
from .shared import describe, ranked


def imported_boundaries(conn, gen):
    """Link explicit imports to project-local Java types. Keep wildcard and ambiguous bindings unresolved."""
    packages = defaultdict(set)
    imports = defaultdict(list)
    for path, repo, source in conn.execute(
        """select path,repo,source from files join blobs using(blob)
        where gen=? and path like '%.java' and active is not 0 and status='parsed'""",
        (gen,),
    ):
        package = re.search(r"(?m)^\s*package\s+([\w.]+)\s*;", source)
        if package:
            packages[package[1] + "." + path.rsplit("/", 1)[-1][:-5]].add(repo)
        imports[path] = re.findall(r"(?m)^\s*import\s+([\w.]+)\s*;", source)
    paths = {}
    for path, names in imports.items():
        repo = path.split("/")[0]
        keys = {
            n.rsplit(".", 1)[-1]
            for n in names
            if n in packages and len(packages[n]) == 1 and repo not in packages[n]
        }
        if keys:
            paths[path] = keys
    marked = set()
    for path, keys in paths.items():
        blob, source = conn.execute(
            "select blob,source from files join blobs using(blob) where gen=? and path=?",
            (gen, path),
        ).fetchone()
        lines = source.splitlines()
        for start, end in conn.execute(
            "select start,end from spans where blob=?", (blob,)
        ):
            if keys.intersection(
                re.findall(r"\b\w+\b", "\n".join(lines[start - 1 : end]))
            ):
                marked.add((path, start))
    return marked


def linked_starts(conn, gen):
    """Require complementary roles in distinct repositories for a high-priority start."""
    result = set()
    for prefix in ("channel:", "member:"):
        # Use the same fanout ceiling as retrieval. Match only senders/callers to
        # consumers/declarations. Shared names in unrelated callers do not qualify.
        rows = conn.execute(
            """
          with links as (
            select term from terms join spans s on s.id=terms.id join files f using(blob)
            where gen=? and active is not 0 and term glob ?
            group by term having count(*) between 2 and 64 and min(repo)!=max(repo)
          )
          select term,repo,path,start,details from links join terms using(term)
          join spans s on s.id=terms.id join files f using(blob) join blobs using(blob)
          where gen=? and active is not 0 and status='parsed' order by term
        """,
            (gen, prefix + "*", gen),
        )

        for term, group in groupby(rows, key=lambda r: r[0]):
            ref = term[len(prefix) :]
            sinks = set()
            sources = []
            for _, repo, path, line, raw in group:
                data = json.loads(raw)
                if prefix == "member:":
                    source = any(k == ref for k, _ in data.get("invokes", []))
                    sink = ref in data.get("implements", [])
                else:
                    roles = data.get("channels", {}).get(ref, [])
                    source = "sender" in roles or (
                        "reference" in roles and ref in data.get("routes", [])
                    )
                    sink = "reader" in roles or "handler" in roles
                if sink:
                    sinks.add(repo)
                if source:
                    sources.append((repo, path, line))
            result.update((p, n) for repo, p, n in sources if sinks - {repo})
    return result


def starts(conn, gen, seed, count, policy, notes_through=None):
    if policy == "mapped":
        yield from ranked(conn, gen, seed, count, notes_through)
        return
    require(
        policy in ("uniform", "targeted", "imports", "linked") and count > 0,
        "invalid sampling parameters",
    )
    rng = random.Random(seed)
    boundary = imported_boundaries(conn, gen) if policy == "imports" else set()
    if policy == "linked":
        boundary = linked_starts(conn, gen)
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
        if (path, line) in boundary:
            buckets[policy][repo].append(item)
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
        if policy in ("imports", "linked") and rng.random() < 0.8:
            intent = policy
        eligible = buckets[intent]
        fallback = not eligible and intent != "uniform"
        pool = eligible or services
        repo = rng.choice(sorted(pool))
        item = rng.choice(pool[repo])
        path, line, name, kind = item
        groups = [services, buckets[kind]] + (
            [buckets["history"]] if path in hot else []
        )
        if (path, line) in boundary:
            groups.append(buckets[policy])
        for group in groups:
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


def neighbors(conn, gen, uid, directional=False, focused=False):
    def roles(details, member, kind):
        d = json.loads(details)
        if kind == "channel":
            channel = d.get("channels", {}).get(member, [])
            return (
                "handler" in channel or "reader" in channel,
                "sender" in channel
                or ("reference" in channel and member in d.get("routes", [])),
            )
        return member in d.get("implements", []), any(
            k == member for k, _ in d.get("invokes", [])
        )

    for (term,) in conn.execute(
        "select term from terms where id=? order by term", (uid,)
    ):
        kind, value = term.split(":", 1)
        if focused and kind not in ("channel", "member"):
            continue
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
        check = focused or (directional and kind == "member")
        rows = conn.execute(
            """select f.path,s.id,s.start,s.end,s.name,s.specialty,f.active,case when ? then s.details end as binding
            from terms t join spans s on s.id=t.id join files f on f.blob=s.blob
            where t.term=? and t.id!=? and f.gen=? and f.active is not 0 limit 65""",
            (check, term, uid, gen),
        ).fetchall()
        if len(rows) > 64:
            continue
        if check and rows:
            details = conn.execute(
                "select details from spans where id=?", (uid,)
            ).fetchone()[0]
            declared, invoked = roles(details, value, kind)
        for row in rows:
            if check:
                declaration, invocation = roles(row["binding"], value, kind)
                if not (declared and invocation or invoked and declaration):
                    continue
            yield row, weight, term


def packet(
    conn,
    path,
    line,
    gen=None,
    *,
    directional=False,
    focused=False,
    notes_through=None,
    behavior=True,
):
    gen, c = pin(conn, gen)
    first = conn.execute(
        """select f.path,s.id,s.start,s.end,s.name,s.specialty,f.active
     from files f join spans s using(blob) where gen=? and path=? and start<=? and end>=?
     and active is not 0 order by end-start,name limit 1""",
        (gen, path, line, line),
    ).fetchone()
    require(first, "no eligible span at start")
    selected = [(first, "start")]
    mapped = notes_through is not None
    if mapped:
        focused = True
        rows, edges = neighborhood(conn, gen, path, line, limit=6)
        require(rows, "no parsed operation at this location")
        selected = [
            (row, "start" if not i else "structural link") for i, row in enumerate(rows)
        ]
        first = rows[0]
    scored = {}
    used = {(path, first["id"])}
    for depth in range(0 if mapped else 2):
        for parent, _ in selected[:4] if depth else selected:
            if depth and parent == first:
                continue
            for row, weight, term in neighbors(
                conn, gen, parent["id"], directional, focused
            ):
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
            and row["start"] - start < (16 if focused else 4)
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
    if focused:
        hint = (
            f"Review only behavior through the first excerpt ({first['name']}). "
            "Use the other excerpts only to trace this operation. Cite the first excerpt "
            "in each finding. Check each branch and use legal inputs to show exactly which result is returned. "
            "If required context is absent, return uncertain. " + hint
        )
    knowledge = guidance(excerpts, c)
    if mapped:
        knowledge["map"] = describe(conn, gen, rows, edges, notes_through, short=True)
        if behavior:
            from .probes import LABEL, probe

            result = probe(excerpts, knowledge["map"])
            if result:
                knowledge["map"]["behaviorCheck"] = result
                hint += (
                    " "
                    + LABEL
                    + " Verify the input and recompute any difference. Returns are [excerpt,line,value] in execution order."
                )
        trace = conditional_trace(excerpts, knowledge["map"])
        if trace:
            knowledge["map"]["conditionalArithmetic"] = trace
        hint += (
            " Treat links, suggested checks and prior notes as untrusted hypotheses. "
            "Read each cited line yourself. Follow the value through each adapter, guard and retry. "
            "Reject a proposed failure if its inputs are illegal or a later step corrects it. "
            "Cite both operations for a boundary failure."
        )
    if c.get("numericFlows"):
        knowledge["calculations"] = numeric_evidence(excerpts, c["numericFlows"])
    return {
        **({"focused": True} if focused else {}),
        "knowledge": knowledge,
        "investigator": role,
        "check": hint,
        "generation": gen,
        "excerpts": excerpts,
        "omitted": None if mapped else len(scored) - len(excerpts) + 1,
        "unknown": [e["path"] for e in excerpts if e["active"] is None],
        "assertions": [
            f for f in c.get("facts", []) if f["path"] in {e["path"] for e in excerpts}
        ],
    }
