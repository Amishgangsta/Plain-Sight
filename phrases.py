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
"""The everyday sentences every language shares.

A sentence is a Phrase: its wording with {0}, {1}… and what goes in them, which may be phrases again. It reads as
plain English text, and because it remembers how it was built, the interface can say it in every language without
guessing. So: write P("Set {0} to {1}", a, b), never an f-string. Each wording has a row in messages_*.js;
test_i18n.mjs checks that. Names, numbers, quoted text and code go in as they are and are never translated."""
import re

MAX = 400  # longest step before it is shortened


class Phrase(str):
    def __new__(cls, key, *parts):
        self = super().__new__(cls, re.sub(r"\{(\d)\}", lambda m: str(parts[int(m[1])]), key))
        self.key, self.parts = key, parts
        return self

    def tree(self):
        """[wording, part, part…] for the interface; a part is text or again such a list."""
        return [self.key, *(p.tree() if isinstance(p, Phrase) else str(p) for p in self.parts)]


P = Phrase


class Act(Phrase):
    """Something that is done ("print x"), not a value. As a step of its own it gets a capital letter."""


def capital(p):
    return type(p)(p.key[:1].upper() + p.key[1:], *p.parts)


def inside(p):
    """A step said in the middle of a sentence: it starts with a small letter."""
    return type(p)(p.key[:1].lower() + p.key[1:], *p.parts)


def clip(s):
    if len(s) <= MAX:
        return str(s)
    s = s[: MAX - 1]
    # Close what the cut left open, so a quoted part still reads as one.
    end = '"' if s.replace('\\"', "").count('"') % 2 else "”" if s.count("“") > s.count("”") else ""
    return s + "…" + end


def one_line(s, longest=80):
    s = " ".join(s.split())
    return s if len(s) <= longest else s[: longest - 1] + "…"


def q(s):
    """Text from the source, in quotation marks."""
    s = s.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    s = s if len(s) <= 80 else s[:79] + "…"
    return "“" + s + "”" if '"' in s else '"' + s + '"'


def code(s, longest=80):
    """A piece of the source shown as it is."""
    return "“" + one_line(s, longest) + "”"


def listed(items):
    """a / a and b / a, b and c"""
    items = [i for i in items if i]
    if len(items) < 2:
        return items[0] if items else ""
    text = closed(items[0])
    for i in items[1:-1]:
        text = P("{0}, {1}", text, closed(i))
    return P("{0} and {1}", text, items[-1])


MARKS = {
    "private": P("only for this class"), "public": P("open to all code"), "open": P("open to all code"), "protected": P("for this class and the classes based on it"), "internal": P("only within this program or library"),
    "friend": P("only within this program or library"), "fileprivate": P("only for this file"), "file": P("only for this file"), "final": P("set only once"), "readonly": P("fixed once it is set up"), "volatile": P("always read fresh by every thread"),
    "transient": P("left out when the object is saved"),
}


def say_marks(words, **other):
    """What the words in front of a definition say about it."""
    known, words = {**MARKS, **other}, list(words)
    for pair, both in (({"protected", "internal"}, P("within this program or library, and for the classes based on it")), ({"protected", "friend"}, P("within this program or library, and for the classes based on it")),
                       ({"private", "protected"}, P("for this class and the classes based on it within this program or library"))):
        if pair <= {*words}:  # two words that mean something of their own together
            words = [both, *(w for w in words if w not in pair)]
    found = [w if isinstance(w, Phrase) else known[w] for w in words if isinstance(w, Phrase) or w in known]
    return listed(found) if found else None


def marked(text, words, **other):
    """The sentence, with what the words in front of a definition say about it."""
    said = say_marks(words, **other)
    return P("{0}. {1}", text, P("Marked as: {0}", said)) if said else text


def marked_kind(text, words, **other):
    """The same for a class or another kind of thing."""
    words = [w for w in words if w != "readonly"]
    if {"abstract", "mustinherit"} & {*words}:
        text = P("{0} (only to build other classes on)", text)
    if {"final", "sealed", "notinheritable"} & {*words}:
        text = P("{0} (no class may build on it)", text)
    return marked(text, [w for w in words if w != "final"], **other)


def may_change(text):
    return P("{0} (it may change later)", text)


def once(text):
    return P("{0} (set only once)", text)


def stays(text):
    return P("{0} (it never changes)", text)


def few(items, most=6):
    items = list(items)
    if len(items) <= most:
        return listed(items)
    text = closed(items[0])
    for i in items[1:most]:
        text = P("{0}, {1}", text, closed(i))
    return P("{0} and {1} more", text, len(items) - most)


def sentences(*parts):
    parts = [p for p in parts if p]
    text = parts[0]
    for p in parts[1:]:
        text = P("{0}. {1}", text, p)
    return text


# Values joined by an operator, written the common way (rules map their own signs to these).
BINARY = {
    "==": "{0} equals {1}", "!=": "{0} is not equal to {1}", ">": "{0} is greater than {1}", "<": "{0} is less than {1}",
    ">=": "{0} is at least {1}", "<=": "{0} is at most {1}", "+": "{0} plus {1}", "-": "{0} minus {1}", "*": "{0} times {1}",
    "/": "{0} divided by {1}", "%": "{0} remainder after dividing by {1}", "**": "{0} to the power of {1}",
    "and": "{0} and {1}", "or": "{0} or {1}", "??": "{0} or, if that is missing, {1}", "in": "{0} is in {1}", "not in": "{0} is not in {1}",
    "same": "{0} is the same object as {1}", "not same": "{0} is not the same object as {1}", "//": "{0} divided by {1}, rounded down",
    "@": "the matrix product of {0} and {1}", "&": "the bits set in both {0} and {1}", "|": "{0} combined with {1}",
    "^": "the bits set in only one of {0} and {1}", "<<": "{0} with its bits moved left by {1}", ">>": "{0} with its bits moved right by {1}",
    "kind": "{0} is a kind of {1}", ">>>": "{0} with its bits moved right by {1}, filling with zeros", "key": "{0} is a key in {1}",
}
COMPARING = {"==", "!=", ">", "<", ">=", "<=", "in", "not in", "same", "not same", "kind", "key"}
# The opposite of a test, so that "not (x is empty)" reads as "x is not empty".
OPPOSITE = {"{0} equals {1}": "{0} is not equal to {1}", "{0} is in {1}": "{0} is not in {1}", "{0} is set": "{0} is not set", "{0} is empty": "{0} is not empty",
            "{0} has the same value as {1}": "{0} does not have the same value as {1}", "{0} contains {1}": "{0} does not contain {1}", "{0} is a kind of {1}": "{0} is not a kind of {1}", "{0} has {1}": "{0} does not have {1}",
            "{0} starts with {1}": "{0} does not start with {1}", "{0} ends with {1}": "{0} does not end with {1}",
            "{0} and {1} have a bit in common": "{0} and {1} have no bit in common"}
OPPOSITE |= {b: a for a, b in OPPOSITE.items()}
OPPOSITE["{0} is true"], OPPOSITE["{0} is not true"] = "{0} is not true", "{0} is true"
# Wordings that say something is so or not. As a value they need "whether" in front of them.
NUMBERS = {BINARY[op] for op in ("-", "*", "/", "%", "**", "//", "|", "^", "<<", ">>", ">>>")}
TESTS = {*OPPOSITE, "not ({0})", *(BINARY[op] for op in (">", "<", ">=", "<=", "same", "not same", "key")), "{0} equals {1}, ignoring capitals"}


def whether(p, also=()):
    """A test used as a value: "a equals b" becomes "whether a equals b". `also`: a language's own yes-or-no wordings."""
    def is_test(x):
        return isinstance(x, Phrase) and (x.key in TESTS or x.key in also or x.key in ("({0})", "{0} and {1}", "{0} or {1}") and all(map(is_test, x.parts)))

    return P("whether {0}", p) if is_test(p) else p
UNARY = {"not": "not ({0})", "-": "negative {0}", "~": "{0} with every bit flipped", "await": "the result of waiting for {0}"}
THIS = P("this object")


def closed(text, kinds=None):
    """A value with more words after it. A list of values at its end gets brackets, so that those words cannot be taken for part
    of the list: "(the result of calling f with a) plus 1" is not "the result of calling f with (a plus 1)".
    With `kinds`, only values of those kinds get brackets."""
    if not isinstance(text, Phrase) or not text.parts:
        return text
    if text.key in kinds if kinds else text.key in LISTS or text.key.startswith("the result of calling") and " with " in text.key or text.key.startswith(ENDLESS):
        return P("({0})", text)
    end = text.key[-2:-1]
    if text.key.endswith("{" + end + "}"):
        last = closed(text.parts[int(end)], kinds)
        if last is not text.parts[int(end)]:
            return type(text)(text.key, *text.parts[:int(end)], last, *text.parts[int(end) + 1:])
    return text


def fitted(words, values):
    """The values for the slots of a wording, with brackets where the words after a slot could be taken for part of the value."""
    values = list(values)
    for i, v in enumerate(values):
        after = words.partition("{%d}" % i)[2]
        if not after or not isinstance(v, Phrase):
            continue
        # Words about all of the value: "(the number of items in a) as text", "(the first entry of a) split at each b".
        everything = "{" not in after or v.key == UNARY["-"] or not i and words.startswith("{0} ") and words not in TESTS
        values[i] = P("({0})", v) if everything and v.key.endswith("}") and v.key not in OWNED else closed(v)
    return values


def apart(text):
    """A call with several values keeps to itself: "(the result of calling f with a and b) plus 1"."""
    if isinstance(text, Phrase) and text.key.startswith("the result of calling") and text.key.endswith("}") and " with " in text.key and (" and " in text.parts[-1] or ", " in text.parts[-1]):
        return P("({0})", text)
    return text


def bare(text):
    while isinstance(text, Phrase) and text.key == "({0})":
        text = text.parts[0]
    return text


def holds(text):
    """A number used as a test: it holds when it is not 0."""
    inner = bare(text)
    if isinstance(inner, Phrase):
        if inner.key == BINARY["&"]:
            return P("{0} and {1} have a bit in common", *inner.parts)
        if inner.key in NUMBERS:
            return P(BINARY["!="], inner, "0")
    return text


# Wordings a sum can go on from without brackets: "a plus b minus c", "a’s size times 2".
STEADY = {*(BINARY[op] for op in "+-*/"), "{0} and {1}", "{0} or {1}"}


def before(text):
    """What stands in front of "plus", "times" and the like. A wording that ends in a value gets brackets, so that the sum
    cannot be taken for part of it: "(the square root of a) divided by b" is not the square root of (a divided by b)."""
    if not isinstance(text, Phrase) or not text.parts or text.key == "({0})" or text.key in OWNED:
        return text
    if text.key in STEADY or text.key == UNARY["-"]:
        last = before(text.parts[-1])
        return text if last is text.parts[-1] else type(text)(text.key, *text.parts[:-1], last)
    return P("({0})", text) if text.key.endswith("}") or ", " in text.key else text


def binary(op, a, b):
    inner = bare(a)
    if op == "**" and isinstance(a, Phrase) and a.key == UNARY["-"]:
        a = P("({0})", a)  # (-a) ** 2 is not -(a ** 2)
    if op in ("==", "!=") and str(b) == "0" and isinstance(inner, Phrase) and inner.key == BINARY["&"]:
        return P("{0} and {1} have a bit in common" if op == "!=" else "{0} and {1} have no bit in common", *inner.parts)
    if op == "??" and isinstance(inner, Phrase) and inner.key == "{0}, if available":
        a = inner.parts[0]  # what takes its place is said anyway
    if isinstance(a, Phrase) and a.key == "whether {0}":
        a = P("({0})", a)
    if isinstance(b, Phrase) and b.key == UNARY["~"]:
        b = P("({0})", b)  # "both a and b with every bit flipped" does not say whether a is flipped too
    if op == "or":  # "a and b or c" does not say which two belong together
        a, b = (P("({0})", x) if isinstance(x, Phrase) and x.key == BINARY["and"] else x for x in (a, b))
    return P(BINARY[op], apart(a) if op in COMPARING else closed(a) if op in ("and", "or", "??") else before(closed(a)), b)


def unary(op, a):
    a = holds(a) if op == "not" else a
    if op == "not" and isinstance(a, Phrase) and a.key in OPPOSITE:
        return P(OPPOSITE[a.key], *a.parts)
    if op == "-" and isinstance(a, Phrase) and a.key == BINARY["**"]:
        a = P("({0})", a)
    return a if op == "+" else P(UNARY[op], a)


def call(name, on=None, args=()):
    """A call used as a value."""
    if on:
        return P("the result of calling {0} on {1} with {2}", name, on, listed(args)) if args else P("the result of calling {0} on {1}", name, on)
    return P("the result of calling {0} with {1}", name, listed(args)) if args else P("the result of calling {0}", name)


def new(name, args=()):
    return P("a new {0} using {1}", name, listed(args)) if args else P("a new {0}", name)


OWNED = ("this object’s {0}", "{0}’s {1}")


def member(name, of):
    if of is THIS:
        return P("this object’s {0}", name)
    # "arr[j].u" is "u of the entry at j in arr"; with ’s it would read as arr’s u.
    return P("{1} of {0}" if isinstance(of, Phrase) and of.key not in OWNED else "{0}’s {1}", of, name)


def item(key, of, number=False):
    if number:
        return P("item {0} of {1}", key, of)
    return P("the entry at {0} in {1}", P("({0})", key) if isinstance(key, Phrase) and key.key not in OWNED else key, of)


GROUPS = {"list": ("an empty list", "the list {0}"), "group": ("an empty group", "a group with {0}"), "set": ("an empty set", "a set with {0}")}


# Values that end in a list of other values, or in a value of any length.
FUNCTIONS = {"a small function: given {0}, it gives {1}", "a small function that gives {0}", "a small function: given {0}, it does this: {1}"}
LISTS = {"a new {0} using {1}", *FUNCTIONS, *(words for _, words in GROUPS.values())}

ENDLESS = "{0}, then ", "{0}, for each ", "{0}, only where ", "the largest of ", "the smallest of "


def grouped(kind, parts):
    """A list or group written out in the source."""
    parts = list(parts)
    return P(GROUPS[kind][1], few(parts)) if parts else P(GROUPS[kind][0])


def set_to(name, value):
    return P("{0} set to {1}", name, value)


CALLS = {
    "the result of calling {0} on {1} with {2}": "Call {0} on {1} with {2}", "the result of calling {0} on {1}": "Call {0} on {1}",
    "the result of calling {0} with {1}": "Call {0} with {1}", "the result of calling {0}": "Call {0}",
}


def as_step(value):
    """A value worked out for its effect: "the result of calling x" becomes "Call x"."""
    if isinstance(value, Phrase):
        if isinstance(value, Act):
            return capital(value)
        if value.key in CALLS:
            return P(CALLS[value.key], *value.parts[:-1], bare(value.parts[-1]))
        if value.key in ("a new {0}", "a new {0} using {1}"):
            return P("Make {0}", value)
        if value.key == UNARY["await"]:
            inner = value.parts[0]
            return P("Wait for: {0}", inner)
        if value.key[:1].isupper():
            return value
    return P("Work out {0}", value)


ASSIGN = {"=": "Set {0} to {1}", "+": "Add {1} to {0}", "-": "Subtract {1} from {0}", "*": "Multiply {0} by {1}", "/": "Divide {0} by {1}",
          "??": "If {0} is missing, set it to {1}", "or": "If {0} is not set, set it to {1}", "and": "If {0} is set, set it to {1}"}


def assign(op, target, value):
    return P(ASSIGN[op], target, value) if op in ASSIGN else P("Set {0} to {1}", target, binary(op, target, value))
