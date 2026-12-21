"""Sample Pi worker CPU and memory without reading command lines or payloads."""

import os
import sys
import threading
import time
from pathlib import Path


def mac_samples(pid):
    """Sample the native, tool-free Node process. macOS exposes RSS, not PSS."""
    import ctypes as c

    # Darwin sys/resource.h, struct rusage_info_v0. Use the fixed V0 ABI.
    class Usage(c.Structure):
        _fields_ = [
            ("uuid", c.c_uint8 * 16),
            ("user", c.c_uint64),
            ("system", c.c_uint64),
            ("idle_wakeups", c.c_uint64),
            ("interrupt_wakeups", c.c_uint64),
            ("pageins", c.c_uint64),
            ("wired", c.c_uint64),
            ("resident", c.c_uint64),
            ("footprint", c.c_uint64),
            ("started", c.c_uint64),
            ("exited", c.c_uint64),
        ]

    try:
        read = c.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage
        read.argtypes = [c.c_int, c.c_int, c.POINTER(Usage)]
        timebase = c.CDLL("/usr/lib/libSystem.B.dylib").mach_timebase_info
    except (AttributeError, OSError):
        return
    # Mach ticks differ between Intel and Apple silicon.
    scale = (c.c_uint32 * 2)()
    if timebase(c.byref(scale)) or not all(scale):
        return
    seconds_per_tick = scale[0] / scale[1] / 1e9
    info = Usage()
    started = None
    while read(pid, 0, c.byref(info)) == 0:
        if started is not None and started != info.started:
            return  # PID reused
        started = info.started
        yield (info.user + info.system) * seconds_per_tick, info.resident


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
        self.cpu = None
        self.peak = self.pss = self.samples = self.processes = 0
        self.finished = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.start = time.monotonic()
        self.thread.start()

    def sample(self):
        if sys.platform == "darwin":
            for cpu, resident in mac_samples(self.pid):
                self.cpu = cpu
                self.peak = max(self.peak, resident)
                self.samples += 1
                self.processes = 1
                if self.finished.wait(0.075):
                    break
            return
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
            if count:
                self.peak = max(self.peak, rss * os.sysconf("SC_PAGE_SIZE"))
            self.pss = max(self.pss, pss)
            self.samples += int(count > 0)
            self.finished.wait(0.075)

    def close(self):
        self.finished.set()
        self.thread.join()
        if self.ticks:
            self.cpu = sum(self.ticks.values()) / os.sysconf("SC_CLK_TCK")
        return {
            "seconds": round(time.monotonic() - self.start, 3),
            "cpuSeconds": round(self.cpu, 3) if self.cpu is not None else None,
            "peakRssMiB": round(self.peak / 2**20, 2) if self.peak else None,
            "peakPssMiB": round(self.pss / 1024, 2) if self.pss else None,
            "samples": self.samples,
            "processes": self.processes,
        }
