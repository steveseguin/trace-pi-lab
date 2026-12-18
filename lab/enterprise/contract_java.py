"""Build small, exact-signature call graphs for concrete pinned Java examples."""

import re
from collections import defaultdict
from functools import lru_cache
from pathlib import PurePosixPath

from tree_sitter import Parser

from dashboard.indexer import nodes

from .java_values import LANGUAGE, Machine, Unsupported, field, parts, text
from .probes import EXAMPLE, contract


def require_binding(ok, reason):
    if not ok:
        raise Unsupported(reason)


def modifiers(node):
    return {x.type for m in node.children if m.type == "modifiers" for x in m.children}


def unit(source):
    root = Parser(LANGUAGE).parse(source.encode()).root_node
    require_binding(
        not root.has_error and not re.search(r"\\u+[0-9a-fA-F]{4}", source),
        "unparsed source",
    )
    package = ""
    imports = {}
    classes = {}
    for member in parts(root):
        if member.type == "package_declaration":
            package = text(parts(member)[-1])
        elif member.type == "import_declaration":
            if any(c.type == "static" for c in member.children):
                continue
            name = text(parts(member)[0])
            short = name.rsplit(".", 1)[-1]
            if parts(member)[-1].type == "asterisk":
                imports["*"] = True
            else:
                require_binding(
                    imports.setdefault(short, name) == name, "ambiguous imports"
                )
        elif member.type == "class_declaration":
            name = text(field(member, "name"))
            require_binding(name not in classes, "ambiguous owner")
            classes[name] = member
    return package, imports, classes


def int_signature(member, arity):
    params = parts(field(member, "parameters"))
    return len(params) == arity and all(
        x.type == "formal_parameter"
        and text(field(x, "type")) == "int"
        and x.child_by_field_name("dimensions") is None
        for x in params
    )


def documentation(source):
    """Accept only concrete examples in an adjacent Javadoc attached to the named method."""
    if "/**" not in source or not EXAMPLE.search(source):
        return
    try:
        package, _, classes = unit(source)
    except Unsupported:
        return
    for cls, node in classes.items():
        for m in parts(field(node, "body")):
            doc = m.prev_named_sibling
            if (
                m.type != "method_declaration"
                or not doc
                or doc.type != "block_comment"
                or not doc.text.startswith(b"/**")
            ):
                continue
            if not int_signature(
                m, len(parts(field(m, "parameters")))
            ) or "static" not in modifiers(m):
                continue
            name = text(field(m, "name"))
            found = contract(
                {"text": text(doc), "start": doc.start_point.row + 1, "name": name}
            )
            if found and found[2]:
                for line, sample in found[2]:
                    if len(sample["input"]) == len(parts(field(m, "parameters"))):
                        yield {
                            **sample,
                            "target": qualified(package, cls),
                            "method": name,
                            "line": line,
                            "framework": "Javadoc",
                        }


def qualified(package, name):
    return f"{package}.{name}" if package else name


class Resolver:
    def __init__(self, db, gen, config):
        self.config = config
        self.paths = defaultdict(list)
        for path, active in db.execute(
            "select path,active from files where gen=? and path like '%.java' and active is not 0 order by path",
            (gen,),
        ):
            self.paths[PurePosixPath(path).stem].append((path, active))

        @lru_cache(maxsize=32)
        def source(path):
            source = db.execute(
                "select source from files join blobs using(blob) where gen=? and path=?",
                (gen, path),
            ).fetchone()[0]
            return source

        self.source = source

        @lru_cache(maxsize=32)
        def load(path):
            return unit(source(path))

        self.load = load

    def parent_source(self, owner):
        try:
            path, _, _ = self.owner(owner)
        except Unsupported:
            return None
        return self.source(path)

    def owner(self, owner):
        package, _, short = owner.rpartition(".")
        matches = []
        for path, active in self.paths.get(short, []):
            pkg, imports, classes = self.load(path)
            if pkg == package and short in classes:
                matches.append((path, active, imports, classes[short]))
        require_binding(matches, "missing owner")
        require_binding(len(matches) == 1, "ambiguous owner")
        path, active, imports, cls = matches[0]
        require_binding(active == 1, "unconfirmed revision")
        return path, imports, cls

    def resolve(self, owner, name, arity):
        path, imports, cls = self.owner(owner)
        methods = []
        for member in parts(field(cls, "body")):
            if (
                member.type != "method_declaration"
                or text(field(member, "name")) != name
            ):
                continue
            if int_signature(member, arity):
                methods.append(member)
        require_binding(methods, "no exact int signature")
        require_binding(len(methods) == 1, "ambiguous signature")
        method = methods[0]
        require_binding("static" in modifiers(method), "instance method")
        return path, imports, method

    def replay(self, record):
        excerpts = []
        links = []
        visited = {}
        scope = []

        def visit(owner, name, arity):
            key = (owner, name, arity)
            if key in visited:
                return visited[key]
            require_binding(len(visited) < 24, "call graph bound")
            path, imports, method = self.resolve(*key)
            start = method.start_point.row + 1
            end = method.end_point.row + 1
            code = text(method)
            ref = f"E{len(excerpts) + 1}"
            visited[key] = ref
            package, _, cls = owner.rpartition(".")
            scope.append(
                {
                    "path": path,
                    "start": start,
                    "end": end,
                    "revision": self.config["repos"][path.split("/")[0]]["revision"],
                    "symbol": owner + "." + name,
                }
            )
            excerpts.append(
                {
                    "id": ref,
                    "path": path,
                    "status": "parsed",
                    "active": True,
                    "start": start,
                    "text": code,
                    "clipped": len(code) > 4800,
                    "name": name,
                    "details": {"implements": [f"{cls}.{name}/{arity}"]},
                }
            )
            require_binding(len(code) <= 4800, "method length bound")
            for call in nodes(method):
                if call.type != "method_invocation":
                    continue
                obj = call.child_by_field_name("object")
                receiver = text(obj) if obj else cls
                if "." in receiver:
                    dest = receiver
                else:
                    dest = imports.get(receiver, qualified(package, receiver))
                    if receiver in ("Math", "StrictMath", "Integer") and (
                        dest == "java.lang." + receiver
                        or (
                            receiver not in imports
                            and receiver not in self.paths
                            and "*" not in imports
                        )
                    ):
                        continue
                    if receiver != cls and receiver not in imports and "*" in imports:
                        raise Unsupported("wildcard binding")
                if dest in (
                    "java.lang.Math",
                    "java.lang.StrictMath",
                    "java.lang.Integer",
                ):
                    continue
                label = text(field(call, "name"))
                count = len(parts(field(call, "arguments")))
                target = visit(dest, label, count)
                edge = {
                    "from": ref,
                    "to": target,
                    "line": call.start_point.row + 1,
                    "via": "call",
                    "binding": f"{dest}.{label}/{count}",
                }
                if edge not in links:
                    links.append(edge)
            return ref

        try:
            visit(record["target"], record["method"], len(record["input"]))
            vm = Machine(excerpts, links)
            require_binding(
                vm.method("E1").result is type(record["expected"]),
                "result type mismatch",
            )
            actual, returns, _ = vm.run(record["input"])
        except (Unsupported, RecursionError, ValueError) as exc:
            reason = (
                str(exc)
                if isinstance(exc, Unsupported) and exc.args
                else "outside supported Java semantics"
            )
            return {"status": "unsupported", "reason": reason, "methods": scope}
        trace = [
            {"method": int(ref[1:]) - 1, "line": line, "value": v}
            for ref, line, v in returns
        ]
        return {
            "status": "matches" if actual == record["expected"] else "difference",
            "actual": actual,
            "methods": scope,
            "trace": trace,
        }
