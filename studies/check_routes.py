"""Offline fixture verification and label-blind retrieval comparison for routed workflows."""

import tempfile
from pathlib import Path

from lab import cases, engine
from review_packet import JavaSnapshot
from studies import routes


def coverage(src, prod):
    key = next(p for p in prod if p.endswith("Workflow.java"))
    endpoint = next(p for p in prod if p.endswith("Endpoint.java"))
    handler = next(p for p in prod if p.endswith("/EstimateController.java"))
    index = JavaSnapshot(src)
    method = index.target(key, 6)
    result = []
    for packet in (engine.JavaMap(src).packet(key), index.packet(method, 7000)):
        result.extend((int(endpoint in packet), int(handler in packet)))
    return result


def main():
    print("flow,broken,disagreements,checks,classCaller,classHandler,routeCaller,routeHandler,digest")
    for flow in routes.ROUTES:
        for broken in (False, True):
            with tempfile.TemporaryDirectory() as d:
                work = Path(d)
                prod = routes.build(work / "src", flow, broken)
                oracle = routes.compile_case(work, flow, prod)
                count = cases.verify(oracle, flow, broken)
                print(
                    flow.name,
                    int(broken),
                    count,
                    189,
                    *coverage(work / "src", prod),
                    cases.fingerprint(prod),
                    sep=",",
                    flush=True,
                )


if __name__ == "__main__":
    main()
