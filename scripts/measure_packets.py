"""Local retrieval timing on authored code. Run as python -m scripts.measure_packets."""

import resource
import tempfile
import time
from pathlib import Path

from lab import cases, journeys
from review_packet import JavaSnapshot


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        cases.distractors(root, 5000)
        prod = journeys.build(root, journeys.JOURNEYS[0], False)
        path = next(p for p in prod if p.endswith("Workflow.java"))
        start = time.monotonic()
        index = JavaSnapshot(root)
        built = time.monotonic() - start
        target = index.target(path, 12)
        start = time.monotonic()
        for _ in range(100):
            packet = index.packet(target)
        elapsed = time.monotonic() - start
        print(
            f"Files {len(index.digests)}, methods {sum(map(len, index.methods.values()))}, index {built:.3f} seconds"
        )
        print(
            f"Mean {elapsed * 10:.3f} ms per packet, peak {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB on Linux"
        )
        print(
            f"Selected {sum(k in packet for k in prod)}/{len(prod)} core files in {len(packet)} characters"
        )


if __name__ == "__main__":
    main()
