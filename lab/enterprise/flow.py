"""Conservative static handoff clues. No application code or expressions are executed."""

import json
import re

# Relative scale within each dimension. Never equate mass, money or duration.
SCALES = {
    "second": ("time", 1000),
    "millisecond": ("time", 1),
    "minute": ("time", 60000),
    "cent": ("money", 1),
    "dollar": ("money", 100),
    "gram": ("mass", 1),
    "kilogram": ("mass", 1000),
    "byte": ("data", 1),
    "kibibyte": ("data", 1024),
}
ALIAS = {
    "ms": "millisecond",
    "millis": "millisecond",
    "kg": "kilogram",
    "kib": "kibibyte",
}


def unit(name):
    word = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).split("_")[-1].lower()
    word = ALIAS.get(word, word.removesuffix("s"))
    return word if word in SCALES else None


def signal(arg, parameters, receiver=False):
    """Only direct, single identifiers. A computed expression needs review in context."""
    if not arg or not re.fullmatch(r"[A-Za-z_]\w*", arg):
        return None
    found = {}
    if u := unit(arg):
        found["unit"] = u
    if arg == "null" and not receiver:
        found["null"] = "literal"
    elif (
        re.search(r"@(?:[\w.]+\.)?(Nullable|CheckForNull)\b", parameters)
        and not receiver
    ):
        found["null"] = "possible"
    elif (
        re.search(r"@(?:[\w.]+\.)?(NotNull|NonNull|Nonnull)\b", parameters) and receiver
    ):
        found["null"] = "forbidden"
    return json.dumps(found, sort_keys=True) if found else None


def parameter(params):
    if "," in params:
        return None
    m = re.search(r"\b([A-Za-z_]\w*)\s*\)$", params)
    return m[1] if m else None


def argument(text, method, params):
    # Do not assign one overload's argument to another call of the same name.
    calls = list(re.finditer(r"\b" + re.escape(method) + r"\s*\(", text))
    if len(calls) != 1:
        return None
    match = re.match(r"\s*([A-Za-z_]\w*)\s*\)", text[calls[0].end() :])
    if not match:
        return None
    arg = match[1]
    contract = params if parameter(params) == arg else ""
    if contract and re.search(
        r"\b"
        + re.escape(arg)
        + r"\s*!=\s*null|\b"
        + re.escape(arg)
        + r"\s*==\s*null|requireNonNull\s*\(\s*"
        + re.escape(arg)
        + r"\b",
        text[: calls[0].start()],
    ):
        contract = ""
    return signal(arg, contract)


def channel_signal(name, side, body):
    # E.g. publish("weight", grams) -> subscribe("weight", n => takeKilograms(n)).
    lit = r"""["']""" + re.escape(name) + r"""["']"""
    if side == "send":
        args = re.findall(
            r"\b(?:emit|send|publish)\s*\(\s*" + lit + r"\s*,\s*(\w+)\s*\)", body
        )
        return signal(args[0], "") if len(args) == 1 else None
    found = re.findall(
        r"\b(?:subscribe|on)\s*\(\s*"
        + lit
        + r"\s*,\s*\(?(\w+)\)?\s*(?:=>|->)\s*(?:\w+\.)*(\w+)\(\s*\1\s*\)",
        body,
    )
    return signal(found[0][1], "", True) if len(found) == 1 else None


def compare(left, right):
    if not left or not right:
        return None
    a, b = json.loads(left), json.loads(right)
    hints = []
    src, dst = a.get("unit"), b.get("unit")
    if src and dst and src != dst and SCALES[src][0] == SCALES[dst][0]:
        # Give the agent an exactly representable example in both units.
        common = max(SCALES[src][1], SCALES[dst][1])
        sent, expected = common // SCALES[src][1], common // SCALES[dst][1]
        hints.append(
            f"If names reflect units, {sent} {src} should become {expected} {dst}. Check for an adapter, rounding or a different contract."
        )
    if a.get("null") in ("possible", "literal") and b.get("null") == "forbidden":
        hints.append(
            "Possible null argument to a required parameter. Check all guards, defaults and actual bindings."
        )
    return " ".join(hints) or None
