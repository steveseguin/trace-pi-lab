"""Bounded interpretation of a small Java subset. Never load application classes."""

import operator
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath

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
CONSTANTS = {"MIN_VALUE": MIN, "MAX_VALUE": MAX, "SIZE": 32, "BYTES": 4}
RADIX = {
    "hex_integer_literal": 16,
    "octal_integer_literal": 8,
    "binary_integer_literal": 2,
}
MASK = (1 << 32) - 1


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
        check(
            type(a) is type(b)
            or (a is None and type(b) in (datetime, str))
            or (b is None and type(a) in (datetime, str))
        )
        # Calendar reference identity is unknown, even with identical timestamps.
        check(not (type(a) is datetime and type(b) is datetime))
        return (a == b) == (op == "==")
    if type(a) is bool and type(b) is bool and op in ("&", "|", "^"):
        return OPS[op](a, b)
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


def integral(owner, name, values):
    """Only operations whose selected overload takes and returns Java ints."""
    check(len(values) in (1, 2) and all(type(x) is int for x in values))
    a = values[0]
    if len(values) == 1:
        if owner == "Integer":
            u = a & MASK
            if name == "numberOfTrailingZeros":
                return (u & -u).bit_length() - 1 if u else 32
            if name == "numberOfLeadingZeros":
                return 32 - u.bit_length()
            if name == "bitCount":
                return u.bit_count()
            if name == "signum":
                return (a > 0) - (a < 0)
            if name == "lowestOneBit":
                return wrap(u & -u)
            if name == "highestOneBit":
                return wrap(1 << (u.bit_length() - 1)) if u else 0
        elif name == "abs":
            return wrap(abs(a))
        elif name in ("incrementExact", "decrementExact", "negateExact", "absExact"):
            value = {
                "incrementExact": a + 1,
                "decrementExact": a - 1,
                "negateExact": -a,
                "absExact": abs(a),
            }[name]
            check(MIN <= value <= MAX)
            return value
        raise Unsupported
    b = values[1]
    if name in ("min", "max"):
        return (min if name == "min" else max)(a, b)
    if owner == "Integer":
        if name == "sum":
            return wrap(a + b)
        if name in ("compare", "compareUnsigned"):
            if name == "compareUnsigned":
                a, b = a & MASK, b & MASK
            return (a > b) - (a < b)
        if name in ("divideUnsigned", "remainderUnsigned"):
            check(b != 0)
            q, r = divmod(a & MASK, b & MASK)
            return wrap(q if name == "divideUnsigned" else r)
        if name in ("rotateLeft", "rotateRight"):
            distance = (b if name == "rotateLeft" else -b) & 31
            return wrap((a << distance) | ((a & MASK) >> (32 - distance)))
    elif name in ("floorDiv", "floorMod"):
        check(b != 0)
        return wrap(a // b if name == "floorDiv" else a % b)
    elif name in ("addExact", "subtractExact", "multiplyExact"):
        value = {
            "addExact": operator.add,
            "subtractExact": operator.sub,
            "multiplyExact": operator.mul,
        }[name](a, b)
        check(MIN <= value <= MAX)
        return value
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
    # Java processes Unicode escapes before it tokenizes even comments.
    check(not re.search(r"\\u+[\da-fA-F]{4}", e["text"]))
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
        name = text(field(p, "name"))
        check(all(previous != name for previous, _ in params))
        params.append((name, int if kind == "int" else datetime))
    ret = text(field(method, "type"))
    check(
        ret in ("int", "boolean")
        and len(params) <= 4
        and method.child_by_field_name("dimensions") is None
    )
    return Method(
        field(method, "body"), params, int if ret == "int" else bool, e["start"] - 1
    )


class Returned(Exception):
    pass


class Machine:
    """Independent call frames, one budget shared by all frames of an input."""

    def __init__(self, excerpts, links):
        self.sources = {}
        for e in excerpts:
            ref = e["id"]
            self.sources[ref] = None if ref in self.sources else e
        self.links = links
        self.methods = {}
        self.total = 60000

    def method(self, ref):
        if ref not in self.methods:
            check(self.sources.get(ref) is not None)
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
                    check(child.child_by_field_name("dimensions") is None)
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
                    and obj.split(".")[0] not in self.env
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
        if tag in RADIX:
            val = text(n).replace("_", "")
            check(not val.endswith(("l", "L")))
            number = int(val, RADIX[tag])
            check(number <= MASK)
            return wrap(number)
        if tag == "cast_expression":
            check(text(field(n, "type")) == "int")
            value = self.expr(field(n, "value"))
            check(type(value) is int)
            return value
        if tag == "field_access":
            obj = text(field(n, "object"))
            name = text(field(n, "field"))
            check(
                obj in ("Integer", "java.lang.Integer")
                and obj.split(".")[0] not in self.env
                and name in CONSTANTS
            )
            return CONSTANTS[name]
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
            if (
                op == "-"
                and operand.type == "decimal_integer_literal"
                and text(operand).replace("_", "") == "2147483648"
            ):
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

    def owner(self, ref, arity):
        source = self.vm.sources.get(ref)
        check(source is not None)
        declarations = source.get("details", {}).get("implements")
        if declarations is None:
            return PurePosixPath(source["path"]).stem
        check(
            isinstance(declarations, list)
            and declarations
            and isinstance(declarations[0], str)
        )
        owner, _, member = declarations[0].partition(".")
        check(owner and member == f"{source['name']}/{arity}")
        return owner

    def invoke(self, n):
        receiver = n.child_by_field_name("object")
        obj = (
            text(receiver)
            if receiver is not None
            else self.owner(self.ref, len(self.method.params))
        )
        name = text(field(n, "name"))
        args = parts(field(n, "arguments"))
        if receiver is not None and type(self.env.get(obj)) is datetime:
            if name == "getClass" and not args:
                return "GregorianCalendar"
            check(name == "get" and len(args) == 1 and "Calendar" not in self.env)
            v = calendar(self.env[obj], text(args[0]))
            if len(self.vm.observations) < 16:
                self.vm.observations.append(
                    [self.ref, self.line(n), obj, text(args[0]), v]
                )
            return v
        check(obj.split(".")[0] not in self.env)
        values = [self.expr(x) for x in args]
        signature = f"{obj}.{name}/{len(args)}"
        targets = []
        for link in self.vm.links:
            if (
                link.get("from") != self.ref
                or link.get("via") != "call"
                or link.get("line") != self.line(n)
            ):
                continue
            binding = link.get("binding")
            check(isinstance(binding, str))
            if (
                binding == signature
                if "." in obj
                else binding.endswith("." + signature)
            ):
                targets.append(link.get("to"))
        # An explicit project edge takes precedence over short java.lang names.
        if (
            not targets
            and receiver is not None
            and obj
            in (
                "Math",
                "java.lang.Math",
                "StrictMath",
                "java.lang.StrictMath",
                "Integer",
                "java.lang.Integer",
            )
        ):
            value = integral(obj.rsplit(".", 1)[-1], name, values)
            if name == "abs" and value < 0 and len(self.vm.observations) < 16:
                self.vm.observations.append(
                    [self.ref, self.line(n), "Math.abs", values[0], value]
                )
            return value
        check(len(targets) == 1 and isinstance(targets[0], str))
        target = targets[0]
        check(self.owner(target, len(args)) == obj.rsplit(".", 1)[-1])
        source = self.vm.sources[target]
        check(source["name"] == name)
        if receiver is None:
            check(source["path"] == self.vm.sources[self.ref]["path"])
        return Frame(self.vm, target, self.stack).call(values)
