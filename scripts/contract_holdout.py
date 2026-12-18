"""Paired cross-repository Java workflows. Only the three source files are model inputs.

The handwritten outcomes and the JVM driver live outside the reviewed inventory.
Each service exposes only the methods needed for one concrete transaction. The two
variants share their entry point and differ at exactly one downstream operation.
"""

import hashlib
import json
import subprocess
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Workflow:
    name: str
    services: tuple[str, str, str]
    contract: str
    caller: str
    middle: str
    receiver: str
    alternatives: tuple[str, str]
    expected: str
    other: str


WORKFLOWS = (
    Workflow(
        "retry",
        ("Dispatch", "Delivery", "Receipts"),
        "Return accepted parcel IDs in order, comma separated. Redelivery of the same event must not add a second parcel.",
        """return Delivery.receive("evt42", "box7", 2);""",
        """public static String receive(String event, String parcel, int attempts) {
    Map<String,String> inbox = new LinkedHashMap<>();
    for (int i = 0; i < attempts; i++) {
        Receipts.record(inbox, @, parcel);
    }
    return String.join(",", inbox.values());
}""",
        """public static void record(Map<String,String> inbox, String key, String value) {
    inbox.putIfAbsent(key, value);
}""",
        ("event", 'event + ":" + i'),
        "box7",
        "box7,box7",
    ),
    Workflow(
        "updates",
        ("Tracking", "Replication", "Projection"),
        "The tracking page shows the state from the greatest event revision, irrespective of arrival order.",
        """return Replication.project(List.of("9:shipped", "11:received", "10:transit"));""",
        """public static String project(List<String> events) {
    Map<Integer,String> states = new LinkedHashMap<>();
    for (String event : events) {
        String[] fields = event.split(":", 2);
        states.put(Integer.valueOf(fields[0]), fields[1]);
    }
    return Projection.current(states);
}""",
        """public static String current(Map<Integer,String> states) {
    int revision = @;
    return states.get(revision);
}""",
        (
            "Collections.max(states.keySet())",
            "new ArrayList<>(states.keySet()).get(states.size() - 1)",
        ),
        "received",
        "transit",
    ),
    Workflow(
        "calendar",
        ("Rosters", "Rotations", "Schedule"),
        "Return the next daily shift start as a UTC instant. Each shift starts at the same local wall time in New York.",
        """return Rotations.next("2025-03-08T09:00", "America/New_York");""",
        """public static String next(String start, String zone) {
    ZonedDateTime local = LocalDateTime.parse(start).atZone(ZoneId.of(zone));
    return Schedule.utc(@);
}""",
        """public static String utc(ZonedDateTime start) {
    return start.toInstant().toString();
}""",
        ("local.plusDays(1)", "local.plusHours(24)"),
        "2025-03-09T13:00:00Z",
        "2025-03-09T14:00:00Z",
    ),
    Workflow(
        "preferences",
        ("Portal", "Patches", "Settings"),
        "Return the display language after applying this patch. An omitted field preserves the saved choice.",
        """return Patches.apply("fr", Map.of("theme", "night"));""",
        """public static String apply(String saved, Map<String,String> patch) {
    String value = @;
    return Settings.merge(saved, value);
}""",
        """public static String merge(String oldValue, String language) {
    if (language == null) return oldValue;
    return language.isEmpty() ? "auto" : language;
}""",
        ('patch.get("language")', 'patch.getOrDefault("language", "")'),
        "fr",
        "auto",
    ),
    Workflow(
        "paging",
        ("Catalog", "Pages", "Warehouse"),
        "The continuation cursor names the last item already delivered. Return the next two IDs in ascending order joined by commas.",
        """return Pages.fetch("B", 2);""",
        """public static String fetch(String cursor, int limit) {
    NavigableSet<String> all = new TreeSet<>(List.of("B","D","A","C"));
    return Warehouse.slice(all.tailSet(cursor, @), limit);
}""",
        """public static String slice(Collection<String> ids, int limit) {
    return String.join(",", ids.stream().limit(limit).toList());
}""",
        ("false", "true"),
        "C,D",
        "B,C",
    ),
    Workflow(
        "aliasing",
        ("Packing", "Outbox", "Manifest"),
        "Return the queued shipment contents joined by commas. Each published shipment keeps a snapshot of its contents.",
        """return Outbox.publish("pen", "pad");""",
        """public static String publish(String first, String second) {
    List<List<String>> queued = new ArrayList<>();
    List<String> staging = new ArrayList<>(List.of(first, second));
    Manifest.queue(queued, staging);
    staging.clear();
    staging.add("tape");
    return String.join(",", queued.get(0));
}""",
        """public static void queue(List<List<String>> jobs, List<String> items) {
    jobs.add(@);
}""",
        ("List.copyOf(items)", "items"),
        "pen,pad",
        "tape",
    ),
    Workflow(
        "identity",
        ("Partners", "Directory", "Accounts"),
        "Return the account name for the supplied partner code. Codes are exact text identifiers, including leading zeroes.",
        """return Directory.resolve("007");""",
        """public static String resolve(String code) {
    return Accounts.lookup(@);
}""",
        """public static String lookup(String key) {
    Map<String,String> partners = Map.of("7", "North", "007", "South");
    return partners.getOrDefault(key, "unknown");
}""",
        ("code", "Integer.toString(Integer.parseInt(code))"),
        "South",
        "North",
    ),
    Workflow(
        "delimiter",
        ("Exchange", "Records", "Importer"),
        "Return the import status. All three columns are required, but an empty nickname in the final column is valid.",
        """return Records.accept("11|River|");""",
        r"""public static String accept(String row) {
    String[] values = row.split("\\|", @);
    return Importer.validate(values);
}""",
        """public static String validate(String[] fields) {
    if (fields.length != 3) return "shape";
    return fields[0].isEmpty() || fields[1].isEmpty() ? "missing" : "ok";
}""",
        ("-1", "0"),
        "ok",
        "shape",
    ),
    Workflow(
        "order",
        ("Reservations", "Waitlist", "Tickets"),
        "Return the next guest. Lower priority numbers go first and tied guests keep arrival order.",
        """return Waitlist.next(List.of("Zoe", "Ana", "Ray"), Map.of("Zoe", 1, "Ana", 1, "Ray", 2));""",
        """public static String next(List<String> arrivals, Map<String,Integer> ranks) {
    List<String> queue = new ArrayList<>(arrivals);
    Tickets.sort(queue, ranks);
    return queue.get(0);
}""",
        """public static void sort(List<String> queue, Map<String,Integer> ranks) {
    Comparator<String> byTier = Comparator.comparingInt(ranks::get);
    queue.sort(@);
}""",
        ("byTier", "byTier.thenComparing(Comparator.naturalOrder())"),
        "Zoe",
        "Ana",
    ),
    Workflow(
        "quantity",
        ("Pricing", "Rates", "Offers"),
        "Return the offer label for the submitted quantity. Quantity equality ignores trailing decimal zeros.",
        """return Rates.quote("2.00");""",
        """public static String quote(String text) {
    BigDecimal requested = new BigDecimal(text);
    return Offers.label(requested, new BigDecimal("2.0"));
}""",
        """public static String label(BigDecimal amount, BigDecimal threshold) {
    return @ ? "bundle" : "standard";
}""",
        ("amount.compareTo(threshold) == 0", "amount.equals(threshold)"),
        "bundle",
        "standard",
    ),
    Workflow(
        "fallback",
        ("Inventory", "Sync", "Shelves"),
        "Return the count of stocked items after a successful full refresh. The latest snapshot replaces the whole cache.",
        """return Sync.refresh(List.of("ink","paper"), List.of());""",
        """public static String refresh(List<String> cache, List<String> received) {
    Optional<List<String>> update = @;
    return Shelves.size(cache, update);
}""",
        """public static String size(List<String> cache, Optional<List<String>> update) {
    return Integer.toString(update.orElse(cache).size());
}""",
        (
            "Optional.of(received)",
            "Optional.of(received).filter(rows -> !rows.isEmpty())",
        ),
        "0",
        "2",
    ),
    Workflow(
        "units",
        ("Notifications", "Preview", "Meter"),
        "Return whether this label fits the preview. The quota counts Unicode code points, with the limit itself allowed.",
        """return Preview.check("A🚲B", 3);""",
        """public static String check(String label, int quota) {
    return Meter.status(@, quota);
}""",
        """public static String status(int size, int cap) {
    return size > cap ? "long" : "fits";
}""",
        ("label.codePointCount(0, label.length())", "label.length()"),
        "fits",
        "long",
    ),
    Workflow(
        "retention",
        ("Benefits", "Eligibility", "Coverage"),
        "Return plan status at the requested date. The paid-through date is the final day with coverage.",
        """return Eligibility.status("2028-02-29", "2028-02-29");""",
        """public static String status(String date, String paidThrough) {
    LocalDate last = LocalDate.parse(paidThrough);
    return Coverage.classify(LocalDate.parse(date), @);
}""",
        """public static String classify(LocalDate date, LocalDate until) {
    return date.isBefore(until) ? "active" : "expired";
}""",
        ("last.plusDays(1)", "last"),
        "active",
        "expired",
    ),
    Workflow(
        "nested",
        ("Orders", "Grouping", "Fulfillment"),
        "Return the total pieces ordered. Separate lines for the same SKU contribute all their pieces.",
        """return Grouping.combine(List.of("staples", "clips", "staples"), List.of(3, 1, 2));""",
        """public static String combine(List<String> items, List<Integer> units) {
    Map<String,Integer> lines = new HashMap<>();
    for (int i = 0; i < items.size(); i++) {
        lines.merge(items.get(i), units.get(i), @);
    }
    return Fulfillment.total(lines);
}""",
        """public static String total(Map<String,Integer> lines) {
    int units = 0;
    for (int count : lines.values()) units += count;
    return Integer.toString(units);
}""",
        ("Integer::sum", "(first, next) -> next"),
        "6",
        "3",
    ),
    Workflow(
        "locale",
        ("Products", "Indexing", "Registry"),
        "Return the warehouse location. Product codes use language-independent uppercase keys on all client locales.",
        """return Indexing.find("indigo", Locale.forLanguageTag("tr-TR"));""",
        """public static String find(String label, Locale displayLocale) {
    String key = label.toUpperCase(@);
    return Registry.search(key);
}""",
        """public static String search(String key) {
    return Map.of("INDIGO", "aisle3").getOrDefault(key, "unknown");
}""",
        ("Locale.ROOT", "displayLocale"),
        "aisle3",
        "unknown",
    ),
    Workflow(
        "transactions",
        ("Checkout", "Settlement", "Ledger"),
        "Return the payment state and available credit joined by a colon. A declined payment leaves credit unchanged.",
        """return Settlement.charge(20, 30);""",
        """public static String charge(int credit, int cost) {
    int[] balance = {credit};
    String state = Ledger.debit(balance, cost);
    return state + ":" + balance[0];
}""",
        """public static String debit(int[] balance, int cost) {
    int next = balance[0] - cost;
    if (next < 0) {
        @
        return "declined";
    }
    balance[0] = next;
    return "paid";
}""",
        ("", "balance[0] = next;"),
        "declined:20",
        "declined:-10",
    ),
)


def _files(w, broken):
    files = {}
    caller = f"""// {w.contract}
public static String submit() {{
    {w.caller}
}}"""
    for i, (name, body) in enumerate(
        zip(w.services, (caller, w.middle, w.receiver), strict=True)
    ):
        package = name.lower()
        imports = []
        if i < 2:
            target = w.services[i + 1]
            imports.append(f"import {target.lower()}.{target};")
        if any(x in body for x in ("ZonedDateTime", "LocalDate", "ZoneId")):
            imports.append("import java.time.*;")
        if "BigDecimal" in body:
            imports.append("import java.math.BigDecimal;")
        if any(
            token in body
            for token in (
                "Map",
                "List",
                "Set",
                "Locale",
                "Collection",
                "Optional",
                "Comparator",
            )
        ):
            imports.append("import java.util.*;")
        body = "\n".join(
            line.rstrip()
            for line in body.replace("@", w.alternatives[int(broken)]).splitlines()
            if line.strip()
        )
        path = f"{package}/src/main/java/{package}/{name}.java"
        files[path] = (
            f"package {package};\n"
            + "\n".join(imports)
            + f"\n\npublic final class {name} {{\n"
            + textwrap.indent(body, "    ")
            + "\n}\n"
        )
    return files


def cases():
    for w in WORKFLOWS:
        for broken in (False, True):
            files = _files(w, broken)
            entry = next(iter(files))
            line = next(
                i
                for i, l in enumerate(files[entry].splitlines(), 1)
                if "String submit()" in l
            )
            yield {
                "name": w.name,
                "broken": broken,
                "files": files,
                "entry": entry,
                "line": line,
                "contract": w.contract,
                "expected": w.expected,
                "actual": w.other if broken else w.expected,
            }


def verify():
    """Only compile the fixtures defined above. Keep oracles and the driver out of prompts."""
    records = []
    for broken in (False, True):
        group = [row for row in cases() if row["broken"] == broken]
        with tempfile.TemporaryDirectory() as work:
            files = []
            calls = []
            for row in group:
                for path, body in row["files"].items():
                    file = Path(work) / path
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text(body, encoding="utf-8")
                    files.append(path)
                cls = Path(row["entry"]).stem
                calls.append(f"System.out.println({cls.lower()}.{cls}.submit());")
            driver = (
                "class Transactions { public static void main(String[] args) {\n"
                + "\n".join(calls)
                + "\n}}"
            )
            (Path(work) / "Transactions.java").write_text(driver)
            subprocess.run(
                [
                    "javac",
                    "-proc:none",
                    "-encoding",
                    "UTF-8",
                    "--release",
                    "17",
                    "-d",
                    ".",
                    *files,
                    "Transactions.java",
                ],
                cwd=work,
                timeout=60,
                check=True,
            )
            output = subprocess.check_output(
                ["java", "-cp", ".", "Transactions"], cwd=work, text=True, timeout=30
            ).splitlines()
            for row, observed in zip(group, output, strict=True):
                if observed != row["actual"] or (observed != row["expected"]) != broken:
                    raise AssertionError(
                        (row["name"], broken, row["expected"], row["actual"], observed)
                    )
                digest = hashlib.sha256(
                    json.dumps(row["files"], sort_keys=True).encode()
                ).hexdigest()
                records.append(
                    {
                        "name": row["name"],
                        "broken": broken,
                        "expected": row["expected"],
                        "actual": observed,
                        "sources": digest,
                    }
                )
    return records


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
