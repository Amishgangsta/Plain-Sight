# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
# ============================================================
"""Plain-English reader for JSON files. Prints the same report shape as analyze.py: each top-level entry becomes a
section (shown where C++ functions are), each value a step tied to its lines in the source."""
import hashlib, json, re, sys
from pathlib import Path

MAX_ROWS = 600  # rows per section; the rest are summed up in one line
SHOWN_ITEMS = 3  # list items explained in full before the rest are summed up


class Node:
    def __init__(self, kind, start, end, value=None, children=None):
        self.kind, self.start, self.end, self.value, self.children = kind, start, end, value, children or []


def parse(text):
    """Small JSON parser that remembers where every value starts and ends (json.loads has already checked it)."""
    i = 0
    n = len(text)

    def ws():
        nonlocal i
        while i < n and text[i] in " \t\r\n﻿":
            i += 1

    def string():
        nonlocal i
        j = i + 1
        while text[j] != '"':
            j += 2 if text[j] == "\\" else 1
        s = json.loads(text[i : j + 1])
        i = j + 1
        return s

    def value():
        nonlocal i
        ws()
        start, c = i, text[i]
        if c == "{":
            i += 1
            kids = []
            ws()
            if text[i] == "}":
                i += 1
                return Node("object", start, i)
            while True:
                ws()
                k = string()
                ws()
                i += 1  # ':'
                kids.append((k, value()))
                ws()
                if text[i] == ",":
                    i += 1
                    continue
                i += 1  # '}'
                return Node("object", start, i, children=kids)
        if c == "[":
            i += 1
            kids = []
            ws()
            if text[i] == "]":
                i += 1
                return Node("array", start, i)
            while True:
                kids.append((None, value()))
                ws()
                if text[i] == ",":
                    i += 1
                    continue
                i += 1  # ']'
                return Node("array", start, i, children=kids)
        if c == '"':
            s = string()
            return Node("string", start, i, s)
        m = re.compile(r"-?\d+(\.\d+)?([eE][+-]?\d+)?|true|false|null").match(text, i)
        i = m.end()
        return Node("scalar", start, i, json.loads(m.group()))

    root = value()
    return root


def words(v):
    if v is None:
        return "empty (null)"
    if v is True:
        return "on (true)"
    if v is False:
        return "off (false)"
    if isinstance(v, (int, float)):
        return f"the number {v}"
    s = str(v)
    short = s if len(s) <= 120 else s[:117] + "…"
    if re.match(r"^[a-z][a-z0-9+.-]*://", s, re.I):
        return f"the web address “{short}”"
    if re.match(r"^(\.{0,2}/|~/|[A-Za-z]:\\)", s):
        return f"the path “{short}”"
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}(:\d+)?$", s):
        return f"the network address “{short}”"
    if re.match(r"^[\^~>=<v ]*\d+\.\d+(\.\d+)?([-+][\w.]+)?$", s):
        return f"version “{short}”"
    if not s:
        return "empty text"
    return f"“{short}”"


def plural(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def keys_text(keys, limit=6):
    keys = [f"“{k}”" for k in keys]
    if len(keys) > limit:
        return ", ".join(keys[:limit]) + f" and {len(keys) - limit} more"
    return ", ".join(keys[:-1]) + (" and " if len(keys) > 1 else "") + keys[-1] if keys else ""


def describe_list(node):
    kids = [c for _, c in node.children]
    if not kids:
        return "an empty list"
    kinds = {c.kind if c.kind != "scalar" else type(c.value).__name__ for c in kids}
    if kinds == {"object"}:
        shared = set.intersection(*({k for k, _ in c.children} for c in kids)) if kids else set()
        order = [k for k, _ in kids[0].children if k in shared]
        each = f", each with {keys_text(order)}" if order else ", each a group of settings"
        return f"a list of {plural(len(kids), 'item')}{each}"
    if kinds == {"string"}:
        return f"a list of {plural(len(kids), 'text entry', 'text entries')}: " + ", ".join(
            words(c.value) for c in kids[:6]
        ) + (f" and {len(kids) - 6} more" if len(kids) > 6 else "")
    if kinds <= {"int", "float"}:
        return f"a list of {plural(len(kids), 'number')}"
    return f"a list of {plural(len(kids), 'item')} of mixed kinds"


def describe(name, node):
    label = f"“{name}”" if isinstance(name, str) else f"Item {name}"
    if node.kind == "object":
        if not node.children:
            return "Group", f"{label} is an empty group"
        return "Group", f"{label} is a group of {plural(len(node.children), 'setting')}: {keys_text([k for k, _ in node.children])}"
    if node.kind == "array":
        return "List", f"{label} is {describe_list(node)}"
    return "Setting", f"{label} is set to {words(node.value)}"


PURPOSES = [
    ("package.json", "This is a Node.js package file: the project’s name, version, the commands it can run and the other packages it needs."),
    ("package-lock.json", "This is a Node.js lock file: it pins the exact version of every package the project installed."),
    ("tsconfig.json", "This is a TypeScript settings file: it tells the TypeScript compiler how to check and build the code."),
    ("compile_commands.json", "This is a C/C++ build record: the exact compile command used for each source file."),
    ("composer.json", "This is a PHP package file: the project’s details and the packages it needs."),
    ("manifest.json", "This is a manifest: it describes an app or browser extension, its name, version and permissions."),
    ("settings.json", "This is a settings file: each entry switches a feature on or off or sets a value."),
    ("launch.json", "This is an editor launch file: how the editor starts and debugs the program."),
    ("tasks.json", "This is an editor tasks file: commands the editor can run, such as build or test."),
]


def guess_purpose(path, root):
    for name, text in PURPOSES:
        if path.name.lower() == name:
            return text
    if root.kind == "object":
        keys = {k for k, _ in root.children}
        if {"name", "version"} <= keys:
            return "This looks like a description of a program or package: its name, version and related details."
        if {"type", "properties"} <= keys or "$schema" in keys:
            return "This looks like a schema or a file that follows one: it describes what shape other data must have."
        return f"This JSON file is a group of {plural(len(root.children), 'top-level entry', 'top-level entries')}."
    if root.kind == "array":
        return f"This JSON file is {describe_list(root)}."
    return f"This JSON file holds a single value: {words(root.value)}."


def analyze(path):
    data = path.read_bytes()
    text = data.decode("utf-8-sig", "replace")
    code = text.splitlines() or [""]
    lines_at = [0]
    for m in re.finditer("\n", text):
        lines_at.append(m.end())

    def line(pos):
        lo, hi = 0, len(lines_at) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if lines_at[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    base = dict(inferredIncludes=[], classes=[], hash=hashlib.sha256(data).hexdigest(), deps=[], code=code,
                build=dict(standard="JSON", source=None, macros=[], warnings=[]))
    try:
        json.loads(text)
    except ValueError as e:
        m = re.search(r"line (\d+) column (\d+)", str(e))
        where = f" (line {m.group(1)}, column {m.group(2)})" if m else ""
        return dict(base, functions=[], issues=[f"This is not valid JSON{where}: {str(e).split(':')[0]}."])
    root = parse(text)

    def rows_for(node, depth, out, name):
        if len(out) >= MAX_ROWS:
            return
        tag, body = describe(name, node)
        out.append(dict(line=line(node.start), end=line(max(node.start, node.end - 1)), tag=tag, body=body, when="", depth=depth))
        if node.kind == "object":
            for k, c in node.children:
                rows_for(c, depth + 1, out, k)
        elif node.kind == "array":
            for idx, (_, c) in enumerate(node.children[:SHOWN_ITEMS], 1):
                rows_for(c, depth + 1, out, idx)
            rest = node.children[SHOWN_ITEMS:]
            if rest:
                first, last = rest[0][1], rest[-1][1]
                out.append(dict(line=line(first.start), end=line(max(first.start, last.end - 1)), tag="List",
                                body=f"…and {plural(len(rest), 'more item')} like these", when="", depth=depth + 1))

    def section(name, title, node, signature):
        rows = []
        if node.kind == "object" and node.children:
            for k, c in node.children:
                rows_for(c, 0, rows, k)
        elif node.kind == "array" and node.children:
            rows_for(node, 0, rows, title)
        else:
            rows_for(node, 0, rows, name)
        if len(rows) >= MAX_ROWS:
            rows.append(dict(line=rows[-1]["line"], end=rows[-1]["end"], tag="Review", depth=0, when="",
                             body=f"Only the first {MAX_ROWS} entries of this section are explained."))
        return dict(name=name, title=title, signature=signature, usr=None, line=line(node.start),
                    end=line(max(node.start, node.end - 1)), calls=[], events=[], summary=None, role=[],
                    purpose=None, owner=None, fieldRefs=[], params=[], rows=rows)

    overview = section("Whole file", "Whole file", root, f"{path.name}   ·   {guess_purpose(path, root)}")
    overview["rows"] = [r for r in overview["rows"] if r["depth"] == 0] or overview["rows"]
    functions = [overview]
    if root.kind == "object":
        for k, c in root.children[:300]:
            _, summary = describe(k, c)
            functions.append(section(k, k, c, summary))
    elif root.kind == "array":
        for idx, (_, c) in enumerate(root.children[:300], 1):
            _, summary = describe(idx, c)
            functions.append(section(f"Item {idx}", f"Item {idx}", c, summary))
    issues = [] if len(getattr(root, "children", [])) <= 300 else ["Only the first 300 top-level entries are listed as sections."]
    return dict(base, functions=functions, issues=issues)


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1]))))
