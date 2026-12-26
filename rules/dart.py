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
"""Dart (2 and 3, also Flutter): from the parser's tree to everyday steps.

The parser lays a call out flat ("a", ".b", "(c)" side by side), nests operators from the right and puts the members of
a file beside each other. So its tree is first copied and put right (`copy_tree`). What it cannot read at all, such as
".name" for a choice of the expected type, is spelled so that it can, byte for byte (`prepare`)."""
import gc, re
from analyze_code import Steps
from phrases import CALLS, P, Act, Phrase, THIS, as_step, assign, binary, call, capital, closed, code as shown, fitted, grouped, inside, item, listed, member, new, q, sentences, set_to, unary, marked, may_change, stays
from rules.common import Common, YES_OR_NO


# ---- The tree, put right ----
class Node:
    """A part of the tree, copied from the parser's so that it can be put right. It answers like the parser's."""

    __slots__ = ("type", "children", "field", "parent", "id", "is_named", "is_error", "is_missing", "is_extra", "has_error",
                 "start_byte", "end_byte", "first_", "last_", "broken")

    def __init__(self, kind, source, field=None, named=True):
        self.type, self.field, self.parent, self.children = kind, field, None, []
        self.id = id(self)
        self.broken = False  # a part of this could not be read
        self.is_named = named
        self.is_error = self.is_missing = self.is_extra = self.has_error = False
        # Lines and columns are asked of the parser's node only when needed: a large file has a million parts.
        if isinstance(source, Node):
            self.first_, self.last_ = source.first_, source.last_
        else:
            self.first_ = self.last_ = source
        self.start_byte, self.end_byte = source.start_byte, source.end_byte

    start_point = property(lambda self: self.first_.start_point)
    end_point = property(lambda self: self.last_.end_point)

    def starts_as(self, other):
        self.start_byte, self.first_ = other.start_byte, other.first_

    def ends_as(self, other):
        self.end_byte, self.last_ = other.end_byte, other.last_

    @property
    def named_children(self):
        return [c for c in self.children if c.is_named]

    def child_by_field_name(self, name):
        return next((c for c in self.children if c.field == name), None)


def made(kind, children, field=None, first=None, last=None):
    """A new node around some parts."""
    node = Node(kind, first or children[0], field)
    node.ends_as(last or children[-1])
    node.children = children
    for c in children:
        c.parent = node
    return node


def extra(n):
    return n.is_extra and not n.is_error or "comment" in n.type


SUFFIXES = ("selector", "unconditional_assignable_selector", "conditional_assignable_selector", "argument_part")
# Values joined by signs: how tightly each sign holds, the loosest first.
PRECEDENCE = {"??": 1, "||": 2, "&&": 3, "==": 4, "!=": 4, "<": 5, ">": 5, "<=": 5, ">=": 5, "as": 5, "is": 5, "|": 6, "^": 7, "&": 8,
              "<<": 9, ">>": 9, ">>>": 9, "+": 10, "-": 10, "*": 11, "/": 11, "%": 11, "~/": 11}
JOINED = ("additive_expression", "multiplicative_expression", "shift_expression", "bitwise_and_expression", "bitwise_or_expression",
          "bitwise_xor_expression", "logical_and_expression", "logical_or_expression", "relational_expression", "equality_expression",
          "if_null_expression", "type_cast_expression", "type_test_expression")


def suffixed(value, suffix):
    """value.name, value(…), value[…] or value!, as one node around the value."""
    inner = suffix.children[0] if suffix.type == "selector" and suffix.children else suffix
    field, value.field = value.field, None
    if inner.type == "argument_part":
        kinds = next((c for c in inner.children if c.type == "type_arguments"), None)
        args = next((c for c in inner.children if c.type == "arguments"), None)
        if args is None:
            return made("unread", [value, inner], field, last=suffix)
        value.field, args.field = "function", "arguments"
        return made("call", [value, *([kinds] if kinds else []), args], field, last=suffix)
    if inner.type in ("unconditional_assignable_selector", "conditional_assignable_selector"):
        optional = inner.type[0] == "c"
        index = next((c for c in inner.children if c.type == "index_selector"), None)
        value.field = "object"
        mark = Node("?." if optional else ".", inner.children[0], named=False)
        if index is not None:
            keys = [c for c in index.children if c.is_named and not extra(c)]
            return made("index", [value, *([mark] if optional else []), *keys], field, last=suffix) if len(keys) == 1 else made("unread", [value, inner], field, last=suffix)
        name = next((c for c in inner.children if c.type == "identifier"), None)
        if name is None:
            return made("unread", [value, inner], field, last=suffix)
        name.field = "name"
        return made("member", [value, mark, name], field, last=suffix)
    if inner.type == "!":
        return made("bang", [value, inner], field, last=suffix)
    if inner.type == "type_arguments":
        return made("generic", [value, inner], field, last=suffix)
    return made("unread", [value, inner], field, last=suffix)


def fold(n):
    """Puts what follows a value, side by side with it, around it."""
    if n.type in ("enum_constant", "selector") or not any(c.type in SUFFIXES or c.type == "cascade_section" for c in n.children):
        return
    out = []
    for c in n.children:
        at = len(out) - 1
        while at >= 0 and extra(out[at]):
            at -= 1
        if c.type in SUFFIXES and at >= 0 and out[at].is_named and out[at].type not in ("cascade_section", "type_arguments", "prefix_operator", "label"):
            out[at] = suffixed(out[at], c)
        elif c.type == "cascade_section" and at >= 0 and out[at].is_named:
            target = out[at]
            if target.type == "cascade":
                target.children.append(c)
                c.parent = target
                target.ends_as(c)
            else:
                # "a ?? b..c()" works on all of "a ?? b", which the parser does not say.
                field, target.field = target.field, None
                out[at] = made("unread" if n.type in JOINED else "cascade", [target, c], field)
        else:
            out.append(c)
    n.children = out
    for c in out:
        c.parent = n


def sign_of(n, data):
    return data[n.start_byte : n.end_byte].decode("utf-8", "replace").strip()


def generic_call(n, data):
    """"foo<int>(x)" read as two comparisons: a < written against the name is not one."""
    kids = [c for c in n.children if not extra(c)]
    if n.type != "relational_expression" or len(kids) < 3 or sign_of(kids[1], data) != ">":
        return None
    left = [c for c in kids[0].children if not extra(c)]
    if kids[0].type != "relational_expression" or len(left) != 3 or sign_of(left[1], data) != "<" or left[0].end_byte != left[1].start_byte:
        return None
    # "foo<T>(x).y": what follows the brackets was put around them.
    around, group = [], kids[2]
    while group.type in ("member", "call", "index", "bang") and group.children:
        around.append(group)
        group = group.children[0]
    if group.type not in ("parenthesized_expression", "record_literal") or len(kids) != 3:
        return None
    kind = Node("type_arguments", left[1])
    kind.ends_as(kids[1])
    parts, last = [], []
    for c in group.children[1:-1]:
        if c.type == ",":
            parts.append(last)
            last = []
        elif not extra(c):
            last.extend([x for x in c.children if not extra(x)] if c.type == "record_field" else [c])
    values = [made("named_argument" if g[0].type == "label" else "argument", g) for g in [*parts, last] if g]
    args = made("arguments", values, "arguments", group, group)
    left[0].field = "function"
    result = made("call", [left[0], kind, args], None, last=group)
    for outer in reversed(around):
        first = outer.children[0]
        result.field, result.parent = first.field, outer
        outer.children[0] = result
        outer.starts_as(result)
        result = outer
    result.field = n.field
    return result


def regroup(top, data):
    """All the values and signs of one expression, joined again the way Dart reads them."""
    items = []  # ("value", node) / ("sign", node, word) / ("type", node, word, type node, negated)
    condition = None
    stack = [top]
    while stack:
        n = stack.pop()
        if isinstance(n, tuple):
            items.append(n)
            continue
        if n.type == "conditional_expression" and condition is None and not stack and n is not top:
            # "a && b ? c : d": the parser puts the question inside the &&.
            kids = [c for c in n.children if not extra(c)]
            condition = n
            stack.append(kids[0])
            continue
        if n.type not in JOINED:
            items.append(("value", n))
            continue
        kids = [c for c in n.children if not extra(c)]
        if n.type in ("type_cast_expression", "type_test_expression"):
            test = kids[-1]
            parts = [c for c in test.children if not extra(c)]
            if len(kids) != 2 or test.type not in ("type_cast", "type_test") or len(parts) < 2:
                items.append(("value", made("unread", kids, n.field)))
                continue
            negated = "!" in sign_of(parts[0], data)
            kind = made("type", parts[1:], None)
            stack.append(("type", parts[0], "as" if test.type == "type_cast" else "is", kind, negated))
            stack.append(kids[0])
            continue
        parts = []
        for c in kids:
            word = sign_of(c, data) if c.type.endswith("_operator") or not c.is_named else None
            parts.append(("sign", c, word) if word in PRECEDENCE else c)
        stack.extend(reversed(parts))
    values, signs = [], []

    def join():
        sign = signs.pop()
        b, a = values.pop(), values.pop()
        a.field, b.field = "left", "right"
        sign[1].field, sign[1].is_named = "operator", False
        values.append(made("binary_expression", [a, sign[1], b]))

    wants_value = True
    for entry in items:
        if entry[0] == "value":
            if not wants_value:
                return None
            values.append(entry[1])
            wants_value = False
        else:
            if wants_value:
                return None
            while signs and PRECEDENCE[signs[-1][2]] >= PRECEDENCE[entry[2]]:
                join()
            if entry[0] == "sign":
                signs.append(entry)
                wants_value = True
            else:
                value = values.pop()
                value.field = "value"
                entry[3].field = "type"
                node = made("is_expression" if entry[2] == "is" else "as_expression", [value, entry[3]])
                if entry[4]:
                    node.children.append(Node("!", entry[1], named=False))
                values.append(node)
    if wants_value:
        return None
    while signs:
        join()
    result = values[0]
    if condition is not None:
        kids = [c for c in condition.children if not extra(c)]
        result.field = "condition"
        result = made("conditional_expression", [result, *kids[1:]])
    return result


def grouped_members(n):
    """The parts of a file or a class stand side by side: a signature, its body, a ";". Each member becomes one node."""
    alone = ("class_definition", "mixin_declaration", "enum_declaration", "extension_declaration", "extension_type_declaration", "type_alias",
             "import_or_export", "part_directive", "part_of_directive", "library_name", "script_tag", "annotation", "ERROR", "enum_constant")
    out, unit = [], []

    def close():
        if unit:
            out.append(made("unit", unit[:]))
            del unit[:]

    for c in n.children:
        if extra(c) or c.type in ("{", "}") or c.type == "," and not unit:
            out.append(c)
        elif c.type in alone and not (c.type == "ERROR" and unit):
            close()
            out.append(c)
        elif c.type == ";":
            if unit:
                unit.append(c)
                close()
            else:
                out.append(c)
        else:
            unit.append(c)
            if c.type == "function_body":
                close()
    close()
    n.children = out
    for c in out:
        c.parent = n


# Parts that hold statements or members: a part that cannot be read is one of them, and the others are still told.
HOLDS = ("program", "block", "class_body", "extension_body", "enum_body", "switch_block", "function_body", "function_expression_body", "switch_statement_case", "switch_statement_default")


def scraps_beside(n):
    """What is left on a line that could not be read may mean anything: it is not told as a declaration."""
    parts = [c for c in n.children if not extra(c)]
    for i, c in enumerate(parts):
        if c.type not in ("unit", "local_variable_declaration", "expression_statement"):
            continue
        near = [b for b in parts[max(0, i - 1) : i] if b.is_error or b.broken and b.type == "unit"]
        same_line = any(b.end_point.row == c.start_point.row for b in near) or any(b.is_error and b.start_point.row == c.end_point.row for b in parts[i + 1 : i + 2])
        cut = not any(x.type == "function_body" for x in c.children) and not any(";" in (y.type for y in x.children) or x.type == ";" and x.end_byte > x.start_byte for x in [c, *c.children])
        if same_line or cut:
            c.type = "unread"


def is_label(n, data):
    kids = [c for c in n.children if not extra(c)]
    return len(kids) == 2 and kids[0].type == "identifier" and sign_of(kids[1], data) == ":"


def copy_tree(root, data, fine):
    def copy(source, field):
        node = Node(source.type, source, field, source.is_named)
        node.is_error, node.is_missing, node.is_extra, node.has_error = source.is_error, source.is_missing, source.is_extra, source.has_error
        return node

    top = copy(root, None)
    damaged = root.has_error
    stack, order = [(root, top)], []
    while stack:
        source, node = stack.pop()
        order.append(node)
        # A cursor gives each part and its name in one walk; asking by number would start at the first one every time.
        cursor = source.walk()
        more = cursor.goto_first_child()
        while more:
            c = cursor.node
            child = copy(c, cursor.field_name)
            child.parent = node
            node.children.append(child)
            if c.child_count:
                stack.append((c, child))
            else:
                order.append(child)
            more = cursor.goto_next_sibling()
    for n in reversed(order):
        for i, c in enumerate(n.children):
            if c.is_missing and c.type == "identifier" and c.parent.type == "constant_pattern":  # "Foo()" in a pattern
                fine.add(c.start_byte)
                c.is_missing = c.has_error = False
                c.type, c.is_named = "nothing", False
            elif c.is_error and is_label(c, data):
                fine.add(c.start_byte)
                c.type, c.is_error = "label_mark", False
            elif c.is_error and sign_of(c, data) == ";":
                fine.add(c.start_byte)
                c.type, c.is_error, c.is_extra, c.is_named = ";", False, False, False
        if not n.children:
            continue
        fold(n)
        for i, c in enumerate(n.children):
            swapped = generic_call(c, data) if c.type == "relational_expression" else None
            if swapped is not None:
                swapped.parent = n
                n.children[i] = swapped
        if n.type not in JOINED:
            for i, c in enumerate(n.children):
                if c.type in JOINED:
                    joined = regroup(c, data)
                    if joined is None:
                        c.type = "unread"
                    else:
                        joined.field, joined.parent = c.field, n
                        n.children[i] = joined
        if n.type in ("program", "class_body", "extension_body", "enum_body") or n.type == "ERROR" and n.parent is None:
            grouped_members(n)
        if n.type in ("program", "block", "class_body"):
            scraps_beside(n)
        if damaged and n.type not in HOLDS and any(c.is_error or c.is_missing or c.broken for c in n.children):
            if hasattr(Dart, "say_" + n.type) or hasattr(Dart, "step_" + n.type):
                n.type = "unread"
            else:
                n.broken = True
    return top


# ---- What the parser cannot read ----
QUIET = re.compile(rb"""//[^\n]*|/\*.*?\*/|r?'''.*?'''|r?\"\"\".*?\"\"\"|r'[^'\n]*'|r"[^"\n]*"|'(?:\\.|\$\{(?:[^{}'\n]|'[^'\n]*')*\}|[^'\\\n])*'|"(?:\\.|\$\{(?:[^{}"\n]|"[^"\n]*")*\}|[^"\\\n])*\"""", re.S)


def prepare(reading, grammar):
    """A few things the parser cannot read are spelled differently for it. Each keeps its place: the sentences are still
    made from the file as it is."""
    data = reading.data
    bare = QUIET.sub(lambda m: re.sub(rb"[^\n]", b"\x01", m[0]), data)
    # "class A extends B;" has no braces; they are put in, on the same line.
    ends = [m.end() - 1 for m in re.finditer(rb"(?m)^[ \t]*(?:(?:abstract|base|final|sealed|interface|mixin)[ \t]+)*class[ \t]+[^;{}=]*;", bare)]
    for at in reversed(ends):
        data = data[:at] + b"{}" + data[at + 1 :]
        bare = bare[:at] + b"{}" + bare[at + 1 :]
    reading.data = data
    out = bytearray(data)
    # ".name" where the kind is clear from around it (Dart 3.10).
    for m in re.finditer(rb"\.(?=[A-Za-z_])", bare):
        at = m.start()
        if at and (bare[at - 1 : at].isalnum() or bare[at - 1 : at] in b"_$)]}.?!>"):
            continue
        before = bare[max(0, at - 200) : at].rstrip()
        if before[-1:] in (b":", b"(", b",", b"[", b"{") and before[-2:] != b"?:" or before[-2:] in (b"=>", b"==", b"!=", b"??", b"&&", b"||") \
                or before[-1:] == b"=" and before[-2:-1] not in b"<>!=" or before[-1:] == b"?" and bare[at - 1 : at].isspace() \
                or re.search(rb"\b(?:return|case|const|await)$", before[-7:]):
            out[at] = ord("_")
    for m in re.finditer(rb"(?<=[\w>])\.new\b", bare):
        out[m.end() - 3 : m.end()] = b"nw_"
    # "when(…)" as the name of a function.
    for m in re.finditer(rb"\bwhen(?=\()", bare):
        before = bare[max(0, m.start() - 200) : m.start()].rstrip(b" \t\r")
        if not before.strip() or before[-1:] in (b"\n", b";", b"{", b"}") or before[-2:] == b"=>":
            out[m.start() : m.end()] = b"whe_"
    for m in re.finditer(rb"\bdeferred(?=[ \t\n]+as\b)", bare):
        out[m.start() : m.end()] = b" " * 8
    # "?value" in a list or a group (Dart 3.8): left out when it is missing.
    reading.unless_missing = set()
    for m in re.finditer(rb"[:,\[{]\s*(\?)(?=[A-Za-z_(])", bare):
        out[m.start(1)] = 32
        reading.unless_missing.add(m.end())
    # "map<int, String>(…)": two types written for a call are not read; they are put back after the name.
    reading.generics = {}
    for m in re.finditer(rb"(?<=\w)<[\w.?]+(?:,[ \t]*[\w.?]+)+>(?=\()", bare):
        reading.generics[m.start()] = m[0].decode("utf-8", "replace")
        out[m.start() : m.end()] = b" " * len(m[0])
    # A mark such as @Deprecated in front of an import or an export.
    reading.marks = []
    found, below = [], None
    for m in reversed(list(re.finditer(rb"(?m)^@([\w.]+)(\((?:[^()]|\([^()]*\))*\))?", bare))):  # from the last one up: a mark may stand above other marks
        gap = re.compile(rb"[\s\x01]*\n").match(bare, m.end())  # \x01: a comment
        if gap and (gap.end() == below or re.compile(rb"(?:export|import|library|part)\b").match(bare, gap.end())):
            below = m.start()
            found.append(m)
    for m in reversed(found):
        first, last = data.count(b"\n", 0, m.start()) + 1, data.count(b"\n", 0, m.end()) + 1
        args = data[m.start(2) + 1 : m.end(2) - 1].decode("utf-8", "replace") if m[2] else ""
        reading.marks.append((first, last, m[1].decode(), args))
        out[m.start() : m.end()] = re.sub(rb"[^\n]", b" ", m[0])
    # "library;" without a name.
    reading.libraries = []
    for m in re.finditer(rb"(?m)^[ \t]*library[ \t]*;", bare):
        reading.libraries.append(data.count(b"\n", 0, m.end()) + 1)
        out[m.start() : m.end()] = b" " * len(m[0])
    return bytes(out)


# ---- Words ----
KNOWN = {
    ("print", 1): "Print {0}", ("debugPrint", 1): "Print {0}", ("identical", 2): "{0} is the same object as {1}",
    ("max", 2): "the largest of {0} and {1}", ("min", 2): "the smallest of {0} and {1}",
    ("DateTime.now", 0): "the current date and time", ("Future.wait", 1): "the results once all of {0} finish",
    ("int.parse", 1): "the whole number in {0}", ("double.parse", 1): "{0} as a number", ("num.parse", 1): "{0} as a number",
}
KNOWN_ON = {
    ("toString", 0): "{0} as text", ("trim", 0): "{0} without spaces at the ends", ("toUpperCase", 0): "{0} in capitals",
    ("toLowerCase", 0): "{0} in lower case", ("split", 1): "{0} split at each {1}", ("replaceAll", 2): "{0} with {1} replaced by {2}",
    ("substring", 1): "the part of {0} from position {1} on", ("substring", 2): "the part of {0} from position {1} to just before {2}",
    ("contains", 1): "{0} contains {1}", ("containsKey", 1): "{0} has {1}", ("startsWith", 1): "{0} starts with {1}", ("endsWith", 1): "{0} ends with {1}",
    ("toList", 0): "{0} as a list", ("join", 0): "the items of {0} joined together", ("join", 1): "the items of {0} joined with {1}",
    ("round", 0): "{0} rounded to a whole number", ("floor", 0): "{0} rounded down", ("ceil", 0): "{0} rounded up", ("abs", 0): "{0} without its sign",
    ("toInt", 0): "{0} cut off to a whole number",
}
# Only for what the file shows to be a list, a set or a group: elsewhere "add" may mean anything.
ON_COLLECTION = {
    ("add", 1): "Put {1} into {0}", ("addAll", 1): "Put everything in {1} into {0}", ("remove", 1): "Remove {1} from {0}", ("clear", 0): "Empty {0}",
}
WITH_FUNCTION = {
    "map": "{0} with each item changed by {1}", "where": "the items of {0} that pass {1}", "firstWhere": "the first item of {0} that passes {1}",
    "any": "whether any item of {0} passes {1}", "every": "whether every item of {0} passes {1}",
}
WITH_VALUE = {
    "map": "{0}, for each {1} in {2}", "where": "the items (each called {1}) of {2} for which {0}", "firstWhere": "the first item (called {1}) of {2} for which {0}",
    "any": "whether {0} for any {1} in {2}", "every": "whether {0} for every {1} in {2}",
}
# What a small function handed to these, or under these names, gives back is used.
USES_RESULT = {*WITH_FUNCTION, "fold", "reduce", "expand", "sort", "lastWhere", "singleWhere", "indexWhere", "takeWhile", "skipWhile", "removeWhere",
               "retainWhere", "putIfAbsent", "generate", "compute", "builder", "create", "build", "expect", "act", "when", "thenAnswer", "selector"}
USED_AS = re.compile(r"\w*(?:[Bb]uilder|[Vv]alidator|[Ff]ormatter|[Ss]elector|When|Generate)$|create|compare|test|seed|expect|setUp|build|orElse|combine|onData|onError")
MAY_MISS = "{0} (if there is one)"
NUMBERS = ("decimal_integer_literal", "decimal_floating_point_literal", "hex_integer_literal")
DOES = ("{0}, after doing this to it: {1}",)


def lowered(act):
    """A step said in the middle of a sentence. "{0}, then {1}" begins with its first part."""
    if act.key == "{0}, then {1}" and isinstance(act.parts[0], Phrase):
        return type(act)(act.key, lowered(act.parts[0]), act.parts[1])
    return inside(act)


class Dart(Common):
    DEFINITIONS = ("class_definition", "mixin_declaration", "enum_declaration", "extension_declaration", "unit")
    CALLS = ("call",)
    NEW = ("new",)
    BLOCKS = ("block",)
    TEXTS = ("string_literal",)
    PLAIN = (*NUMBERS, "identifier", "true", "false", "null_literal")
    COMPOUND = ("binary_expression", "conditional_expression", "is_expression", "as_expression", "assignment_expression", "function_expression", "cascade", "throw_expression")
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON
    SELF = ("this",)
    SIGNS = {"&&": "and", "||": "or", "~/": "~/"}

    def __init__(self, reading):
        super().__init__(reading)
        self.kinds = {}  # name of a call -> the <types> written for it
        self.collections = set()  # names the file declares as lists, sets or groups
        self.built = set()  # "Class.name" of every constructor the file declares
        self.used = False  # the small function being put into words hands back a result that is used
        self.gives = None  # what the value of a case of a switch is called
        self.on_it = False  # reading what a cascade does to its object
        self.shaky = False  # parts of the file could not be read

    # ---- Looking at nodes ----
    def has(self, n, *words):
        return any(c.type in words for c in n.children)

    def inner(self, n):
        while n is not None and n.type == "parenthesized_expression" and self.kids(n):
            n = self.kids(n)[0]
        return n

    def type_text(self, nodes):
        if not nodes:
            return ""
        text = " ".join(self.r.data[nodes[0].start_byte : nodes[-1].end_byte].decode("utf-8", "replace").split())
        return shown(text) if "(" in text or "{" in text else text  # a type of functions or records is code

    def after(self, n, word):
        """The named parts after a sign."""
        kids, seen = [], False
        for c in n.children:
            if seen and c.is_named and not extra(c):
                kids.append(c)
            seen = seen or c.type == word
        return kids

    # ---- Simple values ----
    plain = Common.plain
    say_identifier = say_type_identifier = say_decimal_integer_literal = say_decimal_floating_point_literal = say_hex_integer_literal = plain
    say_symbol_literal = say_qualified = say_scoped_identifier = say_type = say_identifier_dollar_escaped = plain
    say_this = Common.say_this
    say_super = lambda self, n: P("the class this one is based on")

    def say_true(self, n):
        return P("true")

    def say_false(self, n):
        return P("false")

    def say_parenthesized_expression(self, n):
        kids = self.kids(n)
        return self.say(kids[0]) if len(kids) == 1 else self.r.unknown(n)

    def text_pieces(self, n):
        """The texts and the values written into them, or None."""
        data, at, end, out = self.r.data, n.start_byte, n.end_byte, []
        holes = {c.start_byte: c for c in n.children if c.type == "template_substitution"}
        opening = re.compile(rb"(r?)('''|\"\"\"|'|\")")
        while at < end:
            gap = re.compile(rb"(?:\s+|//[^\n]*|/\*.*?\*/)*", re.S).match(data, at, end)
            at = gap.end()
            if at >= end:
                break
            found = opening.match(data, at, end)
            if not found:
                return None
            raw, mark = found[1], found[2]
            start = at = found.end()
            if len(mark) == 3:
                first = re.compile(rb"[ \t]*\r?\n").match(data, at, end)  # a line end right after the quotes does not count
                start = at = first.end() if first else at
            piece = bytearray()
            while at < end and not data.startswith(mark, at):
                if data[at : at + 1] == b"\\" and not raw:
                    at += 2
                elif data[at : at + 1] == b"$" and not raw:
                    hole = holes.get(at)
                    if hole is None:
                        return None
                    if at > start:
                        out.append(("text", data[start:at].decode("utf-8", "replace")))
                    inner = [c for c in hole.children if c.is_named and not extra(c)]
                    if len(inner) != 1:
                        return None
                    out.append(("value", inner[0]))
                    start = at = hole.end_byte
                else:
                    at += 1
            if at > end or not data.startswith(mark, at):
                return None
            if at > start:
                out.append(("text", data[start:at].decode("utf-8", "replace")))
            at += len(mark)
        return out

    def say_string_literal(self, n):
        found = self.text_pieces(n)
        if found is None:
            return self.r.unknown(n)
        merged = []
        for kind, value in found:
            if kind == "text" and merged and merged[-1][0] == "text":
                merged[-1] = ("text", merged[-1][1] + value)
            else:
                merged.append((kind, value))
        if not any(kind == "value" for kind, _ in merged):
            return q(merged[0][1]) if merged else q("")
        parts = [q(v) if kind == "text" else self.bracketed(v) for kind, v in merged]
        return self.joined(parts) if len(parts) > 1 else P("the text {0}", parts[0])

    def is_text(self, n):
        return n.type == "string_literal"

    # ---- Lists, groups, records ----
    def elements(self, n):
        return [c for c in self.kids(n) if c.type not in ("type_arguments", "const_builtin", "nothing")]

    def say_list_literal(self, n):
        return self.entries_of(n, "list", self.elements(n))

    def say_set_or_map_literal(self, n):
        entries = self.elements(n)
        kinds = self.first(n, "type_arguments")
        mapping = any(self.has_pair(e) for e in entries) or (len(self.kids(kinds)) == 2 if kinds is not None else not entries)
        if not mapping and not entries:
            return P("an empty set")
        return self.entries_of(n, "group" if mapping else "set", entries)

    def entries_of(self, n, kind, entries):
        # A value that is left out when it is missing must say so: such a list is not merely counted.
        if any(e.start_byte in self.r.unless_missing for e in entries):
            return grouped(kind, [self.element(e) for e in entries])
        return self.group(n, kind, entries, self.element)

    def has_pair(self, e):
        stack = [e]
        while stack:
            at = stack.pop()
            if at.type == "pair":
                return True
            if at.type in ("if_element", "for_element"):
                stack.extend(at.named_children)
        return False

    def say_pair(self, n):
        key, value = self.part(n, "key"), self.part(n, "value")
        return set_to(self.unless_missing(key, self.side(key)), self.unless_missing(value, self.value(value))) if key is not None and value is not None else self.r.unknown(n)

    def element(self, e):
        if e.type in ("if_element", "for_element", "spread_element", "pair"):
            return self.say(e)
        return self.unless_missing(e, self.value(e))

    def unless_missing(self, n, text):
        return P(MAY_MISS, closed(text)) if n.start_byte in self.r.unless_missing else text

    def say_spread_element(self, n):
        values = self.kids(n)
        if not values:
            return self.r.unknown(n)
        text = P("everything in {0}", self.side(values[-1]))
        return P("{0}, if it is there", text) if self.has(n, "?") or self.data_at(n, b"...?") else text

    def data_at(self, n, what):
        return self.r.data[n.start_byte : n.start_byte + len(what)] == what

    def say_if_element(self, n):
        yes, no = self.part(n, "consequence"), self.part(n, "alternative")
        test = self.condition(n)
        if yes is None or test is None:
            return self.r.unknown(n)
        if no is not None:
            return P("{0} if {1}, otherwise {2}", closed(self.element(yes)), test, self.element(no))
        return P("{0}, but only if {1}", closed(self.element(yes)), test)

    def say_for_element(self, n):
        parts, body = self.first(n, "for_loop_parts"), self.part(n, "body")
        if parts is None or body is None:
            return self.r.unknown(n)
        value = closed(self.element(body))
        if self.has(parts, "in"):
            name, of = self.for_in(parts)
            if name is None:
                return self.r.unknown(n)
            return P("{0}, for each {1} in {2}", value, name, of)
        return P("{0}, for every round of this loop: {1}", value, self.loop_words(parts))

    def say_record_literal(self, n):
        fields = [c for c in self.kids(n) if c.type == "record_field"]
        if len(fields) != len(self.kids(n)) and not all(c.type in ("record_field", "const_builtin") for c in self.kids(n)):
            return self.r.unknown(n)
        texts = []
        for f in fields:
            label, values = self.first(f, "label"), [c for c in self.kids(f) if c.type != "label"]
            if len(values) != 1:
                return self.r.unknown(n)
            value = self.value(values[0])
            texts.append(set_to(self.label_name(label), value) if label is not None else value)
        return grouped("group", texts) if texts else P("an empty group")

    def label_name(self, label):
        return self.text(label).rstrip().rstrip(":").rstrip()

    # ---- Names, entries, signs ----
    def say_member(self, n):
        of, name = self.part(n, "object"), self.part(n, "name")
        word = self.text(name)
        optional = self.has(n, "?.")
        if of.type == "identifier" and self.capital(self.text(of)) and not optional and word != "new":
            return self.text(n)  # a value that belongs to a type, such as Icons.email
        on = self.side(of)
        if optional:
            on = P(MAY_MISS, on)
        if word == "new":
            return P("the function {0}", self.text(n))
        if word in ("isEmpty", "isNotEmpty"):
            return P("{0} is empty" if word == "isEmpty" else "{0} is not empty", closed(on))
        if word in ("first", "last"):
            return P("the first item of {0}" if word == "first" else "the last item of {0}", on)
        return self.owned(word, on, of)

    def owned(self, name, of, node=None):
        """"it’s name" would read as "it is name"."""
        return P("{1} of {0}", of, name) if getattr(of, "key", "") == "it" else member(name, of)

    def say_cascade_selector(self, n):
        inner = self.kids(n)
        if len(inner) == 1 and inner[0].type == "identifier":
            return P("{1} of {0}", P("it"), self.text(inner[0]))
        found = next((c for c in n.children if c.type == "index_selector"), None)
        keys = self.kids(found) if found is not None else []
        return item(self.say(keys[0]), P("it")) if len(keys) == 1 else self.r.unknown(n)

    def say_index(self, n):
        kids = self.kids(n)
        if len(kids) != 2:
            return self.r.unknown(n)
        of = self.side(kids[0])
        if self.has(n, "?."):
            of = P(MAY_MISS, of)
        return item(self.say(kids[1]), of, kids[1].type == "decimal_integer_literal")

    def say_bang(self, n):
        return P("{0}, stopping the program if it is missing", closed(self.side(self.kids(n)[0])))

    def say_generic(self, n):
        value, kinds = self.kids(n)[0], self.kids(n)[-1]
        return P("{0} for the type {1}", self.side(value), self.text(kinds).strip()[1:-1])

    def say_argument(self, n):
        kids = self.kids(n)
        return self.value(kids[0]) if len(kids) == 1 else self.r.unknown(n)

    def say_named_argument(self, n):
        label, values = self.first(n, "label"), [c for c in self.kids(n) if c.type != "label"]
        if label is None or len(values) != 1:
            return self.r.unknown(n)
        name = self.label_name(label)
        kept, self.used = self.used, bool(USED_AS.match(name))
        value = self.value(values[0])
        self.used = kept
        return set_to(name, value)

    def held(self, text):
        """"a, stopping the program if it is missing" keeps together inside a longer value."""
        return P("({0})", text) if getattr(text, "key", "") in ("{0}, stopping the program if it is missing", "{0}, if it is there", *DOES) else text

    def side(self, n):
        return self.held(super().side(n))

    def bracketed(self, n):
        return self.held(super().bracketed(n))

    def say_binary_expression(self, n):
        a, op, b = self.part(n, "left"), self.text(self.part(n, "operator")), self.part(n, "right")
        if op in ("&&", "||"):
            return binary(self.SIGNS[op], self.test(a, True), self.test(b, True))
        if op == "~/":
            left, right = self.side(a), self.side(b)
            return P("{0} divided by {1}, as a whole number", closed(left), right)
        return super().say_binary_expression(n)

    def test(self, n, within=False):
        if n.type == "binary_expression" and self.text(self.part(n, "operator")) == "~/":
            return P("{0} is true", self.say(n))
        return super().test(n, within)

    def say_is_expression(self, n):
        value, kind = self.part(n, "value"), self.part(n, "type")
        return P("{0} is not a kind of {1}" if self.has(n, "!") else "{0} is a kind of {1}", closed(self.side(value)), self.type_text([kind]))

    def say_as_expression(self, n):
        value, kind = self.part(n, "value"), self.part(n, "type")
        return P("{0} treated as {1}", *fitted("{0} treated as {1}", (self.side(value), self.type_text([kind]))))

    def say_conditional_expression(self, n):
        a, b = self.part(n, "consequence"), self.part(n, "alternative")
        kids = self.kids(n)
        if a is None or b is None or len(kids) != 3:
            return self.r.unknown(n)
        return self.choose(kids[0], a, b)

    def say_unary_expression(self, n):
        kids = self.kids(n)
        if len(kids) == 1:
            return self.say(kids[0])
        if len(kids) != 2:
            return self.r.unknown(n)
        op, value = self.text(kids[0]).strip(), kids[1]
        if op == "!":
            return unary("not", self.test(value))
        if op in ("-", "~"):
            return unary(op, self.side(value))
        if op in ("++", "--"):
            return P("{0} after adding one" if op == "++" else "{0} after taking away one", self.say(value))
        return self.r.unknown(n)

    def say_await_expression(self, n):
        kids = self.kids(n)
        if len(kids) != 1:
            return self.r.unknown(n)
        return P("the result of waiting for {0}", self.side(kids[0]))

    def say_postfix_expression(self, n):
        kids = self.kids(n)
        if len(kids) == 1:
            return self.say(kids[0])
        if len(kids) == 2 and kids[1].type == "postfix_operator":
            return P("{0}, which then goes up by one" if "++" in self.text(kids[1]) else "{0}, which then goes down by one", self.say(kids[0]))
        return self.r.unknown(n)

    def say_assignable_expression(self, n):
        kids = self.kids(n)
        return self.say(kids[0]) if len(kids) == 1 else self.r.unknown(n)

    def say_throw_expression(self, n):
        kids = self.kids(n)
        return P("raise {0}", self.say(kids[0])) if len(kids) == 1 else self.r.unknown(n)

    say_throw_expression_without_cascade = say_throw_expression

    def say_rethrow_expression(self, n):
        return P("Raise the same error again")

    def say_assignment_expression(self, n):
        target, value = self.part(n, "left"), self.part(n, "right")
        if target is None or value is None:
            return self.r.unknown(n)
        return P("{0} (now set to {1})", self.say(target), self.assigned(n))

    say_assignment_expression_without_cascade = say_assignment_expression

    def assigned(self, n):
        op = self.text(self.part(n, "operator")).strip()[:-1]
        value = self.value(self.part(n, "right"))
        if op == "~/":
            return P("{0} divided by {1}, as a whole number", closed(self.say(self.part(n, "left"))), value)
        return binary(op, self.say(self.part(n, "left")), value) if op else value

    def change(self, e):
        target, value = self.part(e, "left"), self.part(e, "right")
        if target is None or value is None:
            return self.r.unknown(e)
        op = self.text(self.part(e, "operator")).strip()[:-1]
        name = self.say(target)
        if op == "~/":
            return P("Set {0} to {1}", name, P("{0} divided by {1}, as a whole number", closed(name), self.side(value)))
        return assign(op or "=", name, self.side(value) if op else self.value(value))

    def step_of_change(self, n):
        kids = self.kids(n)
        sign = next((self.text(c) for c in kids if c.type in ("postfix_operator", "increment_operator")), "")
        target = next(c for c in kids if c.type not in ("postfix_operator", "increment_operator"))
        return Act("increase {0} by one" if "++" in sign else "decrease {0} by one", self.say(target)), kids[0].type != "increment_operator"

    def is_change(self, e):
        return e.type in ("unary_expression", "postfix_expression") and any(c.type in ("postfix_operator", "increment_operator") for c in e.children)

    # ---- switch and patterns ----
    def say_switch_expression(self, n):
        subject = self.subject(n)
        if subject is None:
            return self.r.unknown(n)
        self.r.apart(n, lambda steps: self.switch_cases(n, steps))
        return P("the outcome of the case chosen below using {0}", subject)

    def subject(self, n):
        found = self.part(n, "condition")
        return self.say(found) if found is not None else None

    def switch_cases(self, n, steps):
        with steps.inside():
            for case in (c for c in self.kids(n) if c.type == "switch_expression_case"):
                self.guard(case, steps, lambda case=case: self.switch_expression_case(case, steps))

    def switch_expression_case(self, case, steps):
        kids = case.children
        at = next(i for i, c in enumerate(kids) if c.type == "=>")
        values = [c for c in kids[at + 1 :] if c.is_named and not extra(c)]
        label = self.case_label(kids[:at])
        if len(values) != 1:
            return steps.unknown(case)
        value = values[0]
        steps.add("Case", label, (self.r.span(case)[0], max(self.r.span(case)[0], self.r.span(value)[0] - 1)))
        with steps.inside(label):
            if value.type in ("throw_expression", "throw_expression_without_cascade"):
                steps.add("Exit", self.raises(self.say(self.kids(value)[0]), steps), value)
            else:
                steps.add("Return", P("The outcome of this case is {0}", self.value(value)), value)

    def case_label(self, parts):
        parts = [c for c in parts if not extra(c) and c.type != "case_builtin"]
        guard = None
        for i, c in enumerate(parts):
            if c.type == "when":
                parts, guard = parts[:i], parts[i + 1 :]
                break
        if len(parts) == 1 and parts[0].type == "constant_pattern" and self.text(parts[0]) == "_":
            label = P("If no case matches")
        else:
            label = P("Case {0}", self.pattern(parts, parts[0] if parts else None))
        if guard is not None:
            label = P("{0}, but only if {1}", label, self.guard_test(guard))
        return label

    def guard_test(self, nodes):
        nodes = [c for c in nodes if c.is_named and not extra(c)]
        return self.test(nodes[0]) if len(nodes) == 1 else self.scraps(nodes)

    def pattern(self, parts, at):
        """A pattern written as a row of parts: "1 || 2", "> 3 && < 5"."""
        if not parts:
            return self.r.unknown(at) if at is not None else P("anything")
        for word, joined_by in (("logical_or_operator", "{0} or {1}"), ("logical_and_operator", "{0} and {1}")):
            groups, last = [], []
            for c in parts:
                if c.type == word:
                    groups.append(last)
                    last = []
                else:
                    last.append(c)
            if groups:
                groups.append(last)
                texts = [self.pattern(g, at) for g in groups]
                text = texts[0]
                for t in texts[1:]:
                    text = P(joined_by, text, t)
                return text
        first = parts[0]
        if first.type in ("relational_operator", "equality_operator") and len(parts) > 1:
            words = {">": "anything greater than {0}", "<": "anything less than {0}", ">=": "anything at least {0}", "<=": "anything at most {0}",
                     "==": "anything equal to {0}", "!=": "anything but {0}"}
            sign = self.text(first).strip()
            values = [c for c in parts[1:] if c.is_named]
            if sign in words and len(values) == 1:
                return P(words[sign], self.side(values[0]))
        elif len(parts) == 1:
            return self.say(first) if first.type.endswith("_pattern") else self.value(first)
        elif len(parts) == 2 and parts[1].type in ("?", "!"):
            inner = self.pattern(parts[:1], at)
            return P("{0}, if it is not missing" if parts[1].type == "?" else "{0}, stopping the program if it is missing", inner)
        return self.scraps(parts)

    def scraps(self, parts):
        self.r.doubt()
        return P("the code {0}", shown(" ".join(self.text(c) for c in parts)))

    def say_constant_pattern(self, n):
        text = self.text(n).strip()
        if text == "_":
            return P("anything")
        kids = self.kids(n)
        if len(kids) == 1:
            return self.value(kids[0])
        if len(kids) == 2 and self.text(kids[0]).strip() == "-":
            return unary("-", self.side(kids[1]))
        return self.r.unknown(n)

    def say_variable_pattern(self, n):
        kids = self.kids(n)
        name = self.text(kids[-1])
        kinds = [c for c in kids[:-1] if c.type not in ("final_builtin", "inferred_type")]
        if kinds:
            kind = self.type_text(kinds)
            return P("anything of the kind {0}", kind) if name == "_" else P("anything of the kind {0} (called {1})", kind, name)
        return P("anything") if name == "_" else P("anything (called {0})", name)

    def split_at_commas(self, inner):
        """The parts between the brackets of a pattern."""
        groups, last = [], []
        for c in inner:
            if c.type == ",":
                groups.append(last)
                last = []
            elif not extra(c) and c.type != "nothing":
                last.append(c)
        groups.append(last)
        return [g for g in groups if g and any(c.start_byte < c.end_byte for c in g)]

    def field_pattern(self, group, at):
        """name: pattern, :var name, or a pattern alone."""
        colon = next((i for i, c in enumerate(group) if c.type == ":"), None)
        if colon is None:
            return self.pattern(group, at)
        inner = self.pattern(group[colon + 1 :], at)
        if not colon:
            last = group[-1]
            while last.type != "variable_pattern" and self.kids(last):
                last = self.kids(last)[-1]
            return P("{0} matching {1}", self.text(self.kids(last)[-1]) if self.kids(last) else self.text(last), inner)
        return P("{0} matching {1}", self.side(group[0]) if group[0].type != "identifier" else self.text(group[0]), inner)

    def say_record_pattern(self, n):
        return P("a group of the parts {0}", listed(closed(self.field_pattern(g, n)) for g in self.split_at_commas(n.children[1:-1])))

    def say_list_pattern(self, n):
        items = [self.field_pattern(g, n) for g in self.split_at_commas(n.children[1:-1])]
        return P("a list of exactly the parts {0}", listed(closed(i) for i in items)) if items else P("an empty list")

    def say_map_pattern(self, n):
        return P("a group with at least {0}", listed(closed(self.field_pattern(g, n)) for g in self.split_at_commas(n.children[1:-1])))

    def say_rest_pattern(self, n):
        inner = self.kids(n)
        return P("any further entries, as {0}", self.say(inner[0])) if inner else P("any further entries")

    def say_object_pattern(self, n):
        at = next((i for i, c in enumerate(n.children) if c.type == "("), None)
        if at is None:
            return self.r.unknown(n)
        kind = self.type_text(n.children[:at])
        parts = [closed(self.field_pattern(g, n)) for g in self.split_at_commas(n.children[at + 1 : -1])]
        text = P("anything of the kind {0}", kind)
        return P("{0}, with {1}", text, listed(parts)) if parts else text

    def say_cast_pattern(self, n):
        kids = self.kids(n)
        return P("{0} treated as {1}", self.say(kids[0]), self.type_text(kids[1:])) if len(kids) > 1 else self.r.unknown(n)

    def say_null_check_pattern(self, n):
        return P("{0}, if it is not missing", self.pattern([c for c in self.kids(n)], n))

    def say_null_assert_pattern(self, n):
        return P("{0}, stopping the program if it is missing", self.pattern([c for c in self.kids(n)], n))

    def say_null_literal(self, n):
        return P("nothing (null)")

    # ---- Making objects ----
    def made_parts(self, n):
        """(type, name of the constructor or None, values) of new X.name(…)."""
        args = self.first(n, "arguments")
        head = [c for c in n.children if c is not args and c.type not in ("new", "const_builtin") and not extra(c)]
        dot = next((i for i, c in enumerate(head) if c.type == "."), None)
        kind = self.type_text(head[: dot if dot is not None else len(head)])
        name = self.text(head[-1]) if dot is not None else None
        return kind, name, self.arguments(args)

    def say_new(self, n):
        kind, name, args = self.made_parts(n)
        kind = f"{kind}.{name}" if name else kind
        return new(kind, self.values(args)) if args is not None else self.r.unknown(n)

    say_new_expression = say_const_object_expression = say_constructor_invocation = say_new

    # ---- Calls ----
    def arguments(self, n):
        out = []
        for c in self.kids(n) if n is not None else []:
            if c.type == "argument":
                inner = self.kids(c)
                out.append(inner[0] if len(inner) == 1 else c)
            else:
                out.append(c)
        return out

    def called(self, n):
        callee = self.part(n, "function")
        args = self.arguments(self.part(n, "arguments"))
        on, name = None, callee
        if callee.type == "member":
            on, name = self.part(callee, "object"), self.part(callee, "name")
        elif callee.type == "cascade_selector" and len(self.kids(callee)) == 1:
            name = self.kids(callee)[0]
        kinds = self.first(n, "type_arguments")
        if kinds is not None:
            self.kinds[name.id] = " ".join(self.text(kinds).split())
        return on, name, args

    def word(self, name):
        if name.type not in ("identifier",):
            return self.side(name)
        return self.text(name) + self.kinds.get(name.id, "") + self.r.generics.get(name.end_byte, "")

    def capital(self, word):
        word = word.lstrip("_$")
        return word[:1].isupper() and not (len(word) > 1 and word.isupper())

    def creates(self, name):
        word = self.text(name)
        return name.type == "identifier" and self.capital(word) and word not in self.own_names

    def unusual(self, a):
        return a.type in ("named_argument", "argument")

    def values(self, args):
        """A long call gets a row for each value."""
        if len(args) > 1 and self.r.span(args[-1])[1] - self.r.span(args[0])[0] >= 2 and (
                any(self.lines(a) > 1 for a in args) or (len(args) > 3 or any(a.type == "named_argument" for a in args)) and args[-1].end_byte - args[0].start_byte > 100):
            def rows(steps):
                with steps.inside():
                    for a in args:
                        self.guard(a, steps, lambda a=a: self.value_row(a, steps))

            self.r.apart((self.r.span(args[0])[0] - 1, self.r.span(args[-1])[1] + 1), rows)
            return [P("{0} values, listed below", len(args))]
        return [self.bracketed(a) for a in args] if len(args) != 1 else super().values(args)

    def value_row(self, a, steps):
        text = self.value(a)
        steps.add("Prepare", text if a.type == "named_argument" else P("Value: {0}", text), a)

    def known_receiver(self, on):
        """Whether the file says that this is a list, a set or a group."""
        if on is None:
            return False
        if on.type == "member" and self.part(on, "object").type == "this":
            on = self.part(on, "name")
        return on.type == "identifier" and self.text(on) in self.collections or on.type in ("list_literal", "set_or_map_literal")

    def special(self, on, base, word, args, effect):
        """Everyday sentences that need more than a table."""
        if any(map(self.unusual, args)):
            return None
        dotted = f"{self.text(base)}.{word}" if base is not None and base.type == "identifier" else word if base is None else None
        if dotted in ("int.tryParse", "double.tryParse", "num.tryParse") and len(args) == 1:
            inner = P("the whole number in {0}" if dotted[0] == "i" else "{0} as a number", self.value(args[0]))
            return P("{0}, or nothing if that fails", inner)
        if dotted == "Future.delayed" and len(args) in (1, 2):
            wait = self.value(args[0])
            if len(args) == 1:
                return P("a wait as long as {0} says", wait)
            kept, self.used = self.used, False
            then = self.value(args[1])
            self.used = kept
            return P("a wait as long as {0} says, followed by {1}", closed(wait), then)
        if on is None and word == "setState" and len(args) == 1 and word not in self.own_names and args[0].type == "function_expression" and effect:
            body = self.part(args[0], "body")
            block = self.first(body, "block") if body is not None else None
            if block is not None:
                def rows(steps):
                    with steps.inside():
                        self.block(block, steps)

                self.r.apart(block, rows)
                return Act("do the steps below, then draw this part of the screen again")
            value = self.arrow(args[0])
            return Act("{0}, then draw this part of the screen again", self.done(value)) if value is not None else None
        if on is None and word == "runApp" and len(args) == 1 and word not in self.own_names and effect:
            return Act("start the app, showing {0}", self.value(args[0]))
        if on is None or word in self.own_names:
            return None
        if len(args) == 1 and args[0].type == "function_expression":
            if word in WITH_FUNCTION:
                return self.over_items(on, word, args[0])
            if effect and word in ("then", "listen", "catchError"):
                kept, self.used = self.used, False
                function = self.value(args[0])
                self.used = kept
                words = {"then": "Once {0} has a result, hand it to {1}", "listen": "Each time {0} produces a value, hand it to {1}", "catchError": "If {0} fails, run {1}"}[word]
                return Act(words[0].lower() + words[1:], closed(on), function)
        if (word, len(args)) in ON_COLLECTION and effect and self.known_receiver(base):
            words = ON_COLLECTION[word, len(args)]
            values = fitted(words, [on, *map(self.value, args)])
            return Act(words[0].lower() + words[1:], *values)
        return None

    def over_items(self, on, name, function):
        """list.where((x) => …) and the like."""
        given = self.params(self.part(function, "parameters"))
        value = self.arrow(function)
        kept, self.used = self.used, True
        if len(given) == 1 and isinstance(given[0], str) and value is not None and self.lines(value) == 1:
            words = WITH_VALUE[name]
            inner = self.test(value) if name != "map" else self.value(value)
            text = P(words, closed(inner), given[0], closed(on))
        else:
            values = fitted(WITH_FUNCTION[name], (on, self.value(function)))
            text = P(WITH_FUNCTION[name], *values)
        self.used = kept
        return text

    def call(self, n, effect=False):
        links, at = [], n
        while at is not None and at.type == "call":
            on, name, args = self.called(at)
            callee = self.part(at, "function")
            safe = callee.type == "member" and self.has(callee, "?.")
            links.append((name, args, safe, at))
            # "a.b" in "a.b.c()" may itself hold calls: they are the next links.
            at = on
        links.reverse()
        base = at
        on = None
        if base is not None:
            on = self.side(base)
        left = []
        for i, (name, args, safe, node) in enumerate(links):
            last = i == len(links) - 1
            word = self.text(name) if name.type == "identifier" else None
            if word is not None and not left:
                there = P(MAY_MISS, on) if safe and on is not None else on
                subject = base if not i else links[i - 1][3]
                found = self.special(there, subject, word, args, effect and last)
                if found is None and not any(map(self.unusual, args)):
                    dotted = f"{self.text(base)}.{word}" if not i and base is not None else word if not i else None
                    found = self.known(there, dotted, word, args, effect and last)
                if found is not None:
                    on = found
                    continue
            if not i and base is None and self.creates(name) and name.type == "identifier":
                on = new(self.word(name), self.one_values(name, args))
                continue
            if word is not None and on is not None and not left and base is not None and not i and self.text(base) + "." + word in self.built:
                on = new(self.text(base) + "." + self.word(name), self.one_values(name, args))
                continue
            left.append((name, args, safe))
        if not left:
            return on
        if len(left) > 2 and self.r.span(left[-1][0])[0] - self.r.span(left[0][0])[0] > 2:
            if on is None:
                name, args, _ = left.pop(0)
                on = self.one_call(name, None, args)
            chain = [(name, args) for name, args, _ in left]
            if any(safe for _, _, safe in left):
                on = P(MAY_MISS, on)
            self.r.apart((self.r.span(chain[0][0])[0] - 1, self.r.span(n)[1] + 1), lambda steps: self.links(chain, steps))
            words = "the result of {0} calls in a row on {1}, listed below"
            return Act("make {0} calls in a row on {1}, listed below", len(chain), on) if effect else P(words, len(chain), on)
        text = None
        for i, (name, args, safe) in enumerate(left):
            if not i:
                text = self.one_call(name, P(MAY_MISS, on) if safe and on is not None else on, args)
            else:
                self.used = name.type == "identifier" and self.text(name) in USES_RESULT
                then = self.follow(text, name, args)
                self.used = False
                text = P("{0} (only if there is something to call it on)", then) if safe else then
        return text

    def one_values(self, name, args):
        kept, self.used = self.used, self.text(name) in USES_RESULT
        values = self.values(args)
        self.used = kept
        return values

    def one_call(self, name, on, args):
        kept, self.used = self.used, name.type == "identifier" and self.text(name) in USES_RESULT
        values = self.values(args)
        self.used = kept
        return call(self.word(name), on, values)

    def link(self, name, args):
        self.used = self.text(name) in USES_RESULT
        text = super().link(name, args)
        self.used = False
        return text

    def link_step(self, i, name, args):
        self.used = self.text(name) in USES_RESULT
        text = super().link_step(i, name, args)
        self.used = False
        return text

    def say_call(self, n):
        return self.call(n)

    # ---- Small functions ----
    def arrow(self, function):
        """The value after => in a function, if it is one."""
        body = self.part(function, "body")
        if body is None or not self.has(body, "=>"):
            return None
        values = self.kids(body)
        return values[0] if len(values) == 1 else None

    def params(self, n):
        """The names in a list of parameters, with what they are when nothing is given."""
        out = []
        stack = [n] if n is not None else []
        while stack:
            at = stack.pop(0)
            kids = at.children
            for i, c in enumerate(kids):
                if c.type == "formal_parameter":
                    name = self.param_name(c)
                    if i + 2 < len(kids) and kids[i + 1].type in ("=", ":"):
                        kept = len(self.r.later)
                        name = P("{0} (default {1})", name, self.value(kids[i + 2]))
                        del self.r.later[kept:]
                    out.append(name)
                elif c.type == "optional_formal_parameters":
                    stack.append(c)
        return out

    def param_name(self, c):
        found = self.part(c, "name")
        if found is None:
            inner = self.first(c, "constructor_param", "super_formal_parameter")
            ids = [x for x in self.kids(inner if inner is not None else c) if x.type == "identifier"]
            found = ids[-1] if ids else None
        if found is None:
            return P("the code {0}", shown(self.text(c)))
        return P("a part that is not kept") if self.text(found) == "_" else self.text(found)

    def say_function_expression(self, n):
        params, body = self.part(n, "parameters"), self.part(n, "body")
        if body is None:
            return self.r.unknown(n)
        used, self.used = self.used, False
        given = listed(self.params(params))
        block = self.first(body, "block")
        if block is not None:
            if not self.kids(block):
                return P("a function that does nothing")

            def rows(steps):
                self.in_function(block, steps, P("The function given {0}", given) if given else P("The function used here"), used)

            self.r.apart(block, rows)
            return P("a function given {0}, shown below", given) if given else P("a function, shown below")
        value = self.arrow(n)
        if value is None:
            return self.r.unknown(n)
        act = None
        if value.type in ("assignment_expression", "cascade", "throw_expression") or self.is_change(value):
            act = self.done(value)
        elif not used and value.type in ("call", "unary_expression"):
            kept = len(self.r.later)
            text = self.value(value)
            key = getattr(text, "key", "")
            chain = text.parts[0] if key == "{0}, then {1}" else None
            while getattr(chain, "key", "") in ("{0}, then {1}", "({0})"):
                chain = chain.parts[0]
            if key in CALLS or getattr(chain, "key", "") in CALLS or isinstance(text, Act) or key == "the result of waiting for {0}":
                del self.r.later[kept:]
                act = self.done(value)
            else:
                return P("a small function: given {0}, it gives {1}", given, text) if given else P("a small function that gives {0}", text)
        if act is not None:
            act = lowered(act)
            return P("a small function: given {0}, it does this: {1}", given, act) if given else P("a small function that does this: {0}", act)
        result = self.value(value)
        return P("a small function: given {0}, it gives {1}", given, result) if given else P("a small function that gives {0}", result)

    def in_function(self, block, steps, label, used):
        steps.add("Function", label, self.r.span(block), block)
        name, steps.name, places, self.places, gives = steps.name, P("this function"), self.places, [], self.gives
        self.gives = "Give back {0}" if used else None
        with steps.inside(label):
            self.block(block, steps)
        steps.name, self.places, self.gives = name, places, gives

    # ---- Cascades ----
    def cascade_parts(self, n):
        kids = self.kids(n)
        target, sections = kids[0], kids[1:]
        optional = self.data_at(sections[0], b"?..")
        return target, sections, optional

    def section_step(self, s):
        """What one "..something" does to the object."""
        kids = [c for c in s.children if c.is_named and not extra(c)]
        signs = [c for c in s.children if not c.is_named and c.type not in ("..", "?..")]
        operator = self.part(s, "operator") or next((c for c in s.children if c.type == "=" or c.type.endswith("=")), None)
        if operator is not None:
            at = s.children.index(operator)
            target = [c for c in s.children[:at] if c.is_named and not extra(c)]
            value = [c for c in s.children[at + 1 :] if c.is_named and not extra(c)]
            if len(target) != 1 or len(value) != 1:
                return self.r.unknown(s)
            op = self.text(operator).strip()[:-1]
            name = self.say(target[0])
            if op == "~/":
                return self.r.unknown(s)
            return assign(op or "=", name, self.side(value[0]) if op else self.value(value[0]))
        if len(kids) == 1 and not signs:
            if kids[0].type == "call" and self.part(kids[0], "function").type == "cascade_selector":
                _, name, args = self.called(kids[0])
                return as_step(call(self.word(name), P("it"), self.values(args)))
            if kids[0].type == "call":
                return as_step(self.chained(self.call(kids[0], True)))
            return as_step(self.say(kids[0]))
        return self.r.unknown(s)

    def say_cascade(self, n):
        target, sections, optional = self.cascade_parts(n)
        on = self.value(target)
        if optional:
            on = P(MAY_MISS, on)
        if len(sections) <= 2 and self.lines(n) == 1:
            acts = [inside(self.section_step(s)) for s in sections]
            text = acts[0] if len(acts) == 1 else P("{0}, then {1}", acts[0], acts[1])
        else:
            first = self.r.span(sections[0])[0]
            self.r.apart((first - 1, self.r.span(n)[1] + 1), lambda steps: self.section_rows(sections, steps))
            text = P("the steps below")
        return P("{0}, after doing this to it: {1}", closed(on), text)

    def section_rows(self, sections, steps):
        with steps.inside():
            for s in sections:
                self.guard(s, steps, lambda s=s: steps.add("Action", self.section_step(s), s))

    # ---- What a statement does ----
    def done(self, e):
        if e.type == "parenthesized_expression" and len(self.kids(e)) == 1:
            return self.done(self.kids(e)[0])
        if e.type in ("assignment_expression", "assignment_expression_without_cascade"):
            return self.change(e)
        if e.type in ("unary_expression", "postfix_expression"):
            if self.is_change(e):
                return capital(self.step_of_change(e)[0])
            if len(self.kids(e)) == 1:
                return self.done(self.kids(e)[0])
        if e.type == "await_expression" and len(self.kids(e)) == 1:
            inner = self.kids(e)[0]
            if inner.type == "call" and self.text(self.part(inner, "function")) == "Future.delayed" and len(self.called(inner)[2]) == 1:
                return P("Wait as long as {0} says", self.value(self.called(inner)[2][0]))
            return P("Wait for: {0}", self.side(inner))
        if e.type == "call":
            callee = self.part(e, "function")
            if callee.type == "member" and self.has(callee, "?."):
                on, name, args = self.called(e)
                if not self.safe_inside(on):
                    value = self.side(on)
                    found = self.special(value, on, self.text(name), args, True)
                    if found is None and not any(map(self.unusual, args)):
                        found = self.known(value, None, self.text(name), args, True)
                    return P("If {0} is set: {1}", value, inside(as_step(found if found is not None else self.one_call(name, value, args))))
            return as_step(self.chained(self.call(e, True)))
        if e.type == "rethrow_expression":
            return P("Raise the same error again")
        if e.type == "throw_expression" and len(self.kids(e)) == 1:
            return P("Raise {0}", self.say(self.kids(e)[0]))
        return as_step(self.say(e))

    def safe_inside(self, n):
        while n is not None and n.type in ("call", "member", "index", "bang"):
            if n.type == "member" and self.has(n, "?."):
                return True
            n = self.part(n, "function", "object") or (self.kids(n) or [None])[0]
        return False

    def guard(self, n, steps, add):
        before = len(steps.rows)
        kept = len(self.r.later)
        try:
            add()
        except (*self.FAILURES, StopIteration) as e:
            self.failed(n, e)
            del steps.rows[before:]
            del self.r.later[kept:]
            steps.unknown(n)

    def step_expression_statement(self, n, steps):
        kids = self.kids(n)
        if not kids:
            return self.r.cover(*self.r.span(n))
        if len(kids) != 1:
            return steps.unknown(n)
        self.guard(n, steps, lambda: self.expression(n, kids[0], steps))

    def expression(self, n, e, steps):
        if e.type in ("throw_expression", "throw_expression_without_cascade"):
            return steps.add("Exit", self.raises(self.say(self.kids(e)[0]), steps), n)
        if e.type == "rethrow_expression":
            return steps.add("Exit", P("Raise the same error again"), n)
        if e.type == "cascade":
            target, sections, optional = self.cascade_parts(e)
            on = self.value(target)
            label = P("If {0} is set, do the steps below on it", on) if optional else P("Do the steps below on {0}", on)
            steps.add("Action", label, (self.r.span(n)[0], max(self.r.span(n)[0], self.r.span(sections[0])[0] - 1)) if self.lines(n) > 1 else n)
            self.section_rows(sections, steps)
            return self.r.cover(*self.r.span(n)) if self.lines(n) == 1 else None
        if e.type == "switch_expression":
            subject = self.subject(e)
            steps.add("Branch", P("Choose a case using {0}", subject), n, self.first(e, "switch_expression_case"))
            return self.switch_cases(e, steps)
        if e.type == "pattern_assignment":
            return self.pattern_assignment(e, steps)
        steps.add("Action", self.done(e), n)

    def salvage(self, n, steps):
        """In a part that cannot be read, only whole classes and functions are told: a loose word may mean anything."""
        def whole(c):
            return c.type != "unit" or any(x.type == "function_body" for x in c.children) and any(x.type.endswith("_signature") for x in self.items(c))

        found = [c for c in self.kids(n) if c.type in self.DEFINITIONS and whole(c)]
        for c in found:
            self.step(c, steps)
        if not found:
            steps.unknown(n)

    def step_empty(self, n, steps):
        self.r.cover(*self.r.span(n))

    # Where the parser keeps the marks in front of a definition inside it.
    MARKED = ("class_definition", "mixin_declaration", "enum_declaration", "enum_constant", "extension_declaration", "extension_type_declaration", "type_alias")

    def marks_before(self, n, steps):
        for c in n.children:
            if c.type == "annotation":
                self.step_annotation(c, steps)

    def step(self, n, steps):
        if n.type in self.MARKED and not n.is_error:
            self.marks_before(n, steps)
        return super().step(n, steps)

    def block(self, n, steps, skip=None):
        if n.is_error:
            return self.salvage(n, steps)
        if n.type != "block":
            return self.step(n, steps)
        for c in self.kids(n):
            if c.type == "label_mark":
                name = self.text(c).rstrip().rstrip(":").rstrip()
                steps.add("Prepare", P("The part below is called {0}", name), c)
            else:
                self.step(c, steps)

    def step_block(self, n, steps):
        self.block(n, steps)

    def step_label_mark(self, n, steps):
        steps.add("Prepare", P("The part below is called {0}", self.text(n).rstrip().rstrip(":").rstrip()), n)

    # variables
    def declared(self, n):
        """(words before the name, type nodes) of a declaration."""
        words = {self.text(c).strip() for c in n.children if c.type in ("const_builtin", "final_builtin", "late", "static", "external", "covariant", "abstract", "inferred_type")}
        kinds = [c for c in n.children if c.type in ("type_identifier", "type_arguments", "nullable_type", "function_type", "record_type", ".")]
        return words, kinds

    def step_local_variable_declaration(self, n, steps):
        self.guard(n, steps, lambda: self.local(n, steps))

    def local(self, n, steps):
        found = [c for c in self.kids(n) if c.type != "nothing"]
        if len(found) != 1:
            return steps.unknown(n)
        inner = found[0]
        if inner.type == "pattern_variable_declaration":
            return self.pattern_declaration(n, inner, steps)
        if inner.type != "initialized_variable_definition":
            return steps.unknown(n)
        words, kinds = self.declared(inner)
        more = [c for c in self.kids(inner) if c.type == "initialized_identifier"]
        name = self.part(inner, "name")
        if name is None:
            return steps.unknown(n)
        values = [c for c in self.after(inner, "=") if c.type != "initialized_identifier"]
        first_end = values[0] if values else name
        at = (self.r.span(inner)[0], self.r.span(first_end)[1]) if more else n
        self.variable(steps, self.text(name), values, kinds, words, at, inner)
        for m in more:
            ids = self.kids(m)
            self.variable(steps, self.text(ids[0]), ids[1:], kinds, words, m, m)

    def variable(self, steps, name, values, kinds, words, at, node, field=None):
        if len(values) > 1:
            return steps.unknown(node)
        kind = self.type_text(kinds)
        if not values:
            if not field and self.shaky and not self.surely(node):  # "a b;" in a file with unreadable parts may be any two words
                return steps.unknown(node)
            if field:
                text = self.changing(field, words)
            else:
                text = P("Declare {0} as {1}", name, kind) if kind else P("Declare {0}", name)
                if "late" in words:
                    text = P("{0}, given its value later", text)
            return steps.add("Prepare", text, at)
        kept = self.used
        value = self.value(values[0])
        self.used = kept
        if field:
            text = P("{0}, starting as {1}", field, value)
        elif "const" in words:
            text = P("The fixed value {0} is {1}", name, value)
        elif "late" in words:
            text = P("{0}, worked out on first use as {1}", P("Declare {0}", name), value)
        else:
            text = P("Set {0} to {1}", name, value)
        steps.add("Prepare", self.changing(text, words), at)

    def changing(self, text, words):
        return text if {"final", "const"} & words else may_change(text)

    def surely(self, node):
        """Whether "a b;" is a declaration although the file has unreadable parts: "String? b;" can be nothing else, and in a
        function without such parts there is no reason for doubt."""
        kinds = [c for c in node.children if c.type in ("nullable_type", "type_arguments")]
        at = node
        while at.parent is not None:
            at = at.parent
            if at.type == "function_body":
                return not at.has_error
            if at.type == "unit":
                kinds += [c for c in at.children if c.type in ("nullable_type", "type_arguments")]
        return bool(kinds)

    def pattern_assignment(self, n, steps):
        """(a, b) = f();"""
        pattern = next((c for c in self.kids(n) if c.type.endswith("_pattern")), None)
        values = self.after(n, "=")
        names = self.pattern_names(pattern) if pattern is not None else None
        if not names or len(values) != 1:
            return steps.unknown(n)
        steps.add("Action", P("Set {0}, in this order, to the items of {1}", listed(names), self.value(values[0])), n)

    def pattern_names(self, n):
        """The names of a pattern of plain names, or None."""
        if n.type not in ("record_pattern", "list_pattern"):
            return None
        names = []
        for group in self.split_at_commas(n.children[1:-1]):
            if len(group) != 1 or group[0].type not in ("constant_pattern", "variable_pattern"):
                return None
            found = self.kids(group[0])
            if not found or found[-1].type != "identifier":
                return None
            names.append(P("a part that is not kept") if self.text(found[-1]) == "_" else self.text(found[-1]))
        return names

    def object_fields(self, pattern):
        """[(field, name)] of "Point(:x, y: other)", when every part only takes a value out."""
        if pattern.type != "object_pattern":
            return None
        at = next((i for i, c in enumerate(pattern.children) if c.type == "("), None)
        out = []
        for group in self.split_at_commas(pattern.children[at + 1 : -1]) if at is not None else []:
            last = group[-1]
            found = self.kids(last) if last.type in ("variable_pattern", "constant_pattern") else []
            if not found or found[-1].type != "identifier" or len(group) not in (2, 3) or group[-2].type != ":" or self.text(found[-1]) == "_":
                return None
            out.append((self.text(group[0]) if len(group) == 3 else self.text(found[-1]), self.text(found[-1])))
        return out

    def pattern_declaration(self, n, inner, steps):
        kids = self.kids(inner)
        pattern = next((c for c in kids if c.type.endswith("_pattern")), None)
        values = self.after(inner, "=")
        if pattern is None or len(values) != 1:
            return steps.unknown(n)
        names = self.pattern_names(pattern)
        parts = self.object_fields(pattern) if values[0].type == "identifier" else None
        if parts:
            for field, name in parts:
                steps.add("Prepare", P("Set {0} to {1}", name, member(field, self.say(values[0]))), n)
            return
        if names:
            text = P("Take the items {0}, in this order, from {1}", listed(names), self.value(values[0]))
        else:
            text = P("Split {0} into the shape of {1}", self.value(values[0]), self.say(pattern))
        steps.add("Prepare", text, n)

    def step_local_function_declaration(self, n, steps):
        def add():
            found = self.first(n, "lambda_expression")
            signature, body = self.part(found, "parameters"), self.part(found, "body")
            name = self.text(self.part(signature, "name"))
            steps.add("Prepare", P("Define the function {0}", name), n, body)
            given = self.params(self.first(signature, "formal_parameter_list"))
            self.function_body(name, n, signature, body, given, steps, local=True)

        self.guard(n, steps, add)

    # if
    def condition(self, n):
        """The test between the brackets of an if, with "case" and "when"."""
        kids, inside_, depth = [], False, 0
        for c in n.children:
            if c.type == "(" and not inside_:
                inside_ = True
            elif c.type == ")":
                break
            elif inside_ and not extra(c):
                kids.append(c)
        if not kids:
            return None
        if len(kids) == 1:
            return self.test(kids[0])
        case = next((i for i, c in enumerate(kids) if c.type == "case"), None)
        if case != 1:
            return None
        rest = kids[2:]
        when = next((i for i, c in enumerate(rest) if c.type == "when"), None)
        guard = None
        if when is not None:
            rest, guard = rest[:when], rest[when + 1 :]
        text = P("{0} fits the pattern {1}", closed(self.side(kids[0])), self.pattern(rest, n))
        return P("{0}, but only if {1}", text, self.guard_test(guard)) if guard is not None else text

    def step_if_statement(self, n, steps):
        self.guard(n, steps, lambda: self.if_steps(n, steps))

    def if_steps(self, n, steps, again=None):
        test, body, other = self.condition(n), self.part(n, "consequence"), self.part(n, "alternative")
        if test is None or body is None:
            return steps.unknown(again or n)
        label = P("Otherwise, if {0}" if again else "If {0}", test)
        steps.add("Else" if again else "Check", label, again or n, body, test=bool(again))
        self.body(label, body, steps)
        if other is None:
            return
        if other.type == "if_statement":
            at = made("else", [other])
            at.start_byte, at.first_ = body.end_byte, body.last_
            return self.if_steps(other, steps, other)
        label = P("Otherwise")
        steps.add("Else", label, other, other)
        self.body(label, other, steps)

    def empty(self, body):
        return body.type == "block" and not self.kids(body)

    def body(self, label, body, steps, kind=None):
        with steps.inside(label):
            if self.empty(body):
                return steps.add("Prepare", P("Do nothing here"), body)
            if kind:
                with self.place(kind):
                    self.block(body, steps)
            else:
                self.block(body, steps)

    # loops
    def for_in(self, parts):
        kids = parts.children
        at = next(i for i, c in enumerate(kids) if c.type == "in")
        of = [c for c in kids[at + 1 :] if c.is_named and not extra(c)]
        before = [c for c in kids[:at] if c.is_named and not extra(c) and c.type != "annotation"]
        if len(of) != 1 or not before:
            return None, None
        last = before[-1]
        if last.type.endswith("_pattern"):
            names = self.pattern_names(last)
            name = P("the parts {0}", listed(names)) if names else self.say(last)
        else:
            name = self.text(last)
        return name, self.say(of[0])

    def loop_words(self, parts):
        kids = [c for c in parts.children if not extra(c) and c.type not in ("(", ")")]
        start, rest = [], kids
        init = next((c for c in kids if c.type == "local_variable_declaration"), None)
        if init is not None:
            inner = self.kids(init)[0]
            name, values = self.part(inner, "name"), [c for c in self.after(inner, "=") if c.type != "initialized_identifier"]
            start = [set_to(self.text(name), self.value(values[0]))] if values else [self.text(name)]
            for m in (c for c in self.kids(inner) if c.type == "initialized_identifier"):
                ids = self.kids(m)
                start.append(set_to(self.text(ids[0]), self.value(ids[1])) if len(ids) > 1 else self.text(ids[0]))
            rest = kids[kids.index(init) + 1 :]
        elif ";" in [c.type for c in kids]:
            at = [c.type for c in kids].index(";")
            start = [self.say(c) for c in kids[:at] if c.is_named]
            rest = kids[at + 1 :]
        test, after, seen = [], [], False
        for c in rest:
            if c.type == ";":
                seen = True
            elif c.is_named:
                (after if seen else test).append(c)
        words = [P("Start with {0}", listed(start)) if start else None, P("Repeat while {0}", self.test(test[0])) if test else P("Repeat forever"),
                 P("After each round, {0}", listed(self.after_round(after))) if after else None]
        return sentences(*words)

    def step_for_statement(self, n, steps):
        def add():
            parts, body = self.first(n, "for_loop_parts"), self.part(n, "body")
            if parts is None or body is None:
                return steps.unknown(n)
            if self.has(parts, "in"):
                name, of = self.for_in(parts)
                if name is None:
                    return steps.unknown(n)
                label = P("For each {0} in {1}, waiting for each one", name, of) if self.has(n, "await") else P("For each {0} in {1}", name, of)
            else:
                label = self.loop_words(parts)
            steps.add("Loop", label, n, body)
            self.body(label, body, steps, "loop")

        self.guard(n, steps, add)

    def step_while_statement(self, n, steps):
        def add():
            test, body = self.part(n, "condition"), self.part(n, "body")
            forever = self.text(test).strip("() ") == "true"
            label = P("Repeat forever") if forever else P("Repeat while {0}", self.test(test))
            steps.add("Loop", label, n, body)
            self.body(label, body, steps, "loop")

        self.guard(n, steps, add)

    def step_do_statement(self, n, steps):
        def add():
            body, test = self.part(n, "body"), self.part(n, "condition")
            label = P("Do the following, then repeat while {0}", self.test(test))
            steps.add("Loop", label, n, body)
            self.r.cover(self.r.span(body)[1], self.r.span(n)[1])
            self.body(label, body, steps, "loop")

        self.guard(n, steps, add)

    # switch
    def step_switch_statement(self, n, steps):
        def add():
            subject, body = self.subject(n), self.part(n, "body")
            if subject is None or body is None:
                return steps.unknown(n)
            steps.add("Branch", P("Choose a case using {0}", subject), n, body)
            cases = [c for c in self.kids(body) if c.type in ("switch_statement_case", "switch_statement_default", "label_mark")]
            with steps.inside():
                waiting = []
                for i, case in enumerate(cases):
                    if case.type == "label_mark":
                        self.step(case, steps)
                        continue
                    self.guard(case, steps, lambda: self.switch_case(case, waiting, i == len(cases) - 1, steps))
            for other in self.kids(body):
                if other.type not in ("switch_statement_case", "switch_statement_default", "label_mark"):
                    self.step(other, steps)

        self.guard(n, steps, add)

    def switch_case(self, case, waiting, last, steps):
        kids = case.children
        colons = [i for i, c in enumerate(kids) if c.type == ":"]
        if not colons:
            return steps.unknown(case)
        at = colons[-1] if case.type == "switch_statement_default" else colons[0]
        statements = [c for c in kids[at + 1 :] if c.is_named and not extra(c)]
        head = kids[: at + 1]
        for c in head:
            if c.type == "label":
                steps.add("Prepare", P("The part below is called {0}", self.label_name(c)), c)
        if case.type == "switch_statement_default":
            label = P("If no case matches")
        else:
            label = self.case_label([c for c in kids[:at] if c.type != "label"])
        if not statements and not last:
            waiting.append(label)
            return steps.add("Case", P("{0}: do the same as for the next case", label), case)
        waiting.clear()
        first = statements[0] if statements else None
        end = (self.r.span(case)[0], max(self.r.span(case)[0], self.r.span(first)[0] - 1)) if first is not None else case
        steps.add("Case", label, end)
        self.r.cover(*self.r.span(end) if isinstance(end, tuple) else self.r.span(end))
        with steps.inside(label), self.place("choice"):
            if not statements:
                steps.add("Prepare", P("Do nothing here"), case)
            for s in statements:
                self.step(s, steps)

    # try
    def step_try_statement(self, n, steps):
        def add():
            body = self.part(n, "body")
            if body is None:
                return steps.unknown(n)
            handled = self.has(n, "on", "catch_clause")
            steps.add("Try", P("Try the following steps"), n, body)
            self.body(None, body, steps, "try" if handled else None)
            kids = [c for c in n.children if c is not body and not extra(c) and c.type != "try"]
            kind, caught, start = [], None, None
            for c in kids:
                if c.type == "on":
                    start = c
                elif c.type == "catch_clause":
                    caught, start = c, start or c
                elif c.type == "block":
                    self.handler(start or c, kind, caught, c, steps)
                    kind, caught, start = [], None, None
                elif c.type == "finally_clause":
                    inner = self.first(c, "block")
                    if inner is None:
                        steps.unknown(c)
                        continue
                    self.finish(c, inner, steps)
                elif start is not None:
                    kind.append(c)
                else:
                    steps.unknown(c)

        self.guard(n, steps, add)

    def handler(self, start, kind, caught, body, steps):
        error = self.type_text(kind) if kind else P("an error")
        names = []
        if caught is not None:
            found = self.first(caught, "catch_parameters")
            names = [self.text(c) for c in self.kids(found) if c.type == "identifier"] if found is not None else []
        if len(names) == 2:
            label = P("If the preceding steps raise {0} (called {1}, with the record of where it happened called {2}), handle it here", error, names[0], names[1])
        elif names:
            label = P("If the preceding steps raise {0} (called {1}), handle it here", error, names[0])
        else:
            label = P("If the preceding steps raise {0}, handle it here", error)
        at = (self.r.span(start)[0], max(self.r.span(start)[0], self.r.span(body)[0]))
        steps.add("Catch", label, at, body)
        self.body(label, body, steps)

    # leaving
    def step_return_statement(self, n, steps):
        def add():
            values = self.kids(n)
            if not values:
                return steps.add("Return", P("Leave this function"), n)
            if len(values) != 1:
                return steps.unknown(n)
            value = values[0]
            if value.type == "switch_expression" and self.subject(value) is not None:
                steps.add("Branch", P("Choose a case using {0}", self.subject(value)), n, self.first(value, "switch_expression_case"))
                return self.switch_cases(value, steps)
            kept, self.used = self.used, True
            text = self.value(value)
            self.used = kept
            steps.add("Return", P("Return {0}", text), n)

        self.guard(n, steps, add)

    def step_yield_statement(self, n, steps):
        values = self.kids(n)
        if len(values) != 1:
            return steps.unknown(n)
        self.guard(n, steps, lambda: steps.add("Action", P("Hand out {0}", self.value(values[0])), n))

    def step_yield_each_statement(self, n, steps):
        values = self.kids(n)
        if len(values) != 1:
            return steps.unknown(n)
        self.guard(n, steps, lambda: steps.add("Action", P("Hand out everything in {0}", self.value(values[0])), n))

    def jump_label(self, n):
        return next((self.text(c) for c in self.kids(n) if c.type == "identifier"), None)

    def step_break_statement(self, n, steps):
        label = self.jump_label(n)
        steps.add("Exit", P("Leave the {0} loop", label) if label else P("Leave this case") if self.places[-1:] == ["choice"] else P("Leave the loop"), n)

    def step_continue_statement(self, n, steps):
        label = self.jump_label(n)
        if label and self.places[-1:] == ["choice"]:
            return steps.add("Exit", P("Continue at the part called {0}", label), n)
        steps.add("Exit", P("Skip to the next round of the {0} loop", label) if label else P("Skip to the next loop round"), n)

    def step_assert_statement(self, n, steps):
        self.guard(n, steps, lambda: self.check_that(self.first(n, "assertion"), n, steps))

    def check_that(self, assertion, n, steps):
        args = self.kids(self.first(assertion, "assertion_arguments"))
        if not args or len(args) > 2:
            return steps.unknown(n)
        text = P("Check that {0}", self.test(args[0]))
        if len(args) == 2:
            text = P("{0}. {1}", text, P("The note on failure is {0}", self.value(args[1])))
        steps.add("Guard", text, n)

    def raises(self, value, steps):
        if "try" in self.places:
            return sentences(P("Raise {0}", value), P("Look for a matching catch here before leaving the function"))
        return P("Stop {0} and raise {1}", steps.name, value)

    # ---- Definitions ----
    def remark(self, n):
        """The comment directly above a definition and its marks."""
        lines, row = self.r.code, n.start_point.row - 1
        while row >= 0 and lines[row].strip().startswith("@"):
            row -= 1
        if row < 0:
            return None
        if lines[row].strip().endswith("*/"):
            top = row
            while top > 0 and "/*" not in lines[top]:
                top -= 1
            return self.clean("\n".join(lines[top : row + 1])) if lines[top].strip().startswith("/*") else None
        top = row
        while top >= 0 and lines[top].strip().startswith("//"):
            top -= 1
        return self.clean("\n".join(lines[top + 1 : row + 1])) if top < row else None

    def step_annotation(self, n, steps):
        def add():
            name = self.part(n, "name") or self.first(n, "identifier", "scoped_identifier", "qualified")
            args = self.first(n, "arguments")
            word = self.text(name)
            if word == "override" and args is None:
                return steps.add("Prepare", P("The function below replaces the one of the class or interface this is based on"), n)
            given = listed(self.value(a) for a in self.arguments(args)) if args is not None else ""
            steps.add("Prepare", P("Mark the definition below with {0}: {1}", word, given) if given else P("Mark the definition below with {0}", word), n)

        self.guard(n, steps, add)

    def step_unit(self, n, steps):
        self.guard(n, steps, lambda: self.unit(n, steps))

    def items(self, n):
        """The parts of a member, with what "declaration" and "method_signature" wrap."""
        out = []
        for c in n.children:
            if extra(c):
                continue
            out.extend(self.items(c) if c.type in ("declaration", "method_signature") else [c])
        return out

    def unit(self, n, steps):
        parts = self.items(n)
        if any(c.is_error or c.type == "unread" for c in parts):
            return steps.unknown(n)
        if any(c.broken for c in n.children):
            return steps.unknown(n)
        signature = next((c for c in parts if c.type.endswith("_signature")), None)
        if signature is not None:
            body = next((c for c in parts if c.type == "function_body"), None)
            return self.member_function(n, parts, signature, body, steps)
        found = next((c for c in parts if c.type in ("initialized_identifier_list", "static_final_declaration_list")), None)
        if found is None:
            return steps.unknown(n)
        self.variables(n, parts, found, steps)

    def variables(self, n, parts, found, steps):
        if parts[-1].type != ";":  # loose words, such as those of another language
            return steps.unknown(n)
        head = parts[: parts.index(found)]
        words = {self.text(c).strip() for c in head if c.type in ("const_builtin", "final_builtin", "late", "static", "external", "covariant", "inferred_type") or not c.is_named}
        kinds = [c for c in head if c.type in ("type_identifier", "type_arguments", "nullable_type", "function_type", "record_type", ".")]
        entries = [c for c in self.kids(found) if c.type in ("initialized_identifier", "static_final_declaration")]
        if len(entries) != len(self.kids(found)):
            return steps.unknown(n)
        for i, entry in enumerate(entries):
            ids = self.kids(entry)
            if not ids or ids[0].type != "identifier":
                steps.unknown(entry)
                continue
            name, values = self.text(ids[0]), self.after(entry, "=")
            at = entry if i else (self.r.span(n)[0], self.r.span(entry)[1])
            field = None
            if self.owner_name:
                field = P("All objects of the class share {0}", name) if "static" in words else P("Each object has {0}", name)
                if kinds:
                    field = P("{0} ({1})", field, self.type_text(kinds))
                if "const" in words:
                    field = None
                elif "late" in words and not values:
                    field = P("{0}, given its value later", field)
                elif "late" in words:
                    field = P("{0}, worked out on first use", field)
            if "external" in words:
                steps.add("Prepare", P("Use {0}, defined in another file", name), at)
                continue
            self.variable(steps, name, values, kinds, words, at, entry, field)

    def signature_name(self, signature):
        """(identifiers before the parameters, parameter list, type given back)"""
        names, params, kinds = [], None, []
        for c in signature.children:
            if c.type == "formal_parameter_list":
                params = c
                break
            if c.type == "identifier":
                names.append(c)
            elif c.type in ("type_identifier", "type_arguments", "nullable_type", "function_type", "record_type", "void_type"):
                kinds.append(c)
        return names, params, kinds

    def operator_word(self, signature):
        at = next(i for i, c in enumerate(signature.children) if c.type == "operator")
        end = next(i for i, c in enumerate(signature.children) if c.type == "formal_parameter_list")
        return "".join(self.text(c) for c in signature.children[at + 1 : end]).strip()

    def member_function(self, n, parts, signature, body, steps):
        kind = signature.type
        names, params, kinds = self.signature_name(signature)
        if kind == "setter_signature" or kind == "getter_signature":
            names = [self.part(signature, "name")]
        if "constructor" in kind:
            made_here = kind != "constructor_signature" or (names and self.text(names[0]) == self.owner_name)
            if made_here and self.owner_name:
                return self.constructor(n, parts, signature, names, params, body, steps)
            kind = "function_signature"  # a function written without the type it gives
        if kind == "operator_signature":
            name = self.operator_word(signature)
        elif not names or names[0] is None:
            return steps.unknown(n)
        else:
            name = self.text(names[-1])
        given = self.params(params)
        gives = self.type_text(kinds)
        words = {c.type if c.is_named else self.text(c) for c in parts}
        if body is None:
            if "external" in words:
                text = sentences(P("There is a function {0}", name), P("Its code is not in this file"))
            elif not self.owner_name:
                text = P("There is a function {0}", name)
            elif kind == "getter_signature":
                text = P("Every {0} must offer the value {1}", self.owner_name, name)
            elif kind == "setter_signature":
                text = P("Every {0} must allow {1} to be changed", self.owner_name, name)
            else:
                shown_name = q(name) if kind == "operator_signature" else name
                if gives and gives != "void":
                    text = P("Every {0} must offer the function {1}, giving {2}", self.owner_name, shown_name, gives)
                else:
                    text = P("Every {0} must offer the function {1}", self.owner_name, shown_name)
            if given and kind != "setter_signature":
                text = P("{0}. {1}", text, P("Takes {0}", listed(given)))
            return steps.add("Prepare", text, n)
        block = self.first(body, "block")
        value = None
        if block is None:
            values = self.kids(body)
            if not self.has(body, "=>") or len(values) != 1:
                return steps.unknown(n)
            value = values[0]
        label = {"getter_signature": "Define what reading {0} gives", "setter_signature": "Define what happens when {0} is changed",
                 "operator_signature": "Define what {0} does with these objects"}.get(kind, "Define the function {0}")
        text = P(label, q(name) if kind == "operator_signature" else name)
        if "static" in words and self.owner_name:
            text = P("{0}. {1}", text, P("It belongs to the class itself, not to each object"))
        pace = next((self.text(c) for c in body.children if c.type in ("async", "async*", "sync*")), None)
        if pace == "async":
            text = P("{0}. {1}", text, P("It can pause and go on later"))
        elif pace:
            text = P("{0}. {1}", text, P("It hands out values one at a time, as they are asked for"))
        steps.add("Prepare", text, n, block if block is not None else value)
        full = f"{name}.set" if kind == "setter_signature" else name
        start = name == "main" and self.owner_name is None and kind == "function_signature"
        effect = gives == "void" or kind == "setter_signature" or pace in ("async*", "sync*") or value is not None and value.type in (
            "assignment_expression", "throw_expression", "rethrow_expression", "cascade") or value is not None and self.is_change(value) or gives == "Future<void>"
        kept, self.gives = self.gives, None
        inner = block if block is not None else value
        self.make(n, full, given, inner, self.head_text(n, body), start, self.types(params), body, gives=not effect)
        self.gives = kept

    def head_text(self, n, body):
        return self.r.data[n.start_byte : body.start_byte].decode("utf-8", "replace").rstrip(" \t\r\n={:")

    def simple(self, n, values, steps):
        if len(values) == 1:
            return self.expression(n, values[0], steps)
        super().simple(n, values, steps)

    def make(self, n, name, params, body, signature=None, start=False, types=None, header=None, usr=None, gives=True):
        before = self.used
        self.used = gives
        record = super().make(n, name, params, body, signature, start, types, header, usr, gives)
        self.used = before
        return record

    def types(self, params):
        found, stack = {}, [params] if params is not None else []
        while stack:
            at = stack.pop()
            for c in self.kids(at):
                if c.type == "optional_formal_parameters":
                    stack.append(c)
                elif c.type == "formal_parameter":
                    name = self.part(c, "name")
                    kind = self.first(c, "type_identifier")
                    if name is not None:
                        found[self.text(name)] = self.plain_name(self.text(kind)) if kind is not None else None
        return found

    def function_body(self, name, n, signature, body, given, steps, local):
        """The body of a function written inside another one: its steps follow below."""
        block = self.first(body, "block")
        kept, steps.name, places, self.places, gives = steps.name, name, self.places, [], self.gives
        self.gives = None
        with steps.inside():
            if block is not None:
                self.block(block, steps)
            else:
                values = self.kids(body)
                if len(values) != 1:
                    steps.unknown(body)
                elif values[0].type in ("assignment_expression", "throw_expression", "cascade") or self.is_change(values[0]):
                    self.expression(values[0], values[0], steps)
                else:
                    steps.add("Return", P("Return {0}", self.value(values[0])), values[0])
        steps.name, self.places, self.gives = kept, places, gives

    # constructors
    def constructor(self, n, parts, signature, names, params, body, steps):
        owner = self.owner_name
        if not names:
            return steps.unknown(n)
        named = self.text(names[-1]) if len(names) > 1 else None
        name = f"{owner}.{named}" if named else owner
        redirect = next((c for c in signature.children if c.type == "="), None)
        if redirect is not None:
            after = signature.children[signature.children.index(redirect) + 1 :]
            return steps.add("Prepare", P("Making a new {0} this way makes a {1} instead", name, self.type_text(after)), n)
        block = self.first(body, "block") if body is not None else None
        value = None
        if body is not None and block is None:
            values = self.kids(body)
            if len(values) != 1:
                return steps.unknown(n)
            value = values[0]
        starts = next((c for c in parts if c.type in ("initializers", "redirection")), None)
        text = P("Define how a new {0} is set up", name)
        if any(c.type == "const_builtin" for c in parts) or signature.type == "constant_constructor_signature" and self.has(signature, "const_builtin"):
            text = P("{0}. {1}", text, P("It can be made while the program is built"))
        if signature.type == "factory_constructor_signature" or any(c.type == "factory" for c in parts):
            text = P("{0}. {1}", text, P("It decides which object to give back"))
        inside_ = Steps(self.r, name, self.owner)
        begin = starts if starts is not None else body
        steps.add("Prepare", text, n, begin)
        given = []
        stack = [params] if params is not None else []
        while stack:
            at = stack.pop(0)
            for c in self.kids(at):
                if c.type == "optional_formal_parameters":
                    stack.append(c)
                    continue
                if c.type != "formal_parameter":
                    continue
                word = self.param_name(c)
                given.append(word)
                if self.first(c, "constructor_param") is not None:
                    inside_.add("Prepare", P("Store the supplied {0} in this object", word), c)
                elif self.first(c, "super_formal_parameter") is not None:
                    inside_.add("Prepare", P("Hand {0} on to the setup of the class this one is based on", word), c)
        shown_params = self.params(params)
        if starts is not None:
            self.guard(starts, inside_, lambda: self.initializers(starts, inside_))
        places, self.places = self.places, []
        if block is not None:
            self.block(block, inside_)
        elif value is not None:
            self.guard(value, inside_, lambda: inside_.add("Return", P("Return {0}", self.value(value)), value))
        self.places = places
        if not inside_.rows:
            self.r.cover(*self.r.span(n))
        record = self.r.function(f"{owner}.{named or owner}", n, inside_, shown_params, self.head_text(n, body) if body is not None else self.text(n).rstrip("; "),
                                 self.remark(n), self.owner, n if not inside_.rows else (begin if begin is not None else signature))
        self.separate.add(n.id)
        self.trace(n, record, self.types(params))

    def initializers(self, n, steps):
        if n.type == "redirection":
            return self.hand_over(n, P("Start with another setup of this class"), steps)
        for entry in self.kids(n):
            if entry.type != "initializer_list_entry":
                steps.unknown(entry)
                continue
            self.guard(entry, steps, lambda: self.initializer(entry, steps))

    def initializer(self, entry, steps):
        kids = self.kids(entry)
        if kids and kids[0].type == "super":
            return self.hand_over(entry, P("Start with the setup of the class this one is based on"), steps)
        if len(kids) == 1 and kids[0].type == "assertion":
            return self.check_that(kids[0], entry, steps)
        found = next((c for c in kids if c.type == "field_initializer"), None)
        if found is None:
            return steps.unknown(entry)
        values = self.after(found, "=")
        at = next(i for i, c in enumerate(found.children) if c.type == "=")
        names = [c for c in found.children[:at] if c.type == "identifier"]
        if len(values) != 1 or len(names) != 1:
            return steps.unknown(entry)
        steps.add("Prepare", P("Set {0} to {1}", member(self.text(names[0]), THIS), self.value(values[0])), entry)

    def hand_over(self, n, which, steps):
        args = self.first(n, "arguments")
        if args is None:
            return steps.unknown(n)
        name = next((self.text(c) for c in n.children if c.type == "identifier"), None)
        if name:
            which = P("{0} called {1}", which, name)
        values = self.values(self.arguments(args))
        steps.add("Action", P("{0}, using {1}", which, listed(values)) if values else which, n)

    # classes
    def type_names(self, n):
        """The types named in "with A, B<C>" and the like."""
        out, last = [], []
        for c in n.children if n is not None else []:
            if c.type in ("type_identifier", "type_arguments", "nullable_type", "."):
                if c.type == "type_identifier" and last and last[-1].type != ".":
                    out.append(self.type_text(last))
                    last = []
                last.append(c)
            elif last:
                out.append(self.type_text(last))
                last = []
        return out + ([self.type_text(last)] if last else [])

    def bases_of(self, n):
        found = []
        for c in n.children:
            if c.type in ("superclass", "interfaces", "mixin_application"):
                found += self.type_names(c)
                found += self.bases_of(c) if c.type == "superclass" else []
            elif c.type == "mixins":
                found += self.type_names(c)
        return found

    def fields_of(self, body):
        found = []
        for unit in self.kids(body) if body is not None else []:
            if unit.type != "unit":
                continue
            parts = self.items(unit)
            listing = next((c for c in parts if c.type in ("initialized_identifier_list", "static_final_declaration_list")), None)
            if listing is None:
                continue
            kind = self.type_text([c for c in parts[: parts.index(listing)] if c.type in ("type_identifier", "type_arguments", "nullable_type", "function_type")])
            for entry in self.kids(listing):
                ids = self.kids(entry)
                if ids and ids[0].type == "identifier":
                    values = self.after(entry, "=")
                    made_ = self.made_name(values[0]) if values else ""
                    found.append((self.text(ids[0]), kind or made_, entry))
        return found

    def made_name(self, value):
        if value.type == "call":
            f = self.part(value, "function")
            return self.text(f) if f is not None and f.type == "identifier" and self.creates(f) else ""
        if value.type == "new":
            return self.made_parts(value)[0]
        return ""

    def define(self, n, name, text, steps, bases, body, more=None, fields=()):
        steps.add("Prepare", text, (self.r.span(n)[0], self.r.span(n)[1]), body)
        fields = [*fields, *self.fields_of(body)]
        plain = [self.plain_name(b) for b in bases]
        usr = self.r.type(name, n, fields, self.remark(n), plain)
        self.fields[name] = {f: self.plain_name(t) if t else None for f, t, _ in fields}
        with steps.inside(), self.inside_class(name, usr, plain):
            if more:
                more()
            if body is not None:
                self.members(body, steps)
        self.separate.add(n.id)

    def members(self, body, steps):
        for c in self.kids(body):
            self.step(c, steps)

    def step_class_definition(self, n, steps):
        def add():
            alias = self.first(n, "mixin_application_class")
            at = alias if alias is not None else n
            name_node = self.part(at, "name") or self.first(at, "identifier")
            body = self.part(n, "body")
            if name_node is None:
                return steps.unknown(n)
            name = self.text(name_node)
            bases = self.bases_of(at)
            text = P("Define the class {0}", name)
            if bases:
                text = P("{0}, based on {1}", text, listed(bases))
            marks = {c.type for c in n.children}
            if "sealed" in marks:
                text = sentences(text, P("All kinds of it are known in advance"))
            if "abstract" in marks:
                text = sentences(text, P("Only classes based on it can be made into objects"))
            if "interface" in marks:
                text = sentences(text, P("Other files may offer the same things, but may not build on it"))
            if "final" in marks:
                text = sentences(text, P("Other files cannot build on it"))
            if "base" in marks:
                text = sentences(text, P("Other files may only build on it, not offer the same things on their own"))
            if "mixin" in marks:
                text = sentences(text, P("Other classes can also take in its parts"))
            self.define(n, name, text, steps, bases, body)

        self.guard(n, steps, add)

    def step_mixin_declaration(self, n, steps):
        def add():
            name_node, body = self.first(n, "identifier"), self.first(n, "class_body")
            if name_node is None:
                return steps.unknown(n)
            name = self.text(name_node)
            text = P("Define {0}, a set of parts that classes can take in", name)
            only, offered = [], []
            if self.has(n, "on"):
                at = next(i for i, c in enumerate(n.children) if c.type == "on")
                only = self.type_names(made("types", [c for c in n.children[at + 1 :] if c.type not in ("interfaces", "class_body")] or [name_node]))
                text = P("{0}, only for classes based on {1}", text, listed(only))
            for c in n.children:
                if c.type == "interfaces":
                    offered = self.type_names(c)
                    text = P("{0}, based on {1}", text, listed(offered))
            self.define(n, name, text, steps, [*only, *offered], body)

        self.guard(n, steps, add)

    def step_enum_declaration(self, n, steps):
        def add():
            name_node, body = self.part(n, "name"), self.part(n, "body")
            name = self.text(name_node)
            text = P("Define the set of choices {0}", name)
            bases = self.bases_of(n)
            if bases:
                text = P("{0}, based on {1}", text, listed(bases))
            choices = [c for c in self.kids(body) if c.type == "enum_constant"]

            def entries():
                if len(choices) > 1 and all(len(self.kids(c)) == 1 for c in choices) and self.r.span(choices[-1])[1] - self.r.span(choices[0])[0] < 2:
                    steps.add("Prepare", P("The choices are {0}", listed(self.text(self.part(c, "name")) for c in choices)),
                              (self.r.span(choices[0])[0], self.r.span(choices[-1])[1]))
                else:
                    for c in choices:
                        self.marks_before(c, steps)
                        self.guard(c, steps, lambda c=c: self.enum_choice(c, steps))

            fields = [(self.text(self.part(c, "name")), name, c) for c in choices]
            steps.add("Prepare", text, n, body)
            fields += self.fields_of(body)
            usr = self.r.type(name, n, fields, self.remark(n), [self.plain_name(b) for b in bases])
            self.fields[name] = {f: self.plain_name(t) if t else None for f, t, _ in fields}
            with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
                entries()
                for c in self.kids(body):
                    if c.type != "enum_constant":
                        self.step(c, steps)
            self.separate.add(n.id)

        self.guard(n, steps, add)

    def enum_choice(self, n, steps):
        name = self.text(self.part(n, "name"))
        args = self.first(n, "arguments")
        inner = self.first(n, "argument_part")
        if inner is not None:
            args = self.first(inner, "arguments")
        named = next((self.text(c) for c in [c for c in self.kids(n) if c.type != "annotation"][1:] if c.type == "identifier"), None)
        values = self.values(self.arguments(args)) if args is not None else []
        if named:
            name = P("{0}, made with {1}", name, f"{self.owner_name}.{named}")
        text = P("The choice {0}, set up with {1}", name, listed(values)) if values else P("The choice {0}", name)
        steps.add("Prepare", text, n)

    def step_extension_declaration(self, n, steps):
        def add():
            body, kind = self.part(n, "body"), self.part(n, "class")
            if body is None or kind is None:
                return steps.unknown(n)
            at = n.children.index(kind)
            type_ = self.type_text([c for c in n.children[at:] if c is not body and not extra(c)])
            steps.add("Prepare", P("Add to the type {0}", type_), n, body)
            name = self.plain_name(type_) or type_
            with steps.inside(), self.inside_class(name, None, []):
                self.members(body, steps)
            self.separate.add(n.id)

        self.guard(n, steps, add)

    def step_extension_type_declaration(self, n, steps):
        def add():
            name_node, held, body = self.part(n, "name"), self.part(n, "representation"), self.part(n, "body")
            if name_node is None or held is None:
                return steps.unknown(n)
            name = self.text(name_node)
            kind, field = self.part(held, "type"), self.part(held, "name")
            text = sentences(P("Define the class {0}", name), P("It wraps a single value"))
            bases = self.bases_of(n)
            if bases:
                text = sentences(text, P("It can be used as {0}", listed(bases)))

            def more():
                steps.add("Prepare", P("{0} ({1})", P("Each object has {0}", self.text(field)), self.text(kind)), held)

            self.define(n, name, text, steps, bases, body, more, [(self.text(field), self.text(kind), held)])

        self.guard(n, steps, add)

    def step_type_alias(self, n, steps):
        def add():
            kids = self.kids(n)
            equals = next((c for c in n.children if c.type == "="), None)
            if equals is not None:
                before = n.children[: n.children.index(equals)]
                after = [c for c in n.children[n.children.index(equals) + 1 :] if c.type != ";"]
                name = next(c for c in before if c.type == "type_identifier")
                return steps.add("Prepare", P("The name {0} stands for {1}", self.text(name), self.type_text(after)), n)
            params = next((c for c in kids if c.type == "formal_parameter_list"), None)
            if params is None:
                return steps.unknown(n)
            name = [c for c in kids[: kids.index(params)] if c.type == "type_identifier"][-1]
            steps.add("Prepare", P("Name a kind of function {0}", self.text(name)), n)

        self.guard(n, steps, add)

    # the top of a file
    def step_library_name(self, n, steps):
        found = self.first(n, "dotted_identifier_list")
        if found is None:
            return steps.add("Prepare", P("This file is a library of its own"), n)
        steps.add("Prepare", P("The code below belongs to {0}", self.text(found)), n)

    def step_part_directive(self, n, steps):
        found = self.first(n, "uri")
        steps.add("Prepare", P("The file {0} is a further piece of this one", self.text(found)[1:-1]), n) if found is not None else steps.unknown(n)

    def step_part_of_directive(self, n, steps):
        found = self.first(n, "uri", "dotted_identifier_list")
        if found is None:
            return steps.unknown(n)
        name = self.text(found)
        steps.add("Prepare", P("This file is a piece of {0}", name[1:-1] if found.type == "uri" else name), n)

    def step_script_tag(self, n, steps):
        steps.add("Prepare", P("Tells the system which program runs this file"), n)

    def step_import_or_export(self, n, steps):
        self.guard(n, steps, lambda: self.importing(n, steps))

    def address(self, uri):
        return q(self.text(uri).strip()[1:-1])

    def importing(self, n, steps):
        inner = self.kids(n)[0]
        exported = inner.type == "library_export"
        spec = inner if exported else self.first(inner, "import_specification")
        if spec is None:
            return steps.unknown(n)
        where = self.first(spec, "configurable_uri")
        uri = self.first(where if where is not None else spec, "uri")
        if uri is None:
            return steps.unknown(n)
        source = self.address(uri)
        alias = next((self.text(c) for c in self.kids(spec) if c.type == "identifier"), None)
        shown_, hidden = [], []
        for c in self.kids(spec):
            if c.type == "combinator":
                names = [self.text(x) for x in self.kids(c) if x.type == "identifier"]
                (shown_ if self.data_at(c, b"show") else hidden).extend(names)
            elif c.type not in ("configurable_uri", "uri", "identifier"):
                return steps.unknown(n)
        if exported:
            text = P("Pass on {0} from {1}", listed(shown_), source) if shown_ else P("Pass on everything from {0}", source)
        elif shown_:
            text = P("Use {0} from {1}", listed(shown_), source)
            if alias:
                text = P("{0} (called {1} here)", text, alias)
        else:
            text = P("Use everything from {0} (called {1} here)", source, alias) if alias else P("Use everything from {0}", source)
        if hidden:
            text = P("{0}, except {1}", text, listed(hidden))
        if re.search(r"\bdeferred\s+as\b", self.text(spec)):
            text = sentences(text, P("It is loaded only when asked for"))
        for c in self.kids(where) if where is not None else []:
            if c.type == "configuration_uri":
                test, other = self.first(c, "configuration_uri_condition"), self.first(c, "uri")
                if test is None or other is None:
                    return steps.unknown(n)
                text = sentences(text, P("If {0} holds when the program is built, {1} is used instead", self.text(test).strip("() "), self.address(other)))
        if alias:
            self.imports[alias] = source[1:-1]
        for word in shown_:
            self.imports[word] = source[1:-1]
        steps.add("Prepare", text, n)

    # ---- Links ----
    def wanted(self, n, env):
        if n.type == "new":
            kind, name, args = self.made_parts(n)
            kind = self.plain_name(kind)
            return kind, [f"{kind}.{name or kind}"] if kind else [], len(args or [])
        on, name, args = self.called(n)
        if name.type != "identifier":
            return None, [], 0
        word = self.text(name)
        if on is None:
            if self.creates(name):
                return word, [f"{word}.{word}"], len(args)
            return word, [*(f"{c}.{word}" for c in reversed(self.around)), word], len(args)
        if on.type == "super":
            return word, [f"{b}.{word}" for b in self.bases], len(args)
        kind = self.type_of(on, env)
        module = self.imports.get(self.text(on))
        return word, [f"{kind}.{word}", *([word] if module else [])] if kind else [], len(args)

    def declares(self, n):
        if n.type != "initialized_variable_definition":
            return
        name = self.part(n, "name")
        if name is None:
            return
        kind = self.first(n, "type_identifier")
        values = self.after(n, "=")
        yield self.text(name), self.text(kind) if kind is not None else self.made_name(values[0]) if values else ""

    def own_fields(self, n):
        mine = self.fields.get(self.owner_name, {})
        if n.type == "identifier" and self.text(n) in mine and n.field != "name" and n.parent.type not in ("label", "initialized_variable_definition", "formal_parameter"):
            yield self.text(n)
        elif n.type == "member" and self.part(n, "object").type == "this" and self.text(self.part(n, "name")) in mine:
            yield self.text(self.part(n, "name"))


COLLECTION = re.compile(rb"\b(?:List|Set|Map|Queue)\b(?:<[^;=(){}]*>)?\??[ \t]+(\w+)\b|\b(?:var|final|const)[ \t]+(\w+)[ \t]*=[ \t]*(?:const[ \t]*)?(?:<[\w<>, ?]*>[ \t]*)?[\[{]")


def read(reading, root):
    # The copied tree points both ways, so the collector would walk all of it again and again while it grows.
    collecting = gc.isenabled()
    gc.disable()
    try:
        explain(reading, root)
    finally:
        if collecting:
            gc.enable()


def explain(reading, root):
    dart = Dart(reading)
    dart.shaky = root.has_error
    tree = copy_tree(root, reading.data, reading.fine)
    stack = [tree]
    while stack:
        n = stack.pop()
        if n.type in ("function_signature", "getter_signature"):
            name = n.child_by_field_name("name")
            if name is not None:
                dart.own_names.add(reading.text(name))
        elif n.type == "constructor_signature":
            names = [reading.text(c) for c in n.children if c.type == "identifier"]
            if len(names) == 2:
                dart.built.add(".".join(names))
        stack.extend(n.named_children)
    dart.collections = {(a or b).decode() for a, b in COLLECTION.findall(reading.data)}
    steps = Steps(reading, P("the program"))
    dart.block_of_file(tree, steps)
    for line in reading.libraries:
        reading.note(line, line, P("This file is a library of its own"))
    for first, last, name, args in reading.marks:
        args = " ".join(args.split()).rstrip(",")
        reading.note(first, last, P("Mark the definition below with {0}: {1}", name, shown(args)) if args else P("Mark the definition below with {0}", name))
