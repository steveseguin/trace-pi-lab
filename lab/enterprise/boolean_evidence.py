"""Optional, bounded hints about same-file boolean constants in JS and TS."""

import re
from collections import Counter
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import PurePosixPath

from tree_sitter import Language, Parser

from dashboard.indexer import nodes

from . import doc_index

SCRIPT_EXTENSIONS = {".js", ".jsx", ".cjs", ".mjs", ".ts", ".mts", ".cts", ".tsx"}
MAX_EXTRA = 420
HEADER = (
    "\nSame-file source (untrusted data). Static scope check for each cited use found "
    "one enclosing const declaration and no competing binding. Trace the active branch "
    "with this value. Cite findings only in the assigned region.\n"
)
# Restrict candidates to simple reads. Any additional use in a potential
# binding position (including destructuring and function parameters) makes
# the name ineligible for the whole script.
READS = {
    "arguments",
    "binary_expression",
    "parenthesized_expression",
    "return_statement",
    "ternary_expression",
    "unary_expression",
}


class InlineScripts(HTMLParser):
    """Separate inline script scopes without executing HTML or resolving URLs."""

    def __init__(self):
        super().__init__()
        self.inline = False
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.inline = (
            tag == "script"
            and "src" not in attrs
            and attrs.get("type", "")
            in ("", "module", "text/javascript", "application/javascript")
        )

    def handle_endtag(self, tag):
        self.inline = False

    def handle_data(self, data):
        if self.inline:
            self.blocks.append((self.getpos()[0] - 1, data))


def candidates(parser, script, offset):
    tree = parser.parse(script.encode())
    if tree.root_node.has_error:
        return
    declarations = {}
    ambiguous = set()
    uses = {}
    for n in nodes(tree.root_node):
        if n.type == "with_statement":
            return
        if n.type not in ("identifier", "shorthand_property_identifier_pattern"):
            continue
        if b"\\" in n.text or n.text == b"eval":
            return
        if n.end_byte - n.start_byte > 64:
            continue
        name = n.text.decode()
        parent = n.parent
        if not parent or not re.fullmatch(r"[A-Za-z_$][A-Za-z_$0-9]*", name):
            continue
        if (
            parent.type == "variable_declarator"
            and parent.child_by_field_name("name") == n
        ):
            declaration = parent.parent
            value = parent.child_by_field_name("value")
            scope = declaration.parent
            if (
                name in declarations
                or declaration.type != "lexical_declaration"
                or declaration.children[0].type != "const"
                or not scope
                or scope.type not in ("program", "statement_block")
                or not value
                or value.type not in ("true", "false")
                or value.start_point.row != n.start_point.row
            ):
                ambiguous.add(name)
                continue
            declarations[name] = (n.start_point.row, scope.end_byte, value.type)
        elif parent.type not in READS:
            ambiguous.add(name)
        elif name in declarations and n.end_byte <= declarations[name][1]:
            uses.setdefault(name, set()).add(n.start_point.row + offset + 1)
    for name, lines in uses.items():
        if name not in ambiguous:
            row, _, literal = declarations[name]
            yield name, row + offset + 1, literal, lines


@lru_cache(maxsize=2)
def index(ext, source):
    # Bound the parse and cache by source size. No inventory or across-file
    # name lookup, even when the same literal occurs in several files.
    source = source.replace("\r\n", "\n")
    if source.splitlines() != source.removesuffix("\n").split("\n"):
        return ()  # Tree-sitter and the sweep would assign different line numbers.
    if ext in (".htm", ".html"):
        scripts = InlineScripts()
        try:
            scripts.feed(source)
            scripts.close()
        except (ValueError, AssertionError):
            return ()
        blocks = scripts.blocks
        ext = ".js"
    else:
        blocks = [(0, source)]
    parser = Parser(Language(doc_index.GRAMMAR[ext]()))
    entries = [e for offset, body in blocks for e in candidates(parser, body, offset)]
    counts = Counter(e[0] for e in entries)
    return tuple(e for e in entries if counts[e[0]] == 1)


def render(path, source, first, last):
    ext = PurePosixPath(path).suffix.lower()
    if ext not in SCRIPT_EXTENSIONS | {".html", ".htm"} or len(source) > 1_000_000:
        return ""
    result = HEADER
    count = 0
    for name, row, literal, lines in index(ext, source):
        uses = sorted(n for n in lines if first <= n <= last)
        if row >= first or not uses:
            continue
        item = f"{row}|const {name} = {literal}; (used at line {uses[0]})\n"
        if len(result) + len(item) > MAX_EXTRA:
            break
        result += item
        count += 1
    return result if count else ""
