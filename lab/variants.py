"""Bounded variations for exploring skill loading, citations and optional observations."""

import re
from pathlib import Path

from . import engine, skill

SKILLS = ("map", "inline", "discover", "skill", "quote")
CHECKOUT = ("vanilla", "map", "observations")
MOUNT_SKILL = ("skill", "discover")

# Fixed before running any arm. Probe code receives no patch, label or reference answer.
PROBES = (
    (0, 30, 0),
    (1, 100, 0),
    (1, 499, 0),
    (2, 250, 0),
    (1, 500, 0),
    (2, 120, 1),
    (3, 120, 2),
    (3, 120, 3),
    (2, 120, 4),
    (3, 120, 10),
    (3, 120, 16),
    (3, 120, 18),
    (2, 250, 31),
)


def prompt(target, profile, packet, observations=None):
    if profile not in SKILLS + CHECKOUT:
        raise ValueError("Unknown profile")
    if profile == "vanilla":
        return engine.instruction(target, profile, packet)
    text = engine.instruction(target, "map", packet)
    if profile == "map":
        return text
    if profile == "inline":
        extra = skill.body()
    elif profile in MOUNT_SKILL:
        # Pi advertises only the single reviewed skill in this mount.
        text = text.replace("Work only in /review", "Work only in /review and /review-skills")
        if profile == "discover":
            return text
        extra = "Before reviewing, read and use the service-contracts skill."
    elif profile == "quote":
        extra = (
            'In the bug object also include "quote", an exact copy of the causal source line '
            "without the line number. Preserve the original spelling and internal spacing."
        )
    elif profile == "observations":
        if observations is None or len(observations) != len(PROBES):
            raise ValueError("Missing or mismatched observations")
        rows = [f"{list(xs)} -> {n}" for xs, n in zip(PROBES, observations, strict=True)]
        extra = (
            "Actual submit return values from the assigned implementation. These are observations, "
            "not a specification. Compare with the public contract. You may use any valid input.\n"
            + "\n".join(rows)
        )
    return text.replace(engine.FORMAT, extra + "\n\n" + engine.FORMAT)


def quoted_line(answer, prod):
    """Use only the assigned source and citation. No access to a label, twin or grader."""
    if not answer or answer.get("verdict") != "bug":
        return None
    citation, quote = answer.get("where"), answer.get("quote")
    if not isinstance(citation, str) or not isinstance(quote, str):
        return None
    match = re.fullmatch(r"(?:.*/)?([A-Za-z0-9]+\.java):[0-9]{1,5}", citation)
    quote = quote.strip()
    if (
        not match
        or not quote
        or len(quote.splitlines()) != 1
        or not re.search(r"[a-zA-Z0-9]", quote)
        or quote.startswith(("//", "/*", "*"))
    ):
        return None
    versions = [body for path, body in prod.items() if Path(path).name == match[1]]
    if len(versions) != 1:
        return None
    matches = [n for n, line in enumerate(versions[0].splitlines(), 1) if line.strip() == quote]
    return f"{match[1]}:{matches[0]}" if len(matches) == 1 else None
