"""Trusted development check. Read actual pinned wire expressions, never run the application."""

import json
import re

from .index import digest, require


def one(pattern, text):
    matches = re.findall(pattern, text)
    require(len(matches) == 1, "unsupported or ambiguous fixture expression")
    return matches[0]


def booking(case, files):
    sender = files["booking/Booking.java"]
    relay = files["relay/Relay.java"]
    reader = files["checkout/checkout.js"]
    channel = one(r'String channel = "([^"]+)";', sender)
    require(
        one(r'String channel = "([^"]+)";', relay) == channel,
        "unexpected gateway route",
    )
    require(
        one(r'bus\.(?:post|subscribe)\("([^"]+)"\)', reader) == channel,
        "unexpected client route",
    )
    emitted = one(r'return Map.of\("(\w+)", paidId\);', sender)
    required = one(r'if \(!message\.(\w+)\) return "confirmation failed";', reader)
    require(
        one(r"return confirm\(message\.(\w+)\);", reader) == required,
        "different confirmation argument",
    )
    wire = {emitted: "B-123"}
    # A local shape check only requires one durable reference string.
    require(list(wire.values()) == ["B-123"], "local contract")
    delivered = json.loads(json.dumps(wire))
    if "return message;" not in relay:
        dest, src = one(r'return Map.of\("(\w+)", message.get\("(\w+)"\)\);', relay)
        delivered = {dest: delivered[src]}
    live = case["repos"]["checkout"]["active"]
    outcome = (
        "unknown deployment"
        if live is None
        else "unused"
        if not live
        else "confirmed"
        if delivered.get(required) == "B-123"
        else "confirmation failed"
    )
    return {
        "snapshot": digest(files),
        "channel": channel,
        "input": "B-123",
        "localShape": True,
        "sent": wire,
        "delivered": delivered,
        "requires": required,
        "expected": "confirmed" if live else outcome,
        "actual": outcome,
        "verdict": "uncertain"
        if live is None
        else "bug"
        if outcome == "confirmation failed"
        else "clean",
    }
