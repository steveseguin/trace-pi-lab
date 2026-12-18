"""Conditional functional examples from stated contracts, independent of model verdicts."""

import math
import re
from datetime import datetime, timedelta

from lab.v2.index import require

from .java_values import MAX, MIN, Machine, Unsupported, snippet_source

RULES = {
    "gcd": r"greatest common divisor",
    "local-equality": r"same local (?:date and )?time",
    "minimum": r"(?:minimum|smaller|lesser) of (?:the )?two (?:values|numbers|integers|arguments)",
    "maximum": r"(?:maximum|greater|larger) of (?:the )?two (?:values|numbers|integers|arguments)",
    "ordering": r"compares? two (?:signed )?(?:int|integer)s? (?:values )?numerically",
    "seconds-to-millis": r"converts? (?:whole )?seconds (?:to|into) milliseconds",
    "minutes-to-seconds": r"converts? (?:whole )?minutes (?:to|into) seconds",
    "grams-to-milligrams": r"converts? (?:whole )?grams (?:to|into) milligrams",
}
PATTERNS = {
    k: re.compile(r"\b(?:" + v + r")\b", re.IGNORECASE) for k, v in RULES.items()
}
ANY_RULE = re.compile("|".join(RULES.values()), re.IGNORECASE)
PAIRS = [
    (6, 4),
    (2, 2),
    (MIN, 2),
    (2, MIN),
    (MAX, -1),
    (-8, 6),
    (MIN, MAX),
    (-1, 1),
    (24, 18),
    (27, 9),
    (1, 1),
    (MAX, MAX),
    (8, -2),
    (64, 32),
    (-12, -18),
]
LABEL = "Conditional on the stated contract, legal inputs, Java standard types and proposed static bindings. A sample cannot prove correctness."


EXAMPLE = re.compile(
    r"\b([A-Za-z_]\w{0,79})\([ \t]*(-?\d{1,10}(?:[ \t]*,[ \t]*-?\d{1,10}){0,3})[ \t]*\)"
    r"[ \t]*(?:==?|->|returns)[ \t]*(-?\d{1,10}|true|false)(?=[ \t]*(?:$|[,;}]|[.](?!\d)|\*/|</))",
    re.MULTILINE,
)


def contract(e):
    """Only consider the adjacent introductory comment, never method names or notes."""
    m = re.match(r"\s*(?:(?://[^\n]*|/\*.*?\*/)\s*)+", snippet_source(e), re.DOTALL)
    if not m:
        return None
    examples = []
    for sample in EXAMPLE.finditer(m[0]):
        if sample[1] != e["name"]:
            continue
        args = [int(s) for s in sample[2].split(",")]
        expected = {"true": True, "false": False}.get(sample[3])
        if expected is None:
            expected = int(sample[3])
        if not all(MIN <= x <= MAX for x in [*args, expected]):
            continue
        line = e["start"] + m[0][: sample.start()].count("\n")
        examples.append((line, {"input": args, "expected": expected}))
    if examples:
        return ("documented-examples", examples[0][0], examples[:16])
    found = [(k, p.search(m[0])) for k, p in PATTERNS.items()]
    hits = [
        (k, e["start"] + m[0][: h.start()].count("\n"), None) for k, h in found if h
    ]
    return hits[0] if len(hits) == 1 else None


def cases(rule):
    if rule == "local-equality":
        a = datetime(2024, 2, 29, 3, 17, 48, 2000)
        for delta in (
            0,
            43200000,
            1,
            1000,
            60000,
            3600000,
            86400000,
            -43200000,
            604800000,
        ):
            b = a + timedelta(milliseconds=delta)
            yield {
                "input": [v.isoformat(timespec="milliseconds") for v in (a, b)],
                "expected": a == b,
            }
    elif rule in ("minimum", "maximum", "ordering", "gcd"):
        for a, b in PAIRS:
            expected = {
                "minimum": min(a, b),
                "maximum": max(a, b),
                "gcd": math.gcd(a, b),
                "ordering": (a > b) - (a < b),
            }[rule]
            yield {"input": [a, b], "expected": expected}
    else:
        scale = 60 if rule == "minutes-to-seconds" else 1000
        for value in (1, 2, 7, 59, 60, 61, 100, 250, 600):
            yield {"input": [value], "expected": value * scale}


def arguments(row, method):
    require(
        isinstance(row, dict)
        and set(row) == {"input", "expected"}
        and isinstance(row["input"], list)
        and len(row["input"]) == len(method.params)
        and type(row["expected"]) is method.result,
        "invalid input or expected result type",
    )
    args = []
    for v, (_, kind) in zip(row["input"], method.params):
        if kind is int:
            require(type(v) is int and MIN <= v <= MAX, "expected Java int")
            args.append(v)
        else:
            require(
                isinstance(v, str)
                and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}", v),
                "use UTC YYYY-MM-DDTHH:MM:SS.sss",
            )
            d = datetime.fromisoformat(v)
            require(d.year >= 1900, "use modern Gregorian dates")
            args.append(d)
    return args


def probe(excerpts, graph, examples=None, rule=None):
    first = excerpts[0]
    inferred = contract(first)
    automatic = examples is None and rule is None
    if examples is not None:
        require(
            rule is None and isinstance(examples, list) and 1 <= len(examples) <= 64,
            "supply 1 to 64 examples only",
        )
        rule = "examples"
    elif rule is None:
        if not inferred:
            return None
        rule = inferred[0]
    else:
        require(rule in RULES, "unknown contract")
    doc_cases = inferred[2] if automatic else None
    data = (
        examples
        if examples is not None
        else [v for _, v in doc_cases]
        if doc_cases
        else list(cases(rule))
    )
    report = {
        "rule": rule,
        "basis": "comment" if automatic else "operator",
        "sampleCount": len(data),
        "evaluated": 0,
        "differences": 0,
        "status": "unsupported",
    }
    if automatic:
        report["commentLine"] = inferred[1]
    vm = Machine(excerpts, graph["possibleLinks"])
    try:
        method = vm.method("E1")
    except (Unsupported, RecursionError):
        return report
    for idx, row in enumerate(data):
        try:
            args = arguments(row, method)
        except ValueError:
            if examples is not None:
                raise
            continue
        try:
            actual, returned, seen = vm.run(args)
        except (Unsupported, RecursionError):
            continue
        report["evaluated"] += 1
        observed = (actual > 0) - (actual < 0) if rule == "ordering" else actual
        if observed != row["expected"]:
            report["differences"] += 1
            if "firstDifference" not in report:
                if doc_cases:
                    report["commentLine"] = doc_cases[idx][0]
                facts = [
                    item
                    for item in seen
                    if len(item) == 5
                    and item[3]
                    in (
                        "Calendar.HOUR",
                        "Calendar.AM_PM",
                        "Calendar.HOUR_OF_DAY",
                        "Calendar.ERA",
                    )
                    or len(item) == 5
                    and item[2] == "Math.abs"
                ]
                report["firstDifference"] = {
                    **row,
                    "actual": actual,
                    "returns": returned,
                    "observations": facts[:6],
                }
    if report["differences"]:
        report["status"] = "counterexample"
    elif report["evaluated"]:
        report["status"] = "sampled" if report["evaluated"] == len(data) else "partial"
    return report


def candidates(conn, gen):
    """Stream source once, then use the indexed declarations only on matching files."""
    for path, blob, source in conn.execute(
        """select path,blob,source from files join blobs using(blob)
        where gen=? and path like '%.java' and active=1 and status='parsed' order by path""",
        (gen,),
    ):
        lower = source.lower()
        has_example = bool(re.search(r"\(\s*-?\d", source) and EXAMPLE.search(source))
        if not has_example and not any(
            x in lower
            for x in (
                "greatest common divisor",
                "same local",
                "of two",
                "of the two",
                "numerically",
                "convert seconds",
                "converts seconds",
                "convert grams",
                "converts grams",
                "convert minutes",
                "converts minutes",
                "convert whole",
                "converts whole",
            )
        ):
            continue
        if not has_example and not ANY_RULE.search(source):
            continue
        lines = source.splitlines()
        for (start,) in conn.execute(
            "select distinct start from spans where blob=? and specialty!='declaration' order by start",
            (blob,),
        ):
            header = "\n".join(lines[max(0, start - 17) : start - 1])
            if ANY_RULE.search(header) or EXAMPLE.search(header):
                yield path, start


def inspect(conn, path=None, line=None, rule=None, examples=None, limit=100):
    from .catalog import pin
    from .graph import cutoff
    from .search import packet

    require(1 <= limit <= 10000, "invalid scan limit")
    require(
        (path is None) == (line is None) and (path or (not rule and examples is None)),
        "operator rules and examples require a path and line",
    )
    gen, _ = pin(conn)
    stamp = cutoff(conn, gen)
    rows = []
    checked = 0
    truncated = False
    for target, at in [(path, line)] if path else candidates(conn, gen):
        p = packet(conn, target, at, gen, notes_through=stamp, behavior=False)
        checked += 1
        graph = p["knowledge"]["map"]
        e = p["excerpts"]
        result = probe(e, graph, examples, rule)
        if result is None:
            continue
        if len(rows) >= limit:
            truncated = True
            break
        rows.append(
            {
                "path": target,
                "line": graph["operations"][0]["line"],
                "sources": {x["id"]: [x["path"], x["revision"]] for x in e},
                **result,
            }
        )
    require(pin(conn)[0] == gen, "inventory changed during probes")
    return {
        "generation": gen,
        "assumptions": LABEL,
        "version": 1,
        "providerCalls": 0,
        "candidatesExamined": checked,
        "truncated": truncated,
        "counterexamples": sum(r["status"] == "counterexample" for r in rows),
        "checks": rows,
    }
