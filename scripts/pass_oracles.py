"""Execute only the existing lab fixtures and four explicitly pinned historical Java files."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from lab.v2.index import require
from scripts.pass_study import OUT
from scripts.probe_validation import jvm, sources
from scripts.real_pair import FRACTION_PINS, FRACTION_PROBE, PINS, PROBE
from scripts.transfer_cases import SPEC, export


def generate():
    pairs = []
    for name, (_, domain, *_, oracle) in SPEC.items():
        for broken in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                src = sources(name, broken)
                export(root, src, "unused")
                code = (
                    """class Witness { public static void main(String[] args) {
                for(int x:new int[]{"""
                    + ",".join(map(str, domain))
                    + """})
                System.out.println(origin.Begin.apply(x));
                }}"""
                )
                values = jvm(root, code, list(src))
                outcomes = {
                    str(i): [oracle(i), v] for i, v in zip(domain, values, strict=True)
                }
                require(
                    any(a != b for a, b in outcomes.values()) == broken,
                    "ground truth disagreement",
                )
                pairs.append({"name": name, "broken": broken, "values": outcomes})
    return pairs


def historical():
    rows = {}
    for c, pins, name, main, code in [
        ("time", PINS, "DateUtils.java", "CheckTimes", PROBE),
        ("fraction", FRACTION_PINS, "Fraction.java", "CheckFractions", FRACTION_PROBE),
    ]:
        for state, (commit, sha) in pins.items():
            data = Path(f"private/probes/{c}/{state}/lang/{name}").read_bytes()
            require(hashlib.sha256(data).hexdigest() == sha, "source drift")
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                (work / name).write_bytes(data)
                (work / (main + ".java")).write_text(code)
                subprocess.run(
                    ["javac", "-proc:none", "-d", ".", name, main + ".java"],
                    cwd=work,
                    timeout=90,
                    check=True,
                )
                output = subprocess.check_output(
                    ["java", "-cp", ".", main], cwd=work, timeout=15, text=True
                ).splitlines()
            expected = (
                ["true", "false", "false"]
                if c == "time"
                else ["3/1", "-1073741824/1", "-4/1"]
            )
            require((output == expected) == (state == "after"), "unexpected behavior")
            rows[c + "-" + state] = {
                "commit": commit,
                "expected": expected,
                "observed": output,
            }
    return rows


if __name__ == "__main__":
    report = {"historical": historical(), "generated": generate()}
    (OUT / "oracles.json").write_text(json.dumps(report, separators=(",", ":")) + "\n")
    print(sum(len(x["values"]) for x in report["generated"]), report["historical"])
