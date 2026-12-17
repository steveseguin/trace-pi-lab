"""Order events benchmark. Related variations on one workflow, not independent projects."""

import itertools
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import cases

SOURCE = Path(__file__).resolve().parents[1] / "fixtures" / "checkout"


@dataclass(frozen=True)
class Journey:
    name: str
    file: str
    expression: str
    faulty: str
    equivalent: str

    high = (9, 500, 31)
    valid = cases.Flow.valid

    @staticmethod
    def expected(units, price, flags):
        if units == 0 or flags & 1:
            return 0
        retained = units - int(bool(flags & 2))
        return retained * price + 35 * int(units * price < 500)


JOURNEYS = [
    Journey(
        "Replay",
        "AccountView",
        "String key = change.id();",
        "String key = notification.deliveryId();",
        "String key = change.order() + change.id();",
    ),
    Journey(
        "Reorder",
        "AccountView",
        "before + change.cents()",
        "Math.max(0, before + change.cents())",
        "Math.addExact(before, change.cents())",
    ),
    Journey(
        "LegacyType",
        "PostingCodec",
        '"CREDIT".equals(map.get("type"))',
        '"REFUND".equals(map.get("type"))',
        'map.get("type").equals("CREDIT")',
    ),
    Journey(
        "LegacyField",
        "PostingCodec",
        'map.getOrDefault("amount", "0")',
        'map.getOrDefault("amountCents", "0")',
        'map.get("amount")',
    ),
    Journey("Waiver", "BillingService", "goods >= FREE_FROM", "goods > FREE_FROM", "FREE_FROM <= goods"),
    Journey(
        "Cancellation",
        "ReturnService",
        '"void", invoice.total()',
        '"void", invoice.goods()',
        '"void", invoice.goods() + invoice.delivery()',
    ),
    Journey(
        "Partial",
        "ReturnService",
        '"return", order.price()',
        '"return", order.goods()',
        '"return", order.goods() / order.units()',
    ),
    Journey("EmptyCart", "Order", "units == 0", "units < 0", "units <= 0"),
    Journey(
        "Precedence",
        "CheckoutWorkflow",
        "if (options.cancelled())",
        "if (options.cancelled() && !options.returned())",
        "if (options.cancelled() == true)",
    ),
    Journey(
        "Identity",
        "ReturnService",
        'order.number() + "/" + reason',
        'order.number() + "/sale"',
        'reason + "/" + order.number()',
    ),
]


def files(journey, broken):
    sources = {}
    for f in sorted(SOURCE.glob("*/*.java")):
        path = f"{f.parent.name}/src/main/java/shop/{f.name}"
        text = f.read_text()
        if f.stem == journey.file:
            if text.count(journey.expression) != 1:
                raise ValueError(f"Wrong mutation target for {journey.name}")
            text = text.replace(journey.expression, journey.faulty if broken else journey.equivalent)
        sources[path] = text
    if sum(p.endswith("/" + journey.file + ".java") for p in sources) != 1:
        raise ValueError("Missing or ambiguous file")
    return sources


def build(src, journey, broken):
    prod = files(journey, broken)
    for path, text in prod.items():
        (src / path).parent.mkdir(parents=True, exist_ok=True)
        (src / path).write_text(text)
    return prod


def compile_case(work, prod):
    # All variants expose the same public class regardless of the label in the schedule.
    class Entry:
        name = "Checkout"

    return cases.compile_case(work, Entry, prod)


def exhaustive(out, journey):
    """Enumerate all 160,320 legal inputs. Run only our fixed Java program."""
    enumerate_java = out / "Enumerate.java"
    enumerate_java.write_text("""package shop;
public class Enumerate {
  public static void main(String[] args) throws java.io.IOException {
    var values = new java.io.DataOutputStream(new java.io.BufferedOutputStream(System.out));
    for (int u=0; u<=9; u++)
      for (int p=0; p<=500; p++)
        for (int f=0; f<=31; f++)
          values.writeInt(CheckoutEndpoint.submit(u, p, f));
    values.flush();
  }
}
""")
    subprocess.run(
        ["javac", "-proc:none", "-cp", str(out), "-d", str(out), str(enumerate_java)],
        timeout=20,
        check=True,
        capture_output=True,
    )
    data = subprocess.run(
        ["java", "-Xmx128m", "-cp", str(out), "shop.Enumerate"],
        timeout=30,
        check=True,
        capture_output=True,
    ).stdout
    if len(data) != 160320 * 4:
        raise ValueError("Incorrect enumeration size")
    domain = itertools.product(*(range(h + 1) for h in journey.high))
    return sum(
        int.from_bytes(data[4 * i : 4 * i + 4], "big", signed=True) != journey.expected(*xs)
        for i, xs in enumerate(domain)
    )


def main():
    print("case,broken,disagreements,combinations,digest")
    for journey in JOURNEYS:
        for broken in (False, True):
            with tempfile.TemporaryDirectory() as d:
                work = Path(d)
                prod = build(work / "src", journey, broken)
                oracle = compile_case(work, prod)
                cases.verify(oracle, journey, broken)
                disagreements = exhaustive(oracle, journey)
                if bool(disagreements) != broken:
                    raise ValueError(f"Invalid fixture {journey.name}")
                print(
                    journey.name,
                    int(broken),
                    disagreements,
                    160320,
                    cases.fingerprint(prod),
                    sep=",",
                    flush=True,
                )


if __name__ == "__main__":
    main()
