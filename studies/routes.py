"""Original functional contracts across dynamically registered Java services."""

from collections.abc import Callable
from dataclasses import dataclass

from lab import cases


@dataclass(frozen=True)
class Route:
    name: str
    args: str
    high: tuple[int, int, int]
    contract: str
    calculation: str
    site: str
    original: str
    replacement: str
    expected: Callable

    valid = cases.Flow.valid


ROUTES = [
    Route(
        "GiftWrap",
        "bundles itemsPerBundle costPerItem",
        (40, 30, 250),
        "Return wrapping cost in cents. Wrap every item in each bundle at the same unit cost.",
        "bundles * itemsPerBundle * costPerItem",
        "sender",
        '"itemsPerBundle", itemsPerBundle',
        '"itemCount", itemsPerBundle',
        lambda b, i, c: sum(i * c for _ in range(b)),
    ),
    Route(
        "FirstMonth",
        "months monthlyFee waiver",
        (30, 300, 500),
        "Charge each month in cents. Apply a one-time waiver only to the first month, never below zero. No months cost zero.",
        "months == 0 ? 0 : months * monthlyFee - Math.min(waiver, monthlyFee)",
        "receiver",
        '"waiver"',
        '"welcomeWaiver"',
        lambda n, f, w: sum(max(0, f - w) if i == 0 else f for i in range(n)),
    ),
    Route(
        "Surcharge",
        "fareCents surchargeBps minimumCents",
        (900, 800, 200),
        "Return the surcharge alone. Round fare times the basis point rate down to cents and enforce the minimum. 10000 basis points is 100 percent.",
        "Math.max(minimumCents, fareCents * surchargeBps / 10000)",
        "sender",
        '"surchargeBps", surchargeBps',
        '"surchargeBps", surchargeBps / 100',
        lambda n, b, m: max(m, (n * b) // 10000),
    ),
    Route(
        "Badge",
        "visits needed bonus",
        (80, 50, 200),
        "Award bonus points for every full block of needed visits. A zero block size switches off awards.",
        "needed == 0 ? 0 : visits / needed * bonus",
        "logic",
        "visits / needed * bonus",
        "visits * bonus / needed",
        lambda v, n, b: sum(b for _ in range(n, v + 1, n)) if n else 0,
    ),
    Route(
        "Capacity",
        "seats occupied groupSize",
        (200, 200, 60),
        "Return how many more complete groups of groupSize fit. No space or zero-sized groups give zero.",
        "groupSize == 0 ? 0 : Math.max(0, seats - occupied) / groupSize",
        "receiver",
        '"occupied"',
        '"reserved"',
        lambda s, o, g: len(range(o + g, s + 1, g)) if g else 0,
    ),
    Route(
        "Share",
        "gross expenses partners",
        (500, 400, 12),
        "Return a single partner's cut of positive profit in cents, rounded down. Zero partners or a loss pays zero.",
        "partners == 0 ? 0 : Math.max(0,gross - expenses) / partners",
        "sender",
        '"expenses", expenses',
        '"expenses", gross',
        lambda g, e, n: (g - e) // n if g > e and n else 0,
    ),
    Route(
        "Transit",
        "zones dailyPass balance",
        (60, 1, 500),
        "Each zone normally costs 25 cents. A dailyPass value of 1 makes travel free. Return the remaining balance, with a floor of zero.",
        "dailyPass == 1 ? balance : Math.max(0, balance - zones * 25)",
        "logic",
        "dailyPass == 1",
        "dailyPass != 1",
        lambda z, p, b: b - min(b, (1 - p) * z * 25),
    ),
    Route(
        "Cooldown",
        "last now gap",
        (360, 360, 90),
        "Return seconds still to wait. Requests are allowed at or after last plus gap. Earlier clocks must wait through the entire difference.",
        "Math.max(0,last + gap - now)",
        "logic",
        "last + gap - now",
        "gap - Math.abs(now - last)",
        lambda l, n, g: len(range(n, l + g)),
    ),
    Route(
        "Stacking",
        "boxes layerSize maxLayers",
        (100, 20, 20),
        "Stack as many boxes as possible in at most maxLayers layers of layerSize. Return the number of unstacked boxes.",
        "Math.max(0,boxes - layerSize * maxLayers)",
        "sender",
        '"maxLayers", maxLayers',
        '"maxLayer", maxLayers',
        lambda b, s, l: b - min(b, sum(s for _ in range(l))),
    ),
    Route(
        "Overnight",
        "startHour endHour nightlyFee",
        (23, 23, 300),
        "Return one nightlyFee if the stay crosses midnight. Equal hours mean a full day and include one midnight. Otherwise return zero.",
        "endHour <= startHour ? nightlyFee : 0",
        "logic",
        "endHour <= startHour",
        "endHour < startHour",
        lambda s, e, f: 0 if s < e else f,
    ),
    Route(
        "BulkDiscount",
        "quantity price breakAt",
        (90, 400, 40),
        "A 10 percent discount applies only to items beyond breakAt. Return discount cents rounded down once on eligible items together.",
        "Math.max(0, quantity - breakAt) * price / 10",
        "receiver",
        '"breakAt"',
        '"discountThreshold"',
        lambda q, p, b: sum(p for _ in range(b, q)) // 10,
    ),
    Route(
        "PackageWeight",
        "pieces gramsPerPiece tareGrams",
        (50, 250, 500),
        "Return shipping weight in grams. For a nonempty shipment add one tare weight. A shipment without pieces weighs zero.",
        "pieces == 0 ? 0 : pieces * gramsPerPiece + tareGrams",
        "logic",
        "pieces == 0 ? 0 : pieces * gramsPerPiece + tareGrams",
        "pieces * (gramsPerPiece + tareGrams)",
        lambda n, g, t: sum(g for _ in range(n)) + (t if n else 0),
    ),
    Route(
        "Waterfall",
        "owed firstPayment secondPayment",
        (1000, 500, 500),
        "Apply the first payment then the second. Return only the part of the second payment that could not be used.",
        "Math.max(0, secondPayment - Math.max(0, owed - firstPayment))",
        "sender",
        '"firstPayment", firstPayment',
        '"firstPayment", secondPayment',
        lambda o, a, b: b - min(b, max(o - a, 0)),
    ),
    Route(
        "Counter",
        "completed target reward",
        (100, 90, 500),
        "Return reward if completed reaches the target exactly or exceeds it. A target of zero is already achieved.",
        "completed >= target ? reward : 0",
        "logic",
        "completed >= target",
        "completed > target",
        lambda c, t, r: r if t - c <= 0 else 0,
    ),
    Route(
        "Dividends",
        "pot members heldBack",
        (800, 30, 500),
        "Reserve up to heldBack cents of the pot, then share the remainder equally among members. Return only the leftover indivisible cents. With no members the whole unreserved amount is left over.",
        "members == 0 ? available : available % members",
        "receiver",
        '"heldBack"',
        '"reserveCents"',
        lambda p, m, h: divmod(max(0, p - h), m)[1] if m else max(0, p - h),
    ),
    Route(
        "Kilometres",
        "metres freeMetres costPerKm",
        (4000, 1500, 200),
        "Return travel cents. Subtract freeMetres before charging for each full kilometre beyond the allowance. One kilometre is 1000 metres.",
        "Math.max(0,metres - freeMetres) / 1000 * costPerKm",
        "sender",
        '"freeMetres", freeMetres',
        '"freeMetres", freeMetres / 1000',
        lambda m, f, c: len(range(f + 1000, m + 1, 1000)) * c,
    ),
]


TRANSPORT = """package shop;

import java.util.Map;
import java.util.ServiceLoader;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;

public final class Http {
    @Retention(RetentionPolicy.RUNTIME)
    public @interface PostMapping { String value(); }
    public interface Controller {
        int handle(Map<String,Integer> body);
    }

    // Each registered handler receives the exact request map. No field renaming.
    public static int post(String path, Map<String,Integer> body) {
        for (Controller candidate : ServiceLoader.load(Controller.class)) {
            try {
                var method = candidate.getClass().getMethod("handle", Map.class);
                if (path.equals(method.getAnnotation(PostMapping.class).value())) {
                    return candidate.handle(body);
                }
            } catch (NoSuchMethodException e) {
                throw new IllegalStateException(e);
            }
        }
        throw new IllegalArgumentException(path);
    }
}
"""


def path(module, cls):
    return f"{module}/src/main/java/shop/{cls}.java"


def controller(cls, url, bindings, logic):
    return f"""package shop;

import java.util.Map;

public final class {cls} implements Http.Controller {{
    @Http.PostMapping("{url}")
    public int handle(Map<String,Integer> body) {{
{bindings}
        return {logic};
    }}
}}
"""


def files(flow, broken):
    keys = flow.args.split()
    params = ", ".join("int " + k for k in keys)
    values = ", ".join(keys)
    ranges = ", ".join(f"{k} 0..{n}" for k, n in zip(keys, flow.high, strict=True))
    route = "/api/v2/" + flow.name.lower() + "/estimate"
    fields = ", ".join(f'"{k}", {k}' for k in keys)
    bindings = "\n".join(f'        int {k} = body.getOrDefault("{k}", 0);' for k in keys)
    if flow.name == "Dividends":
        bindings += "\n        int available = Math.max(0, pot - heldBack);"
    logic = flow.calculation
    if broken:

        def change(source):
            if source.count(flow.original) != 1:
                raise ValueError(flow.name)
            return source.replace(flow.original, flow.replacement)

        if flow.site == "sender":
            fields = change(fields)
        elif flow.site == "receiver":
            bindings = change(bindings)
        elif flow.site == "logic":
            logic = change(logic)
        else:
            raise ValueError("Unknown site")
    n = flow.name
    prod = {
        path("frontend", n + "Endpoint"): f"""package shop;

public final class {n}Endpoint {{
    // Guarantee: {flow.contract}
    // Valid integer inputs: {ranges}. All combinations are legal.
    public static int submit({params}) {{
        return {n}Workflow.process({values});
    }}
}}
""",
        path("order-service", n + "Workflow"): f"""package shop;

import java.util.Map;

public final class {n}Workflow {{
    public static int process({params}) {{
        var payload = Map.of({fields});
        return Http.post("{route}", payload);
    }}
}}
""",
        path("transport", "Http"): TRANSPORT,
        path("valuation-service", "EstimateController"): controller(
            "EstimateController", route, bindings, logic
        ),
    }
    for i in range(24):
        cls = f"Region{i:02}Controller"
        prod[path(f"branch-{i:02}", cls)] = controller(
            cls,
            f"/api/v2/region{i:02}/estimate",
            '        int count = body.getOrDefault("quantity", 0);\n        int rate = body.getOrDefault("price", 0);',
            f"Math.max(0, count - {i}) * rate",
        )
    return prod


def build(src, flow, broken):
    prod = files(flow, broken)
    for key, body in prod.items():
        p = src / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
    return prod


def compile_case(work, flow, prod):
    oracle = cases.compile_case(work, flow, prod)
    registry = oracle / "META-INF/services/shop.Http$Controller"
    registry.parent.mkdir(parents=True)
    registry.write_text(
        "shop.EstimateController\n" + "".join(f"shop.Region{i:02}Controller\n" for i in range(24))
    )
    return oracle


# Workflows whose two versions were both absent from the 18 attempted rows in routes01.
# Freeze before pacing changes. Tests verify that this list is exactly the unused set.
UNUSED = {
    "Capacity",
    "Cooldown",
    "Counter",
    "Dividends",
    "FirstMonth",
    "Kilometres",
    "Overnight",
    "Stacking",
}
PACED = [f for f in ROUTES if f.name in UNUSED]

# Fixed at paced01's rate breaker. Include every attempted packet regardless of outcome.
PRIOR_PACKETS = {("Dividends", False), ("Dividends", True), ("Overnight", True), ("FirstMonth", True)}
