"""Extract direct JUnit obligations without compiling tests or executing project code.

The caller must still establish a unique deployed static method with matching
primitive types. This file can only check bindings visible in one compilation unit.
"""

import re

from tree_sitter import Parser

from .java_values import (
    LANGUAGE,
    MAX,
    MIN,
    Unsupported,
    check,
    field,
    only,
    parts,
    text,
    wrap,
)

TESTS = {"org.junit.Test": "JUnit 4", "org.junit.jupiter.api.Test": "JUnit 5"}
ASSERTS = {"org.junit.Assert": "JUnit 4", "org.junit.jupiter.api.Assertions": "JUnit 5"}
NAMES = {"assertTrue", "assertFalse", "assertEquals"}
BASES = {
    "decimal_integer_literal": 10,
    "binary_integer_literal": 2,
    "octal_integer_literal": 8,
    "hex_integer_literal": 16,
}


def _unwrap(node):
    while node.type == "parenthesized_expression":
        node = only(node)
    return node


def _literal(node, constants):
    node = _unwrap(node)
    if node.type == "identifier":
        check(text(node) in constants)
        return constants[text(node)]
    if node.type in ("true", "false"):
        return node.type == "true"
    sign = 1
    if node.type == "unary_expression":
        op = text(field(node, "operator"))
        check(op in ("+", "-"))
        sign = -1 if op == "-" else 1
        node = field(node, "operand")
        if (
            sign == -1
            and node.type == "decimal_integer_literal"
            and text(node).replace("_", "") == "2147483648"
        ):
            return MIN
        node = _unwrap(node)
        if node.type == "identifier":
            value = constants.get(text(node))
            check(type(value) is int)
            return wrap(sign * value)
    check(node.type in BASES)
    digits = text(node).replace("_", "")
    check(len(digits) <= 40 and not digits.endswith(("l", "L")))
    base = BASES[node.type]
    number = int(digits, base)
    check(number <= (MAX if base == 10 else 0xFFFFFFFF))
    return wrap(sign * number)


def _mods(node):
    mods = next((n for n in node.children if n.type == "modifiers"), None)
    if not mods:
        return set(), []
    return {n.type for n in mods.children if not n.is_named}, parts(mods)


class _Imports:
    def __init__(self, root):
        self.package = ""
        self.types = {}
        self.static = {}
        self.stars = set()
        self.junit = set()
        self.declared = set()
        for n in parts(root):
            if n.type == "package_declaration":
                self.package = text(only(n))
            elif n.type == "import_declaration":
                owner = text(parts(n)[0])
                static = any(c.type == "static" for c in n.children)
                if parts(n)[-1].type == "asterisk":
                    if static:
                        check(owner in ASSERTS)
                        self.junit.add(owner)
                    else:
                        self.stars.add(owner)
                else:
                    names = self.static if static else self.types
                    key = owner.split(".")[-1]
                    check(names.setdefault(key, owner) == owner)
            elif n.child_by_field_name("name"):
                self.declared.add(text(field(n, "name")))

    def qualify(self, raw, shadow):
        first = raw.split(".")[0]
        check(first not in shadow | self.declared and first not in self.static)
        if "." in raw:
            check(first not in self.types and re.fullmatch(r"(?:[\w$]+\.)+[\w$]+", raw))
            return raw
        if raw in self.types:
            return self.types[raw]
        if self.stars:
            check(len(self.stars) == 1)
            name = next(iter(self.stars)) + "." + raw
            check(name in TESTS or name in ASSERTS)
            return name
        return f"{self.package}.{raw}" if self.package else raw

    def call(self, node, shadow, methods):
        check(
            node.type == "method_invocation"
            and not node.child_by_field_name("type_arguments")
        )
        name = text(field(node, "name"))
        obj = node.child_by_field_name("object")
        if obj:
            check(obj.type in ("identifier", "field_access"))
            owner = self.qualify(text(obj), shadow)
        else:
            check(name not in methods)
            if name in self.static:
                owner = self.static[name].rsplit(".", 1)[0]
            else:
                check(name in NAMES and len(self.junit) == 1)
                owner = next(iter(self.junit))
        return owner, name, [_unwrap(a) for a in parts(field(node, "arguments"))]


def _assertion(call, imports, shadow, methods, constants, framework):
    owner, name, args = imports.call(call, shadow, methods)
    check(name in NAMES and ASSERTS.get(owner) == framework)
    required = 2 if name == "assertEquals" else 1
    if len(args) == required + 1:
        # A string message can be distinguished from a numeric delta or supplier.
        check(args.pop(0 if framework == "JUnit 4" else -1).type == "string_literal")
    check(len(args) == required)
    expected = _literal(args[0], constants) if required == 2 else name == "assertTrue"
    target, method, values = imports.call(args[-1], shadow, methods)
    check(target not in ASSERTS and 1 <= len(values) <= 4)
    inputs = [_literal(n, constants) for n in values]
    check(all(type(v) is int for v in inputs))
    return {
        "line": call.start_point.row + 1,
        "framework": framework,
        "target": target,
        "method": method,
        "input": inputs,
        "expected": expected,
    }


def _method(method, imports, fields, methods, public):
    flags, annotations = _mods(method)
    check(len(annotations) == 1 and not flags & {"private", "static", "abstract"})
    anno = annotations[0]
    check(
        not anno.child_by_field_name("arguments") or not parts(field(anno, "arguments"))
    )
    name = imports.qualify(text(field(anno, "name")), fields)
    check(name in TESTS)
    framework = TESTS[name]
    check(framework != "JUnit 4" or (public and "public" in flags))
    check(
        text(field(method, "type")) == "void" and not parts(field(method, "parameters"))
    )
    check(not method.child_by_field_name("type_parameters"))
    shadow = set(fields)
    constants = {}
    for stmt in parts(field(method, "body")):
        if stmt.type == "local_variable_declaration":
            final = "final" in _mods(stmt)[0]
            kind = text(field(stmt, "type"))
            for decl in stmt.children_by_field_name("declarator"):
                name = text(field(decl, "name"))
                shadow.add(name)
                constants.pop(name, None)
                if (
                    final
                    and kind in ("int", "boolean")
                    and not decl.child_by_field_name("dimensions")
                ):
                    try:
                        value = _literal(field(decl, "value"), constants)
                        if type(value) is (int if kind == "int" else bool):
                            constants[name] = value
                    except Unsupported:
                        pass
        elif stmt.type == "expression_statement":
            try:
                yield _assertion(
                    only(stmt), imports, shadow, methods, constants, framework
                )
            except Unsupported:
                continue
        else:
            # No speculative execution through branches, guards or local classes.
            break


def extract(path, source):
    """Yield narrowly supported test cases in source order, including duplicates."""
    if (
        not str(path).endswith(".java")
        or "assert" not in source
        or re.search(r"\\u+[0-9a-fA-F]{4}", source)
    ):
        return
    root = Parser(LANGUAGE).parse(source.encode()).root_node
    if root.has_error:
        return
    try:
        imports = _Imports(root)
    except Unsupported:
        return
    for cls in parts(root):
        if cls.type != "class_declaration" or any(
            cls.child_by_field_name(k)
            for k in ("superclass", "interfaces", "type_parameters")
        ):
            continue
        flags, annotations = _mods(cls)
        if annotations or "abstract" in flags:
            continue
        members = parts(field(cls, "body"))
        fields = {
            text(field(d, "name"))
            for m in members
            if m.type == "field_declaration"
            for d in m.children_by_field_name("declarator")
        }
        fields.update(
            text(field(m, "name"))
            for m in members
            if m.type not in ("method_declaration", "constructor_declaration")
            and m.child_by_field_name("name")
        )
        methods = {
            text(field(m, "name")) for m in members if m.type == "method_declaration"
        }
        for method in members:
            if method.type == "method_declaration":
                try:
                    yield from _method(
                        method, imports, fields, methods, "public" in flags
                    )
                except Unsupported:
                    continue
