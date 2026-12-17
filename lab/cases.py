"""Original Java service contracts. Only generated production sources enter Pi's mount."""

import hashlib
import itertools
import random
import subprocess
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Flow:
    name: str
    args: str
    high: tuple[int, int, int]
    rule: str
    transport: str
    policy: str
    output: str
    operation: str
    replacement: str
    expected: Callable

    @property
    def params(self):
        return ", ".join("int " + k for k in self.args.split())

    @property
    def values(self):
        return ", ".join(self.args.split())

    def valid(self, xs):
        return (
            isinstance(xs, list)
            and len(xs) == 3
            and all(type(x) is int and 0 <= x <= cap for x, cap in zip(xs, self.high, strict=True))
        )


# Only the code strings and public contracts are rendered. Each patch affects a single stage.
DEV = [
    Flow(
        "Checkout",
        "units price coupon",
        (30, 500, 120),
        "Return total cents. Each unit gets the coupon in cents, with a minimum net unit price of zero.",
        "units, price, coupon",
        "units * Math.max(0, price - coupon)",
        "value",
        "units * Math.max(0, price - coupon)",
        "Math.max(0, units * price - coupon)",
        lambda n, p, c: sum(max(p - c, 0) for _ in range(n)),
    ),
    Flow(
        "Restock",
        "stock reserved incoming",
        (100, 100, 50),
        "Add incoming units to stock, then cover reservations. Return nonnegative available units.",
        "stock, reserved, incoming",
        "Math.max(0, stock + incoming - reserved)",
        "value",
        "stock, reserved, incoming",
        "stock, incoming, reserved",
        lambda s, r, i: max(s - r + i, 0),
    ),
    Flow(
        "Loyalty",
        "points tier threshold",
        (300, 5, 280),
        "An account at or above the points threshold earns double its tier bonus. Return its new points.",
        "points, tier, threshold",
        "points + (points >= threshold ? 2 * tier : tier)",
        "value",
        "points >= threshold",
        "points > threshold",
        lambda p, t, h: p + t + t * int(p >= h),
    ),
    Flow(
        "Postage",
        "grams allowance blockCost",
        (500, 200, 30),
        "First allowance grams ship free. Charge blockCost cents for each started 100 grams above it.",
        "grams, allowance, blockCost",
        "((Math.max(0, grams - allowance) + 99) / 100) * blockCost",
        "value",
        "+ 99",
        "+ 0",
        lambda g, a, b: b * len(range(a, g, 100)),
    ),
    Flow(
        "Wallet",
        "balance requested cap",
        (1000, 500, 500),
        "Return the balance after debiting at most the requested amount, the cap and the available funds.",
        "balance, requested, cap",
        "Math.min(balance, Math.min(requested, cap))",
        "balance - value",
        "balance - value",
        "Math.max(0, balance - requested)",
        lambda b, r, c: max(b - min(r, c), 0),
    ),
    Flow(
        "Calendar",
        "firstDay lastDay dailyRate",
        (31, 31, 80),
        "Both endpoints are billable. Reversed dates cost zero. Return the total rent in cents.",
        "firstDay, lastDay, dailyRate",
        "Math.max(0, lastDay - firstDay + 1) * dailyRate",
        "value",
        "lastDay - firstDay + 1",
        "lastDay - firstDay",
        lambda a, b, r: len(range(a, b + 1)) * r,
    ),
    Flow(
        "Reward",
        "spendCents ratePercent dailyCap",
        (999, 50, 100),
        "Earn ratePercent of spendCents. Round down to whole cents once, then apply dailyCap.",
        "spendCents, ratePercent, dailyCap",
        "Math.min(dailyCap, spendCents * ratePercent / 100)",
        "value",
        "spendCents * ratePercent / 100",
        "spendCents / 100 * ratePercent",
        lambda s, r, c: min(s * r // 100, c),
    ),
    Flow(
        "Returns",
        "paid returned pending",
        (500, 400, 100),
        "Pending and completed returns both consume the refundable balance. Never return a negative amount.",
        "paid, returned, pending",
        "Math.max(0, paid - returned - pending)",
        "value",
        "paid, returned, pending",
        "paid, returned, 0",
        lambda a, b, c: max(a - (b + c), 0),
    ),
]

# Separate workflows for confirmation. Keep their labels and traces out of development decisions.
HOLDOUT = [
    Flow(
        "Parking",
        "minutes grace hourly",
        (600, 90, 300),
        "A visit no longer than grace costs zero. Otherwise every started hour of the entire stay is billed.",
        "minutes, grace, hourly",
        "minutes <= grace ? 0 : (minutes + 59) / 60 * hourly",
        "value",
        "minutes + 59",
        "minutes - grace + 59",
        lambda m, g, h: 0 if m <= g else len(range(0, m, 60)) * h,
    ),
    Flow(
        "Settlement",
        "dollars cents payoutCents",
        (400, 99, 950),
        "Return the signed net position in cents, combining whole dollars and loose cents then subtracting payoutCents. Debts are negative.",
        "dollars, cents, payoutCents",
        "100 * dollars + cents - payoutCents",
        "value",
        "return value;",
        "return Math.max(0, value);",
        lambda d, c, p: d * 100 + c - p,
    ),
    Flow(
        "Rollover",
        "minutes launchHour offset",
        (720, 23, 23),
        "Return the local 24-hour clock hour after adding minutes and offset hours to launchHour. Wrap past midnight.",
        "minutes, launchHour, offset",
        "(launchHour + minutes / 60 + offset) % 24",
        "value",
        "minutes, launchHour, offset",
        "minutes, launchHour, offset % 12",
        lambda m, h, z: (60 * (h + z) + m) // 60 % 24,
    ),
    Flow(
        "Dispatch",
        "items truckSize vans",
        (200, 15, 10),
        "Use the vans first. Each holds truckSize items. Return how many items still need transport, with no negative counts.",
        "items, truckSize, vans",
        "Math.max(0, items - truckSize * vans)",
        "value",
        "items, truckSize, vans",
        "items, truckSize, Math.min(1, vans)",
        lambda n, s, v: max(n - sum(s for _ in range(v)), 0),
    ),
    Flow(
        "Reissue",
        "quantity issued limit",
        (90, 80, 80),
        "Return the additional quantity approved under a lifetime unit limit. Already issued units count toward the limit.",
        "quantity, issued, limit",
        "Math.min(quantity, Math.max(0, limit - issued))",
        "value",
        "return value;",
        "return Math.min(quantity, limit);",
        lambda q, i, l: min(q, max(0, l - i)),
    ),
    Flow(
        "Renewal",
        "anchor now termDays",
        (350, 350, 50),
        "Renewal begins on the later of today's day number and the existing expiry day anchor. Return the new expiry day.",
        "anchor, now, termDays",
        "Math.max(anchor, now) + termDays",
        "value",
        "anchor, now, termDays",
        "anchor, Math.min(now, anchor), termDays",
        lambda a, n, t: max([a, n]) + t,
    ),
    Flow(
        "Freight",
        "cartons unitsEach loose",
        (40, 90, 90),
        "Return total individual items including loose items, even without any full cartons.",
        "cartons, unitsEach, loose",
        "cartons * unitsEach + loose",
        "value",
        "return value;",
        "return cartons == 0 ? 0 : value;",
        lambda c, u, l: sum([u] * c + [l]),
    ),
    Flow(
        "Membership",
        "count fee credit",
        (8, 999, 400),
        "Return monthly cents due. Subtract the account credit just once, never paying out surplus credit.",
        "count, fee, credit",
        "Math.max(0, count * fee - credit)",
        "value",
        "count * fee - credit",
        "count * (fee - credit)",
        lambda n, f, c: max(0, sum(f for _ in range(n)) - c),
    ),
    Flow(
        "Seating",
        "adults children freeChildren",
        (40, 40, 20),
        "Return paid seats. Only children consume the freeChildren allowance. Every adult pays.",
        "adults, children, freeChildren",
        "adults + Math.max(0, children - freeChildren)",
        "value",
        "adults + Math.max(0, children - freeChildren)",
        "Math.max(0, adults + children - freeChildren)",
        lambda a, c, f: a + c - min(c, f),
    ),
    Flow(
        "Invoice",
        "subtotal taxPercent handling",
        (3000, 25, 800),
        "Return total cents. Only subtotal is taxable. Round the percentage tax down, then add the tax-exempt handling fee.",
        "subtotal, taxPercent, handling",
        "subtotal + subtotal * taxPercent / 100",
        "value + handling",
        "subtotal * taxPercent / 100",
        "(subtotal + handling) * taxPercent / 100",
        lambda s, r, h: s * (100 + r) // 100 + h,
    ),
    Flow(
        "Meter",
        "previous current tariff",
        (999, 999, 12),
        "A three-digit counter may wrap from 999 to 000 once. Equal readings mean no use. Return the charge for the increase.",
        "previous, current, tariff",
        "((current + 1000 - previous) % 1000) * tariff",
        "value",
        "current + 1000 - previous",
        "current + 999 - previous",
        lambda p, c, t: (c - p if c >= p else 1000 - p + c) * t,
    ),
    Flow(
        "Bonus",
        "orders threshold base",
        (100, 100, 400),
        "Pay base points, plus 50 if threshold is positive and orders reached it. Zero threshold disables the promotion.",
        "orders, threshold, base",
        "base + (threshold != 0 && orders >= threshold ? 50 : 0)",
        "value",
        "threshold != 0 && orders >= threshold",
        "orders >= threshold",
        lambda o, t, b: b + 50 * int(0 < t <= o),
    ),
]


def files(flow, broken):
    n = flow.name
    limit = ", ".join(f"{k} 0..{cap}" for k, cap in zip(flow.args.split(), flow.high, strict=True))
    bodies = [
        (
            "web",
            "Endpoint",
            f"""    // Client guarantee: {flow.rule}
    // Valid inputs (inclusive): {limit}. All combinations are accepted.
    public static int submit({flow.params}) {{
        return {n}Workflow.process({flow.values});
    }}""",
        ),
        (
            "orders",
            "Workflow",
            f"""    public static int process({flow.params}) {{
        int value = {n}Bridge.quote({flow.values});
        return {flow.output};
    }}""",
        ),
        (
            "gateway",
            "Bridge",
            f"""    public static int quote({flow.params}) {{
        return {n}Policy.compute({flow.transport});
    }}""",
        ),
        (
            "accounting",
            "Policy",
            f"""    public static int compute({flow.params}) {{
        return {flow.policy};
    }}""",
        ),
    ]
    result = {}
    for module, role, body in bodies:
        path = f"{module}/src/main/java/shop/{n}{role}.java"
        result[path] = "package shop;\n\npublic final class " + n + role + " {\n" + body + "\n}\n"
    if broken:
        # Restrict the replacement to one expression, even when argument names repeat.
        if flow.operation == flow.values:
            path = next(p for p in result if p.endswith("Bridge.java"))
        else:
            path = next(p for p in result if flow.operation in result[p])
        result[path] = result[path].replace(flow.operation, flow.replacement, 1)
    return result


def distractors(root, count):
    """Unrelated services exercise navigation and repeated, overloaded business vocabulary."""
    for i in range(count):
        kind = (
            "Catalog",
            "Acquisition",
            "Fulfillment",
            "Billing",
            "Support",
            "Inventory",
            "Price",
            "Return",
        )[i % 8]
        cls = f"{kind}Partition{i // 8}"
        path = root / f"region-{i % 32:02}/src/main/java/region/{cls}.java"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"""package region;

public final class {cls} {{
    private static final int QUOTA = {1 + i % 71};

    public int process(int units, int reserved, int weight) {{
        if (units <= reserved) return 0;
        int ready = available(units, reserved);
        return quote(ready, weight);
    }}

    public int available(int units, int reserved) {{
        return Math.min(QUOTA, Math.max(0, units - reserved));
    }}

    public int quote(int quantity, int fee) {{
        int total = quantity * fee;
        return total + (quantity > {2 + i % 8} ? {i % 100} : 0);
    }}
}}
""")


def build(root, flow, broken):
    prod = files(flow, broken)
    for path, src in prod.items():
        out = root / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(src)
    return prod


def compile_case(work, flow, prod):
    """Compile only lab-authored Java. The model supplies no code or command strings."""
    out = work / "oracle"
    out.mkdir()
    runner = out / "Observe.java"
    runner.write_text(f"""package shop;
public class Observe {{
  public static void main(String[] args) {{
    var in = new java.util.Scanner(System.in);
    while (in.hasNextInt()) System.out.println({flow.name}Endpoint.submit(in.nextInt(),in.nextInt(),in.nextInt()));
  }}
}}
""")
    subprocess.run(
        ["javac", "-proc:none", "-d", str(out), str(runner), *[str(work / "src" / p) for p in prod]],
        check=True,
        capture_output=True,
        timeout=25,
    )
    return out


def observe(out, inputs):
    stream = "".join(" ".join(map(str, x)) + "\n" for x in inputs)
    proc = subprocess.run(
        ["java", "-cp", str(out), "shop.Observe"],
        input=stream,
        text=True,
        capture_output=True,
        check=True,
        timeout=8,
    )
    values = [int(v) for v in proc.stdout.splitlines()]
    assert len(values) == len(inputs)
    return values


def verify(out, flow, broken):
    rnd = random.Random(321)
    points = list(itertools.product(*[(0, 1, h // 2, h - 1, h) for h in flow.high]))
    points.extend([rnd.randint(0, h) for h in flow.high] for _ in range(64))
    outputs = observe(out, points)
    diffs = sum(y != flow.expected(*x) for x, y in zip(points, outputs, strict=True))
    if bool(diffs) != broken:
        raise ValueError("Fixture verification failed: " + flow.name)
    return diffs


def fingerprint(prod):
    return hashlib.sha256("".join(k + "\0" + v for k, v in sorted(prod.items())).encode()).hexdigest()
