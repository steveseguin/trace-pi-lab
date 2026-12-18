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


FRACTION_PINS = {
    "before": (
        "7e8d044b7b8c6d2786a88f416d17eed2f472445c",
        "e892a61c1439e7ac6ff645a44c903189e09db8af84d7207ffb3aee7e8919e54b",
    ),
    "after": (
        "2270d830fda743de1ce8a61e33b9542cb39a0f4b",
        "f2f36409f36e4128e82680734cf94f439646a4941bc2bcd37f0008bdff8ecddd",
    ),
}
FRACTION_PROBE = """import org.apache.commons.lang3.math.Fraction;
class CheckFractions {
  public static void main(String[] args) {
    for (int value : new int[]{6, Integer.MIN_VALUE, -8}) {
      Fraction f = Fraction.getReducedFraction(value, 2);
      System.out.println(f.getNumerator() + "/" + f.getDenominator());
    }
  }
}
"""


def run(kit, folder, variant, profile, live, focused, case, mapped=False):
    if case == "fraction":
        revision, sha = FRACTION_PINS[variant]
        name, subdir, line, probe, main = (
            "Fraction.java",
            "math",
            581,
            FRACTION_PROBE,
            "CheckFractions",
        )
        expected = [
            "3/1",
            "-2147483648/2" if variant == "before" else "-1073741824/1",
            "-4/1",
        ]
    else:
        revision, sha = PINS[variant]
        name, subdir, line, probe, main = (
            "DateUtils.java",
            "time",
            258,
            PROBE,
            "CheckTimes",
        )
        expected = ["true", "true" if variant == "before" else "false", "false"]
    folder.mkdir(parents=True, mode=0o700)
    src = folder / "lang" / name
    src.parent.mkdir()
    url = (
        "https://raw.githubusercontent.com/apache/commons-lang/"
        + revision
        + f"/src/main/java/org/apache/commons/lang3/{subdir}/{name}"
    )
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("upstream bytes changed")
    src.write_bytes(data)
    (folder / (main + ".java")).write_text(probe)
    subprocess.run(
        ["javac", "-proc:none", "-d", ".", "lang/" + name, main + ".java"],
        cwd=folder,
        check=True,
    )
    output = subprocess.check_output(
        ["java", "-cp", ".", main], cwd=folder, text=True
    ).splitlines()
    if output != expected:
        raise ValueError("unexpected witness result")
    config = {
        "root": ".",
        "profile": profile,
        "repos": {
            "lang": {
                "active": True,
                "revision": revision,
                "paths": [name],
                "hashes": {name: sha},
            }
        },
    }
    change = {"target": "lang/" + name, "line": line, "diff": ""}
    (folder / "config.json").write_text(json.dumps(config))
    (folder / "change.json").write_text(json.dumps(change))

    def trace(*args):
        return json.loads(subprocess.check_output([kit / "trace", *args], cwd=folder))

    trace("init", "--config", "config.json")
    flags = ["--live"] if live else []
    if mapped:
        flags.append("--mapped")
    elif focused:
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
    p.add_argument("--case", choices=["time", "fraction"], default="time")
    p.add_argument("--only", choices=["before", "after"])
    focus = p.add_mutually_exclusive_group()
    focus.add_argument("--focused", action="store_true")
    focus.add_argument("--mapped", action="store_true")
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
    for v in [args.only] if args.only else PINS:
        receipt = run(
            args.kit.resolve(),
            args.folder / v,
            v,
            profile,
            bool(args.local_model or args.allow_hosted_nemotron),
            args.focused,
            args.case,
            args.mapped,
        )
        (args.folder / (v + ".json")).write_text(json.dumps(receipt, indent=2) + "\n")
        print(v, receipt["observed"], receipt["verdict"], receipt["tokens"], flush=True)
