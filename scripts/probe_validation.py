"""Lab only. Compile fixed public revisions or lab-authored Java, never inventory code."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from lab.enterprise.catalog import connect, refresh
from lab.enterprise.graph import cutoff
from lab.enterprise.java_values import Machine
from lab.enterprise.probes import arguments, cases, inspect
from lab.enterprise.search import packet
from lab.v2.index import digest, require
from scripts.real_pair import FRACTION_PINS, PINS
from scripts.transfer_cases import SPEC, export


def jvm(root, code, src=()):
    (root / "Witness.java").write_text(code)
    subprocess.run(
        ["javac", "-proc:none", "-d", ".", *src, "Witness.java"],
        cwd=root,
        check=True,
        timeout=30,
    )
    rows = subprocess.check_output(
        ["java", "-cp", ".", "Witness"], cwd=root, text=True, timeout=15
    )
    return [json.loads(x) for x in rows.splitlines()]


def exercise(folder, src, entry, line, rows, code, compile_files):
    cfg = export(folder, src, "unused")
    cfg["deployment"] = "Lab-only static calls among pinned classes."
    db = connect(":memory:")
    try:
        gen = refresh(db, folder, cfg)["generation"]
        p = packet(db, entry, line, notes_through=cutoff(db, gen))
        vm = Machine(p["excerpts"], p["knowledge"]["map"]["possibleLinks"])
        predicted = [vm.run(arguments(row, vm.method("E1")))[0] for row in rows]
        expected = [r["expected"] for r in rows]
        receipt = inspect(db, entry, line, examples=rows)["checks"][0]
        observed = jvm(folder, code, compile_files)
        require(observed == predicted, "interpreter disagreed with Java")
        require(
            receipt["evaluated"] == len(rows)
            and receipt["differences"]
            == sum(a != b for a, b in zip(expected, observed, strict=True)),
            "wrong count",
        )
        return {
            "sources": digest(src),
            "testInputs": len(rows),
            "jvmMatches": len(observed),
            "javaOutputs": observed,
            "check": receipt,
        }
    finally:
        db.close()


def java_expr(s):
    # All inputs in the generated domains are nonnegative for these floor and ceil steps.
    return (
        s.replace("Math.floor(y / 12)", "(y / 12)")
        .replace("Math.floor(y / 60)", "(y / 60)")
        .replace("Math.floor(y / 10)", "(y / 10)")
        .replace("Math.floor(v / 3)", "(v / 3)")
        .replace("Math.ceil(v / 3)", "((v + 2) / 3)")
    )


def sources(name, broken):
    _, _, first, variants, last, _ = SPEC[name]
    # Caller, translating adapter, final reader. Explicit Java integer operations.
    return {
        "origin/Begin.java": f"""package origin;
import middle.Translate;
public class Begin {{
    public static int apply(int x) {{
        return Translate.forward({first});
    }}
}}
""",
        "middle/Translate.java": f"""package middle;
import finalstep.End;
public class Translate {{
    public static int forward(int v) {{
        return End.take({java_expr(variants[broken])});
    }}
}}
""",
        "finalstep/End.java": f"""package finalstep;
public class End {{
    public static int take(int y) {{
        return {java_expr(last)};
    }}
}}
""",
        "other/Translate.java": """package other;
public class Translate {
    public static int forward(int v) { return 42; }
}
""",
    }


def generated(folder, name, broken):
    _, domain, _, _, _, oracle = SPEC[name]
    src = sources(name, broken)
    # Fixed grid includes the endpoints, irrespective of which implementation is tested.
    inputs = sorted({domain[i * (len(domain) - 1) // 31] for i in range(32)})
    rows = [{"input": [i], "expected": oracle(i)} for i in inputs]
    code = (
        """class Witness { public static void main(String[] args) {
        for(int x:new int[]{"""
        + ",".join(map(str, inputs))
        + """}) System.out.println(origin.Begin.apply(x));
    }}"""
    )
    result = exercise(folder, src, "origin/Begin.java", 4, rows, code, list(src))
    require(
        bool(result["check"]["differences"]) == broken,
        "unexpected generated classification",
    )
    return {"name": name, "broken": broken, **result}


def historical(folder, root, case, variant):
    clock = case == "time"
    revision, sha = (PINS if clock else FRACTION_PINS)[variant]
    name = "DateUtils.java" if clock else "Fraction.java"
    body = (root / case / variant / "lang" / name).read_bytes()
    require(hashlib.sha256(body).hexdigest() == sha, "public file digest mismatch")
    rule = "local-equality" if clock else "gcd"
    rows = list(cases(rule))
    # Compile the pure method itself to check intermediate outputs as well as public probes.
    line = 258 if clock else 581
    end = 270 if clock else (623 if variant == "before" else 630)
    snippet = "\n".join(body.decode().splitlines()[line - 1 : end])
    main = []
    for row in rows:
        a, b = row["input"]
        if clock:
            call = f'isSameLocalTime(utc("{a}"),utc("{b}"))'
        else:
            call = f"greatestCommonDivisor({a},{b})"
        main.append(f"System.out.println({call});")
    code = (
        """import java.util.*;
class Witness {
    static Calendar utc(String timestamp) {
        Calendar d = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
        d.setTimeInMillis(java.time.Instant.parse(timestamp+"Z").toEpochMilli());
        return d;
    }
"""
        + snippet
        + "\npublic static void main(String[] args) {\n"
        + "\n".join(main)
        + "\n}}\n"
    )
    result = exercise(
        folder, {"lang/" + name: body.decode()}, "lang/" + name, line, rows, code, []
    )
    return {"case": case, "variant": variant, "revision": revision, **result}


def run(root):
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        known = [
            historical(folder / c / v, root, c, v)
            for c in ("time", "fraction")
            for v in ("before", "after")
        ]
        generated_pairs = [
            generated(folder / name / str(b), name, b)
            for name in SPEC
            for b in (False, True)
        ]
        return {
            "historical": known,
            "generated": generated_pairs,
            "totalInputs": sum(a["testInputs"] for a in known + generated_pairs),
            "matchedJava": sum(a["jvmMatches"] for a in known + generated_pairs),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public_pairs", type=Path)
    print(json.dumps(run(parser.parse_args().public_pairs), indent=2))
