"""Measure Pi process concurrency using a loopback inventory or generated hosted cases."""

import argparse
import json
import os
import resource
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path

import pi_harness as pi
from lab.enterprise.catalog import connect, refresh
from lab.enterprise.resources import proc_tree
from lab.enterprise.runner import execute, verify
from lab.enterprise.selfcheck import Fixture
from lab.v2.index import require
from scripts.model_cases import COMPARE
from scripts.swarm_models import OUT, evaluate
from scripts.transfer_cases import export

ORDER = (1, 2, 4, 8, 8, 4, 2, 1)


class Service(Fixture):
    def do_POST(self):
        time.sleep(0.75)
        super().do_POST()


def inventory(root, port):
    src = {}
    for i in range(50):
        for path, prefix in [("stock/stock.js", "s"), ("dispatch/Dispatch.java", "p")]:
            text = (pi.ROOT / "examples/enterprise" / path).read_text()
            text = text.replace("    void publish(String topic, long value) { }\n", "")
            src[f"{prefix}{i}/{path}"] = text.replace(
                "shipping.dispatched.v1", f"warehouse{i}.dispatched.v1"
            )
    config = export(root, src, pi.DEFAULT)
    config["profile"] = {"provider": "local", "port": port, "model": pi.DEFAULT}
    return config


def memory(stop, stats):
    while not stop.is_set():
        roots = set()
        for info in Path("/proc/self/task").glob("*/children"):
            try:
                roots.update(map(int, info.read_text().split()))
            except OSError:
                pass
        pss = 0
        for pid in roots:
            for base, _, _, _ in proc_tree(pid):
                try:
                    with (base / "smaps_rollup").open() as f:
                        for line in f:
                            if line.startswith("Pss:"):
                                pss += int(line.split()[1])
                                break
                except OSError:
                    pass
        stats["peakWorkerPssMiB"] = max(stats["peakWorkerPssMiB"], round(pss / 1024, 2))
        stats["peakChildren"] = max(stats["peakChildren"], len(roots))
        stop.wait(0.09)


def cpu(who):
    r = resource.getrusage(who)
    return r.ru_utime + r.ru_stime


def measure(workers, conn, hosted):
    stop = threading.Event()
    stats = {"workers": workers, "peakWorkerPssMiB": 0, "peakChildren": 0}
    sample = threading.Thread(target=memory, args=(stop, stats), daemon=True)
    sample.start()
    before = cpu(resource.RUSAGE_CHILDREN)
    base = cpu(resource.RUSAGE_SELF)
    start = time.monotonic()
    try:
        if hosted:
            # Reuse the preselected Luna profile on the same cases for every worker count.
            chosen = json.loads((OUT / "6-luna" / "selection.json").read_text())[
                "chosen"
            ]
            with ThreadPoolExecutor(workers) as pool:
                rows = list(pool.map(lambda c: evaluate("6-luna", c, chosen), COMPARE))
            receipts = [r["metrics"] for r in rows]
            stats.update(
                grades=[r["outcome"] for r in rows],
                profile=chosen,
                answers=[r["answer"] for r in rows],
            )
        else:
            bundle = execute(
                conn,
                live=True,
                policy="linked",
                count=16,
                tokens=1200000,
                seconds=120,
                workers=workers,
                pool_mib=2048,
            )
            receipts = [a["stages"][0] for a in bundle["attempts"]]
            stats["starts"] = [a["start"]["target"] for a in bundle["attempts"]]
    finally:
        wall = time.monotonic() - start
        stop.set()
        sample.join()
    stats.update(
        wallSeconds=round(wall, 3),
        childCpuSeconds=round(cpu(resource.RUSAGE_CHILDREN) - before, 3),
        hostCpuSeconds=round(cpu(resource.RUSAGE_SELF) - base, 3),
        calls=receipts,
    )
    if not hosted:
        stats["replayed"] = verify(conn, bundle)["replayed"]
    return stats


def main(live, out):
    out.mkdir(parents=True, exist_ok=False)
    plans = {
        "order": ORDER,
        "mode": "generated GPT-6 Luna"
        if live
        else "100 generated repositories, synthetic responses, 750 ms service delay",
        "cpuAffinity": len(os.sched_getaffinity(0)),
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
    }
    (out / "plan.json").write_text(json.dumps(plans, indent=2) + "\n")
    with (
        tempfile.TemporaryDirectory() as tmp,
        ThreadingHTTPServer(("127.0.0.1", 0), Service) as server,
    ):
        root = Path(tmp)
        config = inventory(root, server.server_port)
        if not live:
            threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for i, n in enumerate(ORDER):
                with closing(connect(":memory:")) as db:
                    if not live:
                        refresh(db, root, config)
                    stats = measure(n, db, live)
                    (out / f"{i}.json").write_text(json.dumps(stats, indent=2) + "\n")
                    print(
                        i,
                        n,
                        stats["wallSeconds"],
                        stats["peakWorkerPssMiB"],
                        [r["status"] for r in stats["calls"]],
                        flush=True,
                    )
                    require(
                        len(stats["calls"]) == (8 if live else 16)
                        and all(
                            r["status"] == "ok" and r["tokens"] > 0
                            for r in stats["calls"]
                        ),
                        "incomplete block",
                    )
        finally:
            if not live:
                server.shutdown()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    main(args.live, args.output)
