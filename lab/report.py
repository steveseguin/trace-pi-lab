"""Summaries for paired functional review. Export only measured, non-text fields."""

import argparse
import csv
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

from .run import ARMS, PRIVATE, STAGES, planned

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
EXTRAS = [
    "skillRead",
    "quoteFound",
    "quoteVerified",
    "probeExposes",
    "usedProbe",
    "callerInPacket",
    "handlerInPacket",
]
HTTP_FIELDS = ["httpResponses", "lastStatus", "retryAfter"]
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


def compare(rows, profile, baseline="vanilla"):
    pairs = {}
    for row in rows:
        if row["broken"] and row["profile"] in (baseline, profile):
            k = row["flow"], row["rep"], row["digest"]
            pairs.setdefault(k, {})[row["profile"]] = row["verified"]
    paired = [(v[profile], v[baseline]) for v in pairs.values() if len(v) == 2]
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
    assert r["profile"] in {a for names in ARMS.values() for a in names}
    assert r["flow"] in {f.name for flows in STAGES.values() for f in flows}
    for k in HTTP_FIELDS:
        if k in r:
            assert type(r[k]) is int and r[k] >= 0
    for k in EXTRAS:
        if k in r:
            assert type(r[k]) is bool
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
    stage = config["stage"]
    if not set(profiles) <= set(ARMS[stage]) or len(set(profiles)) != len(profiles):
        raise ValueError("Invalid profile set")
    expected = {
        f"{rep}-{flow.name}-{int(broken)}-{arm}"
        for rep, flow, broken, arms in planned(stage, profiles, config["seed"], config["reps"])
        for arm in arms
    }
    if not {r["id"] for r in rows} <= expected:
        raise ValueError("Unexpected trial ID")
    baseline = "vanilla" if "vanilla" in profiles else profiles[0]
    total = len(expected)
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
        ]
    )
    if len(profiles) > 1:
        lines.extend(
            [
                "",
                "## Paired faulty workflows",
                "",
                f"| Candidate vs {baseline} | Wins | Losses | Ties | Unmatched | Two-sided sign p |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
    for a in profiles:
        if a == baseline:
            continue
        w, l, t, u, p = compare(rows, a, baseline)
        pv = (
            "—" if p is None or not complete or stage not in ("dev", "confirm", "routes") else f"{p:.5f}"
        )
        lines.append(f"| {a} | {w} | {l} | {t} | {u} | {pv} |")
    if complete and config["stage"] == "dev" and any(x["arm"] != "vanilla" for x in table):
        choice = min((x for x in table if x["arm"] != "vanilla"), key=rank)["arm"]
        lines += [
            "",
            f"Development selection under the frozen rule is **{choice}**. Confirmation requires independent cases.",
        ]
    if stage == "skills":
        lines += [
            "",
            "## Skill and quote checks",
            "",
            "| Arm | Skill reads / trials | Exact quotes | Hits with quote resolver | Gained | Lost |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for arm in profiles:
            group = [r for r in rows if r["profile"] == arm]
            reads = sum(r["skillRead"] for r in group)
            found = sum(r["quoteFound"] for r in group)
            verified = sum(r["quoteVerified"] for r in group)
            gains = sum(r["quoteVerified"] and not r["verified"] for r in group)
            losses = sum(r["verified"] and not r["quoteVerified"] for r in group)
            lines.append(f"| {arm} | {reads}/{len(group)} | {found} | {verified} | {gains} | {losses} |")
    if stage in ("routes", "paced", "remainder"):
        group = [r for r in rows if r["profile"] in ("route", "packet")]
        lines += [
            "",
            "## Packet coverage",
            "",
            f"Both caller and actual handler appeared in {sum(r['callerInPacket'] and r['handlerInPacket'] for r in group)}/{len(group)} prepared route packets. This counts supplied context independently of model completion. See [the shared transport limitations](../../docs/ROUTES.md).",
        ]
    if stage in ("journey", "single"):
        group = [r for r in rows if r["profile"] in ("observations", "observed") and r["broken"]]
        lines.extend(
            [
                "",
                "## Fixed observations",
                "",
                (
                    f"The probes exposed a discrepancy on {sum(r['probeExposes'] for r in group)}/{len(group)} faulty assignments. "
                    f"{sum(r['usedProbe'] and r['verified'] for r in group)} of the {sum(r['verified'] for r in group)} verified observations-arm reports reused a probe. "
                    "All treatments are variants of a single checkout. Treat differences as descriptive."
                ),
            ]
        )
    if config["budget"].get("interval_ms"):
        lines += [
            "",
            "## Request pacing",
            "",
            f"Pi requested at least {config['budget']['interval_ms']} ms between model calls within a trial. New trial starts were spaced by at least {config['spacing']} seconds. The same wall timer ran during waits within each trial. Inter-trial spacing is excluded from model seconds.",
            "",
            "| Arm | HTTP responses seen | Rate interruptions | Retry instructions |",
            "|---|---:|---:|---:|",
        ]
        for arm in profiles:
            values = [r for r in rows if r["profile"] == arm]
            lines.append(
                f"| {arm} | {sum(r['httpResponses'] for r in values)} | {sum(r['status'] == 'rate' for r in values)} | {sum(r['retryAfter'] > 0 for r in values)} |"
            )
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
        writer = csv.DictWriter(
            f,
            FIELDS + [k for k in EXTRAS + HTTP_FIELDS if any(k in r for r in rows)],
            extrasaction="ignore",
            lineterminator="\n",
        )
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
