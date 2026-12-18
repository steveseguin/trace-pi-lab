"""Bounded interpretation of a small Java subset. Never load application classes."""

import operator
from dataclasses import dataclass
from datetime import datetime

from tree_sitter import Language, Parser

from dashboard.indexer import GRAMMARS

MIN, MAX = -(1 << 31), (1 << 31) - 1
LANGUAGE = Language(GRAMMARS[".java"].language())
UNSET = object()
COMMENTS = {"line_comment", "block_comment"}
OPS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "|": operator.or_,
    "&": operator.and_,
    "^": operator.xor,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}
CONSTANTS = {"Integer.MIN_VALUE": MIN, "Integer.MAX_VALUE": MAX}


class Unsupported(Exception):
    """An assumption, syntax feature or execution path exceeded our model."""


def check(ok):
    if not ok:
        raise Unsupported


def text(node):
    check(node is not None)
    return node.text.decode()


def field(node, name):
    part = node.child_by_field_name(name)
    check(part is not None)
    return part


def parts(node):
    return [c for c in node.named_children if c.type not in COMMENTS]


def only(node):
    items = parts(node)
    check(len(items) == 1)
    return items[0]


def wrap(x):
    return ((x - MIN) & 0xFFFFFFFF) + MIN


def binary(op, a, b):
    if op in ("==", "!="):
        check(type(a) is type(b) or a is None or b is None)
        # Calendar reference identity is unknown, even with identical timestamps.
        check(not (type(a) is datetime and type(b) is datetime))
        return (a == b) == (op == "==")
    check(type(a) is int and type(b) is int)
    if op in OPS:
        r = OPS[op](a, b)
        return r if type(r) is bool else wrap(r)
    if op in ("/", "%"):
        check(b != 0)
        q = (abs(a) // abs(b)) * (-1 if (a < 0) != (b < 0) else 1)
        return wrap(q if op == "/" else a - b * q)
    if op in ("<<", ">>", ">>>"):
        if op == "<<":
            return wrap(a << (b & 31))
        return wrap((a if op == ">>" else a & 0xFFFFFFFF) >> (b & 31))
    raise Unsupported


def calendar(d, name):
    # All inputs are modern Gregorian dates in the same UTC time zone.
    values = {
        "ERA": 1,
        "YEAR": d.year,
        "MONTH": d.month - 1,
        "DATE": d.day,
        "DAY_OF_MONTH": d.day,
        "DAY_OF_YEAR": d.timetuple().tm_yday,
        "DAY_OF_WEEK": (d.weekday() + 1) % 7 + 1,
        "HOUR": d.hour % 12,
        "AM_PM": d.hour // 12,
        "HOUR_OF_DAY": d.hour,
        "MINUTE": d.minute,
        "SECOND": d.second,
        "MILLISECOND": d.microsecond // 1000,
    }
    check(name.startswith("Calendar.") and name[9:] in values)
    return values[name[9:]]


@dataclass
class Method:
    body: object
    params: list
    result: type
    start: int


def snippet_source(e):
    # A focused window can begin inside a longer JavaDoc block.
    raw = e["text"]
    if raw.lstrip().startswith("*") and "*/" in raw:
        return "/* " + raw
    return raw


def parse(e):
    check(e["active"] is True and not e["clipped"] and e["status"] == "parsed")
    check(e["path"].endswith(".java") and len(e["text"]) <= 4800)
    code = ("class Snippet {\n" + snippet_source(e) + "\n}").encode()
    root = Parser(LANGUAGE).parse(code).root_node
    check(not root.has_error)
    method = only(field(only(root), "body"))
    check(
        method.type == "method_declaration" and text(field(method, "name")) == e["name"]
    )
    check(
        any(
            x.type == "modifiers" and any(t.type == "static" for t in x.children)
            for x in method.children
        )
    )
    params = []
    for p in parts(field(method, "parameters")):
        check(
            p.type == "formal_parameter" and p.child_by_field_name("dimensions") is None
        )
        kind = text(field(p, "type"))
        check(kind in ("int", "Calendar", "java.util.Calendar"))
        params.append((text(field(p, "name")), int if kind == "int" else datetime))
    ret = text(field(method, "type"))
    check(ret in ("int", "boolean") and 1 <= len(params) <= 4)
    return Method(
        field(method, "body"), params, int if ret == "int" else bool, e["start"] - 1
    )


class Returned(Exception):
    pass


class Machine:
    """Independent call frames, one budget shared by all frames of an input."""

    def __init__(self, excerpts, links):
        self.sources = {e["id"]: e for e in excerpts}
        self.links = links
        self.methods = {}
        self.total = 60000

    def method(self, ref):
        if ref not in self.methods:
            check(ref in self.sources)
            self.methods[ref] = parse(self.sources[ref])
        return self.methods[ref]

    def run(self, values):
        self.remaining = 5000
        self.returns = []
        self.observations = []
        result = Frame(self, "E1", ()).call(values)
        return result, self.returns, self.observations


class Frame:
    def __init__(self, machine, ref, stack):
        check(ref not in stack and len(stack) < 6)
        self.vm, self.ref, self.stack = machine, ref, (*stack, ref)
        self.method = machine.method(ref)
        self.env = {}

    def tick(self):
        self.vm.remaining -= 1
        self.vm.total -= 1
        check(self.vm.remaining >= 0 and self.vm.total >= 0)

    def line(self, n):
        return self.method.start + n.start_point.row

    def call(self, values):
        check(len(values) == len(self.method.params))
        for (name, kind), v in zip(self.method.params, values):
            check(type(v) is kind)
            if kind is int:
                check(MIN <= v <= MAX)
            self.env[name] = v
        try:
            self.statement(self.method.body)
        except Returned as done:
            value, line = done.args
            check(type(value) is self.method.result and len(self.vm.returns) < 16)
            self.vm.returns.append([self.ref, line, value])
            return value
        raise Unsupported

    def condition(self, n):
        b = self.expr(field(n, "condition"))
        check(type(b) is bool)
        return b

    def statement(self, n):
        self.tick()
        tag = n.type
        if tag == "block":
            scope = set(self.env)
            for child in parts(n):
                self.statement(child)
            for name in self.env.keys() - scope:
                del self.env[name]
        elif tag == "if_statement":
            branch = n.child_by_field_name(
                "consequence" if self.condition(n) else "alternative"
            )
            if branch:
                self.statement(branch)
        elif tag in ("while_statement", "do_statement"):
            first = tag == "do_statement"
            while first or self.condition(n):
                first = False
                self.statement(field(n, "body"))
        elif tag == "return_statement":
            raise Returned(self.expr(only(n)), self.line(n))
        elif tag == "local_variable_declaration":
            check(text(field(n, "type")) == "int")
            for child in parts(n):
                if child.type == "variable_declarator":
                    name = text(field(child, "name"))
                    init = child.child_by_field_name("value")
                    value = UNSET if init is None else self.expr(init)
                    check(
                        name not in self.env and (value is UNSET or type(value) is int)
                    )
                    self.env[name] = value
        elif tag == "expression_statement":
            exp = only(n)
            if exp.type == "method_invocation":
                obj = text(field(exp, "object"))
                check(
                    obj in ("Objects", "java.util.Objects")
                    and obj not in self.env
                    and text(field(exp, "name")) == "requireNonNull"
                )
                args = parts(field(exp, "arguments"))
                check(
                    len(args) == 1
                    or (len(args) == 2 and args[1].type == "string_literal")
                )
                check(type(self.expr(args[0])) is datetime)
            elif exp.type == "assignment_expression":
                name = text(field(exp, "left"))
                op = text(field(exp, "operator"))
                b = self.expr(field(exp, "right"))
                check(
                    (
                        type(self.env.get(name)) is int
                        or (self.env.get(name) is UNSET and op == "=")
                    )
                    and type(b) is int
                )
                self.env[name] = b if op == "=" else binary(op[:-1], self.env[name], b)
            elif exp.type == "update_expression":
                name = text(only(exp))
                check(type(self.env.get(name)) is int)
                op = next(
                    (c.type for c in exp.children if c.type in ("++", "--")), None
                )
                check(op is not None)
                self.env[name] = wrap(self.env[name] + (1 if op == "++" else -1))
            else:
                raise Unsupported
        else:
            raise Unsupported

    def expr(self, n):
        self.tick()
        tag = n.type
        if tag == "parenthesized_expression":
            return self.expr(only(n))
        if tag == "identifier":
            name = text(n)
            check(name in self.env and self.env[name] is not UNSET)
            return self.env[name]
        if tag in ("true", "false", "null_literal"):
            return {"true": True, "false": False, "null_literal": None}[tag]
        if tag == "decimal_integer_literal":
            val = text(n).replace("_", "")
            check(len(val) <= 10 and val.isdigit() and int(val) <= MAX)
            return int(val)
        if tag == "field_access":
            check(text(n) in CONSTANTS and "Integer" not in self.env)
            return CONSTANTS[text(n)]
        if tag == "binary_expression":
            a = self.expr(field(n, "left"))
            op = text(field(n, "operator"))
            if op in ("&&", "||"):
                check(type(a) is bool)
                if a == (op == "||"):
                    return a
                b = self.expr(field(n, "right"))
                check(type(b) is bool)
                return b
            return binary(op, a, self.expr(field(n, "right")))
        if tag == "unary_expression":
            op = text(field(n, "operator"))
            operand = field(n, "operand")
            if op == "-" and text(operand).replace("_", "") == "2147483648":
                return MIN
            a = self.expr(operand)
            if op == "!":
                check(type(a) is bool)
                return not a
            check(type(a) is int and op in ("+", "-", "~"))
            return wrap({"+": a, "-": -a, "~": ~a}[op])
        if tag == "ternary_expression":
            return self.expr(
                field(n, "consequence" if self.condition(n) else "alternative")
            )
        if tag == "method_invocation":
            return self.invoke(n)
        raise Unsupported

    def invoke(self, n):
        obj = text(field(n, "object"))
        name = text(field(n, "name"))
        args = parts(field(n, "arguments"))
        if type(self.env.get(obj)) is datetime:
            if name == "getClass" and not args:
                return "GregorianCalendar"
            check(name == "get" and len(args) == 1 and "Calendar" not in self.env)
            v = calendar(self.env[obj], text(args[0]))
            if len(self.vm.observations) < 16:
                self.vm.observations.append(
                    [self.ref, self.line(n), obj, text(args[0]), v]
                )
            return v
        check(obj not in self.env)
        values = [self.expr(x) for x in args]
        if obj in ("Math", "java.lang.Math", "Integer", "java.lang.Integer"):
            check(all(type(x) is int for x in values))
            if obj.endswith("Math") and name == "abs" and len(values) == 1:
                v = wrap(abs(values[0]))
                if v < 0 and len(self.vm.observations) < 16:
                    self.vm.observations.append(
                        [self.ref, self.line(n), "Math.abs", values[0], v]
                    )
                return v
            if name in ("min", "max") and len(values) == 2:
                return (min if name == "min" else max)(values)
            if (
                obj.endswith("Integer")
                and name == "numberOfTrailingZeros"
                and len(values) == 1
            ):
                x = values[0]
                return (x & -x).bit_length() - 1 if x else 32
            if obj.endswith("Integer") and name == "compare" and len(values) == 2:
                return (values[0] > values[1]) - (values[0] < values[1])
            raise Unsupported
        suffix = f".{obj}.{name}/{len(args)}"
        targets = [
            link["to"]
            for link in self.vm.links
            if link["from"] == self.ref
            and link["via"] == "call"
            and link["binding"].endswith(suffix)
            and link["line"] == self.line(n)
        ]
        check(len(targets) == 1)
        return Frame(self.vm, targets[0], self.stack).call(values)
