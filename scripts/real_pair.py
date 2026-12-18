"""Exercise a documented functional regression and its fixed control through the installed kit."""

import argparse
import hashlib
import json
import os
import subprocess
import urllib.request
from pathlib import Path

PINS = {
    "before": (
        "a655a3fafbc535b09fa0596635d2c87cf48c428e",
        "161a74890481a592a64d41749e64db305881e8245be4d0c654082e0a35fcf0d6",
    ),
    "after": (
        "3e5d5dc9c0a5047152eedb802bc008ce78b8de0c",
        "e8edfaf16d37f23c852071feedc7df6569511fd3362f614d7bae1b86cf2398c1",
    ),
}
PROBE = """import java.util.*;
import org.apache.commons.lang3.time.DateUtils;
class CheckTimes {
  public static void main(String[] args) {
    Calendar first = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
    first.clear();
    first.set(2004, Calendar.JULY, 9, 4, 0, 0);
    for (int hour : new int[]{4, 16, 5}) {
      Calendar second = (Calendar) first.clone();
      second.set(Calendar.HOUR_OF_DAY, hour);
      System.out.println(DateUtils.isSameLocalTime(first, second));
    }
  }
}
"""


def run(kit, folder, variant, profile, live, focused):
    revision, sha = PINS[variant]
    folder.mkdir(parents=True, mode=0o700)
    src = folder / "lang/DateUtils.java"
    src.parent.mkdir()
    url = (
        "https://raw.githubusercontent.com/apache/commons-lang/"
        + revision
        + "/src/main/java/org/apache/commons/lang3/time/DateUtils.java"
    )
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("upstream bytes changed")
    src.write_bytes(data)
    (folder / "CheckTimes.java").write_text(PROBE)
    subprocess.run(
        ["javac", "-proc:none", "-d", ".", "lang/DateUtils.java", "CheckTimes.java"],
        cwd=folder,
        check=True,
    )
    output = subprocess.check_output(
        ["java", "-cp", ".", "CheckTimes"], cwd=folder, text=True
    ).splitlines()
    expected = ["true", "true" if variant == "before" else "false", "false"]
    if output != expected:
        raise ValueError("unexpected witness result")
    config = {
        "root": ".",
        "profile": profile,
        "repos": {
            "lang": {
                "active": True,
                "revision": revision,
                "paths": ["DateUtils.java"],
                "hashes": {"DateUtils.java": sha},
            }
        },
    }
    change = {"target": "lang/DateUtils.java", "line": 258, "diff": ""}
    (folder / "config.json").write_text(json.dumps(config))
    (folder / "change.json").write_text(json.dumps(change))

    def trace(*args):
        return json.loads(subprocess.check_output([kit / "trace", *args], cwd=folder))

    trace("init", "--config", "config.json")
    flags = ["--live"] if live else []
    if focused:
        flags.append("--focused")
    if live and profile["provider"] == "nvidia":
        flags.append("--allow-hosted")
    result = trace("review", "--compact", "--change", "change.json", *flags)
    (folder / "result.json").write_text(json.dumps(result))
    trace("verify", "--bundle", "result.json")
    a = result["attempts"][0]
    return {
        "revision": revision,
        "sha256": sha,
        "observed": output,
        "verdict": a["verdict"],
        "tokens": result["tokens"],
        "accounted": result["accounted"],
        "stages": a.get("stages", []),
    }


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kit", type=Path)
    p.add_argument("folder", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--local-model")
    mode.add_argument("--allow-hosted-nemotron", action="store_true")
    p.add_argument("--focused", action="store_true")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    profile = {
        "provider": "local",
        "model": args.local_model or "preview",
        "port": args.port,
    }
    if args.allow_hosted_nemotron:
        profile = {
            "provider": "nvidia",
            "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
        }
    for v in PINS:
        receipt = run(
            args.kit.resolve(),
            args.folder / v,
            v,
            profile,
            bool(args.local_model or args.allow_hosted_nemotron),
            args.focused,
        )
        (args.folder / (v + ".json")).write_text(json.dumps(receipt, indent=2) + "\n")
        print(v, receipt["observed"], receipt["verdict"], receipt["tokens"], flush=True)
