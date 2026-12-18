"""Read a narrow subset of JUnit Jupiter parameterized tests without running them.

Only default CsvSource records containing unquoted decimal ints or booleans
are supported. The caller still needs a unique active static target.
"""

import re

from tree_sitter import Parser

from .assertions import _assertion, _Imports, _members, _mods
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
)

PARAMETERIZED = "org.junit.jupiter.params.ParameterizedTest"
CSV = "org.junit.jupiter.params.provider.CsvSource"


def _rows(annotations, imports, fields):
    check(len(annotations) == 2)
    resolved = {imports.qualify(text(field(a, "name")), fields): a for a in annotations}
    check(resolved.keys() == {PARAMETERIZED, CSV})
    options = resolved[PARAMETERIZED].child_by_field_name("arguments")
    check(options is None or not parts(options))
    value = only(field(resolved[CSV], "arguments"))
    if value.type == "element_value_pair":
        check(text(field(value, "key")) == "value")
        value = field(value, "value")
    rows = parts(value) if value.type == "element_value_array_initializer" else [value]
    check(all(n.type == "string_literal" for n in rows))
    return rows


def _convert(value, kind):
    value = value.strip(" \t")
    if kind == "boolean":
        check(value.lower() in ("true", "false"))
        return value.lower() == "true"
    # Avoid leading-zero radix ambiguity across Jupiter converters.
    check(re.fullmatch(r"[+-]?(?:0|[1-9][0-9]{0,9})", value))
    number = int(value)
    check(MIN <= number <= MAX)
    return number


def _method(method, imports, fields, methods):
    flags, annotations = _mods(method)
    check(not flags & {"private", "static", "abstract"})
    check(
        text(field(method, "type")) == "void"
        and not method.child_by_field_name("type_parameters")
    )
    rows = _rows(annotations, imports, fields)
    params = {}
    for p in parts(field(method, "parameters")):
        check(p.type == "formal_parameter" and not p.child_by_field_name("dimensions"))
        modifiers, converters = _mods(p)
        check(not converters and modifiers <= {"final"})
        kind = text(field(p, "type"))
        name = text(field(p, "name"))
        check(kind in ("int", "boolean") and name not in params)
        params[name] = kind
    check(params)
    stmt = only(field(method, "body"))
    check(stmt.type == "expression_statement")
    call = only(stmt)
    shadow = fields | params.keys()
    for number, row in enumerate(rows, 1):
        # Preserve the source ordinal even when another record is unsupported.
        values = text(row)[1:-1].split(",")
        if len(values) != len(params):
            continue
        try:
            constants = {
                name: _convert(v, kind)
                for (name, kind), v in zip(params.items(), values, strict=True)
            }
            result = _assertion(call, imports, shadow, methods, constants, "JUnit 5")
        except Unsupported:
            continue
        yield {**result, "row": number}


def extract(path, source):
    """Yield direct assertion examples, numbered from one within each CsvSource."""
    if (
        not str(path).endswith(".java")
        or "CsvSource" not in source
        or "ParameterizedTest" not in source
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
        if cls.type != "class_declaration" or cls.child_by_field_name("superclass"):
            continue
        flags, annotations = _mods(cls)
        if annotations or "abstract" in flags:
            continue
        try:
            fields, methods = _members(cls)
        except Unsupported:
            continue
        names = {text(field(m, "name")) for m in methods}
        for method in methods:
            try:
                yield from _method(method, imports, fields, names)
            except Unsupported:
                continue
