"""Conservative structural hints. No resolver output is evidence of runtime wiring."""

import re
from collections import defaultdict

from dashboard.indexer import field, invocation, nodes


def simple_type(value):
    return re.sub(r"<.*", "", value).strip().split(".")[-1]


def bindings(parent):
    result = {}
    if parent is None:
        return result
    for child in parent.named_children:
        if child.type in (
            "formal_parameter",
            "spread_parameter",
            "field_declaration",
            "local_variable_declaration",
        ):
            kind = simple_type(field(child, "type"))
            if not kind:
                continue
            if name := field(child, "name"):
                result[name] = kind
            for var in child.named_children:
                if var.type == "variable_declarator":
                    result[field(var, "name")] = kind
    return result


def java_types(tree):
    table = {}
    for cls in nodes(tree.root_node):
        if cls.type not in (
            "class_declaration",
            "record_declaration",
            "enum_declaration",
            "interface_declaration",
        ):
            continue
        body = cls.child_by_field_name("body")
        if body is None:
            continue
        aliases = [field(cls, "name")]
        for key in ("interfaces", "superclass"):
            raw = field(cls, key)
            raw = re.sub(r"<[^<>]*>", "", raw)
            aliases.extend(
                simple_type(x)
                for x in re.sub(r"^(implements|extends)\s+", "", raw).split(",")
                if x
            )
        table[body.id] = (aliases, bindings(body))
    return table


def arity(node):
    if node is None:
        return 0
    return sum(
        x.type not in ("line_comment", "block_comment") for x in node.named_children
    )


def structural(method, types):
    owners, fields = types.get(method.parent.id, ([], {}))
    params = method.child_by_field_name("parameters")
    names = {**fields, **bindings(params)}
    declarations = [
        f"{owner}.{field(method, 'name')}/{arity(params)}" for owner in owners if owner
    ]
    calls = []
    returns = []
    for child in nodes(method):
        if child.type == "return_statement":
            returns.append(child.start_point.row + 1)
        if child.type != "method_invocation":
            continue
        receiver, name = invocation(child)
        if not receiver or receiver == "this":
            kind = owners[0] if owners else None
        else:
            kind = names.get(
                receiver, receiver if re.fullmatch(r"[A-Z]\w*", receiver) else None
            )
        if kind and name:
            calls.append(
                [
                    f"{kind}.{name}/{arity(child.child_by_field_name('arguments'))}",
                    child.start_point.row + 1,
                ]
            )
    return {"implements": declarations, "invokes": calls, "returns": returns}


def channel_terms(text, details):
    # Include normalized HTTP paths and explicit event producer/consumer names.
    roles = defaultdict(set)
    for r in details.get("routes", []):
        if r:
            roles[r].add("handler" if details.get("handler") else "reference")
    for name in details.get("topics", []):
        roles[name].add("reference")
    for action, key in re.findall(
        r"""(?<![\w$])(publish|send|subscribe|emit|on|topics?)\s*(?:\(|=)\s*["']([^"']{1,160})["']""",
        text,
    ):
        roles[key].add("sender" if action in ("publish", "send", "emit") else "reader")
    return {k: sorted(v) for k, v in sorted(roles.items())}


def augment(method, text, data, types, terms):
    if method.type in ("method_declaration", "constructor_declaration"):
        info = structural(method, types)
        data.update(info)
        terms.update("member:" + decl for decl in info["implements"])
        terms.update("member:" + ref for ref, line in info["invokes"])
    channels = channel_terms(text, data)
    if channels:
        data["channels"] = channels
        terms.update("channel:" + ch for ch in channels)


def guidance(excerpts, config):
    """Only include relationships whose cited spans are present in this packet."""
    edges = []
    assertions = []
    for a in excerpts:
        data = a["details"]
        for ref, line in data.get("invokes", []):
            destinations = [
                b["id"]
                for b in excerpts
                if b != a and ref in b["details"].get("implements", [])
            ]
            if destinations:
                edges.append(
                    {
                        "caller": a["id"],
                        "line": line,
                        "member": ref,
                        "possibleTargets": destinations,
                    }
                )
        for i, s in enumerate(a["text"].splitlines(), a["start"]):
            if not (
                a["path"].endswith(".md")
                or s.strip().startswith(("//", "/*", "*", "#"))
            ):
                continue
            if re.search(
                r"\b(must|shall|never|required|always|only|at least|at most|cannot|maximum|minimum)\b",
                s,
                re.IGNORECASE,
            ):
                assertions.append(
                    {
                        "origin": "documentation"
                        if a["path"].endswith(".md")
                        else "comment",
                        "path": a["path"],
                        "revision": a["revision"],
                        "line": i,
                        "statement": s.strip()[:320],
                        "environment": config.get("environment"),
                        "status": "unverified",
                    }
                )
    return {"possibleCalls": edges[:20], "claims": assertions[:16]}


SPECIALISTS = [
    (
        "temporal",
        r"expiry|deadline|timezone|utc|localdate|duration|timestamp|midnight",
        "Check inclusive endpoints, time units, offsets and ordering.",
    ),
    (
        "recovery",
        r"retry|rollback|compensat|idempoten|deadletter",
        "Trace partial completion, duplicates and later compensation.",
    ),
    (
        "concurrency",
        r"synchronized|atomic|lock\(|compareandset|concurrent",
        "Show one legal interleaving and identify transaction boundaries.",
    ),
    (
        "migration",
        r"deprecated|legacy|alias|migration|schemaversion",
        "Check backwards compatibility, aliases and coexistence.",
    ),
    (
        "financial",
        r"price|amount|cent[s]?\b|refund|ledger|charge|gross|currency|invoice|rounding|rebate",
        "Recompute the final amount at a legal rounding or cap boundary. Distinguish a transport promise from the required business transformation.",
    ),
    (
        "state",
        r"status|transition|pending|cancelled|fulfilled",
        "Follow state changes through the last persisted result.",
    ),
    (
        "consistency",
        r"override|fallback|variant|equivalent",
        "Compare the same reachable input under equivalent configurations.",
    ),
    (
        "data flow",
        r"convert|mapper|transform|serializ|deserialize",
        "Carry one legal value across each conversion without assuming an intermediate input.",
    ),
    (
        "contract",
        r"publish|subscribe|mapping|topic|request|endpoint",
        "Check both active ends including aliases, field presence and defaults.",
    ),
    ("journey", r".", "Trace the whole journey to the final user-visible value."),
]


def specialist(excerpts):
    text = "\n".join(e["text"] for e in excerpts)
    return next(
        (name, hint)
        for name, regex, hint in SPECIALISTS
        if re.search(regex, text, re.IGNORECASE)
    )
