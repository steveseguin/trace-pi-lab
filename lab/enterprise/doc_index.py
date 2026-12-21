"""Build source-linked function outlines once per file content, independent of scoring."""

import json
from pathlib import Path

from tree_sitter import Language, Parser
from dashboard.indexer import DEFS, GRAMMARS, func_name
from lab.v2.index import require

try:
    from tree_sitter_typescript import language_typescript, language_tsx
except ModuleNotFoundError as error:
    raise SystemExit(
        "Trace needs the TypeScript parser. Run ./install.sh or ./install.sh --manual, then restart Trace."
    ) from error

VERSION = 2
GRAMMAR = {
    **{k: v.language for k, v in GRAMMARS.items()},
    **{ext: GRAMMARS[".js"].language for ext in (".jsx", ".mjs", ".cjs")},
    **{ext: language_typescript for ext in (".ts", ".mts", ".cts")},
    ".tsx": language_tsx,
}
SCHEMA = """
create table if not exists doc_index(
 blob text, version int, state text, symbols text, count int, outline text,
 primary key(blob,version)) without rowid;
create table if not exists doc_notes(
 id integer primary key, path text,blob text,gen text,lo int,hi int,first int,last int,
 origin text,profile text,prompt text,note text,created text default current_timestamp);
create index if not exists doc_anchor on doc_notes(path,blob,lo,hi);
create table if not exists doc_decisions(
 note int, version int, state text, reason text, stamp text default current_timestamp,
 primary key(note,version)) without rowid;
create table if not exists doc_prompts(
 plan text, job int, attempt int, suffix text, primary key(plan,job,attempt)) without rowid;
create table if not exists doc_calls(
 id integer primary key,gen text,path text,lo int,hi int,profile text,prompt text,result text,
 stamp text default current_timestamp);
create index if not exists doc_receipts on doc_calls(gen,path,lo,hi);
"""

BRANCHES = {
    "if_statement": "IF",
    "elif_clause": "ELSE IF",
    "else_clause": "ELSE",
    "for_statement": "FOR",
    "for_in_statement": "FOR",
    "enhanced_for_statement": "FOR",
    "while_statement": "WHILE",
    "do_statement": "DO",
    "switch_statement": "SWITCH",
    "switch_expression": "SWITCH",
    "switch_case": "CASE",
    "switch_default": "DEFAULT",
    "try_statement": "TRY",
    "catch_clause": "CATCH",
    "except_clause": "EXCEPT",
    "finally_clause": "FINALLY",
    "with_statement": "WITH",
}
KINDS = {
    "return_statement": "RETURN",
    "throw_statement": "THROW",
    "raise_statement": "RAISE",
    "break_statement": "BREAK",
    "continue_statement": "CONTINUE",
    "yield_statement": "YIELD",
    "assert_statement": "ASSERT",
    "go_statement": "GO",
    "defer_statement": "DEFER",
    "variable_declarator": "SET",
    "assignment_statement": "SET",
    "short_var_declaration": "SET",
    "expression_statement": "DO",
}


def fragment(node, limit=135):
    if node is None:
        return ""
    text = " ".join(node.text[: limit * 4].decode("utf-8", "replace").split()).rstrip(
        ";"
    )
    return text if len(text) <= limit else text[: limit - 1] + "…"


def instruction(n):
    kind = n.type
    if kind in BRANCHES:
        cond = n.child_by_field_name("condition") or n.child_by_field_name("value")
        arg = fragment(cond)
        if not arg and kind not in (
            "else_clause",
            "finally_clause",
            "try_statement",
            "switch_default",
        ):
            head = (
                n.text[:400]
                .decode("utf-8", "replace")
                .partition("\n")[0]
                .split("{")[0]
                .strip()
                .rstrip(":")
            )
            arg = head.removeprefix(BRANCHES[kind].lower()).strip()[:135]
        return BRANCHES[kind], arg
    if kind in KINDS:
        op = KINDS[kind]
        text = fragment(n)
        if op == "DO":
            if n.named_children and n.named_children[0].type in (
                "assignment_expression",
                "assignment",
                "augmented_assignment",
                "update_expression",
            ):
                op = "SET"
            elif text.startswith("await "):
                op, text = "AWAIT", text[6:]
            elif n.named_children and n.named_children[0].type in (
                "call",
                "call_expression",
                "method_invocation",
            ):
                op = "CALL"
        elif op != "SET":
            text = text.removeprefix(op.lower()).strip()
        return op, text
    return None


def steps(body):
    if body.type not in (
        "block",
        "statement_block",
        "constructor_body",
        "compound_statement",
    ):
        return [[body.start_point.row + 1, 0, "RETURN", fragment(body)]], False
    output = []
    stack = [(body, 0)]
    while stack:
        task = stack.pop()
        if len(output) >= 48:
            return output, True
        if len(task) == 3:
            _, depth, line = task
            output.append([line, min(depth, 8), "ELSE", ""])
            continue
        node, level = task
        if node.type in DEFS:
            continue
        code = instruction(node)
        if code:
            output.append([node.start_point.row + 1, min(level, 8), *code])
            if node.type not in BRANCHES:
                continue
        for child in reversed(node.named_children):
            if child.type in (
                "else_clause",
                "elif_clause",
                "catch_clause",
                "except_clause",
                "finally_clause",
            ):
                stack.append((child, level))
            elif child == node.child_by_field_name("alternative"):
                stack.append((child, level + 1))
                stack.append((None, level, child.start_point.row + 1))
            else:
                stack.append((child, level + int(bool(code))))
    return output, False


def extract(path, source):
    factory = GRAMMAR.get(Path(path).suffix)
    if factory is None:
        return "lines", []
    root = Parser(Language(factory())).parse(source.encode()).root_node
    symbols = []
    stack = [(root, "")]
    while stack:
        node, owner = stack.pop()
        if node.type in (
            "class_declaration",
            "class_definition",
            "class",
            "struct_declaration",
        ):
            owner = fragment(node.child_by_field_name("name"))
        if node.type in DEFS:
            name = func_name(node)
            if name:
                params = fragment(
                    node.child_by_field_name("parameters")
                    or node.child_by_field_name("parameter")
                )
                if node.child_by_field_name(
                    "parameter"
                ) and not node.child_by_field_name("parameters"):
                    params = "(" + params + ")"
                name = (owner + "." if owner else "") + name[:160]
                instructions, partial = steps(node.child_by_field_name("body"))
                symbols.append(
                    dict(
                        name=name,
                        parameters=params,
                        start=node.start_point.row + 1,
                        end=node.end_point.row + 1,
                        steps=instructions,
                        truncated=partial,
                    )
                )
                owner = name[:160]
        stack.extend((child, owner) for child in reversed(node.named_children))
    return ("partial" if root.has_error else "parsed"), symbols


def ensure(db, path, blob, source):
    if db.execute(
        "select 1 from doc_index where blob=? and version=?", (blob, VERSION)
    ).fetchone():
        return False
    state, symbols = extract(path, source)
    db.execute(
        "insert or ignore into doc_index values(?,?,?,?,?,?)",
        (
            blob,
            VERSION,
            state,
            "\n".join(s["name"] for s in symbols),
            len(symbols),
            json.dumps(symbols, ensure_ascii=False),
        ),
    )
    return True


def build(db, gen):
    # Upgrade inventories created before the guide without reading a working tree.
    changed = 0
    while True:
        rows = db.execute(
            """select f.path,f.blob from files f left join doc_index d
          on f.blob=d.blob and d.version=? where f.gen=? and d.blob is null limit 64""",
            (VERSION, gen),
        ).fetchall()
        if not rows:
            return changed
        for path, blob in rows:
            with db:
                body = db.execute(
                    "select source from blobs where blob=?", (blob,)
                ).fetchone()
                require(body, "Indexed source missing.")
                changed += ensure(db, path, blob, body[0])


def get(db, path, blob):
    row = db.execute(
        "select state,outline from doc_index where blob=? and version=?",
        (blob, VERSION),
    ).fetchone()
    if row:
        return row[0], json.loads(row[1])
    return extract(
        path, db.execute("select source from blobs where blob=?", (blob,)).fetchone()[0]
    )
