"""Strict first. Count safe recovery of one unambiguous final JSON object separately."""

import json
import re


def unique_items(items):
    if len(dict(items)) != len(items):
        raise ValueError("Ambiguous JSON")
    return dict(items)


def candidate(text):
    try:
        obj = json.loads(text, object_pairs_hook=unique_items)
    except (ValueError, RecursionError):
        return None
    if isinstance(obj, dict) and obj.get("verdict") in ("bug", "clean", "uncertain"):
        return obj
    return None


def parse(text):
    stripped = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.IGNORECASE)
    strict = candidate(stripped)
    if strict:
        return "strict", strict
    if not text.strip():
        return "empty", None
    # No scanning for answers in hidden reasoning or tool transcripts.
    if re.search(r"</?think(?:ing)?>|<\|(?:analysis|assistant)\|>", text, flags=re.IGNORECASE):
        return "mixed_channels", None
    if text.count('"verdict"') != 1:
        return "ambiguous" if '"verdict"' in text else "unstructured", None
    first = text.find("{")
    end = text.rfind("}")
    if first < 0 or end <= first:
        return "partial", None
    obj = candidate(text[first : end + 1])
    if obj is None:
        return "invalid", None
    return "wrapped", obj
