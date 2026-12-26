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
"""Kotlin: from the parser's tree to everyday steps.

The bundled parser names few parts and gets some things wrong, so its tree is first copied and put right (`Node`,
`copy_tree`): a ! or - in front of a value binds only to the value next to it, and so does a call after `?:`."""
import re
from analyze_code import Steps
from phrases import CALLS, P, Act, Phrase, as_step, assign, binary, call, capital, closed, code as shown, fitted, grouped, inside, item, listed, member, new, q, sentences, set_to, unary, marked, may_change
from rules.common import Common

# Joined values whose parts the parser may have put in the wrong order around a ! or a call.
JOINED = ("additive_expression", "multiplicative_expression", "comparison_expression", "equality_expression", "conjunction_expression",
          "disjunction_expression", "elvis_expression", "infix_expression", "range_expression", "check_expression", "as_expression")
# A call written after these belongs to their last part.
LOOSE = JOINED[:8]


class Node:
    """A part of the tree, copied from the parser's so that it can be put right. It answers like the parser's."""

    __slots__ = ("type", "children", "field", "parent", "id", "is_named", "is_error", "is_missing", "is_extra", "has_error",
                 "start_byte", "end_byte", "start_point", "end_point", "broken")

    def __init__(self, kind, source, field=None):
        self.type, self.field, self.parent, self.children = kind, field, None, []
        self.id = id(self)
        self.broken = False  # a part of this could not be read
        self.is_named, self.is_error, self.is_missing, self.is_extra, self.has_error = source.is_named, source.is_error, source.is_missing, source.is_extra, source.has_error
        self.start_byte, self.end_byte, self.start_point, self.end_point = source.start_byte, source.end_byte, source.start_point, source.end_point

    def starts_as(self, other):
        self.start_byte, self.start_point = other.start_byte, other.start_point

    def ends_as(self, other):
        self.end_byte, self.end_point = other.end_byte, other.end_point

    @property
    def named_children(self):
        return [c for c in self.children if c.is_named]

    @property
    def prev_sibling(self):
        at = self.parent.children.index(self) if self.parent else 0
        return self.parent.children[at - 1] if at else None

    @property
    def next_named_sibling(self):
        rest = self.parent.children[self.parent.children.index(self) + 1 :] if self.parent else []
        return next((c for c in rest if c.is_named), None)

    def child_by_field_name(self, name):
        return next((c for c in self.children if c.field == name), None)

    def children_by_field_name(self, name):
        return [c for c in self.children if c.field == name]


def adopt(parent, children):
    parent.children = children
    for c in children:
        c.parent = parent


def rotate(n):
    """!a && b comes out of the parser as !(a && b), and a ?: f() as (a ?: f)(). Put the inner part back where it belongs."""
    named = n.named_children
    if n.type == "prefix_expression" and len(named) and n.children[0].type != "annotation":
        outer, at = named[-1], 0
        if outer.type not in JOINED or not outer.named_children:
            return
        inner = outer.named_children[0]
        made = Node("prefix_expression", n)
        adopt(made, [*n.children[:-1], inner])
        made.ends_as(inner)
    elif n.type in ("call_expression", "indexing_expression", "navigation_expression", "postfix_expression") and named and named[0].type in LOOSE:
        outer, at = named[0], -1
        if not outer.named_children:
            return
        inner = outer.named_children[-1]
        made = Node(n.type, n)
        adopt(made, [inner, *n.children[1:]])
        made.starts_as(inner)
    else:
        return
    parent, place = n.parent, n.parent.children.index(n)
    changed = list(outer.children)
    changed[changed.index(inner)] = made
    adopt(outer, changed)
    outer.starts_as(n)
    outer.ends_as(n)
    outer.field, outer.parent = n.field, parent
    parent.children[place] = outer
    rotate(made)


def copy_tree(root):
    top = Node(root.type, root)
    stack, order = [(root, top)], []
    while stack:
        source, made = stack.pop()
        order.append(made)
        children = []
        for i, c in enumerate(source.children):
            child = Node(c.type, c, source.field_name_for_child(i))
            children.append(child)
            stack.append((c, child))
        adopt(made, children)
    for n in reversed(order):
        if n.parent:
            rotate(n)
    # A get or set written below a property belongs to it.
    for n in order:
        if not any(c.type in ("getter", "setter") for c in n.children):
            continue
        kept, owner = [], None
        for c in n.children:
            if c.type in ("getter", "setter") and owner is not None:
                adopt(owner, [*owner.children, c])
                owner.ends_as(c)
                continue
            kept.append(c)
            if c.type == "property_declaration":
                owner = c
            elif c.is_named and "comment" not in c.type:
                owner = None
        adopt(n, kept)
    set_aside(order)
    return top


# What holds statements or members: a part that cannot be read is one of them, and the others are still told.
HOLDS = ("source_file", "statements", "function_body", "control_structure_body", "class_body", "enum_class_body", "function_declaration",
         "class_declaration", "object_declaration", "companion_object", "ERROR")
# Parts that only mean something inside what they belong to.
PARTS = ("value_argument", "lambda_literal", "interpolated_expression", "interpolated_identifier", "user_type", "nullable_type", "function_type",
         "type_identifier", "annotation", "label", "simple_identifier")


def set_aside(order):
    """A rule takes it that everything it is made of is there. What has a part that could not be read, or a part left
    out, gets a type no rule covers, and so is shown as not explained."""
    for n in reversed(order):
        if n.type in HOLDS:
            continue
        if not any(c.is_error or c.is_missing or c.broken for c in n.children):
            continue
        if n.type not in PARTS and (hasattr(Kotlin, "say_" + n.type) or hasattr(Kotlin, "step_" + n.type)):
            n.type = "unread"
        else:
            n.broken = True


MISSING = "{0}, stopping the program if it is missing"
HARD_WORDS = ("while", "if", "else", "for", "when", "return", "fun", "val", "var", "class", "object", "try", "throw")
# Calls everyone meets. {0} is the first value, or what it is called on in KNOWN_ON. A capital marks something done.
KNOWN = {
    ("println", 0): "Print an empty line", ("println", 1): "Print {0}", ("print", 1): "Print {0}",
    ("listOf", 0): "an empty list", ("listOf", None): "the list {0}", ("mutableListOf", 0): "an empty list", ("mutableListOf", None): "the list {0}",
    ("arrayListOf", 0): "an empty list", ("arrayListOf", None): "the list {0}", ("arrayOf", None): "the list {0}", ("emptyList", 0): "an empty list",
    ("setOf", 0): "an empty set", ("setOf", None): "a set with {0}", ("mutableSetOf", 0): "an empty set", ("mutableSetOf", None): "a set with {0}", ("emptySet", 0): "an empty set",
    ("mapOf", 0): "an empty group", ("mapOf", None): "a group with {0}", ("mutableMapOf", 0): "an empty group", ("mutableMapOf", None): "a group with {0}",
    ("hashMapOf", 0): "an empty group", ("hashMapOf", None): "a group with {0}", ("emptyMap", 0): "an empty group",
    ("maxOf", 2): "the largest of {0} and {1}", ("minOf", 2): "the smallest of {0} and {1}",
    ("requireNotNull", 1): "{0}, stopping the program if it is missing", ("checkNotNull", 1): "{0}, stopping the program if it is missing",
}
KNOWN_ON = {
    ("isEmpty", 0): "{0} is empty", ("isNotEmpty", 0): "{0} is not empty", ("isBlank", 0): "{0} is empty or only spaces",
    ("isNotBlank", 0): "{0} has more than spaces in it", ("isNullOrEmpty", 0): "{0} is missing or empty",
    ("contains", 1): "{0} contains {1}", ("containsKey", 1): "{0} has {1}", ("startsWith", 1): "{0} starts with {1}", ("endsWith", 1): "{0} ends with {1}",
    ("lowercase", 0): "{0} in lower case", ("uppercase", 0): "{0} in capitals", ("trim", 0): "{0} without spaces at the ends",
    ("trimIndent", 0): "{0} with the indentation taken away", ("trimMargin", 0): "{0} with the indentation taken away",
    ("split", 1): "{0} split at each {1}", ("replace", 2): "{0} with {1} replaced by {2}", ("substring", 1): "the part of {0} from position {1} on",
    ("substring", 2): "the part of {0} from position {1} to just before {2}", ("toString", 0): "{0} as text", ("toList", 0): "{0} as a list",
    ("sum", 0): "the total of {0}", ("sorted", 0): "{0} in sorted order", ("reversed", 0): "{0} in reverse order",
    ("add", 1): "Put {1} into {0}", ("addAll", 1): "Put everything in {1} into {0}", ("put", 2): "Store {2} under {1} in {0}",
    ("remove", 1): "Remove {1} from {0}", ("clear", 0): "Empty {0}",
    ("first", 0): "the first item of {0}", ("firstOrNull", 0): "the first item of {0}, if there is one", ("last", 0): "the last item of {0}",
    ("roundToInt", 0): "{0} rounded to a whole number",
    ("joinToString", 0): "the items of {0} joined with commas", ("joinToString", 1): "the items of {0} joined with {1}",
    ("await", 0): "the result of waiting for {0}", ("inv", 0): "{0} with every bit flipped",
}
# Calls on a list that are handed a small function: {1} is that function.
WITH_FUNCTION = {
    "map": "{0} with each item changed by {1}", "filter": "the items of {0} that pass {1}", "first": "the first item of {0} that passes {1}",
    "any": "whether any item of {0} passes {1}", "all": "whether every item of {0} passes {1}", "sortedBy": "{0}, sorted by {1}",
    "groupBy": "{0} grouped by {1}", "count": "the number of items of {0} that pass {1}",
}
# The same, when the small function is one value: {0} is that value, {1} the name of the item, {2} the list.
WITH_VALUE = {
    "map": "{0}, for each {1} in {2}", "filter": "the items (each called {1}) of {2} for which {0}",
    "first": "the first item (called {1}) of {2} for which {0}",
    "any": "whether {0} for any {1} in {2}", "all": "whether {0} for every {1} in {2}",
    "sortedBy": "{2}, sorted by {0} (each item called {1})", "groupBy": "{2} grouped by {0} (each item called {1})",
    "count": "the number of items (each called {1}) of {2} for which {0}",
}
TESTING = ("filter", "first", "any", "all", "count", "firstOrNull", "find")
# The result of the small function handed to these is used.
USES_RESULT = {*WITH_FUNCTION, "let", "run", "with", "lazy", "firstOrNull", "find", "last", "lastOrNull", "none", "filterNot", "mapNotNull", "flatMap", "associate",
               "associateBy", "associateWith", "sortedByDescending", "maxBy", "minBy", "maxByOrNull", "minByOrNull", "sumOf", "fold", "reduce", "partition",
               "distinctBy", "indexOfFirst", "takeWhile", "dropWhile", "withContext", "async", "remember", "getOrPut", "removeAll", "runCatching", "mapIndexed", "takeIf", "takeUnless"}
CONVERSIONS = {"toInt": "Int", "toLong": "Long", "toDouble": "Double", "toFloat": "Float", "toByte": "Byte", "toShort": "Short"}
ASSERTS = {"assertEquals": 2, "assertTrue": 1, "assertFalse": 1, "assertNull": 1, "assertNotNull": 1}
NUMBERS = ("integer_literal", "long_literal", "hex_literal", "bin_literal", "unsigned_literal", "real_literal")
# Statements that give no value.
NO_VALUE = ("property_declaration", "assignment", "for_statement", "while_statement", "do_while_statement", "jump_expression", "function_declaration",
            "class_declaration", "object_declaration", "label")


SCOPE = ("apply", "also", "let", "run", "with")
SCOPED = ("{0}, after doing this to it: {1}", "{0}, where {1} is {2}", "{0}, worked out on {1}")


class Kotlin(Common):
    DEFINITIONS = ("class_declaration", "object_declaration", "function_declaration")
    CALLS = ("call_expression",)
    BLOCKS = ("control_structure_body", "function_body", "statements")
    NOTHING = ("null_literal",)
    TEXTS = ("string_literal",)
    PLAIN = (*NUMBERS, "simple_identifier", "boolean_literal", "character_literal", "null_literal")
    COMPOUND = (*JOINED, "if_expression", "when_expression", "try_expression", "lambda_literal", "anonymous_function")
    SELF = ("this_expression",)
    KNOWN, KNOWN_ON = KNOWN, KNOWN_ON

    def __init__(self, reading):
        super().__init__(reading)
        self.gives = None  # the wording for the value the current block ends with
        self.kinds = {}  # name of a call -> the <types> written for it
        self.listed_below = False  # the small function handed to a call that is a statement: its steps are listed
        self.result_used = False  # the small function being put into words hands back a result that is used
        self.compose = False  # the file builds screens: functions there have capital names
        self.loops = {}  # label of a list loop -> True
        self.property = None  # the property whose get or set is being read
        self.singleton = False  # reading the members of an object that exists once

    # ---- Looking at nodes ----
    def has(self, n, *words):
        return any(c.type in words for c in n.children)

    def modifiers(self, n):
        found = self.first(n, "modifiers")
        return [c for c in found.children if c.type != "annotation"] if found else []

    def marked(self, n, word):
        return any(self.text(c) == word for c in self.modifiers(n))

    def varies(self, n):
        at = self.first(n, "binding_pattern_kind")
        return at is not None and self.text(at) == "var" or any(c.type == "var" for c in n.children)

    def type_node(self, n):
        return self.first(n, "user_type", "nullable_type", "function_type", "parenthesized_type", "not_nullable_type")

    def expression_after(self, n, sign):
        """The value written after a sign such as = in this node."""
        seen = False
        for c in n.children:
            if seen and c.is_named and "comment" not in c.type:
                return c
            seen = seen or c.type == sign
        return None

    def inner(self, n):
        while n is not None and n.type == "parenthesized_expression" and self.kids(n):
            n = self.kids(n)[0]
        return n

    def statements_of(self, n):
        if n.type == "statements":
            return self.kids(n)
        found = self.first(n, "statements")
        if found is not None:
            return self.kids(found)
        return [c for c in self.kids(n) if c.type not in ("lambda_parameters",)]

    # A ?. marks what may be missing where it stands: a?.b.c and a.b?.c must not read the same.
    def available(self, optional, build, on):
        if optional:
            on = P("{0} (if there is one)", on)
        return build(on)

    def held(self, text):
        """"a, stopping the program if it is missing" keeps together inside a longer value."""
        return P("({0})", text) if getattr(text, "key", "") in (MISSING, "{0}, or nothing if that fails", "{0}, which then goes up by one", "{0}, which then goes down by one", *SCOPED) else text

    def side(self, n):
        return self.held(super().side(n))

    def bracketed(self, n):
        return self.held(super().bracketed(n))

    # ---- Simple values ----
    plain = Common.plain
    say_simple_identifier = say_integer_literal = say_long_literal = say_hex_literal = say_bin_literal = say_unsigned_literal = say_real_literal = plain
    say_user_type = say_nullable_type = say_type_identifier = say_function_type = plain
    say_character_literal = Common.raw_text
    say_this_expression = Common.say_this
    say_super_expression = lambda self, n: P("the class this one is based on")
    say_boolean_literal = lambda self, n: P("true") if self.text(n) == "true" else P("false")

    def say_simple_identifier(self, n):
        name = self.text(n)
        if name == "field" and self.property:
            return P("the stored value of {0}", self.property)
        return name

    def say_string_literal(self, n):
        text = self.text(n)
        cut = 3 if text.startswith('"""') else 1
        parts, start, holes = [], n.start_byte + cut, [c for c in n.children if c.type in ("interpolated_identifier", "interpolated_expression")]

        def between(a, b):
            piece = self.r.data[a:b].decode("utf-8", "replace")
            if cut == 3:
                piece = re.sub(r"[ \t]*\n[ \t]*", "\n", piece)
            if piece:
                parts.append(q(piece))

        for hole in holes:
            braces = hole.type == "interpolated_expression"
            between(start, hole.start_byte - (2 if braces else 1))
            parts.append(self.side(hole) if braces else self.text(hole))
            start = hole.end_byte + (1 if braces else 0)
        between(start, n.end_byte - cut)
        if not holes:
            return parts[0] if parts else q("")
        return self.joined(parts) if len(parts) > 1 else P("the text {0}", parts[0])

    def say_interpolated_expression(self, n):
        return self.say(self.kids(n)[0])

    def is_text(self, n):
        return n.type == "string_literal"

    def say_collection_literal(self, n):
        return self.group(n, "list", self.kids(n), self.say)

    def say_parenthesized_expression(self, n):
        return self.say(self.kids(n)[0])

    def say_spread_expression(self, n):
        return P("everything in {0}", self.side(self.kids(n)[-1]))

    def say_value_argument(self, n):
        kids = self.kids(n)
        if self.has(n, "=") and len(kids) > 1:
            return set_to(self.text(kids[0]), self.value(kids[-1]))
        return self.value(kids[-1])

    # ---- Names with dots, entries ----
    def suffix(self, n):
        """(sign, name node) of a .name, ?.name or ::name."""
        at = self.first(n, "navigation_suffix")
        kids = at.children
        return kids[0].type, kids[-1]

    def say_navigation_expression(self, n):
        base = self.kids(n)[0]
        sign, name = self.suffix(n)
        word = self.text(name)
        if sign == "::":
            return P("the type {0}", self.text(base)) if word == "class" else P("the function {0}", self.text(n))
        if word == "java" and base.type == "callable_reference":
            return self.say(base)
        if base.type in NUMBERS or sign == "." and re.fullmatch(r"[A-Z]\w*(?:\.\w+)*\.[A-Z]\w*", self.text(n)):
            return self.text(n)
        return self.available(sign == "?.", lambda on: self.owned(word, on), self.side(base))

    def owned(self, name, of):
        """"it’s count" would read as "it is count"."""
        return P("{1} of {0}", of, name) if of == "it" else member(name, of)

    def say_callable_reference(self, n):
        name = self.text(n)
        return P("the type {0}", name.rsplit("::", 1)[0]) if name.endswith("::class") else P("the function {0}", name)

    def say_indexing_expression(self, n):
        return self.entry(self.side(self.kids(n)[0]), self.first(n, "indexing_suffix"))

    def entry(self, of, suffix):
        keys = self.kids(suffix)
        if len(keys) == 1:
            return item(self.say(keys[0]), of, keys[0].type == "integer_literal")
        return item(listed(self.say(k) for k in keys), of)

    def say_postfix_expression(self, n):
        value, op = self.kids(n)[0], n.children[-1].type
        if op == "!!":
            return P("{0}, stopping the program if it is missing", closed(self.side(value)))
        act, _ = self.step_of_change(n)
        return P("{0}, which then goes up by one" if op == "++" else "{0}, which then goes down by one", *act.parts)

    def step_of_change(self, n):
        sign = next(c.type for c in n.children if c.type in ("++", "--"))
        return Act("increase {0} by one" if sign == "++" else "decrease {0} by one", self.say(self.kids(n)[0])), n.children[0].is_named

    def say_prefix_expression(self, n):
        first, value = n.children[0], self.kids(n)[-1]
        op = first.type
        if op == "!":
            return unary("not", self.test(value))
        if op in ("-", "+"):
            return unary(op, self.side(value))
        if op in ("++", "--"):
            act, _ = self.step_of_change(n)
            return P("{0} after adding one" if op == "++" else "{0} after taking away one", *act.parts)
        if op in ("annotation", "label"):
            return self.say(value)
        return self.r.unknown(n)

    # ---- Joined values ----
    def split_line(self, n):
        """A + or - at the start of a line begins a new statement in Kotlin, but the parser joins the two."""
        op, left = n.children[1], n.children[0]
        if op.start_point.row == left.end_point.row or op.type not in ("+", "-"):
            return False
        at = n.parent
        while at and at.type not in ("statements", "source_file"):
            if at.type in ("parenthesized_expression", "value_arguments", "indexing_suffix"):
                return False
            at = at.parent
        return True

    def operands(self, n):
        kids = self.kids(n)
        return (kids[0], kids[-1]) if kids else (None, None)

    def operator(self, n):
        found = next((c for c in n.children[1:] if "comment" not in c.type and not c.is_error), None)
        return None if found is None or found.type == "ERROR" else found

    def say_additive_expression(self, n):
        if self.split_line(n):
            return self.r.unknown(n)
        a, b = self.operands(n)
        sign = self.operator(n)
        if a is None or sign is None:
            return self.r.unknown(n)
        op = sign.type
        if op == "+":
            parts = self.sum_parts(n)
            if any(map(self.is_text, parts)):
                return self.joined([self.side(p) for p in parts])
        return binary(op, self.side(a), self.side(b))

    def sum_parts(self, n):
        parts = []
        while n is not None and n.type == "additive_expression" and self.operator(n) is not None and self.operator(n).type == "+":
            left, right = self.operands(n)
            if left is None or right is None:
                break
            parts.append(right)
            n = left
        return [n, *reversed(parts)]

    def joined_pair(self, n):
        a, b = self.operands(n)
        sign = self.operator(n)
        if a is None or sign is None:
            return self.r.unknown(n)
        return binary(sign.type, self.side(a), self.side(b))

    say_multiplicative_expression = say_comparison_expression = joined_pair

    def say_equality_expression(self, n):
        a, b = self.operands(n)
        sign = self.operator(n)
        if a is None or sign is None:
            return self.r.unknown(n)
        op = sign.type
        if a.type in self.NOTHING or b.type in self.NOTHING:
            return P("{0} is set" if op.startswith("!") else "{0} is not set", self.side(a if b.type in self.NOTHING else b))
        if op == "!==":
            return P("{0} is not the same object as {1}", closed(self.side(a)), self.side(b))
        return binary("same" if op == "===" else op, self.side(a), self.side(b))

    def say_conjunction_expression(self, n):
        a, b = self.operands(n)
        if a is None or b is None:
            return self.r.unknown(n)
        return binary("and", self.test(a, True), self.test(b, True))

    def say_disjunction_expression(self, n):
        a, b = self.operands(n)
        if a is None or b is None:
            return self.r.unknown(n)
        return binary("or", self.test(a, True), self.test(b, True))

    def test(self, n, within=False):
        if n.type in ("conjunction_expression", "disjunction_expression"):
            a, b = self.operands(n)
            if a is None or b is None:
                return self.r.unknown(n)
            return binary("and" if n.type[0] == "c" else "or", self.test(a, True), self.test(b, True))
        return super().test(n, within)

    def say_elvis_expression(self, n):
        a, b = self.operands(n)
        if a is None or b is None:
            return self.r.unknown(n)
        if b.type == "jump_expression":
            return P("{0} or, if that is missing, {1}", closed(self.side(a)), self.jump_words(b))
        return binary("??", self.side(a), self.side(b))

    def say_range_expression(self, n):
        a, b = self.operands(n)
        return P("the numbers from {0} to {1}", *fitted("the numbers from {0} to {1}", (self.side(a), self.side(b))))

    def say_check_expression(self, n):
        a, b = self.operands(n)
        op = self.operator(n).type
        left = closed(self.side(a))
        if op in ("is", "!is"):
            return P("{0} is a kind of {1}" if op == "is" else "{0} is not a kind of {1}", left, self.text(b))
        span = self.inner(b)
        if span.type == "range_expression":
            low, high = (self.side(x) for x in self.operands(span))
            return P("{0} is between {1} and {2}" if op == "in" else "{0} is not between {1} and {2}", left, closed(low), high)
        return P("{0} is in {1}" if op == "in" else "{0} is not in {1}", left, self.side(b))

    def say_as_expression(self, n):
        value, kind = self.kids(n)[0], self.kids(n)[-1]
        # "as" only takes the value to be of that kind; toInt() and its like are what convert.
        text = P("{0} treated as {1}", *fitted("{0} treated as {1}", (self.side(value), self.text(kind))))
        return P("{0}, or nothing if that fails", text) if self.has(n, "as?") else text

    def say_infix_expression(self, n):
        if len(self.kids(n)) != 3:
            return self.r.unknown(n)
        a, name, b = self.kids(n)
        word = self.text(name)
        if word in HARD_WORDS:  # the parser has lost its way
            return self.r.unknown(n)
        left, right = self.side(a), self.side(b)
        if word == "to":
            return P("the pair of {0} and {1}", closed(left), right)
        if word in ("until", "downTo"):
            words = "the numbers from {0} to just before {1}" if word == "until" else "the numbers from {0} down to {1}"
            return P(words, *fitted(words, (left, right)))
        if word == "step":
            return P("{0}, in steps of {1}", left, right)
        signs = {"shl": "<<", "shr": ">>", "ushr": ">>>", "xor": "^"}
        if word in signs:
            return binary(signs[word], left, right)
        if word in ("and", "or"):
            # On numbers these work bit by bit, on tests they are the usual "and" and "or". Otherwise nothing is assumed.
            if any(x.type in NUMBERS for x in (a, b)):
                return binary("&" if word == "and" else "|", left, right)
            if all(self.inner(x).type in ("comparison_expression", "equality_expression", "check_expression", "boolean_literal") for x in (a, b)):
                return binary(word, self.test(a, True), self.test(b, True))
            if any(self.bits(x) for x in (a, b)):
                return binary("&" if word == "and" else "|", left, right)
            if word == "or":  # true of tests and of numbers
                return binary("|", left, right)
        return call(word, left, [self.bracketed(b)])

    def bits(self, n):
        """A value that is plainly a number used bit by bit: a fixed value in capitals, or the outcome of such work."""
        n = self.inner(n)
        if n.type == "infix_expression" and len(self.kids(n)) == 3:
            return self.text(self.kids(n)[1]) in ("shl", "shr", "ushr", "xor")
        return bool(re.fullmatch(r"(?:[\w.]+\.)?[A-Z][A-Z0-9]*_[A-Z0-9_]+", self.text(n)))

    # ---- if, when, try as values ----
    def say_if_expression(self, n):
        a, b = self.part(n, "consequence"), self.part(n, "alternative")
        one, two = self.single(a), self.single(b)
        if one is not None and two is not None:
            return self.choose(self.part(n, "condition"), one, two)
        return self.below(n, lambda steps: self.if_steps(n, steps), P("the outcome of the steps below"))

    def single(self, body):
        """The one simple value a branch consists of, when that is all there is."""
        if body is None:
            return None
        found = self.statements_of(body) if body.type in self.BLOCKS else [body]
        if len(found) != 1 or found[0].type in (*NO_VALUE, "when_expression", "try_expression") or found[0].type == "if_expression" and self.lines(found[0]) > 1:
            return None
        return found[0]

    def below(self, n, rows, words):
        """A value worked out by steps of its own, which are listed below the statement."""
        def add(steps):
            kept, self.gives = self.gives, "The outcome of this case is {0}"
            with steps.inside():
                rows(steps)
            self.gives = kept

        self.r.apart(n, add)
        return words

    def say_when_expression(self, n):
        subject = self.subject(n)
        words = P("the outcome of the case chosen below using {0}", subject) if subject else P("the outcome of the steps below")
        return self.below(n, lambda steps: self.entries_of_when(n, steps), words)

    def say_try_expression(self, n):
        return self.below(n, lambda steps: self.step_try_expression(n, steps), P("the outcome of the steps below"))

    def say_jump_expression(self, n):
        return self.jump_words(n)

    def jump_parts(self, n):
        word = n.children[0].type
        label = next((self.text(c) for c in self.kids(n) if c.type == "label"), None)
        value = next((c for c in self.kids(n) if c.type != "label"), None)
        return word.rstrip("@"), label, value

    def jump_words(self, n):
        word, label, value = self.jump_parts(n)
        if word == "throw":
            return P("raise {0}", self.say(value))
        if word == "break":
            return P("leave the {0} loop", label) if label else P("leave the loop")
        if word == "continue":
            return P("skip to the next round of the {0} loop", label) if label else P("skip to the next loop round")
        if value is None:
            return P("leave the function handed to {0}", label) if label else P("leave this function")
        return P("give back {0} from the function handed to {1}", self.value(value), label) if label else P("return {0}", self.value(value))

    # ---- Small functions ----
    def uses_it(self, n):
        stack = [n]
        while stack:
            at = stack.pop()
            if at.type in ("simple_identifier", "interpolated_identifier") and self.text(at) == "it":
                return True
            # An inner function with no names of its own has its own "it".
            stack.extend(c for c in at.named_children if not (c.type == "lambda_literal" and c != n and not self.first(c, "lambda_parameters")))
        return False

    def given(self, n):
        """The names of the values handed to a small function."""
        found = self.first(n, "lambda_parameters")
        if found is None:
            return [P("a value (called it)")] if self.uses_it(n) else []
        names = []
        for c in self.kids(found):
            names += [self.kept(self.first(v, "simple_identifier")) for v in (self.kids(c) if c.type == "multi_variable_declaration" else [c])]
        return names

    def kept(self, name):
        text = self.text(name)
        return P("a part that is not kept") if text == "_" else text

    def say_lambda_literal(self, n):
        if any(c.is_error or c.is_missing for c in n.children):
            return self.r.unknown(n)
        used, self.result_used = self.result_used, False
        listing, self.listed_below = self.listed_below, False
        given = listed(self.given(n))
        found = self.statements_of(n)
        if not found:
            return P("a function that does nothing")
        only = found[0] if len(found) == 1 else None
        if only is not None and only.type == "assignment" and not listing:
            act = inside(self.change(only))
            return P("a small function: given {0}, it does this: {1}", given, act) if given else P("a small function that does this: {0}", act)
        if only is not None and not listing and only.type not in NO_VALUE and self.lines(only) == 1 and not (self.compose and self.capital_call(only)):
            if only.type == "call_expression" and not used:
                kept = len(self.r.later)
                value = self.value(only)
                if getattr(value, "key", "") in CALLS or isinstance(value, Act):
                    del self.r.later[kept:]
                    act = inside(self.done(only))
                    return P("a small function: given {0}, it does this: {1}", given, act) if given else P("a small function that does this: {0}", act)
            else:
                value = self.value(only)
            return P("a small function: given {0}, it gives {1}", given, value) if given else P("a small function that gives {0}", value)
        body = self.first(n, "statements")

        def rows(steps):
            label = P("The function given {0}", given) if given else P("The function used here")
            steps.add("Function", label, body, body)
            self.in_function(body, steps, label, "Give back {0}" if used else None)

        self.r.apart(body, rows)
        return P("a function given {0}, shown below", given) if given else P("a function, shown below")

    def in_function(self, body, steps, label, gives):
        name, steps.name, places, self.places, kept = steps.name, P("this function"), self.places, [], self.gives
        self.gives = gives or "value"
        with steps.inside(label):
            self.block(body, steps)
        steps.name, self.places, self.gives = name, places, kept

    def say_anonymous_function(self, n):
        params = self.params(self.first(n, "function_value_parameters"))
        body = self.first(n, "function_body")
        value = self.expression_after(body, "=")
        if value is not None:
            return self.small(n, params, value)
        return self.small(n, params, body)

    def say_object_literal(self, n):
        bases = self.based_on(n)
        body = self.first(n, "class_body")
        text = P("a class without a name, based on {0}, shown below", listed(bases)) if bases else P("a class without a name, shown below")
        if body is None:
            return text
        for kind, other in self.handed_on(n, body):
            text = sentences(text, P("It hands the work of {0} on to {1}", kind, other))

        def rows(steps):
            plain = [self.plain_name(b) for b in bases]
            with steps.inside(), self.inside_class(plain[0] if plain else "object", self.owner, plain):
                self.members(body, steps)

        self.r.apart(body, rows)
        return text

    # ---- Calls ----
    def suffixes(self, n):
        return self.first(n, "call_suffix")

    def arguments(self, n):
        found, out = self.suffixes(n), []
        if found is None:
            return out
        for c in self.kids(found):
            if c.type == "value_arguments":
                for a in self.kids(c):
                    kids = self.kids(a)
                    if not kids:
                        continue  # a damaged argument is skipped; the call itself is still read
                    named = self.has(a, "=") or kids[-1].type == "spread_expression"
                    out.append(a if named else kids[-1])
            elif c.type == "annotated_lambda":
                out.append(self.first(c, "lambda_literal"))
        return out

    def called(self, n):
        callee = self.kids(n)[0]
        args = self.arguments(n)
        on, name = None, callee
        if callee.type == "navigation_expression":
            on, name = self.kids(callee)[0], self.suffix(callee)[1]
        kinds = self.first(self.suffixes(n), "type_arguments")
        if kinds is not None:
            self.kinds[name.id] = self.text(kinds)
        return on, name, args

    def word(self, name):
        """The name of what is called, with the types written for it: alloc<Int> and alloc<Byte> are not the same."""
        if name.type not in ("simple_identifier", "string_literal"):
            return self.side(name)
        return self.text(name) + self.kinds.get(name.id, "") + self.r.generics.get(name.end_byte, "")

    def capital_call(self, n):
        if n.type != "call_expression":
            return False
        on, name, _ = self.called(n)
        word = self.text(name)
        return on is None and name.type == "simple_identifier" and word[:1].isupper() and word not in self.own_names

    def creates(self, name):
        word = self.text(name)
        return name.type == "simple_identifier" and word[:1].isupper() and not (len(word) > 1 and word.isupper()) and word not in self.own_names

    def unusual(self, a):
        return a.type == "value_argument"

    def values(self, args):
        """A long call gets a row for each value."""
        if len(args) > 3 and self.r.span(args[-1])[1] - self.r.span(args[0])[0] >= 3 and (any(a.type == "value_argument" for a in args) or args[-1].end_byte - args[0].start_byte > 240):
            def rows(steps):
                with steps.inside():
                    for a in args:
                        steps.add("Prepare", P("Value: {0}", self.value(a)), a)

            self.r.apart((self.r.span(args[0])[0] - 1, self.r.span(args[-1])[1] + 1), rows)
            return [P("{0} values, listed below", len(args))]
        return super().values(args)

    def known(self, on, dotted, name, args, effect):
        if name in self.own_names:
            return None
        if on is None and name in ("listOf", "mutableListOf", "arrayListOf") and len(args) > 1 and args[-1].end_byte - args[0].start_byte > 240 \
                and self.r.span(args[-1])[1] > self.r.span(args[0])[0] and not any(a.type in ("value_argument", "lambda_literal") for a in args):
            self.r.apart((self.r.span(args[0])[0] - 1, self.r.span(args[-1])[1] + 1), lambda steps: self.entries(args, self.value, steps, "list"))
            return P("a list of {0} entries, listed below", len(args))
        if on is not None and not args and name in CONVERSIONS:
            return P("{0} converted to {1}", *fitted("{0} converted to {1}", (on, CONVERSIONS[name])))
        if not effect and args and args[-1] is not None and args[-1].type == "lambda_literal":
            if on is not None and len(args) == 1 and name in ("apply", "also", "let", "run"):
                return self.scoped(on, name, args[0])
            if on is None and (name == "run" and len(args) == 1 or name == "with" and len(args) == 2 and not self.unusual(args[0])):
                return self.scoped(self.side(args[0]) if name == "with" else None, name, args[-1])
        if on is not None and len(args) == 1 and args[0].type == "lambda_literal":
            return self.over_items(on, name, args[0])
        if any(a.type == "lambda_literal" for a in args):
            return None
        return super().known(on, dotted, name, args, effect)

    def scoped(self, on, name, function):
        """x.apply { … } gives x itself; let, with and run give what the small function gives."""
        body, found = self.first(function, "statements"), self.statements_of(function)
        if body is None or any(c.is_error or c.is_missing for c in function.children):
            return None
        only = found[0] if len(found) == 1 and self.lines(found[0]) == 1 else None
        given = self.given(function)
        named = self.first(function, "lambda_parameters") is not None
        used, self.result_used = self.result_used, False
        listing, self.listed_below = self.listed_below, False

        def rows(gives):
            def add(steps):
                label = P("The function given {0}", listed(given)) if given else P("The function used here")
                steps.add("Function", label, body, body)
                self.in_function(body, steps, label, gives)
            self.r.apart(body, add)

        if name in ("apply", "also"):
            if named:
                on = P("{0} (called {1} here)", closed(on), listed(given))
            if only is not None and only.type in ("assignment", "call_expression", "postfix_expression", "prefix_expression"):
                act = inside(self.done(only))
            else:
                rows(None)
                act = P("the steps below")
            text = P("{0}, after doing this to it: {1}", closed(on), act)
        else:
            if only is not None and only.type not in (*NO_VALUE, "when_expression", "try_expression", "if_expression"):
                text = self.value(only)
            else:
                rows("Give back {0}")
                text = P("what the steps below give")
            if name == "let":
                text = P("{0}, where {1} is {2}", closed(text), listed(given) if named else "it", on)
            elif on is not None:
                text = P("{0}, worked out on {1}", closed(text), on)
        self.result_used, self.listed_below = used, listing
        return text

    def over_items(self, on, name, function):
        """list.filter { … } and the like."""
        key = "first" if name in ("firstOrNull", "find") else name
        if key not in WITH_FUNCTION:
            return None
        names, found = self.given(function), self.statements_of(function)
        only = found[0] if len(found) == 1 else None
        if len(names) == 1 and isinstance(names[0], str) and only is not None and only.type not in (*NO_VALUE, "when_expression", "try_expression", "if_expression") and self.lines(only) == 1:
            unnamed = self.first(function, "lambda_parameters") is None
            one = P("item (called it)") if unnamed else names[0]
            if unnamed and key not in ("map", "any", "all"):
                one = "it"
            value = self.test(only) if name in TESTING else self.value(only)
            values = (value, one, on)
            words = WITH_VALUE[key]
            text = P(words, *(closed(v) for v in values))
        else:
            self.result_used = True
            values = fitted(WITH_FUNCTION[key], (on, self.value(function)))
            text = P(WITH_FUNCTION[key], *values)
        return P("{0}, or nothing if there is none", text) if name in ("firstOrNull", "find") else text

    def call(self, n, effect=False):
        links, at = [], n
        while at is not None and at.type == "call_expression":
            on, name, args = self.called(at)
            callee = self.kids(at)[0]
            safe = callee.type == "navigation_expression" and self.suffix(callee)[0] == "?."
            links.append((name, args, safe))
            at = on
        links.reverse()
        base = at
        on = self.side(base) if base is not None else None
        left = []
        for i, (name, args, safe) in enumerate(links):
            word = self.text(name)
            last = i == len(links) - 1
            if not left:
                dotted = f"{self.text(base)}.{word}" if not i and base is not None else word if not i else None
                there = P("{0} (if there is one)", on) if safe and on is not None else on
                found = None if any(map(self.unusual, args)) else self.known(there, dotted, word, args, effect and last)
                if found is not None:
                    on = found if last or word not in SCOPE else self.held(found)
                    continue
            elif not safe and not (effect and last) and word not in self.own_names and (word in WITH_FUNCTION or (word, len(args)) in KNOWN_ON and not KNOWN_ON[word, len(args)][0].isupper()) \
                    and not any(map(self.unusual, args)) and self.r.span(name)[0] == self.r.span(left[0][0])[0]:
                before = self.chain(left, on)
                found = self.known(before, None, word, args, False)
                if found is not None:
                    on, left = found, []
                    continue
            elif word in SCOPE and word not in self.own_names and not (effect and last) and len(args) == 1:
                before = self.chain(left, on)
                found = self.known(P("{0} (if there is one)", before) if safe else before, None, word, args, False)
                if found is not None:
                    on, left = found if last else self.held(found), []
                    continue
            if not i and base is None and self.creates(name) and not (effect and last):
                on = new(word, self.values(args))
                continue
            left.append((name, args, safe))
        if not left:
            return on
        lasting = any(a.type == "lambda_literal" for _, args, _ in left for a in args)
        if len(left) > 2 and self.r.span(left[-1][0])[0] - self.r.span(left[0][0])[0] > 2:
            if on is None:
                name, args, _ = left.pop(0)
                on = self.one_call(name, None, args)
            chain = [(name, args) for name, args, _ in left]
            if any(safe for _, _, safe in left):
                on = P("{0} (if there is one)", on)
            self.r.apart((self.r.span(chain[0][0])[0] - 1, self.r.span(n)[1] + 1), lambda steps: self.links(chain, steps))
            words = "the result of {0} calls in a row on {1}, listed below"
            return Act("make {0} calls in a row on {1}, listed below", len(chain), on) if effect else P(words, len(chain), on)
        return self.chain(left, on)

    def chain(self, left, on):
        text = None
        for i, (name, args, safe) in enumerate(left):
            if not i:
                text = self.available(safe, lambda x, name=name, args=args: self.one_call(name, x, args), on)
            else:
                self.result_used = False
                then = self.follow(text, name, args)
                text = P("{0} (only if there is something to call it on)", then) if safe else then
        return text

    def one_call(self, name, on, args):
        self.result_used = self.text(name) in USES_RESULT
        values = self.values(args)
        self.result_used = False
        return call(self.word(name), on, values)

    def link(self, name, args):
        self.result_used = self.text(name) in USES_RESULT
        text = super().link(name, args)
        self.result_used = False
        return text

    def link_step(self, i, name, args):
        self.result_used = self.text(name) in USES_RESULT
        text = super().link_step(i, name, args)
        self.result_used = False
        return text

    def say_call_expression(self, n):
        return self.call(n)

    # ---- What a statement does ----
    def done(self, e):
        if e.type == "parenthesized_expression":
            return self.done(self.kids(e)[0])
        if e.type == "assignment":
            return self.change(e)
        if e.type in ("postfix_expression", "prefix_expression") and self.has(e, "++", "--"):
            return capital(self.step_of_change(e)[0])
        if e.type == "call_expression":
            callee = self.kids(e)[0]
            if callee.type == "navigation_expression" and self.suffix(callee)[0] == "?.":
                on, name, args = self.called(e)
                if on.type != "call_expression" or not self.safe_inside(on):
                    value = self.side(on)
                    plain = self.plain_call(value, name, args)
                    return P("If {0} is set: {1}", value, plain)
            text = self.call(e, True)
            return as_step(self.chained(text))
        return as_step(self.say(e))

    def safe_inside(self, n):
        while n is not None and n.type == "call_expression":
            callee = self.kids(n)[0]
            if callee.type != "navigation_expression":
                return False
            if self.suffix(callee)[0] == "?.":
                return True
            n = self.kids(callee)[0]
        return False

    def plain_call(self, on, name, args):
        """on?.name(args) without the ?, for after "If on is set:"."""
        found = None if any(map(self.unusual, args)) else self.known(on, None, self.text(name), args, True)
        return as_step(found if found is not None else self.one_call(name, on, args))

    def change(self, e):
        target, value = self.kids(e)[0], self.kids(e)[-1]
        sign = self.operator(e).type
        op = sign[:-1]
        return assign(op or "=", self.target(target), self.side(value) if op else self.value(value))

    def target(self, n):
        """What stands left of the = sign."""
        if n.type != "directly_assignable_expression":
            return self.say(n)
        kids = self.kids(n)
        text = self.say(kids[0])
        for c in kids[1:]:
            if c.type == "navigation_suffix":
                text = self.owned(self.text(c.children[-1]), text)
            elif c.type == "indexing_suffix":
                text = self.entry(text, c)
            else:
                return self.r.unknown(n)
        return text

    def statement(self, n, steps):
        """One statement of a block."""
        self.step(n, steps)

    def step(self, n, steps):
        method = getattr(self, "step_" + n.type, None) if not n.is_error else None
        if n.is_error or method or not hasattr(self, "say_" + n.type):
            return super().step(n, steps)
        before = len(steps.rows)
        try:
            steps.add("Action", self.done(n), n)
        except self.FAILURES as e:
            self.failed(n, e)
            del steps.rows[before:]
            steps.unknown(n)
        self.r.later = []

    def block(self, n, steps, skip=None):
        if n.is_error:
            return self.salvage(n, steps)
        if n.type not in (*self.BLOCKS, "catch_block", "finally_block"):
            return self.ending(n, steps) if self.gives else self.step(n, steps)
        found = self.statements_of(n)
        gives, self.gives = self.gives, None
        for i, c in enumerate(found):
            before = c.prev_sibling
            if before is not None and before.is_error and before.end_point.row == c.start_point.row:
                steps.unknown(c)  # what is left of a line that could not be read
                continue
            if i == len(found) - 1 and gives:
                self.gives = gives
                self.ending(c, steps)
            else:
                self.step(c, steps)
        self.gives = gives

    def ending(self, n, steps):
        """The last statement of a block that hands its value back."""
        words = self.gives
        if n.type in ("if_expression", "when_expression", "try_expression"):
            return self.step(n, steps)
        self.gives = None
        # A call may be there only for what it does; in a small function of unknown use it is told as a step.
        if n.type in (*NO_VALUE, "annotation") or words == "value" and self.text(n).startswith("`") or words == "value" and n.type in ("call_expression", "infix_expression", "postfix_expression", "prefix_expression") and not (
                n.type == "postfix_expression" and self.has(n, "!!")):
            self.step(n, steps)
        else:
            def add():
                steps.add("Return", P("Give back {0}" if words == "value" else words, self.value(n)), n)

            self.guard(n, steps, add)
        self.gives = words

    def guard(self, n, steps, add):
        before = len(steps.rows)
        try:
            add()
        except self.FAILURES as e:
            self.failed(n, e)
            del steps.rows[before:]
            steps.unknown(n)
        self.r.later = []

    def empty(self, body):
        return body is None or body.type in self.BLOCKS and not self.statements_of(body)

    def body(self, label, body, steps, kind=None):
        with steps.inside(label):
            if self.empty(body):
                return steps.add("Prepare", P("Do nothing here"), body) if body is not None else None
            if kind:
                gives, self.gives = self.gives, None
                with self.place(kind):
                    self.block(body, steps)
                self.gives = gives
            else:
                self.block(body, steps)

    def step_statements(self, n, steps):
        self.block(n, steps)

    def step_control_structure_body(self, n, steps):
        self.block(n, steps)

    # if
    def step_if_expression(self, n, steps):
        if self.gives:
            a, b = self.single(self.part(n, "consequence")), self.single(self.part(n, "alternative"))
            if a is not None and b is not None and self.lines(n) == 1:
                words = "Give back {0}" if self.gives == "value" else self.gives
                if a.type not in ("call_expression",) or self.gives != "value":
                    return self.guard(n, steps, lambda: steps.add("Return", P(words, self.value(n)), n))
        self.guard(n, steps, lambda: self.if_steps(n, steps))

    def if_steps(self, n, steps, again=False):
        test, body, other = self.part(n, "condition"), self.part(n, "consequence"), self.part(n, "alternative")
        label = P("Otherwise, if {0}" if again else "If {0}", self.test(test))
        steps.add("Else" if again else "Check", label, n if not again else again, body, test=bool(again))
        self.body(label, body, steps)
        if other is None:
            return
        chained = self.statements_of(other) if other.type in self.BLOCKS and not self.data_at(other, b"{") else [other]
        if len(chained) == 1 and chained[0].type == "if_expression":
            return self.if_steps(chained[0], steps, other)
        label = P("Otherwise")
        steps.add("Else", label, other, other)
        self.body(label, other, steps)

    def data_at(self, n, what):
        return self.r.data[n.start_byte : n.start_byte + len(what)] == what

    # when
    def subject(self, n):
        found = self.first(n, "when_subject")
        if found is None:
            return None
        value = self.kids(found)[-1]
        declared = self.first(found, "variable_declaration")
        if declared is not None:
            return P("{0} (now set to {1})", self.text(self.first(declared, "simple_identifier")), self.value(value))
        return self.say(value)

    def step_when_expression(self, n, steps):
        def add():
            subject = self.subject(n)
            steps.add("Branch", P("Choose a case using {0}", subject) if subject else P("Choose the first case that holds"), n, self.first(n, "when_entry"))
            with steps.inside():
                self.entries_of_when(n, steps)

        self.guard(n, steps, add)

    def entries_of_when(self, n, steps):
        with_subject = self.first(n, "when_subject") is not None
        for i, entry in enumerate(c for c in self.kids(n) if c.type == "when_entry"):
            conditions = [self.kids(c)[0] for c in self.kids(entry) if c.type == "when_condition"]
            body = self.first(entry, "control_structure_body")
            if not conditions:
                label = P("If no case matches")
            elif with_subject:
                label = P("Case {0}", self.either([self.matching(c) for c in conditions]))
            else:
                label = P("Otherwise, if {0}" if i else "If {0}", self.either([self.test(c) for c in conditions]))
            steps.add("Case", label, entry, body)
            self.body(label, body, steps)

    def matching(self, c):
        if c.type == "type_test":
            kind = self.text(self.kids(c)[-1])
            return P("anything of the kind {0}", kind) if self.data_at(c, b"is") else P("anything not of the kind {0}", kind)
        if c.type == "range_test":
            span = self.say(self.kids(c)[-1])
            return P("a value in {0}", span) if self.data_at(c, b"in") else P("a value not in {0}", span)
        return self.say(c)

    # loops
    def step_for_statement(self, n, steps):
        def add():
            body = self.first(n, "control_structure_body")
            declared = next(c for c in self.kids(n) if c.type in ("variable_declaration", "multi_variable_declaration"))
            names = self.kids(declared) if declared.type == "multi_variable_declaration" else [declared]
            name = listed(self.kept(self.first(v, "simple_identifier")) for v in names)
            of = [c for c in self.kids(n) if c not in (declared, body) and c.type != "annotation"][-1]
            label = P("For each {0} in {1}", name, self.say(of))
            steps.add("Loop", label, n, body)
            self.body(label, body, steps, "loop")

        self.guard(n, steps, add)

    def step_while_statement(self, n, steps):
        def add():
            test = next(c for c in self.kids(n) if c.type != "control_structure_body")
            body = self.first(n, "control_structure_body")
            label = P("Repeat forever") if self.text(test) == "true" else P("Repeat while {0}", self.test(test))
            steps.add("Loop", label, n, body)
            self.body(label, body, steps, "loop")

        self.guard(n, steps, add)

    def step_do_while_statement(self, n, steps):
        def add():
            body = self.first(n, "control_structure_body")
            test = [c for c in self.kids(n) if c != body][-1]
            label = P("Do the following, then repeat while {0}", self.test(test))
            steps.add("Loop", label, n, body)
            self.r.cover(self.r.span(test)[0], self.r.span(n)[1])
            self.body(label, body, steps, "loop")

        self.guard(n, steps, add)

    def step_label(self, n, steps):
        steps.add("Prepare", P("The part below is called {0}", self.text(n).rstrip("@")), n)

    # try
    def step_try_expression(self, n, steps):
        def add():
            body = self.first(n, "statements")
            handlers = [c for c in self.kids(n) if c.type == "catch_block"]
            last = self.first(n, "finally_block")
            steps.add("Try", P("Try the following steps"), n, body)
            self.body(None, body, steps) if not handlers else self.tried(body, steps)
            for c in handlers:
                name, kind = self.first(c, "simple_identifier"), self.type_node(c)
                inner = self.first(c, "statements")
                label = P("If the preceding steps raise {0} (called {1}), handle it here", self.text(kind), self.text(name))
                if self.text(name) == "_":
                    label = P("If the preceding steps raise {0}, handle it here", self.text(kind))
                steps.add("Catch", label, c, inner)
                self.body(label, inner, steps) if inner is not None else self.nothing(label, c, steps)
            if last is not None:
                inner = self.first(last, "statements")
                gives, self.gives = self.gives, None
                steps.add("Prepare", P("Whatever happened above, finish with these steps"), last, inner)
                self.body(None, inner, steps) if inner is not None else self.nothing(None, last, steps)
                self.gives = gives

        self.guard(n, steps, add)

    def tried(self, body, steps):
        with steps.inside(), self.place("try"):
            if body is not None:
                self.block(body, steps)

    def nothing(self, label, n, steps):
        with steps.inside(label):
            steps.add("Prepare", P("Do nothing here"), n)

    # jumps
    def step_jump_expression(self, n, steps):
        def add():
            word, label, value = self.jump_parts(n)
            if word == "throw":
                return steps.add("Exit", self.raises(self.say(value), steps), n)
            if word == "break":
                return steps.add("Exit", P("Leave the {0} loop", label) if label else P("Leave the loop"), n)
            if word == "continue":
                return steps.add("Exit", P("Skip to the next round of the {0} loop", label) if label else P("Skip to the next loop round"), n)
            if value is None:
                if label and self.loops.get(label):
                    return steps.add("Exit", P("Skip to the next loop round"), n)
                return steps.add("Return", P("Leave the function handed to {0}", label) if label else P("Leave this function"), n)
            if label:
                return steps.add("Return", P("Give back {0} from the function handed to {1}", self.value(value), label), n)
            self.give_back(n, value, steps, "Return {0}")

        self.guard(n, steps, add)

    def give_back(self, n, value, steps, words):
        """return x: when x chooses between steps, each of them returns."""
        if value.type in ("when_expression", "try_expression") or value.type == "if_expression" and (
                self.lines(value) > 1 or self.single(self.part(value, "consequence")) is None or self.single(self.part(value, "alternative")) is None):
            kept, self.gives = self.gives, words
            self.r.cover(*[self.r.span(n)[0]] * 2)
            self.step(value, steps)
            self.gives = kept
            return
        steps.add("Return", P(words, self.value(value)), n)

    # variables
    def step_assignment(self, n, steps):
        def add():
            value = self.kids(n)[-1]
            sign = self.operator(n).type
            if sign == "=" and self.leaves_early(value):
                return self.early(n, self.target(self.kids(n)[0]), value, steps)
            steps.add("Action", self.change(n), n)

        self.guard(n, steps, add)

    def leaves_early(self, value):
        """x ?: return, x ?: throw …, x ?: run { … }: what happens when x is missing gets steps of its own."""
        if value.type != "elvis_expression":
            return False
        other = self.operands(value)[1]
        if other.type == "jump_expression":
            return True
        return self.runs_a_block(other)

    def runs_a_block(self, n):
        return n.type == "call_expression" and self.text(self.kids(n)[0]) == "run" and bool(self.arguments(n)) and self.arguments(n)[-1].type == "lambda_literal"

    def early(self, n, name, value, steps):
        a, b = self.operands(value)
        steps.add("Prepare", P("Set {0} to {1}", name, self.value(a)), (self.r.span(n)[0], max(self.r.span(n)[0], self.r.span(a)[1])))
        self.otherwise_missing(name, b, steps)

    def otherwise_missing(self, name, b, steps):
        label = P("If {0} is not set", name)
        if b.type == "jump_expression" or not self.runs_a_block(b):
            steps.add("Check", label, b, b)
            with steps.inside(label):
                self.step(b, steps)
        else:
            body = self.first(self.arguments(b)[-1], "statements")
            steps.add("Check", label, b, body)
            self.body(label, body, steps) if body is not None else self.nothing(label, b, steps)
        self.r.cover(*self.r.span(b))

    def names(self, declared):
        if declared.type == "multi_variable_declaration":
            return [self.kept(self.first(v, "simple_identifier")) for v in self.kids(declared) if v.type == "variable_declaration"]
        return [self.text(self.first(declared, "simple_identifier"))]

    def step_property_declaration(self, n, steps):
        self.guard(n, steps, lambda: self.local(n, steps))

    def local(self, n, steps):
        if self.first(n, "receiver_type", "getter", "setter") is not None:
            return self.field(n, steps)
        self.labels(n, steps)
        declared = self.first(n, "variable_declaration", "multi_variable_declaration")
        value = self.expression_after(n, "=")
        delegate = self.first(n, "property_delegate")
        start = self.r.span(self.first(n, "binding_pattern_kind") or declared)[0]
        at = (start, max(start, self.r.span(n)[1]))
        if declared.type == "multi_variable_declaration":
            text = P("Take the items {0}, in this order, from {1}", listed(self.names(declared)), self.value(value))
            return steps.add("Prepare", may_change(text) if self.varies(n) else text, at)
        name, kind = self.names(declared)[0], self.type_node(declared)
        if delegate is not None:
            return steps.add("Prepare", self.delegated(P("Declare {0}", name), name, delegate, True), at)
        if value is None:
            text = P("Declare {0} as {1}", name, self.text(kind)) if kind is not None else P("Declare {0}", name)
            return steps.add("Prepare", may_change(text) if self.varies(n) else text, at)
        if self.marked(n, "const"):
            return steps.add("Prepare", P("The fixed value {0} is {1}", name, self.value(value)), at)
        if self.leaves_early(value):
            return self.early(n, name, value, steps)
        text = P("Set {0} to {1}", name, self.value(value))
        steps.add("Prepare", may_change(text) if self.varies(n) else text, at)

    def delegated(self, has, name, delegate, local=False):
        """`by …`: something else looks after the value."""
        inner = self.kids(delegate)[-1]
        word = self.text(self.kids(inner)[0]) if inner.type == "call_expression" else None
        args = self.arguments(inner) if word in ("lazy", "remember") else []
        if args and args[-1].type == "lambda_literal":
            found = self.statements_of(args[-1])
            only = found[0] if len(found) == 1 else None
            if word == "lazy":
                if only is not None and only.type not in NO_VALUE and self.lines(only) == 1:
                    return P("{0}, worked out on first use as {1}", has, self.value(only))
                body = self.first(args[-1], "statements")

                def rows(steps):
                    label = P("The function used here")
                    self.in_function(body, steps, label, "Give back {0}")

                self.r.apart(body, rows)
                return P("{0}, worked out on first use by the steps below", has)
            if only is not None and only.type == "call_expression" and self.text(self.kids(only)[0]).startswith("mutableStateOf") and len(self.arguments(only)) == 1:
                return P("Remember {0} between redraws, starting as {1}", name, self.value(self.arguments(only)[0]))
        return P("{0}, looked after by {1}", has, self.value(inner))

    # Links and labels
    def labels(self, n, steps):
        """Annotations in front of a definition."""
        found = self.first(n, "modifiers")
        for a in self.kids(found) if found is not None else []:
            if a.type == "annotation":
                self.label_row(a, steps)

    def label_row(self, a, steps):
        for c in self.kids(a):
            if c.type == "constructor_invocation":
                name, args = self.text(self.first(c, "user_type")), self.first(c, "value_arguments")
                given = listed(self.value(x) if x.type == "value_argument" and self.has(x, "=") else self.value(self.kids(x)[-1]) for x in self.kids(args))
                steps.add("Prepare", P("Mark the definition below with {0}: {1}", name, given) if given else P("Mark the definition below with {0}", name), a)
            elif c.type == "user_type":
                steps.add("Prepare", P("Mark the definition below with {0}", self.text(c)), a)

    def step_spread_expression(self, n, steps):
        steps.unknown(n)

    def step_annotation(self, n, steps):
        self.label_row(n, steps)

    def step_prefix_expression(self, n, steps):
        first = n.children[0]
        if first.type == "annotation":
            last, name = self.kids(n)[-1], self.first(first, "user_type")
            if last.type == "parenthesized_expression" and name is not None:  # the parser took "@Mark(…)" for a mark and a value behind it
                return self.guard(n, steps, lambda: steps.add("Prepare", P("Mark the definition below with {0}: {1}", self.text(name), listed(map(self.value, self.kids(last)))), n))
            self.label_row(first, steps)
            return self.step(last, steps)
        self.guard(n, steps, lambda: steps.add("Action", self.done(n), n))

    # Statements that are calls with their own steps
    def step_call_expression(self, n, steps):
        self.guard(n, steps, lambda: self.call_statement(n, steps))

    def call_statement(self, n, steps):
        on, name, args = self.called(n)
        word = self.text(name)
        function = args[-1] if args and args[-1] is not None and args[-1].type == "lambda_literal" else None
        others = args[:-1] if function is not None else args
        own = word in self.own_names
        safe = on is not None and self.suffix(self.kids(n)[0])[0] == "?."
        if not own and on is None and word in ("require", "check") and others and len(others) == 1:
            text = P("Stop with an error unless {0}", self.test(others[0]))
            if function is not None:
                found = self.statements_of(function)
                if len(found) == 1:
                    text = P("{0}. {1}", text, P("The error says {0}", self.value(found[0])))
                else:
                    return steps.add("Action", self.done(n), n)
            return steps.add("Guard", text, n)
        if not own and on is None and word == "error" and len(args) == 1:
            return steps.add("Exit", self.raises(P("an error saying {0}", self.value(args[0])), steps), n)
        if not own and on is None and ASSERTS.get(word) == len(args) and function is None and not any(map(self.unusual, args)):
            return steps.add("Guard", P("Check that {0}", self.asserted(word, args)), n)
        if function is None or own:
            return steps.add("Action", self.done(n), n)
        body = self.first(function, "statements")
        names = self.given(function)
        given = listed(names)
        it = self.first(function, "lambda_parameters") is None

        def block(label, tag="Action", kind=None, gives=None, skip=None):
            steps.add(tag, label, n, body if body is not None else function)
            if body is None:
                return self.nothing(label, function, steps)
            kept, self.gives = self.gives, gives
            # A loop may be inside another of the same name, so what was there is put back.
            before = self.loops.get(skip)
            if skip:
                self.loops[skip] = True
            self.body(label, body, steps, kind)
            if skip:
                self.loops[skip] = before
            self.gives = kept
            self.r.cover(self.r.span(body)[1], self.r.span(n)[1])

        # What the call is made on; with ?. the steps only happen when there is something.
        value = self.side(on) if on is not None else None
        if isinstance(value, Phrase) and ", " in value.key:
            value = P("({0})", value)

        def check(words, *parts):
            text = P(words, *parts)
            return P("If {0} is set: {1}", closed(value), inside(text)) if safe else text

        if on is None:
            if word == "repeat" and len(others) == 1:
                times = self.value(others[0])
                return block(P("Repeat {0} times, counting with {1} from 0", times, given) if given else P("Repeat {0} times", times), "Loop", "loop", skip=word)
            if word == "with" and len(others) == 1:
                return block(P("Do the steps below on {0}", self.value(others[0])))
            if word == "run" and not others:
                return block(P("Do the steps below"))
            if word == "synchronized" and len(others) == 1:
                return block(P("Let only one thread at a time do the following, using the lock {0}", self.value(others[0])))
        elif not others:
            if word in ("forEach", "forEachIndexed", "onEach"):
                each = P("item (called it)") if it else given
                label = P("For each {0} in {1}", each, value)
                return block(check("For each {0} in {1}", each, value) if safe else label, "Loop", "loop", skip=word)
            if word == "collect":
                each = P("item (called it)") if it else given
                return block(P("For each {0} in {1}, waiting for each one", each, value), "Loop", "loop", skip=word)
            if word in ("let", "also"):
                return block(check("Do the steps below with {0}, called {1}", value, "it" if it else given), "Check" if safe else "Action")
            if word == "use":
                return block(check("Do the steps below with {0}, called {1}, and close it afterwards", value, "it" if it else given))
            if word in ("apply", "run"):
                return block(check("Do the steps below on {0}", value))
            if word == "withLock":
                return block(check("Let only one thread at a time do the following, using the lock {0}", value))
        if word == "launch" and len(others) <= 1:
            label = P("Start this at the same time, without waiting for it: {0}", P("the steps below"))
            if others:
                label = P("{0}. {1}", label, P("It runs in {0}", self.value(others[0])))
            return block(label)
        if on is None and word == "withContext" and len(others) == 1:
            return block(P("Run the steps below in {0}, and wait for them", self.value(others[0])))
        self.listed_below = word not in USES_RESULT
        text = self.done(n)
        self.listed_below = False
        steps.add("Action", text, n)

    def asserted(self, word, args):
        if word == "assertEquals":
            return binary("==", self.side(args[1]), self.side(args[0]))
        if word in ("assertTrue", "assertFalse"):
            text = self.test(args[0])
            return text if word == "assertTrue" else unary("not", text)
        return P("{0} is not set" if word == "assertNull" else "{0} is set", self.side(args[0]))

    def step_elvis_expression(self, n, steps):
        def add():
            a, b = self.operands(n)
            if a.type == "call_expression" and b.type in ("call_expression", "jump_expression"):
                self.step(a, steps)
                return self.otherwise_missing(P("its result"), b, steps)
            if not self.leaves_early(n):
                return steps.add("Action", self.done(n), n)
            self.otherwise_missing(self.say(a), b, steps)
            self.r.cover(*self.r.span(n))

        self.guard(n, steps, add)

    # ---- Definitions ----
    def remark(self, n):
        """The comment directly above a definition. Read from the lines, as the parser files comments in odd places."""
        row = n.start_point.row - 1
        lines = self.r.code
        if row < 0:
            return None
        if lines[row].strip().endswith("*/"):
            top = row
            while top > 0 and "/*" not in lines[top]:
                top -= 1
            if lines[top].strip().startswith("/*"):
                return self.clean("\n".join(lines[top : row + 1]))
        top = row
        while top >= 0 and lines[top].strip().startswith("//"):
            top -= 1
        return self.clean("\n".join(lines[top + 1 : row + 1])) if top < row else None

    def params(self, n):
        """The names in a list of parameters, with defaults and "any further"."""
        out, vararg = [], False
        kids = n.children if n is not None else []
        for i, c in enumerate(kids):
            if c.type == "parameter_modifiers":
                vararg = "vararg" in self.text(c)
            elif c.type == "parameter":
                name = self.text(self.first(c, "simple_identifier"))
                name = P("any further {0}", name) if vararg else name
                if i + 1 < len(kids) and kids[i + 1].type == "=":
                    value = kids[i + 2]
                    kept = len(self.r.later)
                    name = P("{0} (default {1})", name, self.value(value))
                    del self.r.later[kept:]
                out.append(name)
                vararg = False
        return out

    def types(self, n):
        found = {}
        for c in self.kids(n) if n is not None else []:
            if c.type == "parameter":
                kind = self.type_node(c)
                found[self.text(self.first(c, "simple_identifier"))] = self.plain_name(self.text(kind)) if kind is not None else None
        return found

    def signature(self, n, body):
        word = next((c for c in n.children if c.type in ("fun", "constructor")), n)
        marks = [self.text(c) for c in self.modifiers(n) if self.text(c) in ("private", "protected", "internal", "public", "open", "abstract", "final")]
        end = body.start_byte if body is not None else n.end_byte
        return "".join(m + " " for m in marks) + self.r.data[word.start_byte : end].decode("utf-8", "replace").rstrip(" \t\n={")

    def step_function_declaration(self, n, steps):
        self.labels(n, steps)
        at = next((c for c in n.children if c.type == "fun"), n)
        name = self.text(self.first(n, "simple_identifier"))
        receiver = self.first(n, "receiver_type")
        params = self.first(n, "function_value_parameters")
        body = self.first(n, "function_body")
        kind = None
        seen = False
        for c in n.children:
            seen = seen or c == params
            if seen and c.type in ("user_type", "nullable_type", "function_type"):
                kind = self.text(c)
        lines = (self.r.span(at)[0], self.r.span(n)[1])
        if self.marked(n, "override"):
            steps.add("Prepare", P("The function below replaces the one of the class or interface this is based on"), self.first(n, "modifiers"))
        if body is None:
            shown = f"{name}({', '.join(self.params(params))})"
            text = P("Every {0} must offer the function {1}, giving {2}", self.owner_name or "", shown, kind) if kind and kind != "Unit" else P("Every {0} must offer the function {1}", self.owner_name or "", shown)
            return steps.add("Prepare", text if self.owner_name else P("There is a function {0}", shown), lines)
        if receiver is not None:
            steps.add("Prepare", P("Add to the type {0}", self.text(receiver)), (lines[0], lines[0]))
        text = P("Define the function {0}", name)
        if self.marked(n, "suspend"):
            text = sentences(text, P("It can pause and go on later"))
        value = self.expression_after(body, "=")
        block = body if value is None else value
        steps.add("Prepare", text, lines, block)
        given = self.params(params)
        start = name == "main" and self.owner_name is None and receiver is None
        owner_name, gives, property_ = self.owner_name, self.gives, self.property
        self.gives, self.property = None, None
        if receiver is not None:
            self.owner_name = self.plain_name(self.text(receiver))
        if value is not None and value.type in ("when_expression", "try_expression", "if_expression") and self.lines(value) > 1:
            self.make_choice(n, name, given, value, self.signature(n, body), start, self.types(params), body)
        else:
            unit = kind == "Unit" or value is not None and value.type == "assignment"
            self.make(n, name, given, block, self.signature(n, body), start, self.types(params), body if value is None else value, gives=not unit)
        self.owner_name, self.gives, self.property = owner_name, gives, property_

    def make_choice(self, n, name, params, value, signature, start, types, header):
        """fun f() = when (…) { … }: each case returns."""
        full = f"{self.owner_name}.{name}" if self.owner_name else name
        steps = Steps(self.r, full, self.owner)
        places, self.places = self.places, []
        self.gives = "Return {0}"
        self.step(value, steps)
        self.gives, self.places = None, places
        record = self.r.function(full, n, steps, params, signature, self.remark(n), self.owner, value, start)
        self.separate.update((n.id, value.id))
        self.trace(value, record, dict(types))

    # classes
    def handed_on(self, n, body):
        """(type, object) for every "Type by object" written in front of the body."""
        head = self.r.data[n.start_byte : body.start_byte if body is not None else n.end_byte].decode("utf-8", "replace")
        return re.findall(r"([\w.]+(?:<[^<>]*>)?)\s+by\s+([\w.]+(?:\([^()]*\))?)", head)

    def based_on(self, n):
        names = []
        for c in self.kids(n):
            if c.type == "delegation_specifier":
                inner = self.kids(c)[0]
                if inner.type == "constructor_invocation":
                    names.append(self.text(self.first(inner, "user_type")))
                elif inner.type == "explicit_delegation":
                    names.append(self.text(self.kids(inner)[0]))
                else:
                    names.append(self.text(inner))
        return names

    def fields_of(self, body):
        found = []
        for c in self.kids(body) if body is not None else []:
            if c.type == "property_declaration":
                declared = self.first(c, "variable_declaration")
                if declared is None or self.first(c, "receiver_type") is not None:
                    continue
                kind = self.type_node(declared)
                value = self.expression_after(c, "=")
                made = self.text(self.kids(value)[0]) if value is not None and value.type == "call_expression" and self.capital_call(value) else ""
                found.append((self.names(declared)[0], self.text(kind) if kind is not None else made, c))
            elif c.type == "companion_object":
                found += self.fields_of(self.first(c, "class_body"))
        return found

    def primary(self, n):
        out = []
        found = self.first(n, "primary_constructor")
        for c in self.kids(found) if found is not None else []:
            if c.type == "class_parameter":
                value = self.expression_after(c, "=")
                kind = self.type_node(c)
                out.append((c, self.text(self.first(c, "simple_identifier")), self.text(kind) if kind is not None else "", value,
                            self.first(c, "binding_pattern_kind") is not None))
        return out

    def step_class_declaration(self, n, steps):
        self.labels(n, steps)
        name_node = self.first(n, "type_identifier")
        name = self.text(name_node)
        body = self.first(n, "class_body", "enum_class_body")
        start = self.r.data.rfind(b"\n", 0, name_node.start_byte) + 1
        before = self.r.data[start : name_node.start_byte].decode("utf-8", "replace")
        bases = self.based_on(n)
        if re.search(r"\bannotation\s+class\b", before):
            text = P("Define the label {0}, to mark other code with", name)
        elif self.has(n, "interface"):
            text = P("Define the interface {0}", name)
        elif self.has(n, "enum") or body is not None and body.type == "enum_class_body":
            text = P("Define the set of choices {0}", name)
        elif self.marked(n, "data"):
            text = P("Define the record {0}", name)
        else:
            text = P("Define the class {0}", name)
        if bases:
            text = P("{0}, based on {1}", text, listed(bases))
        if self.marked(n, "sealed"):
            text = sentences(text, P("All kinds of it are known in advance"))
        if self.marked(n, "abstract"):
            text = sentences(text, P("Only classes based on it can be made into objects"))
        if self.marked(n, "value"):
            text = sentences(text, P("It wraps a single value"))
        if self.marked(n, "inner"):
            text = sentences(text, P("Each object of it belongs to an object of {0}", self.owner_name or ""))
        here = P("only for this class") if self.owner_name else P("only for this file")
        text = marked(text, [self.text(c) for c in self.modifiers(n) if self.text(c) != "final"], private=here, open=P("other classes may build on it"))
        header = body if body is not None else None
        steps.add("Prepare", text, (self.r.span(name_node)[0], self.r.span(n)[1]), header)
        given = self.primary(n)
        fields = [(f, t, c) for c, f, t, _, kept in given if kept] + self.fields_of(body)
        if body is not None and body.type == "enum_class_body":
            fields += [(self.text(self.first(c, "simple_identifier")), name, c) for c in self.kids(body) if c.type == "enum_entry"]
        usr = self.r.type(name, n, fields, self.remark(n), [self.plain_name(b) for b in bases])
        self.fields[name] = {f: self.plain_name(t) for f, t, _ in fields}
        singleton, self.singleton = self.singleton, False
        with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
            self.parameters(name, given, steps)
            self.parents(n, steps)
            if body is not None:
                self.members(body, steps)
        self.singleton = singleton
        self.separate.add(n.id)

    def parameters(self, name, given, steps):
        for c, field, kind, value, kept in given:
            self.labels(c, steps)
            if kept:
                text = P("{0} ({1})", P("Each object has {0}", field), kind)
            else:
                text = P("Setting up a new {0} needs {1} ({2})", name, field, kind)
            if value is not None:
                text = P("{0}, normally {1}", text, self.value(value))
            if kept:
                text = marked(may_change(text) if self.varies(c) else text, [self.text(m) for m in self.modifiers(c)], open=P("classes based on it may replace it"), final=P("classes based on it may not replace it"))
            steps.add("Prepare", text, c)

    def parents(self, n, steps):
        for c in self.kids(n):
            if c.type != "delegation_specifier":
                continue
            inner = self.kids(c)[0]
            if inner.type == "constructor_invocation":
                args = self.first(inner, "value_arguments")
                given = [self.value(a if self.has(a, "=") else self.kids(a)[-1]) for a in self.kids(args)]
                if given:
                    steps.add("Action", P("{0}, using {1}", P("Start with the setup of the class this one is based on"), listed(given)), c)
        for kind, other in self.handed_on(n, self.first(n, "class_body")):
            at = self.r.data.find(b"by", self.r.data.find(kind.encode(), n.start_byte))
            line = self.r.data.count(b"\n", 0, at) + 1
            steps.add("Prepare", P("It hands the work of {0} on to {1}", kind, other), (line, line))

    def step_object_declaration(self, n, steps):
        self.labels(n, steps)
        name_node = self.first(n, "type_identifier")
        name, body, bases = self.text(name_node), self.first(n, "class_body"), self.based_on(n)
        text = P("Define {0}, an object of which there is only one", name)
        if bases:
            text = P("{0}, based on {1}", text, listed(bases))
        steps.add("Prepare", text, (self.r.span(name_node)[0], self.r.span(n)[1]), body)
        fields = self.fields_of(body)
        usr = self.r.type(name, n, fields, self.remark(n), [self.plain_name(b) for b in bases])
        self.fields[name] = {f: self.plain_name(t) for f, t, _ in fields}
        singleton, self.singleton = self.singleton, True
        with steps.inside(), self.inside_class(name, usr, [self.plain_name(b) for b in bases]):
            self.parents(n, steps)
            if body is not None:
                self.members(body, steps)
        self.singleton = singleton
        self.separate.add(n.id)

    def step_companion_object(self, n, steps):
        self.labels(n, steps)
        body = self.first(n, "class_body")
        steps.add("Prepare", P("The following belongs to the class {0} itself, not to each object", self.owner_name), n, body)
        singleton, self.singleton = self.singleton, True
        with steps.inside():
            if body is not None:
                self.members(body, steps)
        self.singleton = singleton

    def members(self, body, steps):
        choices = [c for c in self.kids(body) if c.type == "enum_entry"]
        if len(choices) > 1 and self.r.span(choices[-1])[1] - self.r.span(choices[0])[0] < 2 and not any(len(self.kids(c)) > 1 for c in choices):
            steps.add("Prepare", P("The choices are {0}", listed(self.text(self.first(c, "simple_identifier")) for c in choices)),
                      (self.r.span(choices[0])[0], self.r.span(choices[-1])[1]))
            choices = []
        for c in self.kids(body):
            if c.type == "enum_entry":
                self.guard(c, steps, lambda c=c: self.enum_entry(c, steps)) if choices else None
            elif c.type == "property_declaration":
                self.guard(c, steps, lambda c=c: self.field(c, steps))
            else:
                self.step(c, steps)

    def enum_entry(self, n, steps):
        name, given, body = self.text(self.first(n, "simple_identifier")), self.first(n, "value_arguments"), self.first(n, "class_body")
        args = [a if self.has(a, "=") else self.kids(a)[-1] for a in self.kids(given)] if given is not None else []
        text = P("The choice {0}, set up with {1}", name, listed(self.values(args))) if args else P("The choice {0}", name)
        steps.add("Prepare", text, n, body)
        if body is not None:
            with steps.inside(), self.inside_class(name, self.owner, [self.owner_name]):
                self.members(body, steps)

    def step_anonymous_initializer(self, n, steps):
        body = self.first(n, "statements")
        label = P("Each time a new object is set up, do these steps")
        steps.add("Prepare", label, n, body if body is not None else n)
        self.body(label, body, steps) if body is not None else self.nothing(label, n, steps)

    def step_secondary_constructor(self, n, steps):
        self.labels(n, steps)
        word = next(c for c in n.children if c.type == "constructor")
        params = self.first(n, "function_value_parameters")
        name = self.owner_name or "object"
        body = self.first(n, "statements")
        brace = next((c for c in n.children if c.type == "{"), None)
        delegation = self.first(n, "constructor_delegation_call")
        lines = (self.r.span(word)[0], self.r.span(n)[1])
        steps.add("Prepare", P("Define how a new {0} is set up", name), lines, body if body is not None else brace)
        inside_ = Steps(self.r, f"{name}.{name}", self.owner)
        if delegation is not None:
            self.guard(delegation, inside_, lambda: self.delegation(delegation, inside_))
        if body is not None:
            self.block(body, inside_)
        record = self.r.function(f"{name}.{name}", n, inside_, self.params(params), self.signature(n, delegation or brace), self.remark(n), self.owner,
                                 delegation or brace or n)
        self.separate.add(n.id)
        self.trace(n, record, self.types(params))

    def delegation(self, n, steps):
        which = P("Start with the setup of the class this one is based on") if self.data_at(n, b"super") else P("Start with another setup of this class")
        args = [a if self.has(a, "=") else self.kids(a)[-1] for a in self.kids(self.first(n, "value_arguments"))]
        values = self.values(args)
        steps.add("Action", P("{0}, using {1}", which, listed(values)) if values else which, n)

    def field(self, n, steps):
        """A property of a class or an object."""
        self.labels(n, steps)
        declared = self.first(n, "variable_declaration", "multi_variable_declaration")
        if declared is None or declared.type == "multi_variable_declaration":
            return steps.unknown(n)
        name, kind = self.names(declared)[0], self.type_node(declared)
        receiver = self.first(n, "receiver_type")
        value = self.expression_after(n, "=")
        delegate = self.first(n, "property_delegate")
        getter, setter = self.first(n, "getter"), self.first(n, "setter")
        start = self.r.span(self.first(n, "binding_pattern_kind") or declared)[0]
        end = self.r.span(value if value is not None else delegate if delegate is not None else declared)[1]
        if receiver is not None:
            steps.add("Prepare", P("Add to the type {0}", self.text(receiver)), (start, start))
        if self.marked(n, "const"):
            steps.add("Prepare", P("The fixed value {0} is {1}", name, self.value(value)), (start, end))
        else:
            has = P("It has {0}", name) if self.singleton or receiver is not None or not self.owner_name else P("Each object has {0}", name)
            if kind is not None:
                has = P("{0} ({1})", has, self.text(kind))
            if self.marked(n, "override"):
                has = P("{0}, replacing the one it is based on", has)
            if delegate is not None:
                text = self.delegated(has, name, delegate)
            elif value is not None:
                text = P("{0}, starting as {1}", has, self.value(value))
            elif self.marked(n, "lateinit"):
                text = P("{0}, given its value later", has)
            else:
                text = has
            steps.add("Prepare", marked(may_change(text) if self.varies(n) else text, [self.text(c) for c in self.modifiers(n)], private=P("only for this class") if self.owner_name else P("only for this file"), open=P("classes based on it may replace it"), final=P("classes based on it may not replace it")), (start, max(start, end)))
        for part in (getter, setter):
            if part is not None:
                self.accessor(part, name, steps)

    def accessor(self, n, name, steps):
        body = self.first(n, "function_body")
        reading = n.type == "getter"
        if body is None:
            modifiers = self.first(n, "modifiers") or n.prev_sibling
            if modifiers is not None and "private" in self.text(modifiers):
                return steps.add("Prepare", P("Only this class can change {0}", name), n)
            return self.r.cover(*self.r.span(n))
        value = self.expression_after(body, "=")
        block = body if value is None else value
        steps.add("Prepare", P("Define what reading {0} gives", name) if reading else P("Define what happens when {0} is changed", name), n, block)
        given = [] if reading else [self.text(self.kids(c)[0]) for c in self.kids(n) if c.type == "parameter_with_optional_type"]
        full = f"{name}.{n.type[:3]}"
        kept, self.property = self.property, name
        gives, self.gives = self.gives, None
        if value is not None and value.type in ("when_expression", "try_expression", "if_expression") and self.lines(value) > 1:
            self.make_choice(n, full, given, value, full, False, {}, body)
        else:
            self.make(n, full, given, block, f"{full}({', '.join(given)})", header=body if value is None else value, gives=reading)
        self.property, self.gives = kept, gives

    def step_type_alias(self, n, steps):
        self.labels(n, steps)
        name = self.first(n, "type_identifier")
        steps.add("Prepare", P("The name {0} stands for {1}", self.text(name), self.text(self.kids(n)[-1])), n)

    # the top of a file
    def step_package_header(self, n, steps):
        steps.add("Prepare", P("The code below belongs to {0}", self.text(self.first(n, "identifier"))), n.children[0] if n.end_point.row == n.start_point.row else self.first(n, "identifier"))

    def step_import_list(self, n, steps):
        for c in self.kids(n):
            self.step(c, steps)

    def step_import_header(self, n, steps):
        found = self.first(n, "identifier")
        if found is None:
            return steps.unknown(n)  # a damaged import without a readable name
        name, lines = self.text(found), self.r.span(found)
        if self.first(n, "wildcard_import") is not None:
            return steps.add("Prepare", P("Use everything from {0}", name), lines)
        source, _, last = name.rpartition(".")
        alias = self.first(n, "import_alias")
        if alias is not None:
            other = self.text(self.first(alias, "type_identifier"))
            self.imports[other], self.real[other] = name, last
            return steps.add("Prepare", P("Use {0} (called {1} here)", name, other), lines)
        self.imports[last] = name
        steps.add("Prepare", P("Use {0} from {1}", last, source) if source else P("Use {0}", last), lines)

    def step_file_annotation(self, n, steps):
        for c in self.kids(n):
            if c.type == "constructor_invocation":
                args = self.first(c, "value_arguments")
                steps.add("Prepare", P("Mark the whole program with {0}: {1}", self.text(self.first(c, "user_type")), listed(self.value(self.kids(a)[-1]) for a in self.kids(args))), n)
            elif c.type == "user_type":
                steps.add("Prepare", P("Mark the whole program with {0}", self.text(c)), n)

    def step_shebang_line(self, n, steps):
        steps.add("Prepare", P("Tells the system which program runs this file"), n)

    # ---- Links ----
    def wanted(self, n, env):
        on, name, args = self.called(n)
        if name.type != "simple_identifier":
            return None, [], 0
        word = self.text(name)
        if on is None:
            return word, [*(f"{c}.{word}" for c in reversed(self.around)), word], len(args)
        if on.type == "super_expression":
            return word, [f"{b}.{word}" for b in self.bases], len(args)
        kind = self.type_of(on, env)
        return word, [f"{kind}.{word}"] if kind else [], len(args)

    def declares(self, n):
        if n.type == "property_declaration":
            declared = self.first(n, "variable_declaration")
            if declared is None:
                return
            kind, value = self.type_node(declared), self.expression_after(n, "=")
            if kind is not None:
                yield self.names(declared)[0], self.text(kind)
            elif value is not None and value.type == "call_expression" and self.capital_call(value):
                yield self.names(declared)[0], self.text(self.kids(value)[0])

    def own_fields(self, n):
        mine = self.fields.get(self.owner_name, {})
        if n.type == "simple_identifier" and self.text(n) in mine and n.parent.type not in ("navigation_suffix", "variable_declaration", "parameter", "value_argument"):
            yield self.text(n)
        elif n.type == "navigation_expression" and self.kids(n)[0].type == "this_expression" and self.text(self.suffix(n)[1]) in mine:
            yield self.text(self.suffix(n)[1])


def after_brackets(data, i, pair):
    """The place after the bracket that closes the one at i, or None."""
    depth = 0
    for j in range(i, len(data)):
        if data[j] == pair[0]:
            depth += 1
        elif data[j] == pair[1]:
            depth -= 1
            if not depth:
                return j + 1
    return None


def open_constructors(reading, data):
    """"class A<T : B<T>> @Label internal constructor(…)": the word constructor, and what stands before it, is hidden."""
    space = re.compile(rb"(?:\s+|//[^\n]*|/\*.*?\*/)*", re.S)
    label = re.compile(rb"@([\w.]+)")
    for found in list(re.finditer(rb"\bclass\s+\w+", data)):
        i = found.end()
        if data[i : i + 1] == b"<":
            i = after_brackets(data, i, b"<>") or i
        start, labels = i, []
        while True:
            i = space.match(data, i).end()
            m = label.match(data, i)
            if not m:
                break
            i = m.end()
            args = b""
            if data[i : i + 1] == b"(":
                i = after_brackets(data, i, b"()") or i
                args = data[m.end() + 1 : i - 1]
            labels.append((m.start(), i, m[1].decode(), args.decode("utf-8", "replace")))
        word = re.compile(rb"(?:(?:internal|private|protected|public)\s+)?constructor(?=\s*\()").match(data, i)
        if not word:
            continue
        for a, b, name, args in labels:
            reading.hidden.append((data.count(b"\n", 0, a) + 1, name, args))
        data = data[:start] + re.sub(rb"[^\n]", b" ", data[start : word.end()]) + data[word.end() :]
    return data


def hide_types(reading, data):
    """"find<Button>(id).apply { … }" at the start of a statement is read as two comparisons. The <types> are hidden
    from the parser, and word() puts them back after the name."""
    reading.generics = {}
    start = rb"(?m)(?:^|[{;]|->)[ \t]*(?:[\w]+\??\.)*[a-z]\w*(<[\w., <>?*]*>)(?=\()"
    for found in list(re.finditer(start, data)):
        end = after_brackets(data, found.end(), b"()")
        if end and re.compile(rb"\s*\??\.").match(data, end):
            reading.generics[found.start(1)] = found[1].decode("utf-8", "replace")
            data = data[: found.start(1)] + b" " * len(found[1]) + data[found.end(1) :]
    return data


def prepare(reading, grammar):
    """A few things the parser cannot read are hidden from it, or an end is put where it needs one. Every byte keeps
    its place, and the sentences are still made from the file as it is."""
    from tree_sitter import Parser

    def blank(found, group=0):
        a, b = found.span(group)
        start = found.start()
        whole = found.group(0)
        return whole[: a - start] + re.sub(rb"[^\n]", b" ", whole[a - start : b - start]) + whole[b - start :]

    data = re.sub(rb"\bannotation(?=[ \t]+class\b)", blank, reading.data)
    data = re.sub(rb"\b(?:actual|expect)(?=[ \t]+(?:(?:override|open|abstract|final|lateinit|const)[ \t]+)*(?:val|var|constructor)\b)", blank, data)
    # "class A : B by other {" is misread, the braces as something handed to "other". handed_on() still tells about the "by".
    handed = rb"(?m)^([^\n{\"]*\b(?:class|object)\b[^\n{\"]*:[^\n{\"]*?)([ \t]+by[ \t]+[\w.]+(?:\([^()\n]*\))?)(?=[ \t]*[,{])"
    while (found := re.sub(handed, lambda m: blank(m, 2), data)) != data:
        data = found
    # open(…), final = …: words the parser takes for modifiers, used as names. It gets another spelling; text() does not.
    data = re.sub(rb"(?<![\w@])(?:open|abstract|final|sealed|override|operator|infix|inline|external|annotation|inner|enum)(?=\(|\.\w|[ \t]*=[^=])", lambda m: m[0][:-1] + b"_", data)
    data = re.sub(rb"!i(?=[sn]\w)", b"!I", data)
    # A comma after the last one in [ … ], < … > or a function type is allowed, but the parser does not know it there.
    data = re.sub(rb",(?=\s*(?:[\]>]|\)\s*->))", b" ", data)
    for word in (b"set", b"get"):
        if re.search(rb"\bva[lr][ \t]+" + word + rb"\b", data):
            data = re.sub(rb"(?m)^([ \t]*)" + word + rb"(?=[ \t]*\r?$)", lambda m, word=word: m[1] + word[:-1] + b"_", data)
    # In $$"…" one dollar is only a dollar. With $$name or $${…} inside, the text is left as not understood.
    plain = rb'\$\$+(?="")("""(?:(?!""").)*""")|\$\$+("(?:\\.|[^"\\\n])*")'
    data = re.sub(plain, lambda m: m[0] if re.search(rb"\$\$[{A-Za-z_]", m[1] or m[2]) else b" " * (len(m[0]) - len(m[1] or m[2])) + (m[1] or m[2]).replace(b"$", b"S"), data, flags=re.S)
    data = hide_types(reading, data)
    lines = data.split(b"\n")
    # "as Type" on a line of its own goes up to the value; the line break comes after it instead.
    reading.joined = []
    for i in range(1, len(lines) - 1):
        cast = re.match(rb"[ \t]*as\??[ \t]+[\w.]+(?:<[^>\n]*>)?\??[ \t)\],]*\r?$", lines[i])
        if cast and lines[i - 1].strip() and b"//" not in lines[i - 1] and lines[i + 1][:1] in (b" ", b"\t"):
            reading.joined.append(i + 1)
            lines[i - 1 : i + 2] = [lines[i - 1] + b" " + lines[i], b"", lines[i + 1][1:]]
    data = b"\n".join(lines)
    lines = data.split(b"\n")
    before = b""
    for i, line in enumerate(lines):
        bare = line.strip()
        if not bare or bare.startswith((b"//", b"/*", b"*")):
            continue
        indented = line[:1] in (b" ", b"\t")
        # A line that begins with ( or, in a choice, with "in" or "is", starts something new.
        starts = bare.startswith(b"(") and re.search(rb"[\w)\]}]$", before) and not re.search(rb"\b(?:else|return|in|if|while|when|for|or|and|xor|shl|shr|ushr|to|until|step|downTo)$", before)
        tests = re.match(rb"!?(?:in|is)\b.*->", bare) and not before.endswith((b"{", b",", b"->"))
        if indented and (starts or tests):
            lines[i] = b";" + line[1:]
        before = re.sub(rb"//[^\"]*$", b"", bare).strip()
    data = b"\n".join(lines)
    parser = Parser(grammar)
    reading.hidden = []
    if parser.parse(data).root_node.has_error:
        data = open_constructors(reading, data)
    return hide_labels(reading, parser, data)


def hide_labels(reading, parser, data):
    """Some annotations on lines of their own make the parser read the whole definition as a sum of words. They are
    hidden from it, and read() tells about them from the file itself."""
    root = parser.parse(data).root_node
    lost, stack = [], [root]
    while stack:
        n = stack.pop()
        for c in n.named_children:
            if c.type == "prefix_expression" and c.children[0].type == "annotation" and re.search(rb"\b(?:fun|class|object|interface)\b", data[c.start_byte : c.end_byte]):
                lost.append(c)
            elif c.type in ("class_declaration", "object_declaration", "class_body"):
                stack.append(c)
    for n in lost:
        word = re.compile(rb"\b(?:fun|class|object|interface)\b").search(data, n.start_byte, n.end_byte)
        label = re.compile(rb"(?m)^[ \t]*@([\w.]+)(\([^\n]*\))?[ \t]*\r?$")
        for m in list(label.finditer(data, data.rfind(b"\n", 0, n.start_byte) + 1, word.start())):
            args = (m[2] or b"()")[1:-1].decode("utf-8", "replace")
            reading.hidden.append((data.count(b"\n", 0, m.start()) + 1, m[1].decode(), args))
            data = data[: m.start()] + b" " * (m.end() - m.start()) + data[m.end() :]
    return data


def read(reading, root):
    kotlin = Kotlin(reading)
    tree = copy_tree(root)
    stack = [tree]
    while stack:
        n = stack.pop()
        if n.type == "function_declaration":
            name = kotlin.first(n, "simple_identifier")
            if name is not None:
                word = reading.text(name)
                kotlin.own_names.add(word)
        stack.extend(n.named_children)
    kotlin.compose = b"androidx.compose" in reading.data or b"@Composable" in reading.data
    # Only a script (.kts) has things to carry out outside every function.
    script = any(c.type in ("call_expression", "assignment", "if_expression", "for_statement", "infix_expression", "when_expression", "while_statement") for c in tree.named_children)
    steps = Steps(reading, P("the program"))
    kotlin.block_of_file(tree, steps, runs=script)
    for line in reading.joined:
        reading.cover(line, line)
    for line, name, args in reading.hidden:
        reading.note(line, line, P("Mark the definition below with {0}: {1}", name, shown(args)) if args else P("Mark the definition below with {0}", name))
