"""Development lab only. Explicitly opt in to sending the four generated fixtures to NVIDIA."""

import argparse
import json
import time
from pathlib import Path

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.runner import execute, verify
from lab.v2.index import snapshot
from lab.v2.witness import booking

CASES = {
    "http-fault": "c83fddb09dd1dadd36062e73",
    "http-adapter": "3fecb49238ebfc1eb0ca8f2b",
    "event-fault": "47edebf8a5469686bdbc53ba",
    "event-adapter": "6c42b9209972b2deb0094857",
}


def run(hosted=False):
    r = Path("private/v2/development")
    x = json.loads((r / "tasks.json").read_text())
    dest = Path("private/enterprise")
    dest.mkdir(parents=True, exist_ok=True)
    for name, case in CASES.items():
        c = connect(dest / (name + ".sqlite"))
        m = {k: x[case][k] for k in ("deployment", "repos")}
        m["profile"] = {"provider": "nvidia"}
        refresh(c, r / "repos", m)
        out = execute(c, live=hosted, hosted=hosted)
        replay = verify(c, out)
        w = booking(x[case], snapshot(r / "repos", x[case]))
        print(
            name,
            replay,
            w["verdict"],
            out["attempts"][0]["verdict"],
            out["tokens"],
            flush=True,
        )
        c.close()
        if hosted:
            path = dest / (name + ".json")
            path.write_text(
                json.dumps(
                    {
                        "task": case,
                        "inventory": m,
                        "run": out,
                        "replay": replay,
                        "developmentWitness": w,
                    },
                    indent=2,
                )
                + "\n"
            )
            if not out["accounted"]:
                break
            if name != list(CASES)[-1]:
                time.sleep(10)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--allow-hosted", action="store_true")
    run(p.parse_args().allow_hosted)
