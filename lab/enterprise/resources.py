"""Linux process-tree sampling of isolated Pi workers. No command lines or payloads."""

import os
import threading
import time
from pathlib import Path


def proc_tree(pid):
    stack = [pid]
    seen = set()
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        base = Path("/proc") / str(pid)
        try:
            stat = (base / "stat").read_text().rsplit(")", 1)[1].split()
            # bwrap launches its child on the thread-group leader. Pi is tool-free.
            stack.extend(
                map(int, (base / "task" / str(pid) / "children").read_text().split())
            )
            yield (
                base,
                (pid, int(stat[19])),
                int(stat[11]) + int(stat[12]),
                int(stat[21]),
            )
        except (OSError, ValueError, IndexError):
            continue


class WorkerMeter:
    """Sample RSS, proportional set size and CPU ticks before the process exits."""

    def __init__(self, pid):
        self.pid = pid
        self.ticks = {}
        self.peak = self.pss = self.samples = self.processes = 0
        self.finished = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.start = time.monotonic()
        self.thread.start()

    def sample(self):
        while not self.finished.is_set():
            rss = pss = count = 0
            for base, key, ticks, pages in proc_tree(self.pid):
                self.ticks[key] = max(self.ticks.get(key, 0), ticks)
                rss += pages
                count += 1
                try:
                    with (base / "smaps_rollup").open() as f:
                        for line in f:
                            if line.startswith("Pss:"):
                                pss += int(line.split()[1])
                                break
                except OSError:
                    pass
            self.processes = max(self.processes, count)
            self.peak = max(self.peak, rss)
            self.pss = max(self.pss, pss)
            self.samples += int(count > 0)
            self.finished.wait(0.075)

    def close(self):
        self.finished.set()
        self.thread.join()
        return {
            "seconds": round(time.monotonic() - self.start, 3),
            "cpuSeconds": round(sum(self.ticks.values()) / os.sysconf("SC_CLK_TCK"), 3)
            if self.ticks
            else None,
            "peakRssMiB": round(self.peak * os.sysconf("SC_PAGE_SIZE") / 2**20, 2)
            if self.peak
            else None,
            "peakPssMiB": round(self.pss / 1024, 2) if self.pss else None,
            "samples": self.samples,
            "processes": self.processes,
        }
