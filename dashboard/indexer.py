"""Source-only index. Edges are navigation hints, not evidence of a bug."""

import hashlib
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import tree_sitter_go
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_python
from tree_sitter import Language, Parser

import pi_harness as pi

# Functional areas are for map coloring. Each top-level module is a cluster.
AREAS = {
    "Booking": "preserve preserve-other rebook cancel seat execute assurance ticketinfo ticket-office",
    "Orders": "order order-other payment inside-payment voucher",
    "Travel": "travel travel2 travel-plan train station route route-plan basic price",
    "Services": "food food-map consign consign-price contacts notification news",
    "Platform": "auth security user verification-code common config",
    "Interfaces": "admin-order admin-travel admin-route admin-user admin-basic-info ui-dashboard",
}
GROUP = {
    ("ts-" + name + ("" if name in ("ui-dashboard", "common") else "-service")): area
    for area, names in AREAS.items()
    for name in names.split()
}
GRAMMARS = {
    ".java": tree_sitter_java,
    ".js": tree_sitter_javascript,
    ".go": tree_sitter_go,
    ".py": tree_sitter_python,
}
DEFS = {
    "method_declaration",
    "function_declaration",
    "method_definition",
    "function_definition",
    "constructor_declaration",
    "function_expression",
    "arrow_function",
}
VENDOR = {"angular.js", "iscroll.js", "vue.js", "bootstrap.js", "npm.js"}
MAPPING = re.compile(r"(Get|Put|Post|Delete|Patch|Request)Mapping")
URL = re.compile(r"""/api/v\d+/[\w./{}-]+""")
WORDS = re.compile(r"[a-zA-Z_$][\w$]{3,}")
IGNORE = {
    "this",
    "return",
    "null",
    "false",
    "true",
    "public",
    "class",
    "private",
    "void",
    "String",
    "static",
    "import",
    "final",
    "Controller",
    "Response",
    "object",
    "Object",
    "HttpEntity",
    "ResponseEntity",
    "headers",
    "HttpHeaders",
    "HttpMethod",
    "HttpStatus",
    "ResponseBody",
    "RequestHeader",
    "RequestBody",
    "logger",
    "LOGGER",
    "info",
    "else",
    "throw",
    "Exception",
    "function",
    "data",
    "result",
    "name",
    "body",
    "path",
}


def source_files(repo):
    for cluster in GROUP:
        root = repo / cluster
        base = root / ("static" if cluster == "ts-ui-dashboard" else "src/main")
        if cluster in ("ts-ticket-office-service", "ts-voucher-service"):
            paths = [
                root / "server.py",
                root / "app.js",
                root / "bin/www",
                *sorted((root / "bin").glob("*.js")),
            ]
        else:
            paths = sorted(base.rglob("*"))
        for p in paths:
            if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
                continue
            if p.name in VENDOR or p.name.endswith("min.js") or p.name.startswith("jquery"):
                continue
            if p.suffix in GRAMMARS or p.name == "www":
                yield p


def field(node, name):
    child = node.child_by_field_name(name)
    return child.text.decode() if child else ""


def nodes(node):
    stack = [node]
    while stack:
        item = stack.pop()
        yield item
        stack.extend(reversed(item.named_children))


def spring_mapping(declaration):
    """Inspect only annotations attached directly to this Java declaration."""
    modifiers = next((n for n in declaration.named_children if n.type == "modifiers"), None)
    if modifiers is None:
        return (), ""
    for annotation in modifiers.named_children:
        name = field(annotation, "name").split(".")[-1]
        match = MAPPING.fullmatch(name)
        if not match:
            continue
        verb = match[1].upper()
        paths = ("",)
        args = annotation.child_by_field_name("arguments")
        for arg in args.named_children if args else ():
            if arg.type == "element_value_pair":
                key = field(arg, "key")
                if key == "method":
                    method = re.search(r"RequestMethod\.(\w+)", field(arg, "value"))
                    if method:
                        verb = method[1]
                if key not in ("path", "value"):
                    continue
                arg = arg.child_by_field_name("value")
            if arg is None:
                return (), ""
            values = arg.named_children if arg.type == "element_value_array_initializer" else [arg]
            paths = tuple(v.text.decode()[1:-1].strip("/") for v in values if v.type == "string_literal")
        return paths, verb
    return (), ""


def spring_endpoints(method):
    if method.type != "method_declaration":
        return (), ""
    paths, verb = spring_mapping(method)
    if not verb:
        return (), ""
    owner = method.parent.parent
    prefixes, mapping = spring_mapping(owner) if owner else ((), "")
    routes = {}
    for prefix in prefixes if mapping else ("",):
        for path in paths:
            route = "/" + "/".join(part for part in (prefix, path) if part)
            routes[re.sub(r"\{[^}]+\}", "{}", route)] = None
    return tuple(routes), verb


def func_name(node):
    if node.child_by_field_name("body") is None:
        return ""
    if name := field(node, "name"):
        return name
    parent = node.parent
    if parent.type in ("variable_declarator", "pair", "assignment_expression"):
        return field(parent, "name") or field(parent, "key") or field(parent, "left")
    if parent.type == "arguments" and parent.parent.type == "call_expression":
        op = field(parent.parent, "function")
        if op in ("router.get", "router.post", "router.put", "router.delete", "app.get", "app.post"):
            return op + " " + parent.named_children[0].text.decode().strip("\"'")
    return ""


def invocation(node):
    if node.type == "method_invocation":
        receiver = field(node, "object")
        return receiver.removeprefix("this."), field(node, "name")
    if node.type in ("call_expression", "call"):
        obj, _, name = field(node, "function").rpartition(".")
        return obj, name
    return "", ""


def routes(code):
    """Collect likely route shapes, including path variables built by concatenation."""
    for match in URL.finditer(code):
        path = match[0].rstrip("/")
        suffix = code[match.end() : match.end() + 150].split(";")[0].split("\n")[0]
        if match[0].endswith("/") and re.match(r"""["']\s*\+""", suffix):
            path += "/{}" * (1 + len(re.findall(r"""["']/["']\s*\+""", suffix)))
        verb = re.search(r"HttpMethod\.(\w+)", code[match.end() : match.end() + 130])
        yield path, verb[1] if verb else ""


class Index:
    def __init__(self, repo, *, approved=None):
        self.repo = Path(repo)
        self.files = {}
        self.functions = []
        self.refs = []
        self.postings = defaultdict(set)
        self.terms = []
        self.edges = defaultdict(dict)
        self.inbound = defaultdict(dict)
        parsers = {s: Parser(Language(g.language())) for s, g in GRAMMARS.items()}
        digest = hashlib.sha256()
        indexed = {}
        self.clusters = {}
        for p in (source_files(self.repo) if approved is None else approved):
            path = p.relative_to(self.repo).as_posix()
            cluster = path.split("/")[0]
            metadata = self.clusters.setdefault(
                cluster, {"name": cluster, "area": GROUP.get(cluster, cluster), "files": 0, "lines": 0, "ids": []}
            )
            data = p.read_bytes()
            indexed[path] = hashlib.sha256(data).digest()
            digest.update(path.encode() + b"\0" + data + b"\0")
            code = data.decode("utf8", "replace")
            self.files[path] = code.splitlines()
            metadata["files"] += 1
            metadata["lines"] += len(self.files[path])
            root = parsers[p.suffix or ".js"].parse(data).root_node
            types = {v: t for t, v in re.findall(r"\b([A-Z]\w+)\s+([a-z]\w*)\s*;", code)}
            for n in nodes(root):
                if n.type not in DEFS or not (name := func_name(n)):
                    continue
                text = n.text.decode()
                if not text.strip() or len(name) > 100:
                    continue
                i = len(self.functions)
                meta = {
                    "id": i,
                    "name": name,
                    "path": path,
                    "cluster": cluster,
                    "start": n.start_point.row + 1,
                    "end": n.end_point.row + 1,
                }
                metadata["ids"].append(i)
                self.functions.append(meta)
                endpoints, method = spring_endpoints(n)
                calls = set()
                for child in nodes(n):
                    obj, callee = invocation(child)
                    if callee:
                        calls.add((types.get(obj, obj), callee))
                # An endpoint's own mapping is not an outgoing HTTP call.
                self.refs.append((endpoints, method, calls, list(routes(field(n, "body")))))
                identifiers = (
                    set(WORDS.findall(re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.DOTALL))) - IGNORE
                )
                self.terms.append(identifiers)
                for term in identifiers:
                    self.postings[term].add(i)
        self.digest = digest.hexdigest()
        self.input_digest = pi.review_inputs(self.repo, indexed=indexed) if approved is None else self.digest
        self._connect()

    def _connect(self):
        methods, endpoints = defaultdict(list), defaultdict(list)
        for f, (paths, verb, _, _) in zip(self.functions, self.refs):
            methods[f["cluster"], f["name"]].append(f)
            for route in paths:
                endpoints[route].append((f, verb))
        for f, (_, _, calls, urls) in zip(self.functions, self.refs):
            i = f["id"]
            for path, verb in urls:
                # Keep mismatched verbs discoverable even when no exact match exists.
                candidates = endpoints[path]
                if not candidates and path.count("/") >= 4:
                    candidates = endpoints[path + "/{}"]
                exact = [(dest, v) for dest, v in candidates if v == verb]
                for dest, v in exact or candidates:
                    self._link(i, dest["id"], "Route " + v + " " + path)
            for receiver, name in sorted(calls):
                for dest in methods[f["cluster"], name]:
                    cls = Path(dest["path"]).stem
                    if receiver in ("", "this", "self"):
                        match = dest["path"] == f["path"] or (f["path"].endswith(".js") and not receiver)
                    else:
                        match = cls in (receiver, receiver + "Impl") or cls.lower() == receiver.lower()
                    if match:
                        self._link(i, dest["id"], "Call by name")
        self.weights = {
            k: math.log((len(self.functions) + 1) / len(v)) for k, v in self.postings.items()
        }
        self.norms = [math.sqrt(sum(self.weights[t] for t in tokens)) or 1 for tokens in self.terms]

    def _link(self, src, dest, reason):
        if src != dest:
            self.edges[src][dest] = self.inbound[dest][src] = reason

    def peers(self, i):
        f = self.functions[i]
        scores = Counter()
        for term in sorted(self.terms[i]):
            for other in self.postings[term]:
                scores[other] += self.weights[term]
        out = []
        for j, value in scores.items():
            if i == j or j in self.edges[i] or j in self.inbound[i]:
                continue
            g = self.functions[j]
            score = value / (self.norms[i] * self.norms[j])
            same = f["name"] == g["name"] and f["name"] not in ("main", "toString", "equals", "hashCode")
            if not same and score < 0.23:
                continue
            common = sorted(self.terms[i] & self.terms[j], key=lambda t: (-self.weights[t], t))
            why = "Same name" if same else "Shared: " + ", ".join(common[:3])
            out.append((score + 0.55 * same + 0.1 * (g["cluster"] != f["cluster"]), j, why))
        return {j: why for _, j, why in sorted(out, reverse=True)[:12]}

    def context(self, i):
        def links(items):
            return [{"id": j, "reason": why} for j, why in items.items()]

        return {
            "callers": links(self.inbound[i]),
            "calls": links(self.edges[i]),
            "similar": links(self.peers(i)),
        }

    def snippet(self, i):
        f = self.functions[i]
        return "\n".join(self.files[f["path"]][f["start"] - 1 : f["end"]])
