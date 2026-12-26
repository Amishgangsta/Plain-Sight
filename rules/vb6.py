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
"""Visual Basic 6, and the VBA of Office macros. No parser is bundled for it, so this file reads the text itself:
lines into words, words into statements, statements into blocks (matched without recursion), values by precedence.
What cannot be read is marked and the reading goes on at the next line."""
import re
from collections import namedtuple

import analyze_code
from analyze_code import Steps
from phrases import OWNED, P, Phrase, THIS, apart, as_step, assign, binary, call, closed, code, fitted, grouped, holds, inside, listed, member, item, new, one_line, q, set_to, unary, whether, marked
from rules.vb6_words import CONSTANTS, CONVERSIONS, DEFTYPES, EVENTS, KNOWN, NUMERIC, PARTS, RESERVED, SUFFIXES, TYPES, YES_NO

# name, line, text as written, small letters without its type sign, whether blank space stands before it
Token = namedtuple("Token", ["kind", "text", "line", "spaced", "low"])
Statement = namedtuple("Statement", ["kind", "t", "first", "last"])

WORD = re.compile(r"""[^\S\n]+|'|"(?:[^"]|"")*"?|\#[^\S\n]*(?:\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\d{1,2}:\d\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[^\S\n]+\d)[^\#\n"]*\#
    |\[[^\]\n]*\]?|&H[0-9A-F]+[&%^]?|&O[0-7]+[&%^]?|(?:\d+(?:\.\d*)?|\.\d+)(?:[ED][+-]?\d+)?[%&!\#@^]?|[^\W\d]\w*|:=|<=|>=|<>|=<|=>|><|.""", re.I | re.X)

DEEPEST = 90  # blocks and brackets inside each other that are followed; no program nests that far


class Stuck(Exception):
    """This statement is not one the reader knows."""


def decode(data):
    """VB files are written in the code page of the computer: Western, Cyrillic, Japanese. Every line is kept."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data[:3] == b"\xef\xbb\xbf":
        return analyze_code.decode(data)
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        high = sum(1 for b in data[:200_000] if b > 127)
        for page, letters in (("cp932", r"[\u3040-\u30ff]"), ("cp1251", None)):
            if page == "cp1251":
                if sum(map(len, re.findall(rb"[\xc0-\xff]{4,}", data[:200_000]))) * 2 < high:
                    continue
                text = data.decode(page, "replace")
            else:
                try:
                    text = data.decode(page)
                except UnicodeDecodeError:
                    continue
                if len(re.findall(letters, text[:200_000])) * 6 < high:
                    continue
            return analyze_code.decode(text.encode("utf-8"))
    return analyze_code.decode(data)


def lex(lines, trouble):
    """The logical lines of the file, each a list of tokens. A line ending in " _" goes on on the next one."""
    logical, now, comment, comments = [], [], False, {}
    for number, line in enumerate(lines, 1):
        continued = False
        if comment:
            comments[number] = line
            comment = line.rstrip().endswith((" _", "\t_"))
        else:
            spaced = True
            at, end = 0, len(line)
            while at < end:
                m = WORD.match(line, at)
                word, at = m[0], m.end()
                c = word[0]
                if c.isspace():
                    spaced = True
                    continue
                if c == "'" or word.lower() == "rem" and (not now or now[-1].text == ":"):
                    comments[number] = line[m.start() :]
                    comment = line.rstrip().endswith((" _", "\t_"))
                    break
                low = word.lower()
                if c == '"':
                    kind = "text"
                    if len(word) < 2 or not word.endswith('"') or (len(word) - len(word.rstrip('"'))) % 2 == 0 and word.strip('"') != "":
                        kind = "broken"
                        trouble.append(number)
                elif c == "#" and len(word) > 1:
                    kind = "date"
                elif c.isdigit() or c == "." and len(word) > 1 or c == "&" and len(word) > 1:
                    kind = "number"
                elif c == "[":
                    kind = "name"
                    low = word.strip("[]").lower()
                    if not word.endswith("]"):
                        kind = "broken"
                        trouble.append(number)
                elif c.isalpha() or c == "_" and len(word) > 1:
                    kind = "name"
                    after = line[at : at + 1]
                    beyond = line[at + 1 : at + 2]
                    if after and after in "$%@^" or after == "!" and not (beyond.isalpha() or beyond == "[") or after in ("&", "#") and not (beyond.isalnum() or beyond in ('"', "[", "&")):
                        word += after
                        at += 1
                else:
                    kind = "sign"
                    if word == "_" and (spaced or not now) and not line[at:].strip():
                        continued = True
                        break
                now.append(Token(kind, word, number, spaced, low))
                spaced = False
        if not continued and now:
            logical.append(now)
            now = []
    if now:
        logical.append(now)
    return logical, comments


def classify(t):
    """What kind of statement these words are, for matching the blocks."""
    k = 0
    while k < len(t) - 1 and t[k].low in ("public", "private", "friend", "global", "static"):
        k += 1
    w = t[k].low if t[k].kind == "name" else ""
    after = t[k + 1] if k + 1 < len(t) else None
    second = after.low if after else ""
    if w in ("sub", "function") and after and after.kind == "name" and second != "as" or w == "property" and second in ("get", "let", "set"):
        return "proc"
    if w in ("declare", "event", "const") and after:
        return w
    if w in ("type", "enum") and after and after.kind == "name" and len(t) == k + 2:
        return w
    if k:
        return "simple"
    if w == "end":
        return {"sub": "endproc", "function": "endproc", "property": "endproc", "if": "endif", "with": "endwith", "select": "endselect", "type": "endtype", "enum": "endenum"}.get(second, "simple") if len(t) == 2 else "simple"
    if w == "select" and second == "case":
        return "select"
    if after and (after.text in ("=", ".") and not after.spaced):
        return "simple"
    return w if w in ("if", "elseif", "else", "endif", "for", "next", "do", "loop", "while", "wend", "with", "case") else "simple"


def statements(logical):
    """Lines cut at ":" into statements. A one-line If keeps the rest of its line."""
    found = []
    for line in logical:
        first = line[0]
        if first.text == "#" and len(line) > 1 and line[1].low in ("if", "elseif", "else", "end", "const"):
            found.append(Statement("#", line, first.line, line[-1].line))
            continue
        if first.kind == "sign" and first.text not in (".", "!", "#", "["):
            found.append(Statement("simple", line, first.line, line[-1].line))  # no line starts so: none of it is split off
            continue
        at = 0
        if first.kind == "number" and first.text.isdigit():
            found.append(Statement("label", [first], first.line, first.line))
            at = 2 if len(line) > 1 and line[1].text == ":" else 1
        elif first.kind == "name" and len(line) > 1 and line[1].text == ":" and first.low not in RESERVED:
            found.append(Statement("label", [first], first.line, first.line))
            at = 2
        n = len(line)
        while at < n:
            end = at
            while end < n and line[end].text != ":":
                end += 1
            part = line[at:end]
            if part:
                kind = classify(part)
                if kind in ("elseif", "else"):  # statements may follow on the same line
                    cut = 1 if kind == "else" else next((i + 1 for i, x in enumerate(part) if x.low == "then"), len(part))
                    if cut < len(part):
                        found.append(Statement(kind, part[:cut], part[0].line, part[cut - 1].line))
                        part, at = part[cut:], at + cut
                        kind = classify(part)
                if kind == "if":
                    then = next((i for i, x in enumerate(part) if x.low == "then"), None)
                    if then is not None and any(x.text != ":" for x in line[at + then + 1 :]):
                        part, kind, end = line[at:], "if1", n
                found.append(Statement(kind, part, part[0].line, part[-1].line))
            at = end + 1
    return found


OPENERS = {"endproc": "proc", "endif": "if", "next": "for", "loop": "do", "wend": "while", "endwith": "with", "endselect": "select", "endtype": "type", "endenum": "enum"}
MIDDLE = {"elseif": "if", "else": "if", "case": "select"}


def declaration(s):
    """Whether this statement can only stand outside procedures, or starts one."""
    return s.kind in ("proc", "type", "enum", "declare", "event") or s.t[0].low in ("public", "private", "friend", "global")


def between_headings(s):
    """What may stand between the two headings of one procedure: build switches and the notes of the editor."""
    return s.kind == "#" or s.t[0].low == "attribute"


def match(found):
    """For each statement that opens a block: where it ends, and its Else and Case lines. Without recursion."""
    ends, middles, stack, closers, second = {}, {}, [], set(), set()

    def give_up(entries):
        for e in entries:
            ends.setdefault(e[1], None)

    for i, s in enumerate(found):
        kind = s.kind
        if stack and stack[-1][0] in ("type", "enum"):
            if kind not in ("endtype", "endenum", "#", "proc") and not (declaration(s) and s.t[0].kind == "name" and len(s.t) > 1 and s.t[1].low not in ("as", "=", "(")):
                continue  # a field or a choice, whatever its name looks like
            if kind not in ("endtype", "endenum", "#"):
                give_up(stack[-1:])
                stack.pop()
        if kind == "proc":
            if stack and stack[-1][0] == "proc" and all(between_headings(found[k]) for k in range(stack[-1][1] + 1, i)):
                continue  # a second heading for the other way the program can be built
            if stack and stack[0][0] == "proc" and found[i - 1].kind == "#" and found[i - 1].t[1].low in ("else", "elseif"):
                second.add(i)  # the other heading, each with lines of its own, and one end for both
                continue
            give_up(stack)
            stack[:] = [("proc", i)]
        elif kind in ("if", "for", "do", "while", "with", "select", "type", "enum"):
            if stack and stack[-1] == (kind, i - 2) and found[i - 1].kind == "#" and found[i - 1].t[1].low in ("else", "elseif"):
                second.add(i)  # the same block opened in the other way the program can be built
                continue
            stack.append((kind, i))
        elif kind in MIDDLE:
            if stack and stack[-1][0] == MIDDLE[kind]:
                middles.setdefault(stack[-1][1], []).append(i)
                closers.add(i)
        elif kind in OPENERS:
            times = 1
            if kind == "next":
                times = 1 + sum(1 for x in s.t if x.text == ",")
            for _ in range(times):
                at = next((j for j in range(len(stack) - 1, -1, -1) if stack[j][0] == OPENERS[kind]), None)
                if at is None:
                    break
                give_up(stack[at + 1 :])
                ends[stack[at][1]] = i
                closers.add(i)
                del stack[at:]
    give_up(stack)
    return ends, middles, second


# ---- Values ----
LEVELS = {"imp": 1, "eqv": 2, "xor": 3, "or": 4, "and": 5, "=": 7, "<>": 7, "><": 7, "<": 7, ">": 7, "<=": 7, ">=": 7, "=<": 7, "=>": 7, "like": 7, "is": 7,
          "&": 8, "+": 9, "-": 9, "mod": 10, "\\": 11, "*": 12, "/": 12, "^": 14}
SAME = {"><": "<>", "=<": "<=", "=>": ">="}
OPERATORS = {"=": "==", "<>": "!=", "<": "<", ">": ">", "<=": "<=", ">=": ">=", "+": "+", "-": "-", "*": "*", "/": "/", "^": "**", "mod": "%"}
COMPARISONS = {"=", "<>", "<", ">", "<=", ">=", "like", "is"}


class Node:
    __slots__ = ("kind", "a", "b", "c")

    def __init__(self, kind, a=None, b=None, c=None):
        self.kind, self.a, self.b, self.c = kind, a, b, c


class Words:
    """A place in the words of one statement, read as values."""

    def __init__(self, tokens):
        self.t, self.i, self.depth = tokens, 0, 0

    @property
    def now(self):
        return self.t[self.i] if self.i < len(self.t) else Token("end", "", 0, True, "")

    def ahead(self, k=1):
        return self.t[self.i + k] if self.i + k < len(self.t) else Token("end", "", 0, True, "")

    def done(self):
        return self.i >= len(self.t)

    def next(self):
        t = self.now
        if t.kind == "end":
            raise Stuck()
        self.i += 1
        return t

    def take(self, *words):
        if self.now.kind in ("name", "sign") and self.now.low in words:
            return self.next()
        return None

    def need(self, *words):
        if not self.take(*words):
            raise Stuck()

    def finish(self):
        if not self.done():
            raise Stuck()

    def name(self):
        if self.now.kind != "name":
            raise Stuck()
        return self.next()

    def source(self, start, end=None):
        out = ""
        for t in self.t[start : self.i if end is None else end]:
            out += (" " if t.spaced and out else "") + t.text
        return out

    def expression(self, least=1):
        self.depth += 1
        if self.depth > DEEPEST:
            raise Stuck()
        t = self.now
        if t.low == "not" and t.kind == "name":
            self.i += 1
            left = Node("un", "not", self.expression(7))
        elif t.text in ("-", "+"):
            self.i += 1
            left = Node("un", t.text, self.expression(13))
        else:
            left = self.postfix()
        links = 0
        while True:
            t = self.now
            level = LEVELS.get(t.low) if t.kind in ("sign", "name") else None
            if level is None or level < least:
                break
            self.i += 1
            links += 1
            if links > DEEPEST:
                raise Stuck()
            left = Node("bin", SAME.get(t.low, t.low), left, self.expression(level + 1))
        self.depth -= 1
        return left

    def primary(self):
        t = self.next()
        if t.kind in ("number", "date"):
            return Node(t.kind, t.text)
        if t.kind == "text":
            return Node("text", t.text[1:-1].replace('""', '"'))
        if t.text == "(":
            inner = self.expression()
            self.need(")")
            return Node("paren", inner)
        if t.text in (".", "!") and self.now.kind == "name":
            return Node("member" if t.text == "." else "bang", None, self.next().text)
        if t.kind != "name":
            raise Stuck()
        if t.low == "new":
            return Node("new", self.kind_name())
        if t.low == "typeof":
            what = self.postfix()
            self.need("is")
            return Node("typeof", what, self.kind_name())
        if t.low == "addressof":
            return Node("addressof", self.postfix())
        if t.low in ("true", "false", "nothing", "null", "empty", "me"):
            return Node(t.low, t.text)
        if t.low in RESERVED and t.low not in ("string", "date", "input", "object", "step") and t.text[0] != "[":
            raise Stuck()
        return Node("name", t.text, t.low)

    def kind_name(self):
        name = self.name().text
        while self.now.text == "." and self.ahead().kind == "name":
            self.i += 1
            name += "." + self.next().text
        return name

    def postfix(self, head=False):
        """A value with what hangs on it. `head`: the start of a statement, where a blank before "(" or "." starts its values."""
        node = self.primary()
        links = 0
        while True:
            t = self.now
            apart_ = head and t.spaced and t.line == self.t[self.i - 1].line if self.i else False
            if t.text in (".", "!") and self.ahead().kind == "name" and not apart_:
                self.i += 1
                node = Node("member" if t.text == "." else "bang", node, self.next().text)
            elif t.text == "(" and (not apart_ or self.index_follows()):
                self.i += 1
                node = Node("call", node, self.arguments())
            else:
                return node
            links += 1
            if links > DEEPEST:
                raise Stuck()

    def index_follows(self):
        """"a (1) = 2": after the bracket comes "=" or ".", so it belongs to the name."""
        depth = 0
        for k in range(self.i, len(self.t)):
            depth += (self.t[k].text == "(") - (self.t[k].text == ")")
            if not depth:
                after = self.t[k + 1] if k + 1 < len(self.t) else None
                return bool(after) and (after.text == "=" or after.text == "." and not after.spaced)
        return False

    def argument(self):
        if self.now.text in (",", ")") or self.done():
            return Node("missing")
        if self.now.kind == "name" and self.ahead().text == ":=":
            name = self.next().text
            self.i += 1
            return Node("named", name, self.expression())
        if self.take("byval"):
            return Node("byval", self.expression())
        if self.take("#"):
            return Node("file", self.expression())
        value = self.expression()
        if self.take("to"):
            return Node("range", value, self.expression())
        return value

    def arguments(self):
        out = []
        if self.take(")"):
            return out
        while True:
            out.append(self.argument())
            if self.take(")"):
                return out
            self.need(",")
            if len(out) > 2000:
                raise Stuck()

    def plain_arguments(self):
        """The values of a call written without brackets."""
        out = [self.argument()]
        while self.take(","):
            out.append(self.argument())
        self.finish()
        return out


# Words with several values in them: used inside something larger, they need brackets to stay together.
SEVERAL = {words for words in KNOWN.values() if words.count("{") > 1} | {"what {0} gives for {1}"}


def nested(text):
    return P("({0})", text) if isinstance(text, Phrase) and text.key in SEVERAL else text


def compound(n):
    return n.kind == "bin" or n.kind == "un" and not (n.a == "-" and n.b.kind == "number")


def bare_name(n):
    """The name a value is, in small letters and without its type sign."""
    return n.b.rstrip("$%&!#@^") if n.kind == "name" else None


def same(a, b):
    """Whether two places in the code are the same plain name or field."""
    if a.kind != b.kind:
        return False
    if a.kind == "name":
        return a.b == b.b
    if a.kind == "member":
        if a.a is None or b.a is None:
            return a.a is b.a and a.c is None and a.b.lower() == b.b.lower()
        return a.b.lower() == b.b.lower() and same(a.a, b.a)
    return False


class Procedure:
    """What is known about the procedure being read, or about the whole file (name None)."""

    def __init__(self, name=None, kind=None):
        self.name, self.kind = name, kind  # "sub", "function", "get", "let" or "set"
        self.kinds, self.arrays, self.declared, self.classes = {}, set(), set(), {}
        self.calls, self.byref, self.targets, self.static = [], {}, set(), False


class Vb:
    def __init__(self, reading, found, comments):
        self.r, self.found, self.comments = reading, found, comments
        self.ends, self.middles, self.second = match(found)
        self.header_only = False
        self.file = self.here = Procedure()
        self.procs = {}  # name in small letters -> (name, kind, type it gives)
        self.fields = {}  # arrays kept inside a Type, by name
        self.owner = self.owner_name = None
        self.base = 0
        self.withs = []  # what ".name" stands on
        self.depth = 0
        self.deftypes = {}  # first letter -> type
        self.form = set()  # the names of the parts of the window

    # ---- What is declared ----
    def heading(self, s):
        """(kind, name token, words for the values) of the first line of a procedure."""
        w = Words(s.t)
        while w.take("public", "private", "friend", "global", "static"):
            pass
        kind = w.next().low
        if kind == "property":
            kind = w.next().low
        return kind, w.name(), w

    def parameters(self, w):
        """(name token, type, how: ByVal ByRef Optional ParamArray, array, default) for each, and the result type."""
        out = []
        if w.take("("):
            while not w.take(")"):
                how = set()
                while w.now.low in ("optional", "byval", "byref", "paramarray") and w.ahead().kind == "name":
                    how.add(w.next().low)
                name = w.name()
                array = bool(w.take("("))
                if array:
                    w.need(")")
                kind = self.suffix(name)
                if w.take("as"):
                    kind = w.kind_name()
                default = w.expression() if w.take("=") else None
                out.append((name, kind, how, array, default))
                if not w.take(","):
                    w.need(")")
                    break
        result = w.kind_name() if w.take("as") else None
        if w.take("("):
            w.need(")")
        w.finish()
        return out, result

    def suffix(self, name):
        return SUFFIXES.get(name.text[-1]) or self.deftypes.get(name.low[:1])

    def declarators(self, w):
        """The variables of a Dim, ReDim or Type line: (name, type, dims or None, new, length of a text)."""
        out = []
        while True:
            w.take("withevents")
            events = w.t[w.i - 1].low == "withevents" if w.i else False
            node = None
            if w.take("."):  # ReDim of a field of the object in With
                name = w.name()
                node = Node("member", None, name.text)
            else:
                name = w.name()
            dims = None
            while True:  # ReDim of a field, also of a record in a list: a(i).p(0 To n)
                if w.now.text == "." and w.ahead().kind == "name":
                    node = Node("member", node or Node("name", name.text, name.low), w.ahead().text)
                    w.i += 2
                elif w.take("("):
                    dims = w.arguments()
                    if w.now.text != ".":
                        break
                    node, dims = Node("call", node or Node("name", name.text, name.low), dims), None
                else:
                    break
            kind, made, length = self.suffix(name), False, None
            if w.take("as"):
                made = bool(w.take("new"))
                kind = w.kind_name()
                if w.take("*"):
                    length = w.expression()
            out.append((name, kind, dims, made, length, events, node))
            if not w.take(","):
                w.finish()
                return out

    def is_declaration(self, t):
        """The words of a statement that declares variables, after Dim and its like; None for another statement."""
        k = 0
        while k < len(t) and t[k].low in ("public", "private", "friend", "global", "static", "dim"):
            k += 1
        if not k or k >= len(t) or t[k].low in ("sub", "function", "property", "declare", "const", "type", "enum", "event"):
            return None
        return k

    def remember(self, scope, name, kind, array):
        low = name.low
        scope.declared.add(low)
        if array:
            scope.arrays.add(low)
        if kind:
            low_kind = kind.lower()
            scope.kinds[low] = TYPES[low_kind][1] if low_kind in TYPES else "object"
            if low_kind not in TYPES:
                scope.classes[low] = kind.split(".")[-1]

    def scan(self, first, last, scope):
        """Note the variables declared in these statements."""
        for i in range(first, last):
            t = self.found[i].t
            try:
                if (k := self.is_declaration(t)) is not None:
                    w = Words(t)
                    w.i = k
                    for name, kind, dims, *_ in self.declarators(w):
                        self.remember(scope, name, kind, dims is not None)
                elif t[0].low == "redim":
                    w = Words(t)
                    w.i = 2 if len(t) > 1 and t[1].low == "preserve" else 1
                    for name, kind, dims, *_, node in self.declarators(w):
                        if node is None:
                            self.remember(scope, name, kind, True)
            except Stuck:
                pass

    def survey(self):
        """Procedures, module variables and array fields, before anything is said."""
        i = 0
        while i < len(self.found):
            s = self.found[i]
            t = s.t
            end = self.ends.get(i)
            if s.kind in DEFTYPES or t[0].low in DEFTYPES:
                for k in range(1, len(t)):
                    if t[k].kind == "name":
                        last = t[k + 2].low if k + 2 < len(t) and t[k + 1].text == "-" else t[k].low
                        if t[k - 1].text != "-":
                            for c in range(ord(t[k].low[0]), ord(last[0]) + 1):
                                self.deftypes[chr(c)] = DEFTYPES[t[0].low]
            elif s.kind == "proc":
                try:
                    kind, name, w = self.heading(s)
                    result = self.parameters(w)[1] or self.suffix(name)
                    self.procs.setdefault(name.low, (name.text, kind, result))
                except Stuck:
                    pass
                if end:
                    i = end
            elif s.kind == "declare":
                for k, x in enumerate(t[:-1]):
                    if x.low in ("sub", "function"):
                        self.procs.setdefault(t[k + 1].low, (t[k + 1].text, x.low, None))
                        break
            elif s.kind == "type" and end:
                for j in range(i + 1, end):
                    x = self.found[j].t
                    if len(x) > 1 and x[1].text == "(":
                        self.fields[x[0].low] = True
                i = end
            else:
                self.scan(i, i + 1, self.file)
            i += 1

    # ---- Kinds of value ----
    def variable(self, low):
        return low in self.here.declared or low in self.file.declared

    def is_array(self, low):
        if low in self.here.declared:
            return low in self.here.arrays
        return low in self.file.arrays

    def kind_of_name(self, low, text):
        if low in self.here.declared:
            return self.here.kinds.get(low)
        if low in self.file.declared:
            return self.file.kinds.get(low)
        kind = self.suffix(Token("name", text, 0, False, low))
        return TYPES[kind][1] if kind else None

    def kind(self, n):
        """"num", "text", "bool" or None for a value: it decides between "and" and "the bits set in both"."""
        k = n.kind
        if k == "number":
            return "num"
        if k == "text":
            return "text"
        if k in ("true", "false", "typeof"):
            return "bool"
        if k == "paren":
            return self.kind(n.a)
        if k == "un":
            return self.kind(n.b) if n.a == "not" else "num"
        if k == "bin":
            if n.a in COMPARISONS:
                return "bool"
            if n.a == "&":
                return "text"
            if n.a in ("and", "or", "xor", "eqv", "imp"):
                sides = self.kind(n.b), self.kind(n.c)
                return "num" if "num" in sides else "bool" if sides == ("bool", "bool") else None
            if n.a == "+":
                sides = self.kind(n.b), self.kind(n.c)
                return "text" if sides == ("text", "text") else "num" if sides == ("num", "num") else None
            return "num"
        if k == "name":
            low = bare_name(n)
            if self.variable(low):
                return self.kind_of_name(low, n.a)
            if low in self.procs:
                return self.result_kind(low)
            if low.startswith("vb") and low not in CONSTANTS:
                return "num"
            return self.kind_of_name(low, n.a)
        if k == "call" and n.a.kind == "name":
            low = bare_name(n.a)
            if low in self.procs:
                return self.result_kind(low)
            if self.variable(low):
                return self.kind_of_name(low, n.a.a)
            if low in CONVERSIONS:
                return TYPES[CONVERSIONS[low]][1]
            if low.startswith("is"):
                return "bool"
            return "num" if low in NUMERIC else None
        return None

    def result_kind(self, low):
        result = (self.procs[low][2] or "").lower()
        return TYPES[result][1] if result in TYPES else None

    # ---- Links ----
    def linked(self, name, count, line, on=None):
        """A call that may be of a procedure, here or in another file."""
        if on is None:
            wanted = [f"{self.owner_name}.{name}", name] if self.owner_name else [name]
        elif on.kind == "me":
            wanted = [f"{self.owner_name}.{name}"]
        elif on.kind == "name" and self.variable(bare_name(on)):
            kind = self.here.classes.get(bare_name(on)) or self.file.classes.get(bare_name(on))
            if not kind:
                return
            wanted = [f"{kind}.{name}"]
        elif on.kind == "name":
            wanted = [f"{on.a}.{name}", name]
        else:
            return
        self.here.calls.append(dict(name=name, line=line, usr=None, wanted=wanted, args=count))

    # ---- Values in words ----
    def say(self, n):
        method = getattr(self, "say_" + n.kind)
        return method(n)

    def say_number(self, n):
        # The sign of the kind ("1!", "0&") says nothing to a reader.
        return n.a.rstrip("%&!#@^") or n.a

    def say_date(self, n):
        return P("the date {0}", n.a.strip("#").strip())

    def say_text(self, n):
        return q(n.a)

    def say_true(self, n):
        return P("true")

    def say_false(self, n):
        return P("false")

    def say_nothing(self, n):
        return P("no object (Nothing)")

    def say_null(self, n):
        return P("nothing (null)")

    def say_empty(self, n):
        return P("no value yet (Empty)")

    def say_me(self, n):
        return THIS

    def say_paren(self, n):
        return self.say(n.a)

    def say_new(self, n):
        return new(n.a)

    def say_addressof(self, n):
        return P("the memory address of the function {0}", self.source_name(n.a))

    def source_name(self, n):
        if n.kind == "name":
            return n.a
        if n.kind == "member" and n.a is not None:
            return f"{self.source_name(n.a)}.{n.b}"
        raise Stuck()

    def say_typeof(self, n):
        return P("{0} is a kind of {1}", apart(self.operand(n.a)), n.b)

    def say_missing(self, n):
        return P("(left out)")

    def say_named(self, n):
        return set_to(n.a, self.value(n.b))

    def say_byval(self, n):
        return P("a copy of {0}", self.operand(n.a))

    def say_file(self, n):
        return P("file number {0}", self.operand(n.a))

    def say_range(self, n):
        return P("{0} to {1}", self.operand(n.a), self.operand(n.b))

    def say_name(self, n):
        low, here = bare_name(n), self.here
        if not self.variable(low):
            if low == (here.name or "").lower() and here.kind in ("function", "get"):
                return P("what {0} gives back so far", n.a)
            if low in self.procs:
                if self.procs[low][1] in ("sub", "function", "get"):
                    self.linked(self.procs[low][0], 0, self.line)
                    return call(n.a)
                return n.a
            if low == "err":
                return P("the last error (Err)")
            if low in CONSTANTS:
                return CONSTANTS[low]
            if (low, 0) in KNOWN and not KNOWN[low, 0][0].isupper():
                return P(KNOWN[low, 0])
        return n.a

    def say_bang(self, n):
        return item(q(n.b), self.with_object() if n.a is None else self.operand(n.a))

    def with_object(self):
        if not self.withs or self.withs[-1] is None:
            raise Stuck()
        return self.withs[-1]

    def say_member(self, n):
        name = n.b
        if n.a is None:
            return member(name, self.with_object())
        if n.a.kind == "name" and not self.variable(bare_name(n.a)):
            low = bare_name(n.a)
            if low == "err":
                words = {"number": "the number of the last error", "description": "the message of the last error", "source": "the place the last error came from",
                         "lastdllerror": "the error number of the last call into a library"}.get(name.lower())
                if words:
                    return P(words)
            if low in ("vba", "strings", "math", "conversion", "information", "interaction", "datetime", "filesystem", "vbrun", "global"):
                return self.say_name(Node("name", name, name.lower()))
            if low == "app" and name.lower() == "path":
                return P("the folder this program is in")
        return member(name, self.operand(n.a))

    def function_of(self, target):
        """(name in small letters) when the call is of an everyday function, written bare or as VBA.name."""
        if target.kind == "name":
            low = bare_name(target)
            return None if self.variable(low) or low in self.procs else low
        if target.kind == "member" and target.a is not None and target.a.kind == "name" and bare_name(target.a) in ("vba", "strings", "math", "conversion", "information", "interaction", "datetime", "filesystem") and not self.variable(bare_name(target.a)):
            return target.b.lower().rstrip("$")
        return None

    def values(self, args):
        out = []
        for a in args:
            text = self.value(a)
            out.append(P("({0})", text) if compound(a) and " " in text else closed(nested(text)) if len(args) > 1 else nested(text))
        return out

    def known(self, low, args):
        """The words for an everyday function with these values, or None."""
        if any(a.kind in ("named", "missing", "byval") for a in args):
            return None
        if low == "iif" and len(args) == 3:
            test, a, b = self.test(args[0]), self.argument_text(args[1]), self.argument_text(args[2])
            words = "{0} if {1}, otherwise {2}"
            if any(x.kind == "call" for x in args[1:]):
                words = "{0} if {1}, otherwise {2}, after working out both choices"
            return P(words, closed(a), test, b)
        if low in CONVERSIONS and len(args) == 1:
            kind = CONVERSIONS[low]
            words = TYPES[kind][0]
            return P("{0} converted to {1}", *fitted("{0} converted to {1}", (self.argument_text(args[0]), words)))
        if low == "array":
            return grouped("list", self.values(args))
        if low == "choose" and len(args) > 1:
            return P(KNOWN["choose", None], self.argument_text(args[0]), listed(self.values(args[1:])))
        words = KNOWN.get((low, len(args)))
        if low in ("left", "right") and len(args) == 2 and args[1].kind == "number" and args[1].a == "1":
            words = "the first character of {0}" if low == "left" else "the last character of {0}"
            args = args[:1]
        if low == "mid" and len(args) == 3 and args[2].kind == "number" and args[2].a == "1":
            words, args = "the character at position {1} in {0}", args[:2]
        if not words or words[0].isupper():
            return None
        if low == "split" and len(args) == 2 and args[1].kind == "name" and bare_name(args[1]) in ("vbcrlf", "vbnewline"):
            return P("the lines of {0}", *fitted("the lines of {0}", [self.argument_text(args[0])]))
        values = [self.argument_text(a) for a in args]
        for i, value in enumerate(values):  # "the last (the number of characters in name) characters of …"
            after = words.partition("{%d}" % i)[2]
            if after.startswith((" characters", " bytes", " spaces", " times")) and isinstance(value, Phrase) and value.key != "({0})":
                values[i] = P("({0})", value)
        return P(words, *fitted(words, values))

    def argument_text(self, a):
        """One value inside the words of a function."""
        text = self.value(a)
        # "the number of characters in (name without spaces)": words that end a value must not seem to end the larger one.
        ending = isinstance(text, Phrase) and text.key.startswith("{0}") and text.key not in OWNED
        return P("({0})", text) if ending or compound(a) and " " in text else nested(text)

    def say_call(self, n):
        target, args = n.a, n.b
        low = self.function_of(target)
        if target.kind == "name":
            name_low = bare_name(target)
            if self.variable(name_low):
                if self.is_array(name_low) and args:
                    return self.entry(target.a, args)
                return self.gives(target.a, args)
            if name_low in self.procs:
                self.linked(self.procs[name_low][0], len(args), self.line)
                return call(target.a, None, self.values(args))
        if low is not None:
            found = self.known(low, args)
            if found is not None:
                return found
        if target.kind == "name":
            self.linked(target.a, len(args), self.line)
            return self.gives(target.a, args)
        if target.kind == "member":
            if target.b.lower() in self.fields and args:
                return self.entry(self.operand(target), args)
            if args:
                self.linked(target.b, len(args), self.line, target.a)
        return self.gives(self.operand(target), args)

    def gives(self, what, args):
        """"x(3)" when it cannot be told whether x is a list or a function."""
        if not args:
            return call(what)
        return P("what {0} gives for {1}", closed(what), listed(self.values(args)))

    def entry(self, of, args):
        keys = self.values(args)
        if len(keys) == 1:  # the words for an entry add their own brackets
            return item(keys[0].parts[0] if getattr(keys[0], "key", "") == "({0})" else keys[0], of)
        return item(listed(keys), of)

    def say_un(self, n):
        if n.a == "not":
            if self.kind(n.b) == "num":
                return P("{0} with every bit flipped", self.operand(n.b))
            return unary("not", self.test(n.b))
        text = self.operand(n.b)
        return text if n.a == "+" else P("negative {0}", P("({0})", text) if compound(n.b) else text)

    def operand(self, n, parent=None, right=False):
        """A part of a larger value, in brackets when the code's own grouping would otherwise be lost."""
        inner = n
        while inner.kind == "paren":
            inner = inner.a
        text = self.say(inner)
        grouped_ = compound(inner) and (n.kind == "paren" or right and inner.kind == "bin" and parent and LEVELS[inner.a] <= LEVELS[parent])
        if inner.kind == "bin" and parent == "\\":
            grouped_ = True
        if parent and not grouped_:
            text = nested(text)
        if inner.kind == "bin" and parent and (inner.a in ("\\", "mod") or parent in ("or", "xor", "eqv", "imp") and inner.a in ("and", "or", "xor", "eqv", "imp") and (inner.a != parent or right)):
            grouped_ = True
        if parent and text.__class__ is Phrase and text.key in ("what {0} gives for {1}", "{0} if {1}, otherwise {2}", "{0} if {1}, otherwise {2}, after working out both choices") and not right:
            grouped_ = True
        return P("({0})", text) if grouped_ else text

    def say_bin(self, n):
        op = n.a
        if op == "&" or op == "+" and self.kind(n) == "text":
            parts, at = [], n
            while at.kind == "bin" and at.a == op:
                parts.append(self.operand(at.c, op, True))
                at = at.b
            parts.append(self.operand(at, op))
            parts.reverse()
            return self.joined(parts)
        if op in ("and", "or", "xor", "eqv", "imp"):
            return self.logic(n)
        a, b = self.operand(n.b, op), self.operand(n.c, op, True)
        if op == "is":
            if n.c.kind == "nothing":
                return P("{0} is not set", a)
            return binary("same", a, b)
        if op == "like":
            return P("{0} matches the pattern {1}", apart(a), b)
        if op == "\\":
            return P("{0} divided by {1}, as a whole number", closed(a), b)
        return binary(OPERATORS[op], a, b)

    def joined(self, parts):
        text = parts[0]
        for p in parts[1:]:
            text = P("{0} then {1}", text, p)
        return P("the text {0}", text) if len(parts) > 1 else text

    def logic(self, n):
        op = n.a
        if "num" in (self.kind(n.b), self.kind(n.c)):
            a, b = self.operand(n.b, op), self.operand(n.c, op, True)
            words = {"and": "&", "or": "|", "xor": "^"}.get(op)
            if words:
                return binary(words, a, b)
            return P("the bits that are equal in {0} and {1}" if op == "eqv" else "the bits of {1}, together with the bits not set in {0}", closed(a), b)
        a, b = self.test(n.b, op), self.test(n.c, op, True)
        if op in ("and", "or"):
            return binary(op, a, b)
        if op == "xor":
            return P("either {0} or {1}, but not both", closed(a), b)
        if op == "eqv":
            return P("{0} and {1} are both true or both false", a, b)
        return binary("or", unary("not", a), b)

    def test(self, n, parent=None, right=False):
        """A value used as a condition."""
        inner = n
        while inner.kind == "paren":
            inner = inner.a
        if inner.kind == "bin" and inner.a in ("and", "or", "xor", "eqv", "imp") and "num" not in (self.kind(inner.b), self.kind(inner.c)):
            text = self.say(inner)
            mixed = parent and (inner.a != parent or right) and (parent != "and" or inner.a != "and")
            return P("({0})", text) if parent and (n.kind == "paren" or mixed and parent != "and") else text
        text = self.operand(n, parent, right) if parent else self.say(inner)
        if inner.kind in ("true", "false", "typeof") or inner.kind == "bin" and inner.a in COMPARISONS or inner.kind == "un" and inner.a == "not":
            return text
        if inner.kind == "bin" and inner.a == "and":
            return holds(text)
        if self.kind(inner) == "num":
            return P("{0} is not equal to {1}", apart(closed(text)), "0")
        if isinstance(text, Phrase) and text.key in YES_NO:
            return text
        return P("{0} is true", text)

    def value(self, n):
        """A value that is stored, handed over or given back."""
        inner = n
        while inner.kind == "paren":
            inner = inner.a
        text = self.say(inner)
        return whether(text, (*YES_NO, "{0} matches the pattern {1}", "{0} is not set", "{0} is set", "either {0} or {1}, but not both", "{0} and {1} are both true or both false"))


ENDLESS = (Stuck, RecursionError, IndexError, AttributeError, KeyError, TypeError, ValueError)
MODIFIERS = ("public", "private", "friend", "global", "static")


class Reader(Vb):
    line = 1
    owner_kind = None  # "class" or "window" when the file describes objects

    # ---- Rows ----
    def row(self, steps, tag, text, first, last=None, body=None, test=False):
        last = max(first, last or first)
        steps.add(tag, text, (first, last), (body, last) if body else None, test)

    def unknown(self, steps, first, last, words=None):
        source = words if words is not None else " ".join(self.r.code[first - 1 : last])
        steps.rows.append(dict(line=first, end=last, tag="Review", body=self.r.keep(P("Not explained: {0}", code(source.strip(), 120))), depth=steps.depth, when=steps.when))
        self.r.doubt()
        self.r.cover(first, last)

    def failed(self, line, error):
        if not isinstance(error, (Stuck, RecursionError)):
            self.r.faults.append(f"line {line}, vb6: {type(error).__name__}: {error}")

    def attempt(self, line, work):
        """What work() gives, or None when this cannot be read."""
        self.line = line
        calls = len(self.here.calls)
        try:
            return work()
        except ENDLESS as e:
            self.failed(line, e)
            del self.here.calls[calls:]
            return None

    # ---- Walking the statements ----
    def emit(self, i, end, steps):
        while i < end:
            i = self.statement(i, end, steps)

    def statement(self, i, end, steps):
        s = self.found[i]
        kind = s.kind
        self.line = s.first
        if kind == "proc":
            if i not in self.second:
                return self.procedure(i, end, steps)
            heading = self.attempt(s.first, lambda: self.heading(s))
            if heading is None:
                self.unknown(steps, s.first, s.last)
            else:
                self.row(steps, "Prepare", P("Built the other way, {0} starts here", heading[1].text), s.first, s.last)
            return i + 1
        if kind in ("if", "for", "do", "while", "with", "select", "type", "enum"):
            if i in self.second:
                self.header_only = True
                try:
                    getattr(self, "block_" + kind)(i, i, steps)
                finally:
                    self.header_only = False
                return i + 1
            last = self.ends.get(i)
            # "Next j, i" ends the inner block on the very line that ends the outer one.
            over = last is None or last > end or last == end and not (end < len(self.found) and self.found[end].kind == "next")
            if over or self.depth >= DEEPEST:
                if over:  # never further than the declaration or procedure it stands in
                    self.r.trouble.append(s.first)
                    last = next((j for j in range(i + 1, end) if declaration(self.found[j])), end) - 1
                self.unknown(steps, s.first, self.found[last].last)
                return last + 1
            self.depth += 1
            try:
                getattr(self, "block_" + kind)(i, last, steps)
            finally:
                self.depth -= 1
            self.r.cover(self.found[last].first, self.found[last].last)
            return last + 1
        if kind == "#":
            self.directive(s)
        elif kind == "label":
            self.label(s, steps)
        else:
            self.sentence(s, steps)
        return i + 1

    def body(self, i, end, steps, label=None):
        """The steps between two statements of a block."""
        if self.header_only:
            return
        with steps.inside(label):
            if not any(self.found[k].kind != "#" for k in range(i, end)):
                self.row(steps, "Prepare", P("Do nothing here"), self.found[end].first)
            self.emit(i, end, steps)

    def head(self, i, steps, tag, make, last, test=False):
        """The first line of a block: its words, or a mark that it could not be read."""
        s = self.found[i]
        label = self.attempt(s.first, lambda: make(Words(s.t)))
        if label is None:
            self.unknown(steps, s.first, s.last)
        else:
            self.row(steps, tag, label, s.first, self.found[last].last, s.last + 1, test)
        return label

    def condition(self, w, words):
        w.next()
        node = w.expression()
        if not words or w.take("then"):
            w.finish()
            return self.test(node)
        raise Stuck()

    def block_if(self, i, end, steps):
        marks = [i, *self.middles.get(i, ()), end]
        for at, (j, k) in enumerate(zip(marks, marks[1:])):
            s = self.found[j]
            if not at:
                label = self.head(j, steps, "Check", lambda w: P("If {0}", self.condition(w, True)), k)
            elif s.t[0].low == "elseif":
                label = self.head(j, steps, "Else", lambda w: P("Otherwise, if {0}", self.condition(w, True)), k, True)
            else:
                label = P("Otherwise")
                self.row(steps, "Else", label, s.first, self.found[k - 1].last if k - 1 > j else s.last, s.last + 1)
            self.body(j + 1, k, steps, label)

    def loop_body(self, kind, i, end, steps, label):
        self.loops.append(kind)
        try:
            self.body(i + 1, end, steps, label)
        finally:
            self.loops.pop()

    def block_for(self, i, end, steps):
        def make(w):
            w.next()
            if w.take("each"):
                name = w.name().text
                w.need("in")
                of = w.expression()
                w.finish()
                return P("For each {0} in {1}", name, self.say(of))
            name = w.postfix()
            w.need("=")
            a = w.expression()
            w.need("to")
            b = w.expression()
            step = w.expression() if w.take("step") else None
            w.finish()
            a, b, name = self.operand(a), self.operand(b), self.target(name)
            if step is None or step.kind == "number" and step.a == "1":
                return P("For each {0} from {1} to {2}", name, a, b)
            if step.kind == "un" and step.a == "-" and step.b.kind == "number":
                if step.b.a == "1":
                    return P("For each {0} from {1} down to {2}", name, a, b)
                return P("For each {0} from {1} down to {2}, in steps of {3}", name, a, b, step.b.a)
            return P("For each {0} from {1} to {2}, in steps of {3}", name, a, b, self.operand(step))

        self.loop_body("For", i, end, steps, self.head(i, steps, "Loop", make, end))

    def block_do(self, i, end, steps):
        tail = self.found[end]

        def make(w):
            w.next()
            after = Words(tail.t)
            after.next()
            if w.take("while"):
                node = w.expression()
                words = "Repeat while {0}"
            elif w.take("until"):
                node = w.expression()
                words = "Repeat until {0}"
            elif after.take("while"):
                node = after.expression()
                words = "Do the following, then repeat while {0}"
            elif after.take("until"):
                node = after.expression()
                words = "Do the following, then repeat until {0}"
            else:
                w.finish()
                after.finish()
                leaves = any(x.t[k].low == "exit" and x.t[k + 1].low == "do" for x in self.found[i + 1 : end] for k in range(len(x.t) - 1))
                return P("Repeat until something stops it") if leaves else P("Repeat forever")
            w.finish()
            after.finish()
            return P(words, self.test(node))

        self.loop_body("Do", i, end, steps, self.head(i, steps, "Loop", make, end))

    def block_while(self, i, end, steps):
        self.loop_body("While", i, end, steps, self.head(i, steps, "Loop", lambda w: P("Repeat while {0}", self.condition(w, False)), end))

    def block_with(self, i, end, steps):
        held = []

        def make(w):
            w.next()
            node = w.expression()
            w.finish()
            held.append(self.say(node))
            return P("Work with {0} in the steps below", held[0])

        label = self.head(i, steps, "Prepare", make, end)
        self.withs.append(held[0] if held else None)
        try:
            self.body(i + 1, end, steps, label)
        finally:
            self.withs.pop()

    def block_select(self, i, end, steps):
        cases = self.middles.get(i, [])

        def make(w):
            w.next()
            w.next()
            node = w.expression()
            w.finish()
            return P("Choose a case using {0}", self.value(node))

        label = self.head(i, steps, "Branch", make, end)
        with steps.inside(label):
            self.emit(i + 1, cases[0] if cases else end, steps)
            for at, j in enumerate(cases):
                k = cases[at + 1] if at + 1 < len(cases) else end
                s = self.found[j]
                words = self.attempt(s.first, lambda: self.case(Words(s.t)))
                if words is None:
                    self.unknown(steps, s.first, s.last)
                else:
                    self.row(steps, "Case", words, s.first, self.found[k - 1].last if k - 1 > j else s.last, s.last + 1)
                self.body(j + 1, k, steps, words)

    def case(self, w):
        w.next()
        if w.take("else"):
            w.finish()
            return P("If no case matches")
        values = []
        while True:
            if w.take("is"):
                op = w.next().text
                words = {"<": "less than {0}", ">": "more than {0}", "<=": "at most {0}", ">=": "at least {0}", "=": "{0}", "<>": "anything but {0}"}.get(SAME.get(op, op))
                if not words:
                    raise Stuck()
                values.append(P(words, self.operand(w.expression())))
            else:
                a = w.expression()
                values.append(P("anything from {0} to {1}", self.operand(a), self.operand(w.expression())) if w.take("to") else self.value(a))
            if not w.take(","):
                break
        w.finish()
        text = values[0]
        for v in values[1:]:
            text = P("{0} or {1}", text, v)
        return P("Case {0}", text)

    def block_type(self, i, end, steps):
        s = self.found[i]
        name = s.t[-1].text
        self.row(steps, "Prepare", P("Define the structure {0}", name), s.first, self.found[end].last, s.last + 1)
        fields = []
        with steps.inside():
            for k in range(i + 1, end):
                part = self.found[k]
                if part.kind == "#":
                    self.directive(part)
                    continue
                found = self.attempt(part.first, lambda: self.declarators(Words(part.t)))
                if not found:
                    self.unknown(steps, part.first, part.last)
                    continue
                field, kind, dims, made, length, _, _ = found[0]
                words = self.attempt(part.first, lambda: self.kind_words(kind, dims, made, length))
                if words is None:
                    self.unknown(steps, part.first, part.last)
                else:
                    fields.append((field.text, kind or "Variant", (part.first, part.last)))
                    self.row(steps, "Prepare", P("Each object has {0} ({1})", field.text, words), part.first, part.last)
        self.r.type(name, (s.first, self.found[end].last), fields)

    def block_enum(self, i, end, steps):
        s = self.found[i]
        name = s.t[-1].text
        self.row(steps, "Prepare", P("Define the set of choices {0}", name), s.first, self.found[end].last, s.last + 1)
        fields = []
        with steps.inside():
            for k in range(i + 1, end):
                part = self.found[k]
                if part.kind == "#":
                    self.directive(part)
                    continue

                def make():
                    w = Words(part.t)
                    choice = w.name().text
                    value = w.expression() if w.take("=") else None
                    w.finish()
                    return choice, P("The choice {0}, stored as {1}", choice, self.value(value)) if value else P("The choice {0}", choice)

                found = self.attempt(part.first, make)
                if found is None:
                    self.unknown(steps, part.first, part.last)
                else:
                    fields.append((found[0], name, (part.first, part.last)))
                    self.row(steps, "Prepare", found[1], part.first, part.last)
        self.r.type(name, (s.first, self.found[end].last), fields)

    def directive(self, s):
        """Lines that decide, while the program is built, which of the lines around them are used."""
        def make():
            w = Words(s.t)
            w.next()
            word = w.next().low
            if word in ("if", "elseif"):
                node = w.expression()
                w.need("then")
                w.finish()
                return P("Only when this is true while the program is built, the lines below are used: {0}" if word == "if" else "Otherwise, the lines below are used when this is true while the program is built: {0}", self.test(node))
            if word == "else":
                w.finish()
                return P("Otherwise, while the program is built, the lines below are used")
            if word == "end":
                w.need("if")
                w.finish()
                return P("The lines that depend on how the program is built end here")
            name = w.name().text
            w.need("=")
            node = w.expression()
            w.finish()
            return P("While the program is built, set {0} to {1}", name, self.value(node))

        words = self.attempt(s.first, make)
        if words is None:
            words = P("Not explained: {0}", code(" ".join(self.r.code[s.first - 1 : s.last]).strip(), 120))
            self.r.doubt()
        self.r.note(s.first, s.last, words)

    def label(self, s, steps):
        name = s.t[0].text
        if not name.isdigit() or name in self.jumps:
            self.row(steps, "Prepare", P("The part below is called {0}", name), s.first)
        else:
            self.r.cover(s.first, s.first)

    # ---- One statement ----
    def sentence(self, s, steps):
        rows, later = len(steps.rows), self.r.doubtful

        def make():
            if s.kind == "if1":
                self.one_line_if(s, steps)
                return True
            self.simple(s, steps)
            return True

        if not self.attempt(s.first, make):
            del steps.rows[rows:]
            self.r.doubtful = later
            words = Words(s.t)
            self.unknown(steps, s.first, s.last, words.source(0, len(s.t)))

    def inline(self, tokens):
        """The statements of a one-line If: (those after Then, those after Else or None)."""
        parts, other, at, n = [], None, 0, len(tokens)
        target = parts
        while at < n:
            t = tokens[at]
            if t.text == ":":
                at += 1
            elif t.low == "else":
                if other is not None:
                    raise Stuck()
                target = other = []
                at += 1
            elif t.low == "if":
                target.append(Statement("if1", tokens[at:], t.line, tokens[-1].line))
                break
            else:
                end = at
                while end < n and tokens[end].text != ":" and tokens[end].low != "else":
                    end += 1
                part = tokens[at:end]
                if len(part) == 1 and part[0].kind == "number":
                    part = [Token("name", "GoTo", t.line, True, "goto"), part[0]]
                target.append(Statement("simple", part, t.line, part[-1].line))
                at = end
        return parts, other

    def one_line_if(self, s, steps):
        self.depth += 1
        try:
            if self.depth > DEEPEST:
                raise Stuck()
            w = Words(s.t)
            w.next()
            node = w.expression()
            if not w.take("then"):
                if w.now.low != "goto":
                    raise Stuck()
            then, other = self.inline(s.t[w.i :])
            if not then and other is None:
                raise Stuck()
            label = P("If {0}", self.test(node))
            self.row(steps, "Check", label, s.first, s.last)
            with steps.inside(label):
                for part in then:
                    self.sentence(part, steps)
                if not then:
                    self.row(steps, "Prepare", P("Do nothing here"), s.first)
            if other is not None:
                label = P("Otherwise")
                self.row(steps, "Else", label, other[0].first if other else s.last, s.last)
                with steps.inside(label):
                    for part in other:
                        self.sentence(part, steps)
        finally:
            self.depth -= 1

    def simple(self, s, steps):
        w = Words(s.t)
        first = w.now
        k = self.is_declaration(s.t)
        if k is not None:
            return self.declare_variables(s, k, steps)
        word = first.low if first.kind == "name" else ""
        if word in MODIFIERS and len(s.t) > 1:
            while w.now.low in MODIFIERS:
                w.i += 1
            word = w.now.low
            if word not in ("const", "declare", "event"):
                raise Stuck()
        after = w.ahead()
        member_of = after.text in ("=", ".", "!", "(") and not after.spaced or after.text == "="
        handler = getattr(self, "do_" + word, None)
        if self.drawing(s, steps):
            return
        if word and handler and (word in ("mid", "line") or not member_of or word in ("debug", "err") or word in ("print", "input", "open", "close", "put", "get", "write") and after.text != "="):
            w.i += 1
            found = handler(w, s, steps)
            if found is not False:
                return
            w = Words(s.t)
        self.assignment_or_call(w, s, steps)

    def drawing(self, s, steps):
        """Line, Circle, PSet and Print of a window or picture have a way of writing of their own."""
        t, depth = s.t, 0
        for k, x in enumerate(t):
            depth += (x.text == "(") - (x.text == ")")
            if depth or x.text == "=":
                return False
            if x.low not in ("line", "circle", "pset", "print") or x.kind != "name":
                continue
            after = t[k + 1] if k + 1 < len(t) else None
            dotted = k and t[k - 1].text == "."
            if x.low in self.procs or not dotted and (k or self.owner_kind != "window"):
                return False
            if x.low != "print" and not (after and (after.text in ("(", "-") or after.low == "step") and any(y.text == "," for y in t[k:])):
                return False
            on = None
            if dotted and k > 1:
                head = Words(t[: k - 1])
                node = head.postfix()
                head.finish()
                on = P("this window") if node.kind == "me" else self.operand(node)
            elif dotted:
                on = self.with_object()
            w = Words(t)
            w.i = k + 1
            if x.low == "print":
                if k == 2 and t[0].low == "debug":
                    return False
                if w.done():
                    words = P("Write an empty line on {0}", on if on is not None else P("this window"))
                else:
                    text, open_ = self.printed(w)
                    words = P("Write {0} on {1}, without ending the line" if open_ else "Write {0} on {1}", text, on if on is not None else P("this window"))
            else:
                words = getattr(self, "draw_" + x.low)(w)
                w.finish()
                if on is not None:
                    words = P("{0}, on {1}", words, on)
            self.add(steps, s, words)
            return True
        return False

    def point(self, w, after="last"):
        step = w.take("step")
        w.need("(")
        x = self.operand(w.expression())
        w.need(",")
        y = self.operand(w.expression())
        w.need(")")
        if not step:
            return P("the point ({0}, {1})", x, y)
        return P("the point moved by ({0}, {1}) from the last one" if after == "last" else "the point moved by ({0}, {1}) from there", x, y)

    def extras(self, w, most):
        """The values after the points; None for one left out."""
        out = []
        while len(out) < most and w.take(","):
            out.append(None if w.done() or w.now.text == "," else self.operand(w.expression()))
        return out + [None] * (most - len(out))

    def draw_line(self, w):
        first = None if w.now.text == "-" else self.point(w)
        w.need("-")
        second = self.point(w, "there" if first is not None else "last")
        color = box = None
        if w.take(","):
            color = None if w.done() or w.now.text == "," else self.operand(w.expression())
            if w.take(","):
                box = w.name().low
                if box not in ("b", "bf"):
                    raise Stuck()
        if box:
            shape = "a filled box" if box == "bf" else "a box"
            if first is None:
                words = P("Draw a filled box with one corner at the last point and the other at {0}" if shape == "a filled box" else "Draw a box with one corner at the last point and the other at {0}", second)
            else:
                words = P("Draw a filled box with corners at {0} and {1}" if shape == "a filled box" else "Draw a box with corners at {0} and {1}", first, second)
        else:
            words = P("Draw a line from {0} to {1}", first, second) if first is not None else P("Draw a line from the last point to {0}", second)
        return P("{0}, in the color {1}", words, color) if color is not None else words

    def draw_circle(self, w):
        center = self.point(w)
        w.need(",")
        words = P("Draw a circle around {0} with radius {1}", center, self.operand(w.expression()))
        color, start, end, aspect = self.extras(w, 4)
        if color is not None:
            words = P("{0}, in the color {1}", words, color)
        if start is not None:
            words = P("{0}, starting at the angle {1}", words, start)
        if end is not None:
            words = P("{0}, ending at the angle {1}", words, end)
        if aspect is not None:
            words = P("{0}, squashed by the factor {1}", words, aspect)
        return words

    def draw_pset(self, w):
        words = P("Color {0}", self.point(w))
        color = self.extras(w, 1)[0]
        return P("{0}, in the color {1}", words, color) if color is not None else words

    def add(self, steps, s, words, tag="Action"):
        self.row(steps, tag, words, s.first, s.last)

    # Assignments and calls
    def assignment_or_call(self, w, s, steps, is_set=False):
        if w.now.kind != "name" and w.now.text not in (".", "!"):
            raise Stuck()
        head = w.postfix(True)
        if w.take("="):
            value = w.expression()
            w.finish()
            return self.add(steps, s, self.assignment(head, value, is_set))
        if is_set:
            raise Stuck()
        args, bare = None, False
        if not w.done():
            t = w.now
            if not t.spaced or t.text == "-" and w.ahead().spaced or t.text in ("+", "*", "/", "&", "<", ">"):
                raise Stuck()
            args, bare = w.plain_arguments(), True
        self.add(steps, s, self.call_statement(head, args, bare))

    def target(self, n):
        """Something a value is put into."""
        if n.kind == "name":
            return n.a
        if n.kind == "member":
            return member(n.b, self.with_object() if n.a is None else self.operand(n.a))
        if n.kind == "bang":
            return self.say_bang(n)
        if n.kind == "call":
            base, args = n.a, n.b
            if base.kind == "name" and bare_name(base) in self.procs and not self.variable(bare_name(base)):
                self.linked(self.procs[bare_name(base)][0], len(args), self.line)
            of = self.target(base)
            return self.entry(of, args) if args else of
        raise Stuck()

    def assignment(self, head, value, is_set=False):
        here = self.here
        if head.kind == "call" and head.a.kind == "name" and bare_name(head.a) in ("mid", "midb") and not self.variable(bare_name(head.a)) and len(head.b) in (2, 3):
            where, start = self.target(head.b[0]), self.argument_text(head.b[1])
            new_text = self.value(value)
            if len(head.b) == 3:
                return P("Replace up to {0} characters of {1}, from position {2}, with {3}", self.argument_text(head.b[2]), where, start, new_text)
            return P("Replace the characters of {0} from position {1} on with {2}", where, start, new_text)
        result = head.kind == "name" and here.kind in ("function", "get") and bare_name(head) == here.name.lower() and not self.variable(bare_name(head))
        where = self.target(head)
        if head.kind == "name":
            here.targets.add(bare_name(head))
        inner = value
        while inner.kind == "paren":
            inner = inner.a
        if is_set:
            text = self.value(value)
            if inner.kind in ("name", "member", "bang", "me") and (inner.kind != "name" or bare_name(inner) not in self.procs):
                text = P("the object {0}", text)
        elif inner.kind == "bin" and inner.a in ("+", "-", "*", "/", "&"):
            textual = inner.a == "&" or inner.a == "+" and self.kind(inner) == "text"
            left, parts = inner, []
            while left.kind == "bin" and left.a == inner.a:
                parts.append(left.c)
                left = left.b
            if same(head, left):
                if textual:
                    parts = [self.operand(p, inner.a, True) for p in reversed(parts)]
                    added = parts[0]
                    for part in parts[1:]:
                        added = P("{0} then {1}", added, part)
                    return P("Add the text {1} to the end of {0}", where, added)
                if len(parts) == 1:
                    return assign(inner.a, where, self.operand(parts[0]))
            text = self.value(value)
        else:
            text = self.value(value)
        return P("Set what {0} gives back to {1}", head.a, text) if result else P("Set {0} to {1}", where, text)

    def named(self, args, *order):
        """The values of a call by the place they have, also when they are given by name. None for one left out."""
        out = [None] * len(order)
        for i, a in enumerate(args):
            if a.kind == "named":
                at = next((k for k, name in enumerate(order) if name == a.a.lower()), None)
                if at is None:
                    raise Stuck()
                out[at] = a.b
            elif a.kind != "missing":
                if i >= len(order):
                    raise Stuck()
                out[i] = a
        return out

    def message(self, args, asked):
        prompt, buttons, title, help_file, context = self.named(args, "prompt", "buttons", "title", "helpfile", "context")
        if prompt is None or help_file or context:
            raise Stuck()
        values = [self.argument_text(prompt)]
        if buttons:
            values.append(self.argument_text(buttons))
        if title:
            values.append(self.argument_text(title))
        if asked:
            words = {(False, False): "the button chosen in a message box showing {0}", (True, False): "the button chosen in a message box showing {0}, with the buttons and icon {1}",
                     (False, True): "the button chosen in a message box showing {0}, titled {1}", (True, True): "the button chosen in a message box showing {0}, with the buttons and icon {1}, titled {2}"}
        else:
            words = {(False, False): "Show the message {0}", (True, False): "Show the message {0}, with the buttons and icon {1}",
                     (False, True): "Show the message {0} in a window titled {1}", (True, True): "Show the message {0}, with the buttons and icon {1}, in a window titled {2}"}
        return P(words[bool(buttons), bool(title)], *values)

    def question(self, args):
        prompt, title, default, x, y, help_file, context = self.named(args, "prompt", "title", "default", "xpos", "ypos", "helpfile", "context")
        if prompt is None or x or y or help_file or context:
            raise Stuck()
        text = P("the text typed in after the question {0}", self.argument_text(prompt))
        if title:
            text = P("{0}, in a window titled {1}", text, self.argument_text(title))
        if default:
            text = P("{0}, with {1} filled in to begin with", text, self.argument_text(default))
        return text

    def known(self, low, args):
        if low == "msgbox" and args:
            return self.message(args, True)
        if low == "inputbox" and args:
            return self.question(args)
        if low == "shell" and args and args[0].kind != "named":
            return P("the number of the program started with {0}", self.argument_text(args[0]))
        return super().known(low, args)

    def call_statement(self, head, args, bare):
        if head.kind == "call" and args is None:
            head, args = head.a, head.b
        args = args or []
        low = self.function_of(head)
        if head.kind == "name" and self.variable(bare_name(head)):
            raise Stuck()
        if low is not None:
            if low == "msgbox" and args:
                return self.message(args, False)
            if low == "shell" and args and args[0].kind != "named":
                text = P("Run the program {0}", self.argument_text(args[0]))
                return P("{0}, with its window shown in the way {1}", text, self.argument_text(args[1])) if len(args) == 2 else text
            words = KNOWN.get((low, len(args)))
            if words and words[0].isupper() and not any(a.kind in ("named", "missing") for a in args):
                values = [self.argument_text(a) for a in args]
                return P(words, *fitted(words, values))
        if head.kind == "name":
            values = self.call_values(args, bare)
            self.linked(self.procs.get(bare_name(head), (head.a,))[0], len(args), self.line)
            return P("Call {0} with {1}", head.a, listed(values)) if args else P("Call {0}", head.a)
        if head.kind == "member":
            on = self.with_object() if head.a is None else self.operand(head.a)
            values = self.call_values(args, bare)
            if head.a is not None:
                self.linked(head.b, len(args), self.line, head.a)
            return P("Call {0} on {1} with {2}", head.b, on, listed(values)) if args else P("Call {0} on {1}", head.b, on)
        raise Stuck()

    def call_values(self, args, bare):
        """In a call written without brackets, brackets around one value hand over a copy of it."""
        out = []
        for a in args:
            if bare and a.kind == "paren" and a.a.kind in ("name", "member"):
                out.append(P("a copy of {0}", self.say(a.a)))
            else:
                out += self.values([a]) if len(args) == 1 else [self.values([a, a])[0]]
        return out

    # ---- Declarations ----
    def bounds(self, d):
        """The positions one dimension of a list runs over."""
        if d.kind == "range":
            return self.say_range(d)
        return P("{0} to {1}", str(self.base), self.operand(d))

    def kind_words(self, kind, dims, made, length):
        low = (kind or "variant").lower()
        words = TYPES[low][0] if low in TYPES else kind
        if length is not None:
            words = P("text of exactly {0} characters", self.operand(length))
        if made:
            words = P("a new {0}, made when first used", kind)
        if dims is None:
            return words
        if not dims:
            return P("a list, not sized yet, of: {0}", words)
        return P("a list with positions {0}, of: {1}", listed(self.bounds(d) for d in dims), words)

    def declare_variables(self, s, k, steps):
        w = Words(s.t)
        w.i = k
        out, listening = [], False
        for name, kind, dims, made, length, events, _ in self.declarators(w):
            out.append(P("{0} ({1})", name.text, self.kind_words(kind, dims, made, length)))
            listening |= events
        text = listed(out)
        heads = [t.low for t in s.t[:k]]
        if "static" in heads or self.here.static:
            words = "Make the variable {0}, which keeps its value between calls" if len(out) == 1 else "Make the variables {0}, which keep their values between calls"
        elif self.here.name is None and self.owner_name:
            words = "Each object has {0}"
        else:
            words = "Make the variable {0}" if len(out) == 1 else "Make the variables {0}"
        line = P(words, text)
        if listening:
            line = P("{0}, and answer the events it announces", line)
        if self.here.name is None:
            line = marked(line, heads, private=P("only for this file"))
        self.add(steps, s, line, "Prepare")

    def do_const(self, w, s, steps):
        out = []
        while True:
            name = w.name().text
            if w.take("as"):
                w.kind_name()
                if w.take("*"):
                    w.expression(8)  # the length of a text, up to the "="
            w.need("=")
            out.append(P("The fixed value {0} is {1}", name, self.value(w.expression())))
            if not w.take(","):
                break
        w.finish()
        for line in out:
            self.add(steps, s, marked(line, [t.low for t in s.t[:2]], private=P("only for this file")) if self.here.name is None else line, "Prepare")

    def resized(self, n):
        """The list a ReDim names: what is in brackets on the way there is a place in a list."""
        if n.kind == "member" and n.a is not None:
            return member(n.b, self.resized(n.a))
        if n.kind == "call":
            return self.entry(self.resized(n.a), n.b)
        return self.target(n)

    def do_redim(self, w, s, steps):
        keep = bool(w.take("preserve"))
        out = []
        for name, kind, dims, made, length, _, node in self.declarators(w):
            if not dims or made or length is not None:
                raise Stuck()
            where = name.text if node is None else self.resized(node)
            places = listed(self.bounds(d) for d in dims)
            self.here.targets.add(name.low)
            out.append(P("Give the list {0} the positions {1}, keeping what it holds" if keep else "Give the list {0} the positions {1}, emptying it", where, places))
        for line in out:
            self.add(steps, s, line)

    def do_erase(self, w, s, steps):
        names = []
        while True:
            names.append(self.target(w.postfix()))
            if not w.take(","):
                break
        w.finish()
        self.add(steps, s, P("Empty the list {0}", listed(names)))

    def do_declare(self, w, s, steps):
        w.take("ptrsafe")
        if not w.take("sub", "function"):
            raise Stuck()
        name = w.name().text
        w.need("lib")
        if w.now.kind != "text":
            raise Stuck()
        library = q(w.next().text[1:-1])
        alias = None
        if w.take("alias"):
            if w.now.kind != "text":
                raise Stuck()
            alias = q(w.next().text[1:-1])
        self.parameters(w)
        words = P("Use the function {0} from the library {1}, where it is called {2}", name, library, alias) if alias else P("Use the function {0} from the library {1}", name, library)
        self.add(steps, s, words, "Prepare")

    def do_event(self, w, s, steps):
        name = w.name().text
        params = self.parameters(w)[0]
        given = listed(p[0].text for p in params)
        self.add(steps, s, P("It can announce the event {0}, handing over {1}", name, given) if params else P("It can announce the event {0}", name), "Prepare")

    def do_implements(self, w, s, steps):
        name = w.kind_name()
        w.finish()
        self.add(steps, s, P("It offers what {0} asks for", name), "Prepare")

    def do_option(self, w, s, steps):
        word = w.next().low
        if word == "explicit":
            words = P("Every variable must be declared before it is used")
        elif word == "base":
            words = P("Lists are numbered from {0} unless stated otherwise", w.next().text)
        elif word == "compare":
            how = w.next().low
            words = {"text": "Compare texts without regard to capitals", "binary": "Compare texts exactly, capitals included", "database": "Compare texts the way the database does"}.get(how)
            if not words:
                raise Stuck()
            words = P(words)
        elif word == "private":
            w.need("module")
            words = P("Keep this module out of reach of other programs")
        else:
            raise Stuck()
        w.finish()
        self.add(steps, s, words, "Prepare")

    def default_types(self, w, s, steps):
        kind = DEFTYPES[s.t[0].low]
        ranges = []
        while True:
            a = w.name().text
            ranges.append(P("{0} to {1}", a, w.name().text) if w.take("-") else a)
            if not w.take(","):
                break
        w.finish()
        self.add(steps, s, P("Unless stated otherwise, variables whose names start with the letters {0} are: {1}", listed(ranges), TYPES[kind][0]), "Prepare")

    do_defint = do_deflng = do_defstr = do_defbool = do_defdbl = do_defsng = do_defbyte = do_defcur = do_defdate = do_defobj = do_defvar = do_defdec = default_types

    def do_attribute(self, w, s, steps):
        name = w.name().text
        while w.take("."):
            name += "." + w.name().text
        w.need("=")
        values = [self.value(w.expression())]
        while w.take(","):
            values.append(self.value(w.expression()))
        w.finish()
        last = name.split(".")[-1].lower()
        if name.lower() == "vb_name":
            words = P("This module is called {0}", values[0])
        elif last in ("vb_description", "vb_vardescription"):
            words = P("Description: {0}", values[0])
        else:
            words = P("{0} is set to {1}", name, listed(values))
        self.add(steps, s, words, "Prepare")

    # ---- Changing what runs next ----
    def do_set(self, w, s, steps):
        self.assignment_or_call(w, s, steps, True)

    def do_let(self, w, s, steps):
        self.assignment_or_call(w, s, steps)

    def do_call(self, w, s, steps):
        head = w.postfix()
        w.finish()
        self.add(steps, s, self.call_statement(head, None, False))

    def do_exit(self, w, s, steps):
        word = w.next().low
        w.finish()
        if word in ("sub", "function", "property"):
            return self.add(steps, s, P("Leave this function"), "Exit")
        if word not in ("for", "do"):
            raise Stuck()
        kind = {"for": "For", "do": "Do"}[word]
        inner = self.loops[-1:] == [kind] or not self.loops
        self.add(steps, s, P("Leave the loop") if inner else P("Leave the {0} loop", kind), "Exit")

    def do_end(self, w, s, steps):
        w.finish()
        self.add(steps, s, P("Stop the program at once"), "Exit")

    def do_stop(self, w, s, steps):
        w.finish()
        self.add(steps, s, P("Stop here so that a debugging tool can look"))

    def place_name(self, w):
        if w.now.kind not in ("name", "number"):
            raise Stuck()
        return w.next().text

    def do_goto(self, w, s, steps):
        name = self.place_name(w)
        w.finish()
        self.add(steps, s, P("Continue at the part called {0}", name), "Exit")

    def do_gosub(self, w, s, steps):
        name = self.place_name(w)
        w.finish()
        self.add(steps, s, P("Run the part called {0}, then come back here", name))

    def do_return(self, w, s, steps):
        w.finish()
        self.add(steps, s, P("Go back to where this part was started from"), "Return")

    def do_on(self, w, s, steps):
        w.take("local")
        if w.take("error"):
            if w.take("resume"):
                w.need("next")
                words = P("From here on, skip whatever fails and go on")
            else:
                w.need("goto")
                if w.take("-"):
                    if w.next().text != "1":
                        raise Stuck()
                    words = P("Forget the error being handled")
                else:
                    name = self.place_name(w)
                    words = P("From here on, a failure stops the program again") if name == "0" else P("From here on, continue at {0} if something fails", name)
            w.finish()
            return self.add(steps, s, words, "Prepare")
        number = self.value(w.expression())
        how = w.next().low
        if how not in ("goto", "gosub"):
            raise Stuck()
        names = [self.place_name(w)]
        while w.take(","):
            names.append(self.place_name(w))
        w.finish()
        words = "Continue at one of these parts, picked by the number {0}: {1}" if how == "goto" else "Run one of these parts, picked by the number {0}, then come back here: {1}"
        self.add(steps, s, P(words, number, listed(names)), "Branch")

    def do_resume(self, w, s, steps):
        if w.done() or w.take("0"):
            words = P("Try the failed line again")
        elif w.take("next"):
            words = P("Go on with the line after the one that failed")
        else:
            words = P("Clear the error and continue at the part called {0}", self.place_name(w))
        w.finish()
        self.add(steps, s, words, "Exit")

    def do_error(self, w, s, steps):
        number = self.value(w.expression())
        w.finish()
        self.add(steps, s, P("Raise error number {0}", number), "Exit")

    def do_err(self, w, s, steps):
        if not w.take("."):
            return False
        word = w.name().low
        if word == "clear" and w.done():
            return self.add(steps, s, P("Clear the recorded error"))
        if word != "raise":
            return False
        if w.now.text == "(" and w.now.spaced is False:
            w.i += 1
            args = w.arguments()
            w.finish()
        else:
            args = w.plain_arguments()
        number, source, text, help_file, context = self.named(args, "number", "source", "description", "helpfile", "helpcontext")
        if number is None:
            raise Stuck()
        words = P("Raise error number {0}", self.argument_text(number))
        if text:
            words = P("{0} with the message {1}", words, self.argument_text(text))
        if source:
            words = P("{0}, naming {1} as where it comes from", words, self.argument_text(source))
        if help_file or context:
            words = P("{0}, pointing to the help page {1}", words, listed(self.argument_text(a) for a in (help_file, context) if a))
        self.add(steps, s, words, "Exit")

    def do_debug(self, w, s, steps):
        if not w.take("."):
            return False
        word = w.name().low
        if word == "assert":
            node = w.expression()
            w.finish()
            return self.add(steps, s, P("While testing, pause here unless {0}", self.test(node)), "Check")
        if word != "print":
            return False
        if w.done():
            return self.add(steps, s, P("Write an empty line to the debugging window"))
        text, open_ = self.printed(w)
        words = "Write {0} to the debugging window, without ending the line" if open_ else "Write {0} to the debugging window"
        self.add(steps, s, P(words, text))

    def do_raiseevent(self, w, s, steps):
        name = w.name().text
        args = []
        if w.take("("):
            args = w.arguments()
        w.finish()
        self.add(steps, s, P("Announce the event {0}, handing over {1}", name, listed(self.values(args))) if args else P("Announce the event {0}", name))

    def do_load(self, w, s, steps):
        if "load" in self.procs or w.done() or any(t.text == "," for t in s.t):
            return False  # a procedure of that name, not a window
        what = self.target(w.postfix())
        w.finish()
        self.add(steps, s, P("Load the window {0} into memory", what))

    def do_unload(self, w, s, steps):
        node = w.postfix()
        w.finish()
        self.add(steps, s, P("Close this window and remove it from memory") if node.kind == "me" else P("Close the window {0} and remove it from memory", self.target(node)))

    def justify(self, w, s, steps, words):
        where = self.target(w.postfix())
        w.need("=")
        value = self.value(w.expression())
        w.finish()
        self.add(steps, s, P(words, where, value))

    def do_lset(self, w, s, steps):
        self.justify(w, s, steps, "Set {0} to {1}, placed at its left end, keeping its length")

    def do_rset(self, w, s, steps):
        self.justify(w, s, steps, "Set {0} to {1}, placed at its right end, keeping its length")

    def do_name(self, w, s, steps):
        old = self.value(w.expression())
        w.need("as")
        new_name = self.value(w.expression())
        w.finish()
        self.add(steps, s, P("Rename {0} to {1}", old, new_name))

    # ---- Files ----
    def file_number(self, w):
        w.take("#")
        return self.operand(w.expression())

    def do_open(self, w, s, steps):
        path = self.argument_text(w.expression())
        w.need("for")
        mode = w.next().low
        words = {"input": "Open the file {0} for reading, as file number {1}", "output": "Open the file {0} for writing, replacing what it holds, as file number {1}",
                 "append": "Open the file {0} to add to its end, as file number {1}", "binary": "Open the file {0} to read and write its bytes, as file number {1}",
                 "random": "Open the file {0} to read and write records, as file number {1}"}.get(mode)
        if not words:
            raise Stuck()
        may, others = None, None
        if w.take("access"):
            reading, writing = w.take("read"), w.take("write")
            may = "{0}, only to read from it" if reading and not writing else "{0}, only to write to it" if writing and not reading else None
        if w.take("shared"):
            others = "{0}, letting others use it at the same time"
        elif w.take("lock"):
            reading, writing = w.take("read"), w.take("write")
            others = "{0}, keeping others from reading and writing it" if reading and writing else "{0}, keeping others from reading it" if reading else "{0}, keeping others from writing to it"
        w.need("as")
        text = P(words, path, self.file_number(w))
        if w.take("len"):
            w.need("=")
            text = P("{0}, with records of {1} bytes", text, self.operand(w.expression()))
        w.finish()
        for extra in (may, others):
            if extra:
                text = P(extra, text)
        self.add(steps, s, text)

    def do_close(self, w, s, steps):
        if w.done():
            return self.add(steps, s, P("Close every open file"))
        numbers = [self.file_number(w)]
        while w.take(","):
            numbers.append(self.file_number(w))
        w.finish()
        self.add(steps, s, P("Close file number {0}", listed(numbers)))

    def do_reset(self, w, s, steps):
        w.finish()
        self.add(steps, s, P("Close every open file"))

    def do_line(self, w, s, steps):
        if not w.take("input"):
            return False
        number = self.file_number(w)
        w.need(",")
        where = self.target(w.postfix())
        w.finish()
        self.add(steps, s, P("Read the next line of file number {0} into {1}", number, where))

    def do_input(self, w, s, steps):
        if w.now.text != "#":
            return False
        number = self.file_number(w)
        names = []
        while w.take(","):
            names.append(self.target(w.postfix()))
        w.finish()
        if not names:
            raise Stuck()
        self.add(steps, s, P("Read the next values of file number {0} into {1}", number, listed(names)))

    def printed(self, w):
        """(the words of what is printed, whether the line stays open)"""
        text, last = None, ""
        while not w.done():
            t = w.now
            if t.text in (";", ","):
                w.i += 1
                if t.text == ",":
                    text = P("{0}, moved on to the next column", text if text is not None else '""')
                last = t.text
                continue
            part = self.argument_text(w.expression())
            text = part if text is None else P("{0} then {1}", text, part)
            last = ""
        return (text if text is not None else '""'), bool(last)

    def do_print(self, w, s, steps):
        if w.now.text != "#":
            return False
        where = P("file number {0}", self.file_number(w))
        w.need(",")
        if w.done():
            return self.add(steps, s, P("Write an empty line to {0}", where))
        text, open_ = self.printed(w)
        self.add(steps, s, P("Write {0} to {1}, without ending the line" if open_ else "Write {0} to {1}", text, where))

    def do_write(self, w, s, steps):
        if w.now.text != "#":
            return False
        where = P("file number {0}", self.file_number(w))
        w.need(",")
        values = []
        while not w.done():
            if not w.take(",", ";"):
                values.append(self.argument_text(w.expression()))
        self.add(steps, s, P("Write {0} to {1}, with commas between the values", listed(values), where) if values else P("Write an empty line to {0}", where))

    def record(self, w, s, steps, reading):
        if w.now.text != "#" and w.now.kind not in ("number", "name"):
            return False
        number = self.file_number(w)
        w.need(",")
        place = None if w.now.text == "," else self.operand(w.expression())
        w.need(",")
        what = self.target(w.postfix()) if reading else self.argument_text(w.expression())
        w.finish()
        where = P("file number {0}", number)
        text = P("Read {0} from {1}", what, where) if reading else P("Write {0} to {1}", what, where)
        self.add(steps, s, P("{0}, at place {1}", text, place) if place is not None else text)

    def do_get(self, w, s, steps):
        return self.record(w, s, steps, True)

    def do_put(self, w, s, steps):
        return self.record(w, s, steps, False)

    def do_seek(self, w, s, steps):
        number = self.file_number(w)
        w.need(",")
        place = self.operand(w.expression())
        w.finish()
        self.add(steps, s, P("Go to place {1} in file number {0}", number, place))

    # ---- Procedures ----
    def remark(self, first):
        """The comment directly above a definition."""
        lines = []
        n = first - 1
        while n > 0 and n in self.comments and self.r.code[n - 1].strip() == self.comments[n].strip() and len(lines) < 20:
            text = self.comments[n].lstrip("' \t").strip(" '=-*_~#")
            if re.match(r"@\w+", text):
                lines = []  # the notes for tools follow the description
            else:
                lines.insert(0, text)
            n -= 1
        text = " ".join(x for x in lines if x)
        return text if any(c.isalpha() for c in text) and not re.search(r"Copyright|ORIGINAL SOFTWARE|SPDX-", text) else None

    def answers_to(self, name):
        """The sentence for a procedure that Visual Basic runs by itself when something happens."""
        if "_" not in name:
            return None
        part, event = name.rsplit("_", 1)
        words = EVENTS.get(event.lower())
        if not words:
            return None
        low = part.lower()
        if low in ("form", "mdiform", "usercontrol") and self.owner_name:
            return P(words, P("this window"))
        if low == "class" and self.owner_name:
            return P(words, P("a new object") if event.lower() == "initialize" else THIS)
        if low in self.form or low in self.listeners or low in ("app", "workbook", "worksheet", "document"):
            return P(words, part)
        return None

    def procedure(self, i, end, steps):
        s = self.found[i]
        last = self.ends.get(i)
        closed_ = last is not None
        if not closed_:
            self.r.trouble.append(s.first)
            last = next((j for j in range(i + 1, end) if declaration(self.found[j])), end)
        start = i + 1
        while True:  # the same heading for the other way the program can be built
            other = start
            while other < last and between_headings(self.found[other]):
                other += 1
            if other >= last or self.found[other].kind != "proc":
                break
            for part in self.found[start:other]:
                if part.kind == "#":
                    self.directive(part)
                else:
                    self.r.cover(part.first, part.last)  # the same notes follow the other heading
            self.r.cover(self.found[other].first, self.found[other].last)
            start = other + 1
        heading = self.attempt(s.first, lambda: self.heading(s))
        if heading is None:
            self.unknown(steps, s.first, s.last)
            return start
        kind, name_token, words = heading
        name = name_token.text
        here = Procedure(name, kind)
        here.static = any(t.low == "static" for t in s.t[:3])
        self.here = here
        given = self.attempt(s.first, lambda: self.parameters(words))
        params, result = given if given is not None else ([], None)
        for token, type_, how, array, _ in params:
            self.remember(here, token, type_, array or "paramarray" in how)
            if "byval" not in how:
                here.byref[token.low] = token.text
        self.scan(start, last, here)
        full = f"{self.owner_name}.{name}" if self.owner_name else name
        inner = Steps(self.r, full, self.owner)
        first_line = s.first
        final = self.found[last].last if closed_ else self.found[last - 1].last
        if given is None:
            self.unknown(inner, s.first, s.last)
        about = self.answers_to(name)
        if about:
            self.row(inner, "Prepare", about, s.first, s.last)
        if kind in ("get", "let", "set"):
            words_ = {"get": "This runs when {0} is read", "let": "This runs when {0} is given a value", "set": "This runs when {0} is given an object"}[kind]
            self.row(inner, "Prepare", P(words_, name), s.first, s.last)
        for token, _, how, _, default in params:
            if default is not None:
                value = self.attempt(s.first, lambda: self.value(default))
                if value is None:
                    self.unknown(inner, s.first, s.last)
                else:
                    self.row(inner, "Prepare", P("If {0} is not given, it is {1}", token.text, value), token.line)
            if "paramarray" in how:
                self.row(inner, "Prepare", P("{0} holds any further values as a list", token.text), token.line)
        self.loops = []
        for part in self.found[start:last]:
            if part.t[0].low in ("goto", "gosub", "resume", "on", "if"):
                self.jumps.update(t.text for t in part.t if t.kind == "number")
        self.emit(start, last, inner)
        if start >= last and not inner.rows:
            self.row(inner, "Prepare", P("Do nothing here"), s.first, final)
        changed = [here.byref[n] for n in here.byref if n in here.targets]
        if changed:
            body = self.r.keep(P("A change made to {0} here also changes it for the caller", listed(changed)))
            inner.rows.insert(0, dict(line=s.first, end=s.last, tag="Prepare", body=body, depth=0, when=""))
        signature = " ".join(t.text if not t.spaced or not n else " " + t.text for n, t in enumerate(s.t))
        starts = self.start == name.lower() and kind == "sub"
        record = self.r.function(full, (first_line, final), inner, [p[0].text for p in params], signature, self.remark(first_line), self.owner,
                                 (s.last + 1, final) if final > s.last else None, starts)
        if closed_:
            self.r.cover(self.found[last].first, self.found[last].last)
        seen = set()
        for c in here.calls:
            if (c["name"], c["line"]) not in seen:
                seen.add((c["name"], c["line"]))
                record["calls"].append(c)
        self.here = self.file
        return last + 1 if closed_ else last


# ---- The head of a window or class file ----
BEGIN = re.compile(r"\s*Begin\s+(\S+)\s+(\w+)\s*$", re.I)
SETTING = re.compile(r"""\s*([\w.]+(?:\(\d+\))?)\s*=\s*(\$?"(?:[^"]|"")*"(?::[0-9A-F]+)?|\{[^}]*\}|[^'"]*?)\s*(?:'(.*))?$""", re.I)


def head_of_file(reading, lines):
    """(rows as (depth, line, words or None), names of the window's parts, "class"/"window"/None, the last line of the head)"""
    rows, parts, kind, depth, last = [], {}, None, 0, 0
    number = next((n for n, line in enumerate(lines, 1) if line.strip()), 0)
    if not number or not re.match(r"\s*VERSION\s+[\d.]+", lines[number - 1], re.I):
        return rows, parts, kind, 0
    version = lines[number - 1].split()
    if version[-1].upper() == "CLASS":
        kind = "class"
        rows.append((0, number, P("This file is a class, written in format version {0}", version[1])))
    else:
        kind = "window"
        rows.append((0, number, P("Written in format version {0}", version[1])))
    last, inside_ = number, []
    for number in range(number + 1, len(lines) + 1):
        line = lines[number - 1]
        low = line.strip().lower()
        words = None
        if not low:
            continue
        if re.match(r"object\s*=", low) and not inside_:
            name = line.split(";")[-1].strip().strip('"')
            words = P("Use the extra window parts in {0}", q(name))
        elif m := BEGIN.match(line):
            control, name = m[1].split(".")[-1].lower(), m[2]
            parts[name.lower()] = control
            what = PARTS.get(control) or P("a part of the kind {0}", m[1])
            rows.append((len(inside_), number, P("{0}, called {1}", what, name)))
            inside_.append("part")
            last = number
            continue
        elif low == "begin":
            inside_.append("part")
            words = P("The settings of the class begin here")
        elif low.startswith("beginproperty "):
            name = line.split()[1]
            end = next((k for k in range(number, len(lines)) if lines[k].strip().lower() == "endproperty"), number)
            count = sum(1 for k in range(number, end) if "=" in lines[k])
            rows.append((len(inside_), number, P("{0} is a group of one setting", name) if count == 1 else P("{0} is a group of {1} settings", name, count)))
            inside_.append("property")
            last = number
            continue
        elif low in ("end", "endproperty") and inside_:
            inside_.pop()
            last = number
            reading.cover(number, number)
            continue
        elif inside_ and (m := SETTING.match(line)) and m[2]:
            name, value, note = m[1], m[2].strip(), (m[3] or "").strip()
            if kept := re.match(r'''\$?"([^"]*)":[0-9A-Fa-f]+$''', value):
                words = P("{0} is kept in the file {1}", name, q(kept[1]))
            else:
                if value.startswith('"'):
                    shown = q(value[1:-1].replace('""', '"'))
                elif note.lower() in ("true", "false"):
                    shown = P("on (true)") if note.lower() == "true" else P("off (false)")
                else:
                    shown = P("{0} ({1})", value, note) if note else value
                words = P("{0} is set to {1}", name, shown)
        else:
            break
        rows.append((len(inside_) - (low == "begin"), number, words))
        last = number
    return rows, parts, kind, last


def parse(reading):
    lines = reading.code
    header, parts, kind, head_end = head_of_file(reading, lines)
    logical, comments = lex([""] * head_end + lines[head_end:], reading.trouble)
    found = statements(logical)
    reader = Reader(reading, found, comments)
    reader.form, reader.jumps, reader.loops = set(parts), set(), []

    name, flags = None, False
    for s in found[:40]:
        t = s.t
        if len(t) == 4 and t[0].low == "attribute" and t[1].low == "vb_name" and t[3].kind == "text":
            name = t[3].text[1:-1]
        elif len(t) > 1 and t[0].low == "attribute" and t[1].low in ("vb_predeclaredid", "vb_creatable", "vb_exposed"):
            flags = True
    if kind is None and flags:
        kind = "class"
    reader.owner_kind = kind
    if kind:
        reader.owner_name = name or reading.module.split(":", 1)[1].split("/")[-1]

    for n, line in enumerate(lines, 1):
        text = line.strip()
        if n in comments and text.endswith(comments[n].strip()):
            text = text[: len(text) - len(comments[n].strip())].strip()
        if text and (n <= head_end or n not in comments or text != comments[n].strip()):
            if not text.lower().startswith(("'", "rem ")):
                reading.spare.append(n)
    reading.pieces = []
    reading.runs = False

    reader.survey()
    fields, listeners, subs = [], set(), {}
    i = 0
    while i < len(found):
        s = found[i]
        if s.kind == "proc":
            try:
                what, token, _ = reader.heading(s)
                subs.setdefault(token.low, what)
            except ENDLESS:
                pass
            i = reader.ends.get(i) or i
        elif s.kind in ("type", "enum"):
            i = reader.ends.get(i) or i
        elif (k := reader.is_declaration(s.t)) is not None:
            try:
                w = Words(s.t)
                w.i = k
                for token, type_, dims, _, _, events, _ in reader.declarators(w):
                    fields.append((token.text, type_ or "Variant", (s.first, s.last)))
                    if events:
                        listeners.add(token.low)
            except ENDLESS:
                pass
        i += 1
    reader.listeners = listeners
    reader.start = "main" if subs.get("main") == "sub" and kind != "class" else "form_load" if subs.get("form_load") == "sub" else None
    if kind:
        controls = [(n, c, (line, line)) for line, (n, c) in ((r[1], (lines[r[1] - 1].split()[2], lines[r[1] - 1].split()[1])) for r in header if BEGIN.match(lines[r[1] - 1])) if c.split(".")[-1].lower() not in ("form", "mdiform", "usercontrol")]
        reader.owner = reading.type(reader.owner_name, (1, max(1, len(lines))), controls + fields)

    top = Steps(reading, "the program")
    for depth, number, words in header:
        top.depth = depth
        reader.row(top, "Prepare", words, number)
    top.depth = 0
    i = 0
    while i < len(found):
        kept = len(top.rows)
        try:
            i = reader.statement(i, len(found), top)
        except RecursionError:
            del top.rows[kept:]
            reader.unknown(top, found[i].first, found[i].last)
            i += 1
    if top.rows:
        record = reading.top(top, False)
        record["calls"] = reader.file.calls
        record["owner"] = reader.owner
    words = sorted(RESERVED | {"function", "sub", "property", "class", "attribute", "with", "exit", "resume", "gosub", "goto", "error", "explicit"})
    return dict(words=words, anycase=True)
