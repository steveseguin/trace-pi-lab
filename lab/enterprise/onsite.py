"""Prepare local Git snapshots and run one frozen set of functional reviews on site."""

import json
import re
from collections import Counter
from pathlib import Path

from dashboard.indexer import GRAMMARS
from lab.v2.index import digest, git, require
from lab.v2.review import compact_prompt, mapped_answer, normalize

from .catalog import pin, refresh, reviewable, validate
from .graph import VERSION as GRAPH_VERSION
from .graph import cutoff
from .registry import registry
from .runner import execute, review_case, screen, source_map, verify
from .search import packet, starts
from .shared import remember

SKIP = {
    "build",
    "dist",
    "target",
    "out",
    "generated",
    "generated-sources",
    "vendor",
    "node_modules",
    "venv",
    "test",
    "tests",
    "testdata",
    "fixtures",
    "__tests__",
    "integrationtest",
    "androidtest",
    "examples",
    "mocks",
    "archetype-resources",
}


def eligible(path):
    p = Path(path)
    parents = tuple(part.lower() for part in p.parts[:-1])
    if parents[:1] == ("docs",):
        return False
    # Inside a Java source root these names are packages, not output trees.
    for i, part in enumerate(parents):
        if part not in SKIP:
            continue
        if (
            p.suffix == ".java"
            and part in {"generated", "build", "out", "target"}
            and "/src/main/java/" in "/" + "/".join(parents[:i]) + "/"
        ):
            continue
        return False
    return (
        p.suffix in GRAMMARS
        and re.fullmatch(r"[\w-][\w.-]*(?:/[\w-][\w.-]*)*", path)
        and not p.name.endswith(
            (
                "Test.java",
                "Tests.java",
                "IT.java",
                "_test.go",
                "_test.py",
                ".test.js",
                ".spec.js",
                ".min.js",
                ".pb.go",
            )
        )
        and not (p.suffix == ".py" and p.name.startswith("test_"))
    )


def inventory(root, names, model, port, all_source=False):
    """Enumerate committed regular files only. Never run a project build."""
    require(
        root.is_dir() and 0 < port <= 65535,
        "expected a repository parent and valid local port",
    )
    profile = {"provider": "local", "port": port}
    if model is not None:
        require(model.strip() and model == model.strip(), "expected a model identifier")
        profile["model"] = model
    repos, skipped = {}, []
    selected = set(names or [])
    if (root / ".git").exists() and not selected:
        # A direct checkout must never expand scope to its siblings.
        selected = {root.name}
        root = root.parent
    for repo in sorted(root.iterdir()):
        if selected and repo.name not in selected:
            continue
        if repo.is_symlink() or not (repo / ".git").exists():
            continue
        if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", repo.name):
            skipped.append(repo.name)
            continue
        require(
            Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve()
            == repo.resolve(),
            "unexpected checkout root",
        )
        rev = git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        paths = []
        for record in git(repo, "ls-tree", "-rzl", rev).split(b"\0"):
            if not record:
                continue
            meta, raw = record.split(b"\t", 1)
            mode, kind, _, size = meta.split()
            if (
                mode in (b"100644", b"100755")
                and kind == b"blob"
                and int(size) <= 1_000_000
            ):
                # Git paths can be arbitrary bytes. A non-UTF-8 name is outside
                # the supported inventory and will appear in sweep exclusions.
                try:
                    path = raw.decode()
                except UnicodeDecodeError:
                    continue
                if (
                    (reviewable(path) and Path(path).suffix != ".md")
                    if all_source
                    else eligible(path)
                ):
                    paths.append(path)
        if paths:
            repos[repo.name] = {"revision": rev, "active": True, "paths": sorted(paths)}
        else:
            skipped.append(repo.name)
    require(
        not selected.difference(repos),
        "requested repository missing or has no eligible files. Check its name and committed source, or try --all-source",
    )
    require(
        repos,
        "No supported files found. Point setup at a Git checkout with committed source or the directory immediately containing your checkouts. Try --all-source for additional file types.",
    )
    config = {
        "root": str(root.resolve()),
        "repos": repos,
        "environment": "source snapshot",
        "deployment": "Active means included in this source snapshot only. Running versions and runtime wiring are unknown. Return uncertain if the conclusion depends on either. E1, E2 and later identifiers refer to excerpts in display order. Possible calls are unverified.",
        "profile": profile,
    }
    validate(config)
    return config, skipped


def write(path, data):
    with path.open("x", encoding="utf-8") as file:
        file.write(data if isinstance(data, str) else json.dumps(data, indent=2) + "\n")


def prepare(root, config, repo, model, port, all_source=False, contracts=False):
    c, skipped = inventory(root.resolve(), repo, model, port, all_source)
    if contracts:
        c["contractEvidence"] = 1
    config.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    write(config, c)
    return {
        "config": str(config),
        "repositories": len(c["repos"]),
        "files": sum(len(r["paths"]) for r in c["repos"].values()),
        "skippedRepositories": skipped,
        "setupTokens": 0,
        "next": "Check paths, revisions and active versions before building the index in Setup & Pi or with ./trace init.",
    }


def assignment(conn, gen, c, start, focused, snapshot=None):
    p = packet(
        conn,
        start["target"],
        start["line"],
        gen,
        directional=True,
        focused=focused,
        notes_through=snapshot,
    )
    files = source_map(conn, p)
    case = review_case(files, c, start, p)
    prompt = compact_prompt(case, p["excerpts"], p["check"], focused)
    return p, files, case, prompt


def preview(conn, config, folder, count, seed, focused=False, mapped=False):
    require(1 <= count <= 100000, "invalid number of starts")
    require(not folder.exists(), "use a new folder for each preview")
    c = json.loads(config.read_text())
    require(
        c.get("profile", {}).get("provider", "local") == "local",
        "onsite requires a local profile",
    )
    build = refresh(conn, config.resolve().parent / c["root"], c)
    gen = build["generation"]
    require(pin(conn)[0] == gen, "inventory changed")
    knowledge = registry(conn, limit=1)
    snapshot = cutoff(conn, gen) if mapped else None
    focused = focused or mapped
    folder.mkdir(mode=0o700, parents=True)
    rows = []
    checks = []
    for start in starts(
        conn, gen, seed, count, "mapped" if mapped else "linked", snapshot
    ):
        p, _, _, prompt = assignment(conn, gen, c, start, focused, snapshot)
        name = f"{len(rows) + 1:05d}"
        write(folder / (name + ".txt"), prompt)
        behavior = p["knowledge"].get("map", {}).get("behaviorCheck")
        if behavior:
            checks.append({"packet": name, "start": start, **behavior})
        rows.append(
            {
                "name": name,
                "start": start,
                "hash": digest(prompt),
                "repositories": len({e["path"].split("/")[0] for e in p["excerpts"]}),
            }
        )
    require(rows, "no eligible start locations, inspect coverage")
    if mapped:
        write(
            folder / "probes.json",
            {"generation": gen, "checks": checks, "providerCalls": 0},
        )
    require(pin(conn)[0] == gen, "inventory changed")
    write(
        folder / "plan.json",
        {
            "generation": gen,
            "seed": seed,
            "rows": rows,
            "focused": focused,
            **(
                {"notesThrough": snapshot, "graphVersion": GRAPH_VERSION}
                if mapped
                else {}
            ),
        },
    )
    return {
        **({"notesThrough": snapshot, "graphVersion": GRAPH_VERSION} if mapped else {}),
        **(
            {"behaviorChecks": dict(Counter(x["status"] for x in checks))}
            if mapped
            else {}
        ),
        "folder": str(folder),
        "generation": gen,
        "files": build["files"],
        "lines": build["lines"],
        "repositories": len(c["repos"]),
        "reused": build["reused"],
        "parseFailures": len(build["failures"]),
        "ruleClaims": knowledge["totalIndexed"],
        "starts": len(rows),
        "multiRepositoryPackets": sum(r["repositories"] > 1 for r in rows),
        "setupTokens": 0,
        "providerCalls": 0,
    }


def review_batch(conn, folder, live, workers, tokens, seconds):
    plan = json.loads((folder / "plan.json").read_text())
    gen, c = pin(conn)
    profile = c.get("profile", {})
    require(
        gen == plan["generation"] and profile.get("provider", "local") == "local",
        "stale or nonlocal review plan",
    )
    rows = plan["rows"]
    focused = plan.get("focused", False)
    snapshot = plan.get("notesThrough")
    policy = "mapped" if snapshot is not None else "linked"
    if snapshot is not None:
        require(
            focused
            and plan["graphVersion"] == GRAPH_VERSION
            and type(snapshot) is int
            and 0 <= snapshot <= cutoff(conn, gen),
            "invalid map snapshot",
        )
    require(0 < len(rows) <= 100000, "invalid batch size")
    if live:
        require(
            profile.get("model"), "set the approved local model ID before preview"
        )
    results = []
    # Recreate prompts from the pinned database before admitting any inference.
    jobs = starts(conn, gen, plan["seed"], len(rows), policy, snapshot)
    for i, (row, start) in enumerate(zip(rows, jobs, strict=True), 1):
        name = f"{i:05d}"
        p, files, case, prompt = assignment(conn, gen, c, start, focused, snapshot)
        require(
            row["name"] == name
            and start == row["start"]
            and digest(prompt) == row["hash"]
            and (folder / (name + ".txt")).read_text() == prompt,
            "review packet changed",
        )
        if live:
            continue
        reply = folder / (name + ".json")
        if not reply.exists():
            results.append({"start": start, "verdict": "pending", "findings": []})
            continue
        try:
            answer = json.loads(reply.read_text())
        except json.JSONDecodeError:
            answer = None
        if snapshot is not None:
            answer = mapped_answer(answer, p["excerpts"])
        verdict, findings = normalize(answer, case, files)
        result = screen({"start": start, "verdict": verdict, "findings": findings}, p)
        if snapshot is not None and verdict != "incomplete":
            result["note"] = answer.get("note")
            result["excerpts"] = p["excerpts"]
        results.append(result)
    if live:
        bundle = execute(
            conn,
            seed=plan["seed"],
            policy=policy,
            notes_through=snapshot,
            count=len(rows),
            live=True,
            workers=workers,
            tokens=tokens,
            seconds=seconds,
            compact=True,
            focused=focused,
            memory=True,
            expected_generation=gen,
        )
        verify(conn, bundle)
        results = bundle["attempts"]
    else:
        if snapshot is not None:
            with conn:
                for row, result in zip(rows, results, strict=True):
                    remember(
                        conn,
                        gen,
                        result["start"],
                        result.get("note"),
                        result.get("excerpts"),
                        "manual",
                        row["hash"],
                    )
        bundle = {
            "generation": gen,
            "mode": "manual",
            "accounted": False,
            "tokens": None,
            "attempts": results,
        }
    require(pin(conn)[0] == gen, "inventory changed")
    output = folder / ("live-report.json" if live else "manual-report.json")
    temp = output.with_suffix(".tmp")
    write(temp, bundle)
    temp.replace(output)
    return {
        "report": str(output),
        "scheduled": len(rows),
        "processed": sum(r["verdict"] != "pending" for r in results),
        "verdicts": dict(Counter(r["verdict"] for r in results)),
        "candidates": dict(
            Counter(
                f["priority"]
                for r in results
                for f in r.get("findings", [])
                if f["state"] == "candidate"
            )
        ),
        "verifiedCauses": 0,
        "tokens": bundle["tokens"],
        "accounted": bundle["accounted"],
        "stop": bundle.get("stop"),
    }


def configure(sub):
    config = Path("private/site.json")
    folder = Path("private/pilot")
    p = sub.add_parser(
        "prepare",
        help="draft an inventory from a Git checkout or a parent of checkouts",
    )
    p.add_argument("root", type=Path)
    p.add_argument(
        "--contracts",
        action="store_true",
        help="add deterministic Java contract evidence to connected and behavioral reviews",
    )
    p.add_argument(
        "--all-source",
        action="store_true",
        help="include tests, build logic, additional languages, scripts and configuration in the draft",
    )
    p.add_argument(
        "--repo", action="append", help="include only this child name, repeatable"
    )
    p.add_argument("--config", type=Path, default=config)
    p.add_argument("--model", help="approved model ID for optional local inference")
    p.add_argument("--port", type=int, default=8000)
    p = sub.add_parser(
        "onsite", help="index and write compact functional review prompts offline"
    )
    p.add_argument("--config", type=Path, default=config)
    p.add_argument("--folder", type=Path, default=folder)
    p.add_argument("--count", type=int, default=10)
    p.add_argument(
        "--mapped",
        action="store_true",
        help="rank boundary checks and share cited observations",
    )
    p.add_argument(
        "--focused",
        action="store_true",
        help="restrict retrieval to complementary calls and channels",
    )
    p.add_argument("--seed", type=int, default=40721)
    p = sub.add_parser(
        "batch", help="collect manual answers or run the approved loopback endpoint"
    )
    p.add_argument("--folder", type=Path, default=folder)
    p.add_argument(
        "--live",
        action="store_true",
        help="send the prepared requests to the local endpoint",
    )
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--tokens", type=int, default=256000)
    p.add_argument("--seconds", type=int, default=900)
