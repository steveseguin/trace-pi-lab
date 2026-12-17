"""Sealed task order, restart-safe local ledger and blind adjudication exports."""

import fcntl
import json
import os
import random
import re
import subprocess
import tempfile
import time
from dataclasses import asdict

import pi_harness as pi

from .index import digest, require, snapshot
from .review import ARMS, LIMIT, review
from .score import evaluate

ROOT = pi.ROOT / "private/v2"
LOCK = pi.ROOT / "private/lab"


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f, sort_keys=True, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def folder(name):
    require(re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", name), "invalid campaign")
    return ROOT / name


def fingerprint():
    files = [
        "requirements.txt",
        "review_packet.py",
        "pi_harness.py",
        "dashboard/indexer.py",
        "dashboard/reviewer.py",
        "lab/engine.py",
        "lab/output.py",
        "pi/extensions/pace.ts",
    ]
    files.extend(
        str(p.relative_to(pi.ROOT)) for p in sorted((pi.ROOT / "lab/v2").glob("*.py"))
    )
    return digest({p: (pi.ROOT / p).read_text() for p in files})


def schedule(cases, arms, seed):
    rng = random.Random(seed)
    ids = sorted(cases)
    rng.shuffle(ids)
    return [[i, a] for i in ids for a in rng.sample(arms, len(arms))]


def freeze(
    root, cases, *, confirmation=False, seal=None, seed=40721, variant="full", arms=ARMS
):
    require(
        cases and set(arms) <= set(ARMS) and len(arms) == len(set(arms)) and arms,
        "invalid arms",
    )
    if confirmation:
        require(
            len(cases) == 280 and tuple(arms) == ARMS and variant == "full",
            "locked layout",
        )
        require(
            isinstance(seal, str) and re.fullmatch("[0-9a-f]{64}", seal),
            "missing sealed label digest",
        )
        require(len({digest(c) for c in cases.values()}) == 280, "duplicate case")
    for cid, case in cases.items():
        require(re.fullmatch("[a-zA-Z0-9_-]{1,80}", cid), "bad task id")
        require(
            set(case) == {"target", "line", "repos", "diff", "deployment"},
            "unexpected task metadata",
        )
        snapshot(root, case)
    return {
        "cases": cases,
        "order": schedule(cases, arms, seed),
        "seed": seed,
        "confirmation": confirmation,
        "labels": seal,
        "variant": variant,
        "model": pi.DEFAULT,
        "pi": "1.10.0",
        "limits": asdict(LIMIT),
        "code": fingerprint(),
    }


def initialize(path, manifest):
    path.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(path / "manifest.json", manifest)
    write(path / "state.json", {"lock": digest(manifest), "action": "run"})


def control(path, action):
    require(action in ("run", "pause", "cancel"), "invalid action")
    state = read(path / "state.json")
    require(state["action"] != "cancel", "cancel is final")
    write(path / "state.json", {**state, "action": action})


def rows(path):
    # Per-assignment files are atomically replaced. A surviving start is a lost attempt.
    return [read(p) for p in sorted(path.glob("row-*.json"))]


def execute(root, path, max_tokens, seconds, worker=review):
    LOCK.mkdir(parents=True, exist_ok=True)
    with (LOCK / "active.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = read(path / "manifest.json")
        require(
            digest(manifest) == read(path / "state.json")["lock"]
            and fingerprint() == manifest["code"],
            "campaign fingerprint changed",
        )
        if worker is review:
            require(
                read(pi.PI / "package.json")["version"] == manifest["pi"],
                "Pi version changed",
            )
        attempts = rows(path)
        end = time.time() + seconds
        next_start = 0
        rates = 0
        spent = 0
        for i, (cid, arm) in enumerate(manifest["order"]):
            case = manifest["cases"][cid]
            if i < len(attempts):
                row = attempts[i]
                require(
                    (row["arm"], row["id"], row["caseHash"])
                    == (arm, cid, digest(case)),
                    "ledger order mismatch",
                )
            else:
                while time.time() < min(next_start, end):
                    if (
                        read(path / "state.json")["action"] != "run"
                        or (LOCK / "STOP").exists()
                    ):
                        return "stopped"
                    time.sleep(max(0, min(1, min(next_start, end) - time.time())))
                if (
                    read(path / "state.json")["action"] != "run"
                    or (LOCK / "STOP").exists()
                ):
                    return "stopped"
                if (
                    time.time() + LIMIT.seconds > end
                    or spent + LIMIT.tokens > max_tokens
                ):
                    return "budget"
                dest = path / f"row-{i:04}.json"
                row = {
                    "id": cid,
                    "arm": arm,
                    "caseHash": digest(case),
                    "tokens": 0,
                    "metered": False,
                    "verdict": "incomplete",
                    "stages": [],
                    "findings": [],
                    "excerpts": [],
                    "status": "interrupted",
                    "ended": time.time(),
                }
                write(dest, row)
                try:
                    out = worker(root, case, arm, variant=manifest["variant"])
                    row.update(
                        out,
                        status=out["stages"][-1]["status"]
                        if out["stages"]
                        else "incomplete",
                    )
                except (
                    ValueError,
                    OSError,
                    TimeoutError,
                    KeyError,
                    TypeError,
                    RuntimeError,
                    subprocess.CalledProcessError,
                ) as exc:
                    row["status"] = type(exc).__name__
                row["ended"] = time.time()
                write(dest, row)
            spent += (
                row["tokens"] if row["metered"] else max(LIMIT.tokens, row["tokens"])
            )
            status = row["status"]
            rates = rates + 1 if status == "rate" else 0
            if status in ("quota", "auth", "denied", "model"):
                return status
            next_start = row["ended"] + max(
                [90 if status == "rate" else 10]
                + [s["retryAfter"] for s in row["stages"]]
            )
            if rates >= 3:
                if i >= len(attempts):
                    control(path, "pause")
                    return "rate"
                rates = 0
        return "issued"


def blind(path):
    # Random opaque identifiers do not encode the executing arm.
    data = rows(path)
    require(
        all(r["status"] != "interrupted" for r in data), "missing completed attempt"
    )
    random.SystemRandom().shuffle(data)
    return {
        digest(r): {
            "id": r["id"],
            "verdict": r["verdict"],
            "findings": r["findings"],
            "summary": r.get("summary", ""),
        }
        for r in data
    }


def grade(path, labels, grades, audit, *, root=None):
    manifest = read(path / "manifest.json")
    data = rows(path)
    if (
        not manifest["confirmation"]
        or manifest["labels"] != digest(labels)
        or read(path / "state.json")["lock"] != digest(manifest)
    ):
        return {"outcome": "INCONCLUSIVE", "reason": "missing confirmation seal"}
    order = [[r["id"], r["arm"]] for r in data]
    audit = dict(audit)
    audit["orderVerified"] = (
        order
        == manifest["order"]
        == schedule(manifest["cases"], ARMS, manifest["seed"])
    )
    from .audit import replay

    try:
        require(
            root is not None and manifest["code"] == fingerprint(),
            "use locked code and snapshots",
        )
        dispositions = replay(root, manifest, data, grades, labels)
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        subprocess.CalledProcessError,
    ) as exc:
        return {"outcome": "INCONCLUSIVE", "reason": str(exc)}
    result = evaluate(manifest["cases"], labels, data, grades, audit)
    result["dispositions"] = dispositions
    return result


def summary(path, detail=False):
    manifest = read(path / "manifest.json")
    records = rows(path)
    sealed = manifest["confirmation"] and (
        len(records) < len(manifest["order"])
        or any(r["status"] == "interrupted" for r in records)
    )
    info = {
        "name": path.name,
        "lock": digest(manifest),
        "model": manifest["model"],
        "variant": manifest["variant"],
        "scheduled": len(manifest["order"]),
        "issued": len(records),
        "action": read(path / "state.json")["action"],
        "arms": {},
        "sealed": sealed,
    }
    for r in records:
        a = info["arms"].setdefault(
            r["arm"],
            {
                "tokens": 0,
                "issued": 0,
                "decisive": 0,
                "incomplete": 0,
                "errors": 0,
                "seconds": 0,
                "unmetered": 0,
            },
        )
        a["issued"] += 1
        a["tokens"] += r["tokens"]
        a["seconds"] += r.get("seconds", 0)
        a["unmetered"] += int(not r["metered"])
        a["errors"] += int(r["status"] != "ok")
        if not sealed:
            a["decisive"] += int(r["verdict"] in ("bug", "clean"))
            a["incomplete"] += int(r["verdict"] == "incomplete")
    if not sealed and (path / "score.json").exists():
        info["score"] = read(path / "score.json")
    if detail and not sealed:
        if "score" in info:
            states = {
                (e["id"], e["arm"], e["claim"]): e["state"]
                for e in info["score"].get("dispositions", [])
            }
            for row in records:
                for f in row["findings"]:
                    f["state"] = states.get(
                        (row["id"], row["arm"], f["id"]), "candidate"
                    )
        info["rows"] = records
    return info
