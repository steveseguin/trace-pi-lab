"""Development fixtures for discovering executable contracts in a separate test repo.

Each paired change leaves the two JUnit examples untouched. The expected outcomes
below are handwritten, not computed by the interpreter under evaluation.
"""

import hashlib
import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from textwrap import indent


@dataclass(frozen=True)
class Transaction:
    name: str
    classes: tuple[str, str, str]
    methods: tuple[str, str, str]
    choices: tuple[str, str]
    target: tuple[tuple[int, ...], int, int]
    control: tuple[tuple[int, ...], int]


TRANSACTIONS = (
    Transaction(
        "connections",
        ("Metro", "Interchange", "TravelCard"),
        (
            """fare(int start, int change) {
    return Interchange.price(change - start, 250);
}""",
            """price(int elapsed, int base) {
    int credit = elapsed @ 45 ? 150 : 0;
    return TravelCard.debit(base, credit);
}""",
            """debit(int rate, int credit) {
    return rate * 2 - credit;
}""",
        ),
        ("<=", "<"),
        ((120, 165), 350, 500),
        ((380, 410), 350),
    ),
    Transaction(
        "telemetry",
        ("Console", "Telemetry", "Reading"),
        (
            """level(int packet) {
    return Telemetry.decode(packet, 8);
}""",
            """decode(int frame, int offset) {
    int sample = frame >> offset;
    return Reading.scale(sample);
}""",
            """scale(int sample) {
    int magnitude = sample & @;
    return magnitude * 100 / 255;
}""",
        ),
        ("255", "127"),
        ((49152,), 75, 25),
        ((16384,), 25),
    ),
    Transaction(
        "concurrency",
        ("Studio", "Sessions", "Overlap"),
        (
            """shared(int start, int stop, int join, int leave) {
    int first = Math.max(start, join);
    return Sessions.minutes(first, stop, leave);
}""",
            """minutes(int first, int stop, int leave) {
    return Overlap.duration(first, Math.min(stop, leave));
}""",
            """duration(int first, int last) {
    return @;
}""",
        ),
        ("Math.max(0, last - first)", "Math.abs(last - first)"),
        ((8, 12, 15, 18), 0, 3),
        ((10, 18, 15, 20), 3),
    ),
    Transaction(
        "lottery",
        ("Contest", "Standings", "Podium"),
        (
            """winner(int home, int away, int seed) {
    int difference = home - away;
    return Standings.select(difference, seed);
}""",
            """select(int margin, int seed) {
    if (margin @ 0) return 1;
    return Podium.team(margin, seed);
}""",
            """team(int margin, int seed) {
    if (margin < 0) return 2;
    return 1 + seed % 2;
}""",
        ),
        (">", ">="),
        ((6, 6, 3), 2, 1),
        ((3, 5, 4), 2),
    ),
    Transaction(
        "repayment",
        ("Statement", "Allocation", "Principal"),
        (
            """balance(int debt, int interest, int payment) {
    int available = Math.max(0, payment);
    return Allocation.apply(debt, interest, available);
}""",
            """apply(int debt, int charge, int amount) {
    int remainder = @;
    return Principal.reduce(debt, remainder);
}""",
            """reduce(int debt, int paid) {
    return Math.max(0, debt - paid);
}""",
        ),
        ("Math.max(0, amount - charge)", "amount - charge"),
        ((350, 65, 20), 350, 395),
        ((500, 30, 80), 450),
    ),
    Transaction(
        "rotation",
        ("Fixture", "Turntable", "Bearing"),
        (
            """direction(int start, int anticlockwise) {
    return Turntable.rotate(start - anticlockwise);
}""",
            """rotate(int steps) {
    int quarter = steps % 4;
    return Bearing.degrees(@);
}""",
            """degrees(int index) {
    return index * 90;
}""",
        ),
        ("(quarter + 4) % 4", "Math.abs(quarter)"),
        ((1, 2), 270, 90),
        ((3, 1), 180),
    ),
    Transaction(
        "appointments",
        ("Booking", "Availability", "Timeslots"),
        (
            """slot(int desk, int booth) {
    int free = desk @ booth;
    return Availability.first(free);
}""",
            """first(int bits) {
    if (bits == 0) return 0;
    return Timeslots.minute(Integer.numberOfTrailingZeros(bits));
}""",
            """minute(int index) {
    return 480 + index * 15;
}""",
        ),
        ("&", "|"),
        ((12, 6), 510, 495),
        ((10, 14), 495),
    ),
    Transaction(
        "recovery",
        ("Scheduler", "Backoff", "Delay"),
        (
            """next(int clock, int failures) {
    return clock + Backoff.seconds(failures);
}""",
            """seconds(int remaining) {
    int seconds = 5;
    while (remaining > 0) {
        seconds *= 2;
        remaining--;
    }
    return Delay.bound(seconds);
}""",
            """bound(int seconds) {
    return @;
}""",
        ),
        ("Math.min(seconds, 60)", "seconds % 60"),
        ((120, 4), 180, 140),
        ((90, 2), 110),
    ),
    Transaction(
        "parcels",
        ("Counter", "Dimension", "Postage"),
        (
            """quote(int height, int width, int depth) {
    return Dimension.quote(@);
}""",
            """quote(int height, int width, int depth) {
    int girth = 2 * (width + depth);
    return Postage.rate(height + girth);
}""",
            """rate(int size) {
    if (size > 100) return 1200;
    return 750;
}""",
        ),
        ("height, width, depth", "width, height, depth"),
        ((50, 20, 5), 750, 1200),
        ((10, 10, 20), 750),
    ),
    Transaction(
        "queues",
        ("Intake", "Pool", "Workers"),
        (
            """capacity(int tasks, int machines) {
    int waiting = tasks - machines;
    return Pool.allocate(waiting, machines);
}""",
            """allocate(int pending, int count) {
    if (pending <= 0) return count;
    return count + Workers.extra(pending, count);
}""",
            """extra(int tasks, int servers) {
    int rounds = tasks / servers;
    return rounds + (@);
}""",
        ),
        ("tasks % servers == 0 ? 0 : 1", "1"),
        ((15, 5), 7, 8),
        ((18, 5), 8),
    ),
    Transaction(
        "auctions",
        ("Auction", "Reserve", "Premium"),
        (
            """payment(int highest, int runner, int floor) {
    int bid = Reserve.close(highest, runner, floor);
    return bid;
}""",
            """close(int top, int second, int floor) {
    if (top < floor) return 0;
    int price = Math.max(floor, @);
    return Premium.total(price);
}""",
            """total(int hammer) {
    return hammer + hammer / 10;
}""",
        ),
        ("second", "top"),
        ((800, 500, 600), 660, 880),
        ((400, 400, 250), 440),
    ),
    Transaction(
        "dilution",
        ("Batch", "Blend", "Concentration"),
        (
            """strength(int first, int second, int litres) {
    return Blend.combine(first, second, litres, 1);
}""",
            """combine(int a, int b, int x, int y) {
    int amount = @;
    return Concentration.mean(amount, x + y);
}""",
            """mean(int amount, int volume) {
    return amount / volume;
}""",
        ),
        ("a * x + b * y", "a * y + b * x"),
        ((20, 80, 3), 35, 65),
        ((60, 30, 1), 45),
    ),
)


def _call(name, method, args):
    return f"{name}.{method}({', '.join(map(str, args))})"


def cases():
    for i, transaction in enumerate(TRANSACTIONS):
        classes = transaction.classes
        cls = classes[0]
        method = transaction.methods[0].split("(")[0]
        args, expected, other = transaction.target
        ordinary, answer = transaction.control
        checks = [(args, expected), (ordinary, answer)]
        if i % 2:
            checks.reverse()
        tests = "\n\n".join(
            f"    @Test void {test}() {{\n"
            f"        assertEquals({value}, {_call(cls, method, values)});\n"
            "    }"
            for test, (values, value) in zip(
                ("morning", "evening"), checks, strict=True
            )
        )
        for broken in (False, True):
            files = {}
            for j, (name, body) in enumerate(
                zip(classes, transaction.methods, strict=True)
            ):
                package = name.lower()
                path = f"{package}/src/main/java/{package}/{name}.java"
                source = f"package {package};\n"
                if j < 2:
                    target = classes[j + 1]
                    source += f"import {target.lower()}.{target};\n"
                code = "public static int " + body.replace(
                    "@", transaction.choices[broken]
                )
                files[path] = (
                    source
                    + f"\npublic final class {name} {{\n"
                    + indent(code, "    ")
                    + "\n}\n"
                )
            entry = next(iter(files))
            files[f"acceptance/src/test/java/acceptance/{cls}Test.java"] = (
                "package acceptance;\n"
                "import org.junit.jupiter.api.Test;\n"
                "import static org.junit.jupiter.api.Assertions.assertEquals;\n"
                f"import {cls.lower()}.{cls};\n\n"
                f"class {cls}Test {{\n{tests}\n}}\n"
            )
            yield {
                "name": transaction.name,
                "broken": broken,
                "files": files,
                "arguments": list(args),
                "expected": expected,
                "actual": other if broken else expected,
                "control_arguments": list(ordinary),
                "control_expected": answer,
                "entry": entry,
                "line": files[entry].split("public static int")[0].count("\n") + 1,
                "method": method,
            }


def verify():
    """Run only generated production classes and a separate driver, never application tests."""
    records = []
    for broken in (False, True):
        group = [c for c in cases() if c["broken"] == broken]
        with tempfile.TemporaryDirectory() as folder:
            files, calls = [], []
            for case in group:
                for path, source in case["files"].items():
                    if "/src/main/" not in path:
                        continue
                    dest = Path(folder, path)
                    dest.parent.mkdir(exist_ok=True, parents=True)
                    dest.write_text(source)
                    files.append(path)
                cls = Path(case["entry"]).stem
                calls.extend(
                    "System.out.println("
                    + _call(f"{cls.lower()}.{cls}", case["method"], case[key])
                    + ");"
                    for key in ("arguments", "control_arguments")
                )
            driver = (
                "class Driver { public static void main(String[] args) {\n"
                + "\n".join(calls)
                + "\n}}"
            )
            Path(folder, "Driver.java").write_text(driver)
            subprocess.run(
                [
                    "javac",
                    "-proc:none",
                    "--release",
                    "17",
                    "-d",
                    ".",
                    *files,
                    "Driver.java",
                ],
                cwd=folder,
                check=True,
                timeout=45,
            )
            output = subprocess.check_output(
                ["java", "-cp", ".", "Driver"], cwd=folder, text=True, timeout=20
            )
            values = list(map(int, output.splitlines()))
            for case, actual, control in zip(
                group, values[::2], values[1::2], strict=True
            ):
                if (
                    actual != case["actual"]
                    or control != case["control_expected"]
                    or (actual != case["expected"]) != broken
                ):
                    raise AssertionError((case["name"], broken, actual, control))
                meta = {k: v for k, v in case.items() if k != "files"}
                digest = hashlib.sha256(
                    json.dumps(case["files"], sort_keys=True).encode()
                ).hexdigest()
                records.append(
                    dict(meta, actual=actual, control_actual=control, sources=digest)
                )
    return records


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
