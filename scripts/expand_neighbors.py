"""Replay connected prompts on a private backup. No inference and no writes to the study."""

import json
import re
import resource
import sqlite3
import statistics
import tempfile
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from lab.enterprise import neighbors, sweep
from lab.enterprise.catalog import connect, pin
from lab.v2.index import digest, require
from scripts.expand_public import OUT, ROOT

EXCERPT = re.compile(
    r"^(?:possible (caller|callee|test|schema/config) [^\n]*?|(?:preceding|following) source)"
    r" \| (\S+) \(span [0-9]+-[0-9]+\)$",
    re.MULTILINE,
)


def peak():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)


def analyze(db, gen, plan):
    stats = Counter(matchedReceipt=0, meteredReceipt=0)
    sizes = []
    prompts = []
    elapsed = cpu = 0
    files = set()
    counts = Counter()
    hints = Counter()
    jobs = db.execute(
        """select j.*,r.prompt,r.result,l.edge from sweep_jobs j
           left join sweep_results r on j.plan=r.plan and j.job=r.job and r.attempt=1
           left join sweep_links l on j.plan=l.plan and j.job=l.job
           where j.plan=? order by j.job""",
        (plan,),
    )
    for row in jobs:
        start = time.perf_counter()
        then = time.process_time()
        prompt = sweep.render(db, gen, row, attempt=1)
        cpu += time.process_time() - then
        elapsed += time.perf_counter() - start
        checksum = digest(prompt)
        prompts.append(checksum)
        if row["prompt"] is not None:
            require(checksum == row["prompt"], "recorded prompt mismatch")
            stats["matchedReceipt"] += 1
            stats["meteredReceipt"] += bool(json.loads(row["result"]).get("metered"))
        payload = prompt.rsplit("\n" + sweep.INSTRUCTIONS["connected"], 1)[0]
        evidence = payload.partition(neighbors._HEADER)[2]
        size = len(evidence) + len(neighbors._HEADER) if evidence else 0
        sizes.append(size)
        matches = EXCERPT.findall(evidence)
        require(
            bool(size) == bool(matches) and size <= neighbors.MAX_CHARS,
            "unrecognized evidence",
        )
        roles = {r for r, _ in matches}
        paths = {p for _, p in matches}
        files.update(paths)
        counts.update(p for _, p in matches)
        hints.update(p for r, p in matches if r in {"test", "schema/config"})
        # Count duplicate displayed lines across supplemental excerpts in one prompt.
        lines = set()
        current = None
        for line in evidence.splitlines():
            header = EXCERPT.fullmatch(line)
            if header:
                current = header[2]
            elif line:
                number = line.partition("|")[0]
                require(current and number.isdigit(), "unexpected excerpt format")
                stats["displayedLines"] += 1
                stats["repeatLines"] += (current, number) in lines
                lines.add((current, number))
        seeds = {row["path"]}
        if row["edge"]:
            seeds.add(json.loads(row["edge"])[-3])
        stats["anyEvidence"] += bool(size)
        stats["nearBudget"] += size >= 0.95 * neighbors.MAX_CHARS
        stats["sourceOnlyAdjacent"] += roles == {""}
        stats["hasCaller"] += "caller" in roles
        stats["hasCallee"] += "callee" in roles
        stats["bothDirections"] += {"caller", "callee"} <= roles
        stats["hasTest"] += "test" in roles
        stats["hasSchema"] += "schema/config" in roles
        stats["anyOtherRepo"] += any(
            p.split("/")[0] != row["path"].split("/")[0] for p in paths
        )
        stats["beyondOriginalFiles"] += bool(paths - seeds)
        stats["noAdditionalEvidence"] += not size
        stats["blocks"] += len(matches)
    return {
        "plan": plan,
        "jobs": len(prompts),
        "promptDigest": digest(prompts),
        "counts": dict(stats),
        "distinctEvidenceFiles": len(files),
        "mostFrequentFiles": counts.most_common(5),
        "testOrSchemaBlocks": dict(sorted(hints.items())),
        "extraCharacters": {
            "median": statistics.median(sizes),
            "max": max(sizes),
            "total": sum(sizes),
        },
        "seconds": round(elapsed, 4),
        "cpuSeconds": round(cpu, 4),
        "promptsPerSecond": round(len(prompts) / elapsed, 1),
        "processPeakMiB": peak(),
    }


def main():
    source = json.loads((OUT / "source.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "copy.sqlite"
        uri = (ROOT / "connected.sqlite").resolve().as_uri() + "?mode=ro"
        with (
            closing(sqlite3.connect(uri, uri=True)) as live,
            closing(sqlite3.connect(path)) as copy,
        ):
            live.backup(copy, pages=256)
        with closing(connect(path)) as db:
            gen = pin(db)[0]
            require(gen == source["generation"], "generation changed")
            plans = [sweep.setup(db, gen, link, "connected") for link in (False, True)]
            results = {
                "generation": gen,
                "files": source["files"],
                "lines": source["lines"],
                "pins": source["pins"],
                "initialPeakMiB": peak(),
            }
            for name, plan in zip(("source", "links"), plans, strict=True):
                results[name] = analyze(db, gen, plan)
            results["processPeakMiB"] = peak()
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
