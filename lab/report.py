"""Summaries for paired functional review. Export only measured, non-text fields."""

import argparse
import csv
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

from .cases import DEV, HOLDOUT
from .run import PRIVATE, PROFILES

FIELDS = [
    "id",
    "at",
    "profile",
    "rep",
    "flow",
    "broken",
    "digest",
    "promptHash",
    "status",
    "verdict",
    "format",
    "answerCharacters",
    "witness",
    "localized",
    "verified",
    "falseAlarm",
    "cleanControl",
    "seconds",
    "turns",
    "opened",
    "errors",
    "repeated",
    "tokens",
    "inputTokens",
    "outputTokens",
    "reasoningTokens",
    "cached",
]
VALID_STATUS = {
    "ok",
    "quota",
    "auth",
    "denied",
    "model",
    "invalid",
    "rate",
    "network",
    "server",
    "provider",
    "process",
    "retry_blocked",
    "timeout",
    "idle",
    "format",
    "length",
    "turn_cap",
    "token_cap",
    "tool_cap",
    "tool_errors",
    "unexpected_tool",
    "loop",
    "no_progress",
}


def sign_test(wins, losses):
    n = wins + losses
    return min(1, 2 * sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n)


def compare(rows, profile):
    pairs = {}
    for row in rows:
        if row["broken"] and row["profile"] in ("vanilla", profile):
            k = row["flow"], row["rep"], row["digest"]
            pairs.setdefault(k, {})[row["profile"]] = row["verified"]
    paired = [(v[profile], v["vanilla"]) for v in pairs.values() if len(v) == 2]
    wins = paired.count((True, False))
    losses = paired.count((False, True))
    p = sign_test(wins, losses) if len({k[1] for k in pairs}) == 1 else None
    return wins, losses, len(paired) - wins - losses, len(pairs) - len(paired), p


def score(rows, profile):
    group = [r for r in rows if r["profile"] == profile]
    bad = [r for r in group if r["broken"]]
    good = [r for r in group if not r["broken"]]
    hits = sum(r["verified"] for r in bad)
    seconds = sum(r["seconds"] for r in group)
    return {
        "arm": profile,
        "faults": len(bad),
        "hits": hits,
        "witnesses": sum(r["witness"] for r in bad),
        "controls": len(good),
        "false_alarms": sum(r["falseAlarm"] for r in good),
        "clean": sum(r["cleanControl"] for r in good),
        "incomplete": sum(r["status"] != "ok" for r in group),
        "uncertain": sum(r["verdict"] == "uncertain" for r in group),
        "turns": sum(r["turns"] for r in group),
        "tokens": sum(r["tokens"] for r in group),
        "median_s": round(statistics.median(r["seconds"] for r in group), 1) if group else None,
        "seconds": round(seconds, 1),
        "hits_per_hour": round(hits * 3600 / seconds, 2) if seconds else 0,
    }


def rank(score):
    return (-score["hits"], score["false_alarms"], -score["clean"], score["seconds"])


def validate(r):
    assert r["profile"] in PROFILES and r["flow"] in {f.name for f in DEV + HOLDOUT}
    assert r["id"] == f"{r['rep']}-{r['flow']}-{int(r['broken'])}-{r['profile']}"
    assert r["status"] in VALID_STATUS and r["verdict"] in {"incomplete", "uncertain", "clean", "bug"}
    assert re.fullmatch(r"[0-9T:+-]{20,30}", r["at"])
    for k in ("digest", "promptHash"):
        assert re.fullmatch("[0-9a-f]{64}", r[k])
    if "format" in r:
        assert r["format"] in (
            "none",
            "empty",
            "strict",
            "wrapped",
            "invalid",
            "ambiguous",
            "unstructured",
            "mixed_channels",
            "partial",
        )
    for k in FIELDS:
        if k in ("format", "answerCharacters") and k not in r:
            continue
        if k not in (
            "format",
            "profile",
            "flow",
            "id",
            "status",
            "verdict",
            "at",
            "digest",
            "promptHash",
        ):
            assert type(r[k]) in (int, float, bool)


def render(run, folder, rows, config):
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicated assignment")
    for r in rows:
        validate(r)
    profiles = config["profiles"]
    table = [score(rows, a) for a in profiles]
    total = (len(DEV) if config["stage"] == "dev" else len(HOLDOUT)) * 2 * len(profiles) * config["reps"]
    complete = total == len(rows)
    lines = [
        f"# {run} · {config['stage']}",
        "",
        f"Recorded {len(rows)} of {total} assignments. "
        + ("All planned blocks are complete." if complete else "Partial run. Do not select a winner."),
        "",
        f"Pi {config['pi']}, {config['model']}, seed {config['seed']}, {config['reps']} pass(es), {config['backgroundFiles']} generated background files.",
        "",
        f"Build fingerprint `{config['build']}`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).",
        "",
        "| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for a in table:
        lines.append(
            "| {arm} | {hits}/{faults} | {witnesses} | {clean}/{controls} | {false_alarms} | {incomplete} | {uncertain} | {turns} | {tokens} | {median_s} | {seconds} | {hits_per_hour} |".format(
                **a
            )
        )
    lines.extend(
        [
            "",
            "A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.",
            "",
            "## Paired faulty workflows",
            "",
            "| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for a in profiles:
        if a == "vanilla" or "vanilla" not in profiles:
            continue
        w, l, t, u, p = compare(rows, a)
        pv = "—" if p is None or not complete else f"{p:.5f}"
        lines.append(f"| {a} | {w} | {l} | {t} | {u} | {pv} |")
    if complete and config["stage"] == "dev" and any(x["arm"] != "vanilla" for x in table):
        choice = min((x for x in table if x["arm"] != "vanilla"), key=rank)["arm"]
        lines += [
            "",
            f"Development selection under the frozen rule is **{choice}**. Confirmation requires independent cases.",
        ]
    lines += ["", "## Stop reasons", ""]
    for profile in profiles:
        counts = Counter(r["status"] for r in rows if r["profile"] == profile)
        lines += ["- **" + profile + "** · " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))]
    if any("format" in r for r in rows):
        lines += [
            "",
            "## Final answer transport",
            "",
            "| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for arm in profiles:
            group = [r for r in rows if r["profile"] == arm]
            strict = [r for r in group if r.get("format") == "strict"]
            wrapped = [r for r in group if r.get("format") == "wrapped"]
            lines.append(
                f"| {arm} | {len(strict)} | {len(wrapped)} | {len(group) - len(strict) - len(wrapped)} | {sum(r['verified'] for r in strict)} | {sum(r['verified'] for r in wrapped)} |"
            )
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "trials.csv").open("w") as f:
        writer = csv.DictWriter(f, FIELDS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (folder / "README.md").write_text("\n".join(lines) + "\n")
    (folder / "settings.json").write_text(json.dumps(config, sort_keys=True, indent=2) + "\n")
    return table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9-]+", args.run):
        parser.error("Invalid run ID")
    base = PRIVATE / args.run
    config = json.loads((base / "settings.json").read_text())
    rows = [json.loads(r) for r in (base / "trials.jsonl").read_text().splitlines()]
    render(args.run, Path("results") / args.run, rows, config)


if __name__ == "__main__":
    main()
