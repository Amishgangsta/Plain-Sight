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
"""Lua (5.1 to 5.4 and LuaJIT): from the parser's tree to everyday steps."""
import re
from analyze_code import Steps
from phrases import OWNED, Act, P, Phrase, THIS, as_step, assign, binary, call, fitted, item, listed, member, q, sentences, set_to, unary, whether
from rules.common import YES_OR_NO, Common

# Calls of the standard library, by their full name: how many values, and the sentence. A capital marks something done.
KNOWN = {
    ("print", 0): "Print an empty line", ("print", None): "Print {0}",
    ("tostring", 1): "{0} as text", ("tonumber", 1): "{0} as a number", ("tonumber", 2): "the whole number in {0}, read in base {1}",
    ("type", 1): "the type of {0}", ("unpack", 1): "the items of {0} as separate values", ("table.unpack", 1): "the items of {0} as separate values",
    ("unpack", 3): "the items of {0} from position {1} to {2} as separate values", ("table.unpack", 3): "the items of {0} from position {1} to {2} as separate values",
    ("table.insert", 2): "Add {1} to the end of {0}", ("table.insert", 3): "Put {2} into {0} at position {1}",
    ("table.concat", 1): "the items of {0} joined together", ("table.concat", 2): "the items of {0} joined with {1}",
    ("table.concat", 4): "the items of {0} from position {2} to {3}, joined with {1}",
    ("table.sort", 1): "Sort {0}", ("table.sort", 2): "Sort {0}, using {1} to compare",
    ("string.len", 1): "the number of characters in {0}", ("string.lower", 1): "{0} in lower case", ("string.upper", 1): "{0} in capitals",
    ("string.sub", 2): "the part of {0} from position {1} on", ("string.sub", 3): "the part of {0} from position {1} to {2}",
    ("string.rep", 2): "{0} repeated {1} times", ("string.rep", 3): "{0} repeated {1} times, with {2} between them",
    ("string.reverse", 1): "{0} in reverse order", ("string.byte", 1): "the number code of the first character of {0}",
    ("string.byte", 2): "the number code of the character at position {1} in {0}", ("string.char", 1): "the character with the number code {0}",
    ("string.match", 2): "the first match of the pattern {1} in {0}", ("string.gmatch", 2): "each match of the pattern {1} in {0}",
    ("string.find", 2): "where the pattern {1} is first found in {0}", ("string.gsub", 3): "{0} with every match of the pattern {1} replaced by {2}",
    ("string.gsub", 4): "{0} with at most {3} matches of the pattern {1} replaced by {2}",
    ("math.floor", 1): "{0} rounded down", ("math.ceil", 1): "{0} rounded up", ("math.abs", 1): "{0} without its sign", ("math.sqrt", 1): "the square root of {0}",
    ("math.max", None): "the largest of {0}", ("math.min", None): "the smallest of {0}", ("math.random", 0): "a random number from 0 up to 1",
    ("math.random", 1): "a random whole number from 1 to {0}", ("math.random", 2): "a random whole number from {0} to {1}",
    ("os.time", 0): "the current time", ("os.date", 0): "the current date and time", ("os.date", 1): "the current date and time, written as {0}",
    ("os.clock", 0): "the processor time used so far", ("os.getenv", 1): "the system setting {0}", ("os.tmpname", 0): "a name for a temporary file",
    ("os.remove", 1): "Remove the file {0}", ("os.rename", 2): "Rename {0} to {1}", ("os.execute", 1): "Run the command {0}",
    ("os.exit", 0): "Stop the program", ("os.exit", 1): "Stop the program with the code {0}",
    ("io.read", 0): "the line typed in", ("io.write", None): "Write {0} without starting a new line",
    ("io.stdout.write", None): "Write {0} without starting a new line", ("io.stderr.write", None): "Write to the error stream {0}",
    ("io.lines", 1): "the lines of the file {0}", ("io.open", 2): "the file {0}, opened with the mode {1}",
    ("rawget", 2): "the value stored under {1} in {0}, read directly", ("rawset", 3): "Store {2} under {1} in {0}, directly",
    ("getmetatable", 1): "the table that decides how {0} behaves", ("dofile", 1): "Run the file {0}",
}
# The kinds "type(x)" can name, asked as a test and as its opposite.
KINDS = {"table": ("{0} is a table", "{0} is not a table"), "string": ("{0} is a text", "{0} is not a text"), "number": ("{0} is a number", "{0} is not a number"),
         "function": ("{0} is a function", "{0} is not a function"), "boolean": ("{0} is true or false", "{0} is neither true nor false")}
KIND_TESTS = {words for pair in KINDS.values() for words in pair} | {"{0} is empty", "{0} is not empty"}
# Words after which a new sentence part could be taken for part of them: "…, loaded when needed with 1".
TRAILING = {"the module {0}, loaded when needed", "the outcome of calling {0} with {1}, catching any error", "the outcome of calling {0}, catching any error",
            "the outcome of calling {0} with {1}, handling any error with {2}", "the outcome of calling {0}, handling any error with {1}",
            "{0}, stopping the program if it is missing", "{0}, raising the error {1} if it is missing", "{0}, with the behaviour described by {1}",
            "{0}, which looks up what it does not have in {1}"}

# Lua 5.5 writes some things the parser does not know. The words of the file, so that none inside a text or comment is changed:
TOKEN = re.compile(rb"""(?P<skip>\s+|^\#![^\n]*|--\[(?P<c>=*)\[.*?(?:\](?P=c)\]|\Z)|--[^\n]*)|(?P<text>\[(?P<s>=*)\[.*?(?:\](?P=s)\]|\Z)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)"""
                   rb"""|(?P<name>[A-Za-z_\x80-\xff][\w\x80-\xff]*)|(?P<other>\.\.\.|\.\.|::|==|~=|<=|>=|<<|>>|//|\d[\w.]*|.)""", re.S)
KEYWORDS = set("and break do else elseif end false for function goto if in local nil not or repeat return then true until while".split())
# What may stand before a statement.
BEFORE = {None, ";", ")", "]", "}", "end", "then", "do", "else", "repeat", ">", "*", "::", "break", "true", "false", "nil"}


def newer(data):
    """(the same code for the parser, {place: what was changed there}). Same length and same lines."""
    words = [(m.lastgroup, m.group(), m.start(), m.end()) for m in TOKEN.finditer(data) if m.lastgroup != "skip"]
    out, found = bytearray(data), {}

    def at(i):
        return words[i][1].decode("utf-8", "replace") if 0 <= i < len(words) else None

    def name(i):
        return 0 <= i < len(words) and words[i][0] == "name" and at(i) not in KEYWORDS

    def blank(start, end, filler=b""):
        out[start:end] = filler + bytes(c if c in b"\r\n" else 32 for c in data[start + len(filler) : end])

    def attribute(i):
        return at(i) == "<" and at(i + 1) in ("const", "close") and at(i + 2) == ">"

    for i, (kind, word, start, end) in enumerate(words):
        if word == b"global" and (at(i - 1) in BEFORE or i and (name(i - 1) or words[i - 1][0] == "text" or at(i - 1)[0].isdigit())):
            j = i + 4 if attribute(i + 1) else i + 1
            if at(j) == "*":
                stop = words[j][3]
                if b"\n" not in data[start : start + 5]:
                    found[start] = ("all", at(i + 2) if j > i + 1 else None)
                    blank(start, stop, b"::_::")
            elif name(j) or j == i + 1 and at(j) == "function":
                out[start:end] = b"local "
                found[start] = ("global", at(i + 2) if j > i + 1 else None)
                if j > i + 1:
                    blank(words[i + 1][2], words[i + 3][3])
        elif word == b"local" and attribute(i + 1) and name(i + 4):
            found[start] = ("local", at(i + 2))
            blank(words[i + 1][2], words[i + 3][3])
        elif word == b"function":
            j = i + 1
            while name(j) or at(j) in (".", ":"):
                j += 1
            if at(j) == "(":
                while at(j) not in (None, ")"):
                    if at(j) == "..." and name(j + 1) and at(j + 2) == ")":
                        found[words[j][2]] = ("rest", at(j + 1))
                        blank(words[j + 1][2], words[j + 1][3])
                    j += 1
    return bytes(out), found


def prepare(reading, grammar):
    out, reading.newer = newer(reading.data)
    return out


COMPARE = ("==", "~=", "<", ">", "<=", ">=")
SIGNS = {"~=": "!=", "^": "**", "~": "^"}


class Lua(Common):
    DEFINITIONS = ("function_declaration",)
    CALLS = ("function_call",)
    BLOCKS = ("block", "chunk")
    NOTHING = ("nil",)
    TEXTS = ("string",)
    PLAIN = ("identifier", "number", "true", "false", "nil", "dot_index_expression")
    COMPOUND = ("binary_expression", "function_definition")
    TRUTH = "{0} is set"
    KNOWN = KNOWN

    def __init__(self, reading):
        super().__init__(reading)
        self.classes = {}  # name of a class -> its identity
        self.alias = {}  # local name -> the library function it stands for
        self.shared = set()  # ids of the assignments that first set a name all code can see
        self.full_names = set()  # functions this file defines, by their whole name
        self.continues = set()  # ids of "goto" that only skip to the next loop round

    def failed(self, n, error):
        if not n.has_error:  # damaged code has parts missing; it is shown as not explained
            super().failed(n, error)

    # ---- Values ----
    def say_identifier(self, n):
        text = self.text(n)
        return THIS if text == "self" else text

    say_nil = lambda self, n: P("nothing (nil)")

    def in_function(self, n):
        while n is not None:
            if n.type in ("function_definition", "function_declaration"):
                return True
            n = n.parent
        return False

    def say_vararg_expression(self, n):
        return P("any further values") if self.in_function(n) else P("the values this file was loaded with")

    def first_vararg(self, n):
        return P("the first of any further values") if self.in_function(n) else P("the first of the values this file was loaded with")

    def say_parenthesized_expression(self, n):
        inner = self.kids(n)[0]  # brackets take the first of several values
        return self.first_vararg(inner) if inner.type == "vararg_expression" else self.say(inner)

    def literal(self, n):
        """The characters of a written text, as they stand in the source."""
        content = n.child_by_field_name("content")
        return self.text(content) if content else ""

    def say_string(self, n):
        text = self.literal(n)
        if self.text(n).startswith("["):  # long text: nothing in it is an escape, and a first line break is left out
            text = text.removeprefix("\n").replace("\\", "\\\\")
        return q(text)

    def bare_node(self, n):
        while n.type == "parenthesized_expression" and self.kids(n):
            n = self.kids(n)[0]
        return n

    def op(self, n):
        return next(self.text(c) for c in n.children if not c.is_named)  # a comment may stand in front of it

    def operands(self, n):
        return self.part(n, "left"), self.part(n, "right")

    def is_text(self, n):
        n = self.bare_node(n)
        if n.type == "string" or n.type == "binary_expression" and self.op(n) == "..":
            return True
        return n.type == "function_call" and self.text(self.part(n, "name")) in ("tostring", "string.format")

    def is_test(self, n):
        """Code that can only give true or false."""
        n = self.bare_node(n)
        if n.type == "unary_expression":
            return self.op(n) == "not"
        if n.type in ("true", "false"):
            return True
        if n.type != "binary_expression":
            return False
        op = self.op(n)
        return op in COMPARE or op in ("and", "or") and all(map(self.is_test, self.operands(n)))

    def boolish(self, n):
        """A test, a call whose name promises yes or no, or such things joined."""
        n = self.bare_node(n)
        if self.is_test(n):
            return True
        if n.type == "function_call":
            name = self.called(n)[1]
            return YES_OR_NO.match(re.split(r"\W", self.text(name))[-1]) is not None
        return n.type == "binary_expression" and self.op(n) in ("and", "or") and all(map(self.boolish, self.operands(n)))

    def always(self, n):
        """A value that is certainly neither missing nor false."""
        return self.bare_node(n).type in ("string", "number", "table_constructor", "true")

    def operand(self, n):
        text = self.side(n)
        inner = self.bare_node(n)
        if n.type == "unary_expression" and self.op(n) == "not" or n is not inner and inner.type == "unary_expression" and getattr(text, "key", "") != "({0})":
            return P("({0})", text)
        return text

    def kept(self, n):
        """An operand of and / or whose value may be what is stored: a yes-or-no says "whether"."""
        return whether(self.operand(n), KIND_TESTS)

    def kind_test(self, a, op, b):
        """type(x) == "table", and next(t) == nil."""
        for x, y in ((a, b), (b, a)):
            if x.type != "function_call":
                continue
            name, args = self.text(self.part(x, "name")), self.kids(self.part(x, "arguments"))
            if len(args) != 1:
                continue
            if name in self.full_names:
                continue
            if name == "type" and y.type == "string" and self.literal(y) == "nil":
                return binary(SIGNS.get(op, op), self.side(args[0]), P("nothing (nil)"))
            if name == "type" and y.type == "string" and self.literal(y) in KINDS:
                return P(KINDS[self.literal(y)][op == "~="], self.side(args[0]))
            if name == "next" and y.type == "nil":
                return P("{0} is empty" if op == "==" else "{0} is not empty", self.side(args[0]))

    def say_binary_expression(self, n):
        a, b = self.operands(n)
        op = self.op(n)
        if op == "..":
            parts, stack = [], [n]
            while stack:
                x = stack.pop()
                if x.type == "binary_expression" and self.op(x) == "..":
                    stack.extend((self.part(x, "right"), self.part(x, "left")))
                else:
                    parts.append(self.operand(x))
            return self.joined(parts)
        if op in ("==", "~="):
            found = self.kind_test(a, op, b)
            if found:
                return found
        if op in ("and", "or"):
            left = self.bare_node(a)
            if op == "or" and left.type == "binary_expression" and self.op(left) == "and":
                test, chosen = self.operands(left)
                if self.always(chosen):
                    return self.choose(test, chosen, b)
                if not self.boolish(n):
                    return P("{1} if {0} and that value is neither missing nor false, otherwise {2}", self.test(test), self.kept(chosen), self.kept(b))
            if self.boolish(n):
                return binary(op, self.test(a, True), self.test(b, True))
            if op == "and" and self.is_test(a):
                return P("{0} if {1}, otherwise {2}", self.kept(b), self.test(a), P("false"))
            words = "{0} or, if that is missing or false, {1}" if op == "or" else "{0} if that is missing or false, otherwise {1}"
            return P(words, self.kept(a), self.kept(b))
        return binary(SIGNS.get(op, op), self.operand(a), self.operand(b))

    def test(self, n, within=False):
        if n.type == "binary_expression" and self.op(n) in ("and", "or"):
            a, b = self.operands(n)
            return binary(self.op(n), self.test(a, True), self.test(b, True))
        found = self.matching(n)
        if found:
            return P("{0} matches the pattern {1}" if found[0] else "{0} contains {1}", *found[1])
        # "match" hands back what it found, not yes or no.
        if n.type == "function_call" and self.text(self.called(n)[1]) in ("match", "find"):
            return P("{0} is set", self.say(n))
        return super().test(n, within)

    def matching(self, n):
        """s:match(p) or s:find(p) asked as a test: (whether p is a pattern, [s, p])."""
        if n.type != "function_call":
            return None
        on, name, args = self.called(n)
        word = self.text(name)
        if on is None and word in ("string.match", "string.find"):
            word, args = word[7:], args
        elif on is not None and word not in self.own_names and args and (self.is_text(on) or self.pattern_text(args[0])
                                                                       or word == "find" and len(args) == 3 and self.text(args[2]) == "true"):
            args = [on, *args]
        else:
            return None
        if word in ("match", "find") and len(args) == 2:
            return True, [self.bracketed(a) for a in args]
        if word == "find" and len(args) == 4 and self.text(args[3]) == "true" and self.text(args[2]) == "1":
            return False, [self.bracketed(a) for a in args[:2]]

    def value(self, n):
        text = self.say(n)
        if isinstance(text, Phrase) and text.key in KIND_TESTS:
            return P("whether {0}", text)
        if isinstance(text, Phrase) and text.key in ("{0} and {1}", "{0} or {1}") and self.holds_test(text):
            return P("whether {0}", text)
        return whether(text)

    def enclosed(self, text):
        return P("({0})", text) if getattr(text, "key", "") in TRAILING else text

    def bracketed(self, n):
        return self.enclosed(super().bracketed(n))

    def say_unary_expression(self, n):
        op, value = self.op(n), self.part(n, "operand")
        if op == "not":
            found = self.matching(self.bare_node(value))
            if found:
                return P("{0} does not match the pattern {1}" if found[0] else "{0} does not contain {1}", *found[1])
            return unary("not", self.test(value))
        if op == "#":
            return P("the number of characters in {0}" if self.is_text(value) else "the number of items in {0}", self.side(value))
        inner = self.side(value)
        if value.type == "binary_expression":  # -x ^ 2 takes the power first
            inner = P("({0})", inner)
        # "with every bit flipped" stands after the value, so brackets show what it is about.
        if op == "~" and isinstance(inner, Phrase) and inner.key not in ("({0})", "this object", "this object’s {0}", "{0}’s {1}", "{1} of {0}"):
            inner = P("({0})", inner)
        return unary(op, inner)

    def say_dot_index_expression(self, n):
        whole = self.text(n)
        if whole in ("math.pi", "math.huge"):
            return P("the number pi" if whole == "math.pi" else "infinity")
        return member(self.text(self.part(n, "field")), self.enclosed(self.side(self.part(n, "table"))))

    def say_bracket_index_expression(self, n):
        of_node, key = self.part(n, "table"), self.part(n, "field")
        of = self.side(of_node)
        if key.type == "unary_expression" and self.op(key) == "#" and self.text(self.part(key, "operand")) == self.text(of_node):
            return P("the last item of {0}", of)
        return item(self.say(key), of, key.type == "number")

    # ---- Tables ----
    def say_table_constructor(self, n):
        fields = self.kids(n)
        if not fields:
            return P("an empty group")
        if all(f.type == "field" and not self.part(f, "name") for f in fields):
            values = [self.part(f, "value") for f in fields]
            if len(values) == 1 and values[0].type == "vararg_expression":
                return P("a list of any further values") if self.in_function(n) else P("a list of the values this file was loaded with")
            if len(values) == 1 and values[0].type == "function_call":
                return P("a list of all the values from {0}", self.say(values[0]))
            return self.group(n, "list", values, self.value)
        return self.group(n, "group", fields, self.say, lambda steps: self.rows_of(fields, steps))

    def rows_of(self, fields, steps):
        """One row for each entry of a table with names; an entry without one says that it is an entry."""
        with steps.inside():
            for f in fields:
                text = self.say(f)
                if f.type == "field" and not self.part(f, "name"):
                    text = P("Entry: {0}", text.parts[0] if getattr(text, "key", "") == "({0})" else text)
                steps.add("Prepare", text, f)

    def key(self, f):
        """The name a field of a table is stored under; None for the next number."""
        name = self.part(f, "name")
        if name is None:
            return None
        if not any(c.type == "[" for c in f.children) or name.type in ("string", "number"):
            return self.say(name) if name.type != "identifier" else self.text(name)
        return P("the entry at {0}", self.side(name))

    def say_field(self, f):
        key, value = self.key(f), self.part(f, "value")
        text = self.bracketed(value)
        if value.type == "table_constructor" and self.kids(value):
            text = P("({0})", text)
        return text if key is None else set_to(key, text)

    # ---- Calls ----
    def chain(self, n):
        """Whether this is only names joined by dots."""
        while n.type == "dot_index_expression":
            n = self.part(n, "table")
        return n.type == "identifier"

    def called(self, n):
        name, given = self.part(n, "name"), self.part(n, "arguments")
        args = self.kids(given)
        if name.type == "method_index_expression":
            return self.part(name, "table"), self.part(name, "method"), args
        return None, name, args

    def word(self, name):
        if name.type == "identifier":
            text = self.text(name)
            return THIS if text == "self" else text
        if name.type == "dot_index_expression" and self.chain(name) and not self.text(name).startswith("self."):
            return "".join(self.text(name).split())
        if name.type == "dot_index_expression" and not self.chain(name):
            of = self.side(self.part(name, "table"))
            if isinstance(of, Phrase) and " " in of and of.key not in OWNED:
                of = P("({0})", of)  # more words follow the whole name
            return member(self.text(self.part(name, "field")), of)
        return self.side(name)

    def numeric(self, n):
        return n.type == "number" or n.type == "unary_expression" and self.op(n) in ("-", "#") or n.type == "binary_expression" and self.op(n) in ("+", "-")

    def pattern_text(self, n):
        if n.type == "binary_expression" and self.op(n) == "..":
            return any(map(self.pattern_text, self.operands(n)))
        return n.type == "string" and re.search(r"%[a-zA-Z.%()\[\]$^*+?-]|\[.+\]|\.[*+-]|^\^|\$$", self.literal(n)) is not None

    def library(self, n, effect):
        """s:upper() is string.upper(s), when the thing before the colon is certainly (or nearly certainly) a text."""
        on, name, args = self.called(n)
        word = self.text(name)
        if on is None or word in self.own_names or ("string." + word, len(args) + 1) not in KNOWN and word != "format":
            return None
        sure = self.is_text(on) or word in ("format", "gsub", "gmatch") and args or word in ("lower", "upper") and not args \
            or word == "sub" and args and all(map(self.numeric, args)) or word in ("match", "find") and args and self.pattern_text(args[0])
        return self.string_call(word, [on, *args]) if sure else None

    def string_call(self, word, args):
        if word == "sub" and len(args) in (2, 3):
            text = self.cut_out(args)
            if text:
                return text
        if word == "format":
            if len(args) == 1:
                return None
            return P("{0} filled in with {1}", self.bracketed(args[0]), listed(self.values(args[1:])))
        words = KNOWN.get(("string." + word, len(args)))
        # Brackets in a pattern mark what is handed back: then it is not the whole part that fits.
        if word in ("match", "gmatch") and len(args) == 2 and args[1].type == "string" and re.search(r"\(", re.sub(r"%.", "", self.literal(args[1]))):
            words = "what the pattern {1} picks out of {0}" if word == "match" else "each thing the pattern {1} picks out of {0}"
        return P(words, *fitted(words, self.values(args))) if words else None

    def cut_out(self, args):
        """string.sub with places that have a plainer name; places below zero count from the end."""
        s, start, end = args[0], self.text(args[1]), self.text(args[2]) if len(args) > 2 else None
        if end in (None, "-1") and start == "-1":
            return P("the last character of {0}", self.bracketed(s))
        if end in (None, "-1") and start.startswith("-") and start[1:].isdigit():
            return P("the last {1} characters of {0}", self.bracketed(s), start[1:])
        if end is None:
            return None
        if end == start and args[1].type in ("number", "identifier"):
            return P("the character at position {1} in {0}", self.bracketed(s), start)
        if end == "-1":
            return P("the part of {0} from position {1} on", self.bracketed(s), self.bracketed(args[1]))
        if end.startswith("-") and end[1:].isdigit():
            return P("the part of {0} that starts at position {1} and ends at position {2} counted from the end", self.bracketed(s), self.bracketed(args[1]), end[1:])
        if start == "1" and args[2].type != "unary_expression":
            return P("the first {1} characters of {0}", self.bracketed(s), self.bracketed(args[2]))

    def special(self, n, effect):
        """The calls that need more than their values put in a sentence."""
        on, name, args = self.called(n)
        if on is not None:
            return self.library(n, effect)
        word = self.text(name)
        word = self.alias.get(word, word)
        if word in self.full_names:
            return None
        count = len(args)
        if word == "error" and count and not effect:
            return P("an error is raised: {0}", self.value(args[0]))
        if word == "require" and count == 1:
            return P("the module {0}, loaded when needed", self.literal(args[0]) if args[0].type == "string" else self.side(args[0]))
        if word == "string.format" and count > 1 or word == "string.find" and count == 4 and self.text(args[3]) == "true":
            if word == "string.format":
                return self.string_call("format", args)
            return P("the place of the text {1} in {0}, searching from position {2}", *map(self.bracketed, args[:3]))
        if word in ("pcall", "xpcall") and count >= (1 if word == "pcall" else 2):
            function = self.bracketed(args[0])
            rest = listed(self.values(args[1 if word == "pcall" else 2:]))
            if word == "pcall":
                if effect:
                    return Act("call {0} with {1}, catching any error", function, rest) if rest else Act("call {0}, catching any error", function)
                return P("the outcome of calling {0} with {1}, catching any error", function, rest) if rest else P("the outcome of calling {0}, catching any error", function)
            handler = self.bracketed(args[1])
            if rest:
                return P("the outcome of calling {0} with {1}, handling any error with {2}", function, rest, handler)
            return P("the outcome of calling {0}, handling any error with {1}", function, handler)
        if word == "assert" and count in (1, 2):
            if count == 1:
                return P("{0}, stopping the program if it is missing", self.bracketed(args[0]))
            return P("{0}, raising the error {1} if it is missing", self.bracketed(args[0]), self.bracketed(args[1]))
        if word == "select" and count >= 2:
            rest = listed(self.values(args[1:]))
            if args[0].type == "string" and self.literal(args[0]) == "#":
                return P("the number of values in {0}", rest)
            return P("the values from number {0} on among {1}", self.bracketed(args[0]), rest)
        if word == "setmetatable" and count == 2:
            return self.behaving(args[0], args[1], effect)
        if word == "table.remove" and count in (1, 2):
            of = self.bracketed(args[0])
            if count == 1:
                return Act("take the last item out of {0}", of) if effect else P("the last item of {0}, taken out", of)
            at = self.bracketed(args[1])
            return Act("take item {0} out of {1}", at, of) if effect else P("item {0} of {1}, taken out", at, of)
        if word == "io.open" and count == 1:
            return P("the file {0}, opened with the mode {1}", self.bracketed(args[0]), q("r"))
        if word == "io.read" and count == 1 and args[0].type == "string":
            how = self.literal(args[0]).lstrip("*")
            words = {"n": "the number typed in", "l": "the line typed in", "a": "everything typed in"}.get(how)
            return P(words) if words else None
        if word.startswith("string.") and count and word != "string.format":
            return self.string_call(word[7:], args)
        return None

    def index_of(self, x):
        """The table in {__index = X}, when that is all the table holds."""
        if x.type != "table_constructor":
            return None
        fields = self.kids(x)
        if len(fields) == 1 and self.part(fields[0], "name") and self.text(self.part(fields[0], "name")) == "__index":
            value = self.part(fields[0], "value")
            return value if value.type in ("identifier", "dot_index_expression") else None

    def behaving(self, of, meta, effect):
        """setmetatable(of, meta)."""
        name = self.text(meta)
        if meta.type == "identifier" and name in self.classes and of.type == "table_constructor" and not effect:
            return P("a new {0} holding {1}", name, self.value(of)) if self.kids(of) else P("a new {0}", name)
        base = self.index_of(meta)
        if base is not None:
            words = "let {0} look up what it does not have in {1}" if effect else "{0}, which looks up what it does not have in {1}"
            return (Act if effect else P)(words, self.bracketed(of), self.say(base))
        if effect:
            return Act("give {0} the behaviour described by {1}", self.bracketed(of), self.bracketed(meta))
        return P("{0}, with the behaviour described by {1}", self.bracketed(of), self.bracketed(meta))

    def call(self, n, effect=False):
        kept = len(self.r.later)
        found = self.special(n, effect)
        if found is not None:
            return found
        del self.r.later[kept:]
        on, name, args = self.called(n)
        # A call on what another call gave with a colon reads "…, then …"; everything else is one call.
        if on is not None and on.type == "function_call" and not self.library(on, False):
            return super().call(n, effect)
        base = self.enclosed(self.side(on)) if on is not None else None
        word = self.word(name)
        if isinstance(word, str) and not (on is None and word in self.full_names):
            found = self.known(None, self.alias.get(word, word) if on is None else f"{self.text(on)}.{word}", word, args, effect)
            if found is not None:
                return found
        return call(word, base, self.values(args))

    def say_function_call(self, n):
        return self.call(n)

    def done(self, e):
        if e.type == "function_call":
            return as_step(self.chained(self.call(e, True)))
        return super().done(e)

    def link(self, name, args):
        return P("{0} with {1}", self.word(name), listed(self.values(args))) if args else self.word(name)

    # ---- Functions ----
    def params(self, n):
        given = self.part(n, "parameters")
        out = []
        for c in self.kids(given) if given else ():
            if c.type == "vararg_expression":
                rest = self.changed(c, "rest")
                out.append(P("any further values (as the list {0})", rest) if rest else P("any further values"))
            elif c.type == "identifier":
                out.append(self.text(c))
        return out

    def changed(self, n, what):
        """What the Lua 5.5 writing at this place said, when the parser was given something else."""
        found = self.r.newer.get(n.start_byte)
        return found[1] or True if found and found[0] == what else None

    def say_function_definition(self, n):
        body = self.part(n, "body")
        given = self.params(n)
        if body is None:
            return P("a function that does nothing")
        statements = self.kids(body)
        if len(statements) == 1 and statements[0].type == "return_statement":
            values = self.values_of(statements[0])
            if len(values) == 1 and values[0].type != "function_definition":
                self.separate.discard(n.id)
                return self.small(n, given, values[0])
        return self.small(n, given, body)

    def values_of(self, n):
        """The values of a return statement."""
        return [v for c in self.kids(n) for v in (self.kids(c) if c.type == "expression_list" else [c])]

    def define(self, name, at, n, steps, local=False):
        """A function that has a name: a step where it is defined, and a record with its own steps."""
        body = self.part(n, "body")
        shared = self.changed(at, "global")
        steps.add("Prepare", P("Define the function {0}, which all code can see" if shared else "Define the function {0}", name), at, body)
        owner_name = name.rsplit(".", 1)[0] if "." in name else None
        owner = self.classes.get(owner_name)
        kept = self.owner, self.owner_name, self.places
        self.owner, self.owner_name, self.places = owner, owner_name if owner else None, []
        inner = Steps(self.r, name, owner)
        given = self.part(n, "parameters")
        for c in self.kids(given) if given else ():
            rest = c.type == "vararg_expression" and self.changed(c, "rest")
            if rest:
                inner.add("Prepare", P("{0} holds any further values as a list, with their number in {0}.n", rest), c)
        if body is not None:
            self.block(body, inner)
        params = self.params(n)
        record = self.r.function(name, at, inner, params, f"{name}({', '.join(params)})", self.remark(at), owner, body)
        if local:
            record["local"] = True
        self.separate.add(n.id)
        if body is not None:
            self.separate.add(body.id)
            self.trace(body, record, {})
        self.owner, self.owner_name, self.places = kept

    def step_function_declaration(self, n, steps):
        name = "".join(self.text(self.part(n, "name")).split()).replace(":", ".")
        self.define(name, n, n, steps, n.children[0].type == "local" and not self.changed(n, "global"))

    def remark(self, n):
        """The comment lines directly above a definition."""
        at = n.prev_sibling
        if at is None and n.parent is not None and n.parent.type == "block":
            at = n.parent.prev_sibling
        parts, row = [], n.start_point.row
        while at is not None and at.type == "comment" and at.end_point.row >= row - 1:
            before = at.prev_sibling
            if before is not None and before.end_point.row == at.start_point.row and before.type != "comment":
                break  # it belongs to the code on its own line
            parts.insert(0, re.sub(r"^--\[=*\[|(?:--)?\]=*\]$", "", self.text(at)))
            row, at = at.start_point.row, before
        return self.clean("\n".join(parts))

    # ---- Statements ----
    def damaged(self, n):
        """Something in the statement itself, outside the blocks inside it, could not be read."""
        stack = [n]
        while stack:
            for c in stack.pop().children:
                if c.is_missing or c.is_error and c.parent.type != "block":
                    return True
                if c.has_error and c.type != "block":
                    stack.append(c)
        return False

    def step(self, n, steps):
        # The parser leaves out what it cannot place and reads on: "x += 1" would pass for "x = 1".
        if not n.is_error and n.has_error and self.damaged(n):
            return steps.unknown(n)
        super().step(n, steps)

    def body(self, label, body, steps, kind=None, of=None):
        if body is None:
            with steps.inside(label):
                return steps.add("Prepare", P("Do nothing here"), of) if of is not None else None
        super().body(label, body, steps, kind)

    def step_hash_bang_line(self, n, steps):
        steps.add("Prepare", P("Tells the system which program runs this file"), n)

    def simple(self, n, values, steps):
        e = values[0]
        if e.type == "function_call":
            name = self.text(self.part(e, "name"))
            args = self.kids(self.part(e, "arguments"))
            if name not in self.full_names:
                if name == "error" and args:
                    text = self.raises(self.value(args[0]), steps)
                    if len(args) > 1:
                        level = self.text(args[1])
                        text = sentences(text, P("The error points at the caller") if level == "2" else P("The error level is {0}", self.side(args[1])))
                    return steps.add("Exit", text, n)
                if name == "assert" and len(args) in (1, 2):
                    return steps.add("Guard", sentences(P("Stop with an error unless {0}", self.test(args[0])),
                                                        P("The error says {0}", self.value(args[1])) if len(args) > 1 else None), n)
                if name == "require" and len(args) == 1 and args[0].type == "string":
                    return steps.add("Prepare", P("Use the module {0}", self.literal(args[0])), n)
        steps.add("Action", self.done(e), n)

    def counts(self, n):
        """select("#", …) hands back one value, whatever follows."""
        if n.type != "function_call" or self.text(self.part(n, "name")) != "select":
            return False
        args = self.kids(self.part(n, "arguments"))
        return bool(args) and args[0].type == "string" and self.literal(args[0]) == "#"

    def names_of(self, n):
        return [c for c in self.kids(n) if c.type != "attribute"]

    def step_variable_declaration(self, n, steps):
        inner = self.kids(n)[0]
        shared = self.r.newer.get(n.start_byte, ("", None))[0] == "global"
        if inner.type == "assignment_statement":
            return self.assignment(n, inner, steps, not shared)
        names = [self.text(c) for c in self.names_of(inner)]
        attributes = self.attributes(n, inner)
        if shared:
            if names == ["none"]:
                return steps.add("Prepare", P("From here on, no global name may be used unless it is declared"), n)
            words = "Declare {0}, which all code can see and which may not be changed here" if "const" in attributes else "Declare {0}, which all code can see"
            return steps.add("Prepare", P(words, listed(names)), n)
        text = P("Create {0}, empty for now", listed(names))
        if "close" in attributes:
            text = P("{0}. It is closed at the end of this block", text)
        steps.add("Prepare", text, n)

    def attributes(self, at, holder):
        """<const> and <close>, wherever they are written."""
        out = [self.text(self.kids(c)[0]) for c in self.kids(holder) if c.type == "attribute"]
        before = self.r.newer.get(at.start_byte, ("", None))[1]
        return [*out, before] if before else out

    def step_assignment_statement(self, n, steps):
        self.assignment(n, n, steps, False)

    def required(self, value):
        """(module, what is taken from it or None) of require("m") and require("m").x."""
        taken = None
        if value.type == "dot_index_expression":
            taken, value = self.text(self.part(value, "field")), self.part(value, "table")
        if value.type == "function_call" and self.text(self.part(value, "name")) == "require":
            args = self.kids(self.part(value, "arguments"))
            if len(args) == 1 and args[0].type == "string":
                return self.literal(args[0]), taken

    def assignment(self, at, e, steps, local):
        left = self.first(e, "variable_list")
        right = self.first(e, "expression_list")
        targets = left.children_by_field_name("name")
        values = self.kids(right)
        attributes = self.attributes(at, left)
        shared = self.changed(at, "global")
        single = len(targets) == 1 and len(values) == 1 and not shared
        target, value = targets[0], values[0]
        name = "".join(self.text(target).split())
        if single and not attributes:
            if value.type == "function_definition" and target.type in ("identifier", "dot_index_expression") and self.chain(target):
                return self.define(name, at, value, steps, local)
            found = self.required(value) if target.type == "identifier" else None
            if found:
                module, taken = found
                if taken:
                    words = P("Use {0} from the module {1}", taken, module) if taken == name else P("Use {0} from the module {1}, called {2} here", taken, module, name)
                else:
                    words = P("Use the module {0}", module) if module.split(".")[-1] == name else P("Use the module {0}, called {1} here", module, name)
                return steps.add("Prepare", words, at)
            if value.type == "table_constructor" and self.chain(target) and self.holds_functions(value):
                words = P("Set {0} to a group with {1} entries, listed below", self.say(target), len(self.kids(value)))
                steps.add("Prepare", words, at, self.kids(value)[0])
                with steps.inside():
                    return self.members(value, name, steps)
            if target.type == "dot_index_expression" and self.text(self.part(target, "field")) == "__index" and self.text(self.part(target, "table")) == self.text(value):
                return steps.add("Prepare", P("Let objects based on {0} look up what they do not have in {0}", self.say(value)), at)
            if target.type == "bracket_index_expression":
                key = self.part(target, "field")
                of = self.part(target, "table")
                if key.type == "binary_expression" and self.op(key) == "+" and self.text(self.part(key, "right")) == "1":
                    length = self.part(key, "left")
                    if length.type == "unary_expression" and self.op(length) == "#" and self.text(self.part(length, "operand")) == self.text(of):
                        return steps.add("Action", P("Add {1} to the end of {0}", self.side(of), self.bracketed(value)), at)
        said = [self.say(t) for t in targets]
        if "const" in attributes and len(targets) == 1:
            said = [P("{0} (it never changes)", said[0])]
        given = [self.value(v) for v in values]
        if len(targets) == 1 and len(values) == 1 and value.type == "function_call" and self.text(self.part(value, "name")) == "select":
            args = self.kids(self.part(value, "arguments"))
            if len(args) >= 2 and args[0].type != "string":  # one name takes only the first of them
                given = [P("value number {0} among {1}", self.bracketed(args[0]), listed(self.values(args[1:])))]
        if len(targets) == 1 and len(values) == 1 and value.type == "vararg_expression":
            given = [self.first_vararg(values[0])]
        spread = values[-1].type in ("function_call", "vararg_expression") and not self.counts(values[-1])
        if len(targets) > len(values) and not spread:
            text = sentences(assign("=", listed(said[:len(values)]), listed(given)), P("Set {0} to {1}", listed(said[len(values):]), P("nothing (nil)")))
        elif len(targets) > 1 and len(values) > 1:
            text = P("Set {0} to {1}, all at once", listed(said), listed(self.values(values)))
        elif at.id in self.shared or shared:
            text = P("Set {0}, which all code can see, to {1}", listed(said), listed(given))
        else:
            text = assign("=", listed(said), listed(given) if len(given) > 1 else given[0])
        if "close" in attributes:
            text = P("{0}. It is closed at the end of this block", text)
        if "const" in attributes and len(targets) > 1:
            text = sentences(text, P("The values marked const can never be changed"))
        steps.add("Action" if any(t.type != "identifier" for t in targets) else "Prepare", text, at)

    def holds_functions(self, table):
        stack = [table]
        while stack:
            for f in self.kids(stack.pop()):
                value = self.part(f, "value")
                if value is not None and self.part(f, "name") and self.part(f, "name").type == "identifier":
                    if value.type == "function_definition":
                        return True
                    if value.type == "table_constructor":
                        stack.append(value)
        return False

    def members(self, table, prefix, steps):
        """The entries of a table that holds functions: each function is one of its own, called by the table's name and its own."""
        for f in self.kids(table):
            value, name = self.part(f, "value"), self.part(f, "name")
            if value is None:
                steps.unknown(f)
                continue
            if name is not None and name.type == "identifier":
                full = f"{prefix}.{self.text(name)}" if prefix else self.text(name)
                if value.type == "function_definition":
                    self.define(full, f, value, steps)
                    continue
                if value.type == "table_constructor" and self.holds_functions(value):
                    steps.add("Prepare", P("Entry: {0}", set_to(self.text(name), P("a group with {0} entries, listed below", len(self.kids(value))))), f, self.kids(value)[0])
                    with steps.inside():
                        self.members(value, full, steps)
                    continue
            steps.add("Prepare", P("Entry: {0}", self.say(f)), f)

    def step_return_statement(self, n, steps):
        values = self.values_of(n)
        top = n.parent is not None and n.parent.type == "chunk"
        if not values:
            return steps.add("Return", P("Leave this function") if not top else P("Stop reading this file here"), n)
        if len(values) == 1 and values[0].type == "table_constructor" and self.holds_functions(values[0]):
            words = P("Give a group with {0} entries, listed below, to the code that loads this file" if top else "Return a group with {0} entries, listed below", len(self.kids(values[0])))
            steps.add("Return", words, n, self.kids(values[0])[0])
            with steps.inside():
                return self.members(values[0], "", steps)
        said = listed(self.value(v) for v in values) if len(values) == 1 else listed(self.values(values))
        steps.add("Return", P("Hand this to the code that loads this file: {0}", said) if top else P("Return {0}", said), n)

    def step_if_statement(self, n, steps):
        label = P("If {0}", self.test(self.part(n, "condition")))
        body = self.part(n, "consequence")
        steps.add("Check", label, n, body)
        self.body(label, body, steps, of=n if body is None and not n.children_by_field_name("alternative") else None)
        for c in n.children_by_field_name("alternative"):
            if c.type == "elseif_statement":
                label, body = P("Otherwise, if {0}", self.test(self.part(c, "condition"))), self.part(c, "consequence")
                steps.add("Else", label, c, body, test=True)
            else:
                label, body = P("Otherwise"), self.part(c, "body")
                steps.add("Else", label, c, body)
            self.body(label, body, steps)

    def step_while_statement(self, n, steps):
        test, body = self.part(n, "condition"), self.part(n, "body")
        label = P("Repeat forever") if self.always(test) else P("Repeat while {0}", self.test(test))
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop", of=n)

    def step_repeat_statement(self, n, steps):
        body, test = self.part(n, "body"), self.part(n, "condition")
        label = P("Do the following, then repeat until {0}", self.test(test))
        steps.add("Loop", label, n, body)
        if body is not None:
            self.r.cover(self.r.span(body)[1], self.r.span(test)[1])
        self.body(label, body, steps, "loop", of=n)

    def step_for_statement(self, n, steps):
        clause, body = self.part(n, "clause"), self.part(n, "body")
        if clause.type == "for_numeric_clause":
            name = self.text(self.part(clause, "name"))
            start, end, step = (self.part(clause, x) for x in ("start", "end", "step"))
            values = [name, self.bracketed(start), self.bracketed(end)]
            down = step is not None and step.type == "unary_expression" and self.op(step) == "-"
            size = None if step is None else self.part(step, "operand") if down else step
            if size is None or self.text(size) == "1":
                label = P("For each {0} from {1} down to {2}" if down else "For each {0} from {1} to {2}", *values)
            else:
                label = P("For each {0} from {1} down to {2}, in steps of {3}" if down else "For each {0} from {1} to {2}, in steps of {3}", *values, self.bracketed(size))
        else:
            label = self.generic(clause)
        steps.add("Loop", label, n, body)
        self.body(label, body, steps, "loop", of=n)

    def generic(self, clause):
        names = [self.text(c) for c in self.kids(self.first(clause, "variable_list"))]
        given = self.kids(self.first(clause, "expression_list"))
        first = given[0]
        if len(given) == 1 and first.type == "function_call":
            word, args = self.text(self.part(first, "name")), self.kids(self.part(first, "arguments"))
            if word in ("pairs", "ipairs") and word not in self.full_names and len(args) == 1 and len(names) <= 2:
                of = self.side(args[0])
                key, value = names[0], names[1] if len(names) == 2 else None
                if word == "pairs":
                    if value is None or value == "_":
                        return P("For each key {0} of {1}", key, of)
                    return P("For each {0} in {1}", value, of) if key == "_" else P("For each key {0} of {2}, with its value {1}", key, value, of)
                if value is None or value == "_":
                    return P("For each position {0} in the list {1}, in order", key, of)
                return P("For each {0} in {1}, in order", value, of) if key == "_" else P("For each {1} in {2}, in order, with its position {0}", key, value, of)
        return P("For each {0} in {1}", listed(names), listed(self.say(v) for v in given))

    def step_do_statement(self, n, steps):
        body = self.part(n, "body")
        steps.add("Prepare", P("Do the steps below; names made with local there are forgotten afterwards"), n, body)
        self.body(None, body, steps, of=n if body is None else None)

    def step_goto_statement(self, n, steps):
        name = self.text(self.kids(n)[0])
        steps.add("Exit", P("Skip to the next loop round") if n.id in self.continues else P("Continue at the part called {0}", name), n)

    def step_label_statement(self, n, steps):
        star = self.r.newer.get(n.start_byte)
        if star and star[0] == "all":  # "global *" was given to the parser as a label
            words = "From here on, any global name may be read, but none may be changed" if star[1] == "const" else "From here on, any global name may be read and changed"
            return steps.add("Prepare", P(words), n)
        steps.add("Prepare", P("The part below is called {0}", self.text(self.kids(n)[0])), n)

    # ---- Links ----
    def wanted(self, n, env):
        on, name, args = self.called(n)
        if on is None:
            if name.type == "identifier":
                return self.text(name), [self.text(name)], len(args)
            if name.type != "dot_index_expression" or not self.chain(name):
                return None, [], 0
            parts = "".join(self.text(name).split()).split(".")
            shown, path = parts[-1], parts[:-1]
        else:
            if not self.chain(on):
                return None, [], 0
            shown, path = self.text(name), "".join(self.text(on).split()).split(".")
        if path[0] == "self":
            if not self.owner_name:
                return shown, [], len(args)
            path[0] = self.owner_name
        elif len(path) == 1 and env.get(path[0]):
            path[0] = env[path[0]]
        return shown, [".".join([*path, shown])], len(args)

    def declares(self, n):
        """local s = Shop.new(…): s is a Shop."""
        if n.type != "assignment_statement":
            return
        left, right = self.first(n, "variable_list"), self.first(n, "expression_list")
        if not left or not right:
            return
        for target, value in zip(left.children_by_field_name("name"), self.kids(right)):
            if target.type == "identifier" and value.type == "function_call":
                name = self.part(value, "name")
                head, _, tail = self.text(name).replace(":", ".").partition(".")
                if head in self.classes and tail in ("", "new"):
                    yield self.text(target), head

    def own_fields(self, n):
        if n.type == "dot_index_expression" and self.text(self.part(n, "table")) == "self":
            yield self.text(self.part(n, "field"))

    # ---- The file ----
    def survey(self, root):
        """One pass in the order of the file: names all code can see, functions, classes, and "goto continue"."""
        active, scopes, seen, indexed, tables, stack = {}, [[]], set(), {}, {}, [(root, False)]

        def declare(name):
            scopes[-1].append(name)
            active[name] = active.get(name, 0) + 1

        while stack:
            n, leaving = stack.pop()
            if leaving:
                for name in scopes.pop():
                    active[name] -= 1
                continue
            kind = n.type
            if kind == "function_declaration":
                name = self.part(n, "name")
                full = "".join(self.text(name).split()).replace(":", ".")
                self.full_names.add(full)
                self.own_names.add(full.rsplit(".", 1)[-1])
                if n.children[0].type == "local" and not self.changed(n, "global"):
                    declare(full)
            if kind in ("function_declaration", "function_definition", "for_statement", "block"):
                scopes.append([])
                stack.append((n, True))
                if kind == "for_statement":
                    clause = self.part(n, "clause")
                    if clause is not None:
                        holder = self.first(clause, "variable_list") or clause
                        for c in holder.children_by_field_name("name"):
                            declare(self.text(c))
                for c in self.params(n) if kind.startswith("function") else ():
                    declare(str(c))
            if kind == "assignment_statement":
                left, right = self.first(n, "variable_list"), self.first(n, "expression_list")
                targets = left.children_by_field_name("name") if left else []
                values = self.kids(right) if right else []
                local = n.parent is not None and n.parent.type == "variable_declaration" and not self.changed(n.parent, "global")
                for i, t in enumerate(targets):
                    text = "".join(self.text(t).split())
                    value = values[i] if i < len(values) else None
                    if t.type == "identifier":
                        if local:
                            declare(text)
                            if value is not None and value.type == "dot_index_expression":
                                source = "".join(self.text(value).split())
                                if source.split(".")[0] in ("string", "table", "math", "os", "io") and text != source:
                                    self.alias[text] = source
                            if value is not None and value.type == "table_constructor":
                                tables.setdefault(text, n.parent)
                        elif (n.parent is None or not self.changed(n.parent, "global")) and not active.get(text) and text not in seen and text not in ("_", "self", "arg", "_ENV"):
                            seen.add(text)
                            self.shared.add(n.id)
                    if value is None:
                        continue
                    if value.type == "function_definition" and t.type in ("identifier", "dot_index_expression"):
                        self.full_names.add(text)
                        self.own_names.add(text.rsplit(".", 1)[-1])
                    if t.type == "dot_index_expression" and self.text(self.part(t, "field")) == "__index" and self.text(self.part(t, "table")) == self.text(value):
                        if n.parent is not None and (n.parent.type == "chunk" or n.parent.parent is not None and n.parent.parent.type == "chunk" and n.parent.type == "variable_declaration"):
                            indexed[self.text(value)] = n
            elif kind == "variable_declaration" and n.named_children:
                holder = n.named_children[0]
                left = self.first(holder, "variable_list") if holder.type == "assignment_statement" else holder
                for c in left.children_by_field_name("name") if left is not None else []:
                    if self.changed(n, "global"):
                        seen.add(self.text(c))  # said where it is declared
                    elif holder.type == "variable_list":
                        declare(self.text(c))
            elif kind == "goto_statement":
                self.check_continue(n)
            stack.extend((c, False) for c in reversed(n.named_children))
        self.alias = {k: v for k, v in self.alias.items() if k not in self.full_names}
        return {name: tables.get(name, at) for name, at in indexed.items()}

    def check_continue(self, n):
        """A goto to a label that stands at the very end of the loop around it skips to the next round."""
        name, at = self.text(self.kids(n)[0]) if self.kids(n) else "", n
        while at.parent is not None and at.type not in ("for_statement", "while_statement", "repeat_statement", "function_declaration", "function_definition"):
            at = at.parent
        body = at.child_by_field_name("body") if at.type.endswith("_statement") else None
        statements = self.kids(body) if body is not None else []
        if statements and statements[-1].type == "label_statement" and self.text(self.kids(statements[-1])[0]) == name:
            self.continues.add(n.id)

    def declare_classes(self, root, found):
        """A table that looks up its own missing names (X.__index = X) is used as a class."""
        fields, bases = {name: {} for name in found}, {name: [] for name in found}
        stack = [(root, None)]
        while stack:
            n, inside = stack.pop()
            if n.type == "function_declaration":
                full = "".join(self.text(self.part(n, "name")).split()).replace(":", ".")
                head = full.rsplit(".", 1)[0]
                inside = head if "." in full and head in found else None
            elif n.type == "assignment_statement" and inside:
                left = self.first(n, "variable_list")
                for t in left.children_by_field_name("name") if left else []:
                    if t.type == "dot_index_expression" and self.text(self.part(t, "table")) == "self":
                        fields[inside].setdefault(self.text(self.part(t, "field")), t)
            elif n.type == "function_call" and self.text(self.part(n, "name")) == "setmetatable":
                args = self.kids(self.part(n, "arguments"))
                if len(args) == 2:
                    name = self.text(args[1])
                    if name in found and args[0].type == "table_constructor":
                        for f in self.kids(args[0]):
                            key = self.part(f, "name")
                            if key is not None and key.type == "identifier":
                                fields[name].setdefault(self.text(key), f)
                    base = self.index_of(args[1])
                    if base is not None and self.text(args[0]) in found:
                        bases[self.text(args[0])].append(self.text(base))
            stack.extend((c, inside) for c in reversed(n.named_children))
        for name, at in found.items():
            self.classes[name] = self.r.type(name, at, [(f, "", node) for f, node in fields[name].items()], self.remark(at), bases[name])


def read(reading, root):
    lua = Lua(reading)
    found = lua.survey(root)
    lua.declare_classes(root, found)
    steps = Steps(reading, P("the program"))
    # The first line that names the program to run a file is not among the statements.
    shebang = next((c for c in root.named_children if c.type == "hash_bang_line"), None)
    if shebang is not None and shebang.is_extra:
        lua.step_hash_bang_line(shebang, steps)
    lua.block(root, steps)
    if steps.rows:
        record = reading.top(steps, True)
        lua.trace(root, record, {})
        if shebang is not None or "main" in lua.full_names and any(c["name"] == "main" for c in record["calls"]):
            record["start"] = True
