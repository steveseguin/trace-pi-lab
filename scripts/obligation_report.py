"""Replay paired assertion study, including unsupported and unanswered assignments."""

import argparse
import gzip
import hashlib
import json
import tempfile
from contextlib import closing
from pathlib import Path

from lab.enterprise import contracts
from lab.enterprise.catalog import pin, refresh
from lab.v2.index import require
from scripts.expand_cases import index
from scripts.expand_verify import verify
from scripts.obligation_fixtures import cases
from scripts.obligation_study import PLAN, RUN, build
from scripts.pass_report import load, read_rows, select, usage, write, write_csv

OUT = PLAN.parent


def reproduce():
    executed = load(OUT / "jvm.json")
    rows = []
    lookup = {(e["name"], e["broken"]): e for e in executed}
    generated = list(cases())
    require(len(lookup) == len(generated) == len(executed), "case inventory changed")
    for example in generated:
        run = lookup[example["name"], example["broken"]]
        require(
            run["sources"]
            == hashlib.sha256(
                json.dumps(example["files"], sort_keys=True).encode()
            ).hexdigest(),
            "JVM source changed",
        )
        require(
            all(
                example[k] == v
                for k, v in run.items()
                if k not in ("sources", "control_actual")
            ),
            "fixture mismatch",
        )
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            db, gen = index(example["files"], folder)
            with closing(db):
                cfg = pin(db, gen)[1]
                refresh(db, folder, {**cfg, "contractEvidence": 1})
                data = contracts.apply(db, audit=True)
                tests = {tuple(r["input"]): r for r in data["records"]}
                require(len(tests) == 2, "expected two independent examples")
                for prefix in ("", "control_"):
                    actual = tests[tuple(run[prefix + "arguments"])]
                    require(
                        actual["actual"] == run[prefix + "actual"]
                        and actual["expected"] == run[prefix + "expected"],
                        "JVM mismatch",
                    )
                    require(
                        actual["status"]
                        == (
                            "difference"
                            if example["broken"] and not prefix
                            else "matches"
                        ),
                        "unexplained verdict",
                    )
                rows.append(
                    {"case": example["name"], "broken": example["broken"], **data}
                )
    write(OUT / "replay.json", rows)


def score(collect):
    plan, prompts = build()
    require(plan == load(PLAN), "plan drift")
    path = OUT / "attempts.jsonl.gz"
    if collect:
        path.write_bytes(gzip.compress((RUN / "attempts.jsonl").read_bytes(), mtime=0))
    rows = read_rows(plan, gzip.decompress(path.read_bytes()))
    for r in rows:
        require(verify(r, prompts[r["pass"], r["item"]]), "missing Pi receipt")
    evidence = load(OUT / "grades.json")
    reviewed = set(evidence["reviewed"])
    matches = set(evidence["matches"])
    exact = set(evidence["exact"])
    require(
        exact <= matches <= reviewed and reviewed == set(evidence["notes"]),
        "inconsistent grading",
    )
    result = {
        "model": plan["model"],
        "usage": usage(rows),
        "verifiedPrompts": len(rows),
    }
    reports = []
    for primary, stage in [(True, "first"), (False, "recovered")]:
        result[stage] = {}
        for cell in plan["cells"]:
            batch = [
                r
                for r in rows
                if r["pass"] == cell["id"] and (not primary or r["attempt"] == 1)
            ]
            subset = select(batch, primary)
            score = {
                "usage": usage(batch),
                "hits": [],
                "exact": [],
                "alerts": [],
                "resolvedControls": [],
                "openControls": [],
                "misses": [],
            }
            for r in sorted(subset, key=lambda x: x["item"]):
                meta = plan["items"][r["item"] - 1]
                case = meta["project"]
                reply = r["result"]
                ids = set()
                for j, f in enumerate(reply.get("findings", []), 1):
                    fid = f"{r['item']}.{r['pass']}.{j}"
                    ids.add(fid)
                    if not primary:
                        reports.append(
                            {
                                "id": fid,
                                "case": case,
                                "variant": meta["state"],
                                "arm": cell["name"],
                                "attempt": r["attempt"],
                                "causal": fid in matches,
                                "exact": fid in exact,
                                "grade": evidence["notes"][fid],
                                **f,
                            }
                        )
                if meta["state"] == "buggy":
                    score["hits" if ids & matches else "misses"].append(case)
                    if ids & exact:
                        score["exact"].append(case)
                else:
                    require(not ids & matches, "target on control")
                    bucket = {"bug": "alerts", "clean": "resolvedControls"}.get(
                        reply["verdict"], "openControls"
                    )
                    score[bucket].append(case)
            require(
                len(score["hits"]) + len(score["misses"]) == len(subset) // 2,
                "missing outcomes",
            )
            result[stage][cell["name"]] = score
            print(
                stage,
                cell["name"],
                {k: len(v) for k, v in score.items() if k != "usage"},
                score["usage"]["tokens"],
            )
    require({report["id"] for report in reports} == reviewed, "ungraded claims")
    write_csv(OUT / "findings.csv", reports)
    write(OUT / "summary.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collect", action="store_true")
    reproduce()
    score(parser.parse_args().collect)
