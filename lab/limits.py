"""Replay stricter elapsed-time or turn cutoffs on public trial metrics. No model involved."""

import argparse
import csv
import re
from pathlib import Path


def retained(rows, *, seconds=None, turns=None):
    if seconds and turns:
        raise ValueError("Vary one cutoff at a time")
    selected = [
        r
        for r in rows
        if (not seconds or float(r["seconds"]) <= seconds) and (not turns or int(r["turns"]) <= turns)
    ]
    return {
        "verified": sum(r["verified"] == "True" for r in selected),
        "controls": sum(r["cleanControl"] == "True" for r in selected),
        "alarms": sum(r["falseAlarm"] == "True" for r in selected),
        "lost": sum(r["status"] == "ok" for r in rows) - sum(r["status"] == "ok" for r in selected),
        "saved": round(sum(max(0, float(r["seconds"]) - seconds) for r in rows), 1) if seconds else "—",
    }


def render(names):
    lines = [
        "# How long to let Pi work",
        "",
        "This is an offline replay. Drop any verdict that arrived after the stated limit. Earlier stops may have changed later timings. Time saved assumes immediate termination and excludes setup between trials. Completed messages give no per-turn elapsed time. Controls counts correct clean decisions, alarms counts any bug verdict on a clean version, and lost counts newly unfinished verdicts. Keep the original scores in the main reports.",
    ]
    for name in names:
        if not re.fullmatch("[a-z0-9-]+", name):
            raise ValueError("Use a run ID")
        with Path("results", name, "trials.csv").open() as fp:
            rows = list(csv.DictReader(fp))
        lines += [
            "",
            f"## [{name}]({name}/)",
            "",
            "| Arm | Stricter limit | Hits | Controls | Alarms | Lost | Seconds saved |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
        for arm in sorted({r["profile"] for r in rows}):
            group = [r for r in rows if r["profile"] == arm]
            for label, args in [
                ("Recorded", {}),
                *((f"{n} s", {"seconds": n}) for n in (30, 60, 90, 120)),
                *((f"{n} turns", {"turns": n}) for n in (3, 5, 8, 10)),
            ]:
                result = retained(group, **args)
                lines.append(
                    f"| {arm} | {label} | {result['verified']} | {result['controls']} | {result['alarms']} | {result['lost']} | {result['saved']} |"
                )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+")
    print(render(parser.parse_args().runs))
