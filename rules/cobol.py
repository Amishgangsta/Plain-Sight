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
"""COBOL. The bundled parser leaves most real programs in error parts, so this reader works from the text: it cuts the
lines into words (fixed and free form), then reads divisions, data entries, paragraphs, sentences and statements."""
import re
from analyze_code import Steps
from phrases import BINARY, P, Phrase, closed, code, few, listed, one_line, q, unary
from rules.cobol_words import ACCEPTED, AGAINST, ALONE, BITS, BOUNDARY, CICS_EXTRAS, CLASSES, KEYWORDS, PHRASE_STARTS, RELATION_WORDS, SCREEN_OPTIONS, SIGNS, SIZES, USAGES, CONDITIONS, ENDERS, FIGURATIVE, FUNCTIONS, INTRINSICS, LEVEL_NOTES, OPEN_MODES, REGISTERS, VERBS

DEEPEST = 60  # statements, brackets or signs inside each other that are still followed
FIELD_KINDS = {"NUMERIC": "Set every field for numbers in {0} to {1}", "ALPHANUMERIC": "Set every field for text in {0} to {1}", "ALPHABETIC": "Set every field for letters in {0} to {1}",
               "NUMERIC-EDITED": "Set every field for numbers laid out for reading in {0} to {1}", "ALPHANUMERIC-EDITED": "Set every field for laid out text in {0} to {1}"}
MATHS = {BINARY[op] for op in ("+", "-", "*", "/", "**")} | {"negative {0}"}


class Stuck(Exception):
    """This is not something the rules know."""


class Token:
    __slots__ = ("kind", "text", "up", "line", "last", "col", "row", "start", "stop", "inner")

    def __init__(self, kind, text, line, col=0, row=0, start=0, stop=0):
        self.kind, self.text, self.up, self.line, self.last, self.col = kind, text, text.upper(), line, line, col
        self.row, self.start, self.stop, self.inner = row, start, stop, None

    def __repr__(self):
        return self.text


# ---- Lines and words ----
def open_quote(body, quote=None):
    """The quote that is still open at the end of this text, if any."""
    i = 0
    while i < len(body):
        c = body[i]
        if quote:
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif body.startswith("*>", i):
            break
        i += 1
    return quote


def is_free(lines):
    """Whether code may start in any column: told so, or words run across the columns that fixed form reserves."""
    odd = total = 0
    for line in lines:
        upper = line.upper()
        if re.search(r">>\s*SOURCE\s+(?:FORMAT\s+)?(?:IS\s+)?FREE|\$SET\s+SOURCEFORMAT\W*FREE", upper):
            return True
        if re.search(r">>\s*SOURCE\s+(?:FORMAT\s+)?(?:IS\s+)?FIXED", upper):
            return False
        line = line.expandtabs(8)
        # A level number and a name inside columns 1 to 6 cannot be fixed form: a sequence number has no space there.
        if re.match(r"(?=.{0,5}\S)(?!.{6}[ */$>-])\s{0,5}(?:0?[1-9]|[1-4]\d|66|77|78|88) +[A-Za-z]", line):
            return True
        stripped = line.strip()
        if not stripped or stripped.startswith(("*", "/", ">>")):
            continue
        total += 1
        odd += len(line) > 6 and line[6] not in " */-$Dd>" and line[:6].strip() != ""
    return odd * 10 > total


def runs_over(line):
    """Code that crosses column 72 in one piece, or a text that only closes behind it: then what stands there is not a line number."""
    if open_quote(line[7:72]) and not open_quote(line[7:]):
        return True
    return bool(line[71:72].strip() and line[72:73].strip()) and not any(c.isdecimal() for c in line[72:])


def logical_lines(reading, free):
    """(line number, text, column it starts at, is a debugging line), with continued lines joined."""
    found = []
    for n, raw in enumerate(reading.code, 1):
        line = raw.expandtabs(8)
        debug = False
        if free:
            body, col = line, 0
            if body.lstrip().startswith("*>") or body.startswith("*"):
                continue
        else:
            mark = line[6:7]
            # A line longer than a card is not one: nothing is cut from it.
            body, col = (line[7:72] if len(line.rstrip()) <= 80 and "\t" not in raw and not runs_over(line) else line[7:]), 7
            if mark in ("*", "/"):
                continue
            if mark == "-" and found:
                at, text, c, d, _ = found[-1]
                quote = open_quote(text)
                rest = body.lstrip()
                text = text + rest[1:] if quote and rest[:1] == quote else text.rstrip() + rest
                found[-1] = (at, text, c, d, n)
                continue
            if mark in ("D", "d"):
                debug = True
            elif mark.isalpha() and line[:6].isdecimal() and len(line.rstrip()) > 72:
                body = line[7:72]
            elif mark not in (" ", "", "$", ">"):
                reading.trouble.append(n)
                body, col = line, 0
            elif mark in ("$", ">"):
                body, col = line[6:], 6
            if open_quote(body):
                body = body.ljust(65)
        if body.strip():
            found.append((n, body, col, debug, n))
    return found


WORD = re.compile(r"""(?P<skip>[ \t\x0c\x1a]+|[;]\s*|,(?!\d))
 |(?P<comment>\*>.*)
 |(?P<pseudo>==(?:[^=]|=(?!=))*==)
 |(?P<string>(?:[XNZBGxnzbg]|NX|nx|BX|bx)?(?:"(?:[^"]|"")*"|'(?:[^']|'')*'))
 |(?P<broken>["'].*)
 |(?P<number>(?:(?<![\w)])[+-])?(?:\d+(?:[.,]\d+)?|\.\d+)(?![\w-]))
 |(?P<word>(?::[\w-]+:|[^\W_])(?:[\w-]|:[\w-]+:)*)
 |(?P<sign>\*\*|<=|>=|<>|::|[-+*/=<>():&.,])
 |(?P<other>.)""", re.X)


def words(reading, lines):
    """Every word, text, number and sign of the code, without comments."""
    found, pending_picture, i = [], False, 0
    pseudo = None  # a ==text== that goes on over several lines: (its token, its parts)
    for row, (n, body, col, debug, last) in enumerate(lines):
        resume = 0
        if pseudo:
            end = body.find("==")
            if end < 0:
                pseudo[1].append(body.strip())
                continue
            token, parts = pseudo
            token.text = " ".join([*parts, body[:end].strip(), "=="])
            token.last = n
            found.append(token)
            pseudo, resume = None, end + 2
        stripped = body.strip()
        upper = stripped.upper()
        # Orders to the compiler take a line of their own.
        if not resume and upper.startswith((">>", "$")) or re.match(r"(?:CBL|PROCESS|EJECT|SKIP[123]|TITLE)\b(?![-.]?\w)", upper):
            t = Token("directive", stripped, n, col)
            found.append(t)
            continue
        at = resume
        while at < len(body):
            if body.startswith("==", at) and body.find("==", at + 2) < 0 and found and (found[-1].kind == "pseudo" or found[-1].up in ("REPLACING", "BY", "REPLACE", "LEADING", "TRAILING", "ALSO")) \
                    and any("==" in later[1] for later in lines[row + 1:row + 60]):
                token = Token("pseudo", "", n, col + at, row, at, len(body))
                pseudo = token, [body[at:].strip()]
                break
            if pending_picture:
                m = re.compile(r"\s*(?:IS\s+)?", re.I).match(body, at)
                at = m.end()
                m = re.compile(r"\S+").match(body, at)
                if not m:
                    break
                text = m[0].rstrip(".;,")
                found.append(Token("picture", text, n, col + at, row, at, at + len(text)))
                at += len(text)
                pending_picture = False
                continue
            m = WORD.match(body, at)
            kind = m.lastgroup
            at = m.end()
            if kind in ("skip", "comment"):
                continue
            t = Token(kind, m[0], n, col + m.start(), row, m.start(), at)
            if last > n:
                t.last = last if at >= len(body.rstrip()) else n
            if kind == "broken" or kind == "other":
                reading.trouble.append(n)
            elif kind == "sign" and t.text == ".":
                t.kind = "period" if at >= len(body) or body[at] in " \t*" else "sign"
            elif kind == "word" and t.up in ("PIC", "PICTURE"):
                pending_picture = True
            elif kind == "word" and t.up.replace("-", "").replace("_", "").isdecimal() and t.up.isdecimal():
                t.kind = "number"
            if debug:
                t.inner = "debug"
            found.append(t)
    found = blocks(reading, lines, found)
    strays(reading, found)
    return found


def strays(reading, found):
    """A colon outside brackets is no COBOL: such a line is from somewhere else, and is not to be read as steps."""
    depth = 0
    for t in found:
        if t.kind == "exec" or t.kind == "period":
            depth = 0
        elif t.kind == "sign":
            depth += (t.text == "(") - (t.text == ")")
            if t.text in (":", "::") and depth <= 0:
                reading.trouble.append(t.line)


def blocks(reading, lines, found):
    """EXEC … END-EXEC becomes one token that holds its own words and its own text."""
    out, i = [], 0
    while i < len(found):
        t = found[i]
        if t.up == "EXEC" and t.kind == "word" or t.up == "EXECUTE" and i + 1 < len(found) and found[i + 1].up in ("SQL", "CICS"):
            j = i + 1
            while j < len(found) and found[j].up != "END-EXEC":
                if found[j].up == "EXEC":
                    j = len(found)
                    break
                j += 1
            if j >= len(found):
                reading.trouble.append(t.line)
                out.append(t)
                i += 1
                continue
            end = found[j]
            parts = []
            for row in range(t.row, end.row + 1):
                body = lines[row][1]
                parts.append(body[t.stop if row == t.row else 0 : end.start if row == end.row else len(body)])
            block = Token("exec", "EXEC", t.line, t.col, t.row, t.start, end.stop)
            block.last = end.last
            block.inner = (found[i + 1 : j], "\n".join(parts).strip())
            # Database names may hold signs that COBOL itself has no use for.
            reading.trouble[:] = [n for n in reading.trouble if not t.line <= n <= end.line]
            out.append(block)
            i = j + 1
            continue
        out.append(t)
        i += 1
    return out


# ---- Pictures ----
def picture(pic):
    """A PIC clause in everyday words."""
    full = re.sub(r"(.)\((\d+)\)", lambda m: m[1] * min(int(m[2]), 1_000_000), pic.upper())
    size = len(full)
    if m := re.fullmatch(r"X\(([A-Z][\w-]*)\)", full):  # as many as a named number says
        return P("text of {0} characters", pic[m.start(1):m.end(1)])
    if re.fullmatch(r"[XA9]+", full) and "X" in full or re.fullmatch(r"X+", full):
        return P("one character of text") if size == 1 else P("text of {0} characters", size)
    if re.fullmatch(r"A+", full):
        return P("one letter") if size == 1 else P("{0} letters", size)
    number = re.fullmatch(r"(S?)(9*)(?:V(9*))?", full)
    if number and (number[2] or number[3]):
        whole, after = len(number[2]), len(number[3] or "")
        if not whole:
            text = P("a number with {0} decimals, all after the point", after)
        elif after:
            text = P("a number with {0} digits and {1} decimals", whole, after)
        else:
            text = P("a number with one digit") if whole == 1 else P("a number with {0} digits", whole)
        return P("{0}, which may be negative", text) if number[1] else text
    if re.fullmatch(r"(?:[9Z*$+\-,.B0/V]|CR|DB)+", full):
        return P("a number made ready for reading, laid out as {0}", q(pic))
    if re.fullmatch(r"[XAB0/9]+", full):
        return P("text laid out as {0}", q(pic))
    raise Stuck(pic)


class Cobol:
    def __init__(self, reading, found, free):
        self.r, self.t, self.free = reading, found, free
        self.done = Token("end", "", found[-1].last if found else 1)
        self.i = 0
        self.level = 0
        self.names = {}  # data names in small letters -> True, a condition name -> (item, values)
        self.defined = set()  # condition names met so far
        self.paragraphs = {}  # paragraph and section names -> name as written
        self.sections = {}  # section name -> names of its paragraphs
        self.program = None

    # ---- Looking at words ----
    @property
    def now(self):
        return self.t[self.i] if self.i < len(self.t) else self.done

    def ahead(self, n=1):
        return self.t[self.i + n] if 0 <= self.i + n < len(self.t) else self.done

    def next(self):
        t = self.now
        self.i += 1
        return t

    def at(self, *ups):
        return self.now.up in ups and self.now.kind in ("word", "sign", "period")

    def take(self, *ups):
        if self.at(*ups):
            return self.next()
        return None

    def skip(self, *ups):
        """Words that may stand there without changing the meaning."""
        while self.at(*ups):
            self.i += 1

    def need(self, *ups):
        if not self.at(*ups):
            raise Stuck(self.now.text)
        return self.next()

    def last(self):
        """The line of the word just read."""
        return self.t[max(0, min(self.i, len(self.t)) - 1)].last if self.t else 1

    def cover(self, first):
        self.r.cover(first, self.last())

    def boundary(self):
        """Whether a statement may begin, or end, here."""
        t = self.now
        return t is self.done or t.kind in ("period", "exec", "directive") or t.kind == "word" and t.up in BOUNDARY or t.up in PHRASE_STARTS and self.phrase_ahead() is not None

    def deeper(self):
        self.level += 1
        if self.level > DEEPEST:
            raise Stuck("too deep")

    # ---- Names and values ----
    def word(self):
        if self.now.kind != "word" or self.now.up in BOUNDARY:
            raise Stuck(self.now.text)
        return self.next().text

    def name(self):
        """A data name with everything that says which one is meant: OF, IN, subscripts, a part of it."""
        word = self.word()
        text = REGISTERS.get(word.upper(), word)
        while self.at("OF", "IN") and self.ahead().kind == "word":
            self.i += 1
            text = P("{1} of {0}", self.word(), text)
        while self.at("("):
            text = self.bracket(text)
        return text

    def bracket(self, text):
        """(2), (i j) or (start:length) behind a name."""
        self.need("(")
        self.deeper()
        first = self.sum()
        if self.take(":"):
            length = None if self.at(")") else self.sum()
            text = P("the part of {0} from position {1} on", self.held(text), self.held(first)) if length is None else P("{1} characters of {0} from position {2}", self.held(text), self.held(length), self.held(first))
        else:
            subs = [first]
            while not self.at(")"):
                self.take(",")
                subs.append(self.sum())
            for sub in subs:
                text = P("item {0} of {1}", self.wrap(sub), P("({0})", text) if isinstance(text, Phrase) else text)
        self.need(")")
        self.level -= 1
        return text

    def wrap(self, value):
        """A calculation inside other words keeps to itself."""
        return P("({0})", value) if isinstance(value, Phrase) and value.key in MATHS else value

    def held(self, value):
        """A value made of other values, inside further words: brackets show where it ends."""
        return P("({0})", value) if isinstance(value, Phrase) and value.parts and value.key not in ("({0})", "{1} of {0}", "item {0} of {1}") else value

    def literal(self, t):
        if t.kind == "number":
            return t.text.lstrip("+")
        body = t.text
        prefix = body[: len(body) - len(body.lstrip("XNZBGxnzbg"))]
        quote = body[len(prefix)]
        inner = body[len(prefix) + 1 : -1].replace(quote * 2, quote)
        if prefix.upper() in ("X", "NX"):
            return P("the bytes with the hex code {0}", inner)
        if prefix.upper() in ("B", "BX"):
            return P("the bits {0}", inner)
        return q(inner)

    def operand(self):
        """One value, or several joined with &."""
        value = self.single()
        while self.take("&"):
            value = P("{0} then {1}", value, self.single())
        return value

    def single(self):
        t = self.now
        if t.kind in ("string", "number"):
            self.i += 1
            return self.literal(t)
        if t.up in FIGURATIVE:
            self.i += 1
            return FIGURATIVE[t.up]
        if t.up == "ALL" and (self.ahead().kind == "string" or self.ahead().up in FIGURATIVE):
            self.i += 1
            return P("{0} repeated to fill the space", self.operand())
        if t.up == "FUNCTION":
            self.i += 1
            return self.function()
        # The REPOSITORY paragraph may allow function names without the word FUNCTION.
        if t.up in self.intrinsic and t.up not in self.names and (self.ahead().up == "(" or t.up in ("CURRENT-DATE", "WHEN-COMPILED", "RANDOM")):
            return self.function()
        if t.up in ("LENGTH", "ADDRESS") and self.ahead().up == "OF":
            self.i += 2
            return P("the size of {0}" if t.up == "LENGTH" else "the address of {0}", self.name())
        if t.up in ("DFHRESP", "DFHVALUE") and self.ahead().up == "(":
            self.i += 2
            what = self.word()
            self.need(")")
            return P("the code for the outcome {0}" if t.up == "DFHRESP" else "the code for the setting {0}", what)
        return self.name()

    def function(self):
        name = self.word().upper()
        args = []
        if self.at("(") and not (name in ("CURRENT-DATE", "WHEN-COMPILED") and self.ahead().kind == "number"):
            self.i += 1
            self.deeper()
            while not self.at(")"):
                if name == "TRIM" and args and self.at("LEADING", "TRAILING"):
                    break
                args.append(self.sum())
                self.take(",")
            side = self.take("LEADING", "TRAILING")
            self.need(")")
            self.level -= 1
        else:
            side = None
        args = [self.held(a) for a in args]
        if side:
            value = P("{0} without spaces in front" if side.up == "LEADING" else "{0} without spaces behind", args[0])
        elif (name, len(args)) in FUNCTIONS:
            value = P(FUNCTIONS[name, len(args)], *args)
        elif name in ("MAX", "MIN") and len(args) > 1:
            value = P("the largest of {0}" if name == "MAX" else "the smallest of {0}", listed(args))
        else:
            value = P("the result of calling {0} with {1}", name, listed(args)) if args else P("the result of calling {0}", name)
        while self.at("("):
            value = self.bracket(value)
        return value

    # ---- Arithmetic ----
    def sum(self):
        value = self.product()
        while True:
            if self.at("+", "-"):
                op = self.next().text
                right = self.product()
            elif self.now.kind == "number" and self.now.text[0] in "+-" and self.ahead(-1).kind != "sign":
                # "a -1" is a number on its own in a list, and a subtraction in a calculation.
                op, right = self.now.text[0], self.now.text[1:]
                if not self.calculating:
                    return value
                self.i += 1
            else:
                return value
            value = P(BINARY[op], self.left(value, ("+", "-")), self.wrap(right))

    calculating = False
    in_data = False
    intrinsic = frozenset()
    given = ()  # what whatever runs the program hands over

    def left(self, value, same):
        """The left side of a chain such as a + b + c needs no brackets."""
        return value if isinstance(value, Phrase) and value.key in [BINARY[s] for s in same] else self.wrap(value)

    def product(self):
        value = self.power()
        while self.at("*", "/") or self.now.up in BITS:
            if self.now.up in BITS:
                pattern = BITS[self.next().up]
                value = P(pattern, self.wrap(value), self.wrap(self.power()))
                continue
            op = self.next().text
            value = P(BINARY[op], self.left(value, ("*", "/")), self.wrap(self.power()))
        return value

    def power(self):
        value = self.signed()
        while self.take("**"):
            value = P(BINARY["**"], self.wrap(value), self.wrap(self.signed()))
        return value

    def signed(self):
        if self.at("-", "+"):
            op = self.next().text
            self.deeper()
            value = self.signed()
            self.level -= 1
            return value if op == "+" else P("negative {0}", self.wrap(value))
        if self.take("("):
            self.deeper()
            value = self.sum()
            self.need(")")
            self.level -= 1
            return value
        return self.operand()

    def expression(self):
        kept, self.calculating = self.calculating, True
        try:
            return self.sum()
        finally:
            self.calculating = kept

    # ---- Conditions ----
    def is_condition(self):
        """Whether the bracket here holds a test and not a calculation."""
        depth, j, test = 0, self.i, False
        while j < len(self.t):
            t = self.t[j]
            if t.up == "(":
                depth += 1
            elif t.up == ")":
                depth -= 1
                if not depth:
                    break
            elif t.up in RELATION_WORDS or t.up in CLASSES or t.up in SIGNS or t.up in ("AND", "OR", "ZERO") and t.up != "ZERO":
                test = True
            elif t.kind == "word" and isinstance(self.names.get(t.up), tuple):
                test = True
            elif t.kind == "period":
                return False
            j += 1
        return test

    def condition(self):
        """A test with AND, OR and NOT, also the short forms: a = 1 OR 2, a > b AND < c."""
        state = [None, None]  # the last thing compared and how
        return self.either_of(state)

    def either_of(self, state):
        value = self.both_of(state)
        while self.take("OR"):
            value = P("{0} or {1}", self.grouped(value, "{0} or {1}"), self.grouped(self.both_of(state), None))
        return value

    def both_of(self, state):
        value = self.negated(state)
        while self.take("AND"):
            value = P("{0} and {1}", self.grouped(value, "{0} and {1}"), self.grouped(self.negated(state), None))
        return value

    def grouped(self, value, same):
        if isinstance(value, Phrase) and value.key in ("{0} and {1}", "{0} or {1}") and value.key != same:
            return P("({0})", value)
        return value

    def negated(self, state):
        if self.at("NOT") and self.ahead().up not in RELATION_WORDS - {"NOT", "IS"} | set(CLASSES) | set(SIGNS) | {"ZERO"}:
            self.i += 1
            self.deeper()
            inner = self.negated(state)
            self.level -= 1
            return unary("not", self.grouped(inner, None))
        return self.simple_test(state)

    def relation(self):
        """The comparing sign or words here, as one of the signs of BINARY."""
        start = self.i
        self.skip("IS", "ARE")
        turned = bool(self.take("NOT"))
        if self.at("=", "EQUAL", "EQUALS"):
            self.i += 1
            self.skip("TO")
            op = "=="
        elif self.at("<>"):
            self.i += 1
            op = "!="
        elif self.at("<", ">", "<=", ">="):
            op = self.next().text
        elif self.at("GREATER", "LESS"):
            op = ">" if self.next().up == "GREATER" else "<"
            self.skip("THAN")
            if self.at("OR") and self.ahead().up in ("EQUAL", "="):
                self.i += 2
                self.skip("TO")
                op += "="
        else:
            self.i = start
            return None
        return AGAINST[op] if turned else op

    def simple_test(self, state):
        if self.at("(") and self.is_condition():
            self.i += 1
            self.deeper()
            value = self.either_of(list(state))
            self.need(")")
            self.level -= 1
            state[0] = state[1] = None  # what was compared inside the brackets does not carry on behind them
            return value
        op = self.relation()
        if op:  # a short form: the same thing is compared once more
            if state[0] is None:
                raise Stuck("nothing to compare")
            state[1] = op
            return self.compare(state[0], op, self.expression())
        start = self.i
        value = self.expression()
        first = self.t[start]
        self.skip("IS", "ARE")
        turned = self.at("NOT") and self.ahead().up in set(CLASSES) | set(SIGNS) | {"ZERO"}
        if turned:
            self.i += 1
        if self.now.up in CLASSES:
            state[0] = state[1] = None
            return P(CLASSES[self.next().up][turned], value)
        if self.now.up in SIGNS or self.now.up in ("ZERO", "ZEROS", "ZEROES") and (turned or self.ahead(-1).up in ("IS", "NOT")):
            op = SIGNS.get(self.next().up, "==")
            state[0] = state[1] = None
            return self.compare(value, AGAINST[op] if turned else op, "0")
        op = self.relation()
        if op:
            state[0], state[1] = value, op
            return self.compare(value, op, self.expression())
        named = first.kind == "word" and self.names.get(first.up)
        if isinstance(named, tuple) or state[1] is None and first.up not in FIGURATIVE and first.kind == "word":
            return P("{0} is true", value)
        if state[1] is not None:
            # After "a = 1 OR", a lone name is either one more value or a test of its own. Only what it is decides that.
            if first.kind in ("string", "number") or first.up in FIGURATIVE or named or first.up.startswith("DFH"):  # DFH…: the fixed values CICS offers
                return self.compare(state[0], state[1], value)
        raise Stuck("cannot tell what this test compares")

    def compare(self, a, op, b):
        return P(BINARY[op], self.wrap(a), self.wrap(b))

    # ---- Statements ----
    def statements(self, steps):
        """Statements one after the other, until a period or a word that closes the block around them."""
        while True:
            t = self.now
            if t is self.done or t.kind == "period" or t.kind == "word" and (t.up in ENDERS or t.up in ("ELSE", "WHEN")) or t.up in PHRASE_STARTS and self.phrase_ahead() is not None:
                return
            self.statement(steps)

    def statement(self, steps):
        start, rows, level, t = self.i, len(steps.rows), self.level, self.now
        try:
            if t.kind == "exec":
                self.i += 1
                return self.exec_block(t, steps)
            if t.kind == "directive":
                self.i += 1
                return self.directive(t, steps)
            method = getattr(self, "do_" + t.up.lower().replace("-", "_"), None) if t.kind == "word" and t.up in VERBS else None
            if not method:
                raise Stuck(t.text)
            self.i += 1
            self.deeper()
            method(t.line, steps)
            self.level = level
            if not self.boundary():
                raise Stuck(self.now.text)
            if t.inner == "debug":
                for row in steps.rows[rows:]:
                    row["body"] = self.r.keep(P("Only when the program is built with {0}: {1}", P("debugging switched on"), self.r_phrase(row["body"])))
        except (Stuck, IndexError, AttributeError, KeyError, TypeError, ValueError, RecursionError) as e:
            if not isinstance(e, Stuck):
                self.r.faults.append(f"line {t.line}, cobol: {type(e).__name__}: {e}")
            self.level = level
            del steps.rows[rows:]
            self.i = start + 1
            while not self.boundary() or self.now.up == "ENTRY" and self.ahead(-1).up == "TO":
                self.i += 1
            steps.unknown((t.line, max(t.line, self.last())))

    def r_phrase(self, body):
        """The phrase a row's words were built from."""
        def build(tree):
            return P(tree[0], *map(build, tree[1:])) if isinstance(tree, list) else tree

        return build(self.r.said[body]) if body in self.r.said else body

    def step(self, steps, tag, text, first, last=None):
        steps.add(tag, text, (first, max(first, last or self.last())))

    def nested(self, steps, label, row=None):
        """The statements under a condition, one level deeper."""
        with steps.inside(label):
            before = self.i
            self.statements(steps)
            if before == self.i and row:
                self.r.doubt()
                self.cover(row)

    def close(self, *words):
        """The word that ends a block belongs to it."""
        if self.at(*words):
            line = self.next().line
            self.r.cover(line, line)
            return True
        return False

    def block(self, steps, *closers):
        """The statements of a block. A word left over from a statement that was not understood does not end it."""
        while True:
            self.statements(steps)
            t = self.now
            if t is self.done or t.kind == "period" or t.up in closers or self.i and self.t[self.i - 1].kind == "period":
                return
            line = self.next().line
            self.r.trouble.append(line)
            steps.unknown((line, line))

    def phrase_ahead(self):
        """The words of AT END, NOT INVALID KEY, ON SIZE ERROR … here, without using them up."""
        j, found = self.i, []
        up = lambda k: self.t[k].up if k < len(self.t) else ""
        if up(j) == "NOT":
            found, j = ["NOT"], j + 1
        if up(j) in ("AT", "ON"):
            j += 1
        word = up(j)
        if word in ("END", "OVERFLOW", "EXCEPTION", "DATA"):
            return (*found, word), j + 1
        if word in ("END-OF-PAGE", "EOP"):
            return (*found, "END-OF-PAGE"), j + 1
        if word == "INVALID":
            return (*found, word), j + 1 + (up(j + 1) == "KEY")
        if word == "SIZE" and up(j + 1) == "ERROR":
            return (*found, word), j + 2
        if word == "NO" and up(j + 1) == "DATA":
            return ("DATA",), j + 2
        return None

    def outcomes(self, steps, *enders):
        """What follows a statement only in some cases, and its closing word."""
        while True:
            found = self.phrase_ahead() if self.now.up in PHRASE_STARTS else None
            if not found or found[0] not in CONDITIONS:
                break
            first = self.now.line
            self.i = found[1]
            label = P(CONDITIONS[found[0]])
            self.step(steps, "Check", label, first)
            self.nested(steps, label)
        self.close(*enders)

    def targets(self):
        """Names one after the other, each may be marked ROUNDED."""
        found, rounded = [self.name()], []
        while True:
            if self.take("ROUNDED"):
                rounded.append(found[-1])
                if self.take("MODE"):
                    self.skip("IS")
                    self.word()
                continue
            self.take(",")
            if self.now.kind != "word" or self.now.up in BOUNDARY or self.now.up in PHRASE_STARTS or self.now.up == "REMAINDER":
                return found, rounded
            found.append(self.name())

    def values(self, *stop):
        """Values one after the other."""
        found = [self.operand()]
        while True:
            self.take(",")
            if self.now is self.done or self.now.kind in ("period", "exec", "directive") or self.now.up in BOUNDARY or self.now.up in stop or self.now.kind == "sign" or self.now.up in PHRASE_STARTS:
                return found
            found.append(self.operand())

    def result(self, steps, first, words, rounded):
        if rounded:
            words = P("{0}, rounding the result", words)
        self.step(steps, "Action", words, first)

    def giving(self, steps, first, value, tail=None):
        targets, rounded = self.targets()
        words = P("Set {0} to {1}", listed(targets), value)
        if self.take("REMAINDER"):
            rest = self.name()
            self.result(steps, first, words, rounded)
            return self.step(steps, "Action", P("Set {0} to what is left over from that division", rest), first)
        self.result(steps, first, words, rounded)

    def do_add(self, first, steps):
        if self.take("CORRESPONDING", "CORR"):
            a = self.name()
            self.need("TO")
            targets, rounded = self.targets()
            self.result(steps, first, P("Add every field of {0} to the field of the same name in {1}", a, listed(targets)), rounded)
        else:
            values = self.values("TO", "GIVING")
            to = self.take("TO")
            extra = self.values("GIVING") if to and self.giving_ahead() else []
            if self.take("GIVING"):
                value = values[0]
                for v in values[1:] + extra:
                    value = P(BINARY["+"], self.left(value, ("+",)), self.wrap(v))
                self.giving(steps, first, value)
            elif to:
                targets, rounded = self.targets()
                self.result(steps, first, P("Add {1} to {0}", listed(targets), listed(values)), rounded)
            else:
                raise Stuck("add")
        self.outcomes(steps, "END-ADD")

    def giving_ahead(self):
        """Whether GIVING follows in this statement."""
        for t in self.t[self.i : self.i + 40]:
            if t.kind in ("period", "exec") or t.up in BOUNDARY:
                return False
            if t.up == "GIVING":
                return True
        return False

    def do_subtract(self, first, steps):
        if self.take("CORRESPONDING", "CORR"):
            a = self.name()
            self.need("FROM")
            targets, rounded = self.targets()
            self.result(steps, first, P("Subtract every field of {0} from the field of the same name in {1}", a, listed(targets)), rounded)
        else:
            values = self.values("FROM")
            self.need("FROM")
            if self.giving_ahead():
                value = self.operand()
                for v in values:
                    value = P(BINARY["-"], self.left(value, ("-",)), self.wrap(v))
                self.need("GIVING")
                self.giving(steps, first, value)
            else:
                targets, rounded = self.targets()
                self.result(steps, first, P("Subtract {1} from {0}", listed(targets), listed(values)), rounded)
        self.outcomes(steps, "END-SUBTRACT")

    def do_multiply(self, first, steps):
        a = self.operand()
        self.need("BY")
        if self.giving_ahead():
            b = self.operand()
            self.need("GIVING")
            self.giving(steps, first, P(BINARY["*"], a, b))
        else:
            targets, rounded = self.targets()
            self.result(steps, first, P("Multiply {0} by {1}", listed(targets), a), rounded)
        self.outcomes(steps, "END-MULTIPLY")

    def do_divide(self, first, steps):
        a = self.operand()
        if self.take("INTO"):
            if self.giving_ahead():
                b = self.operand()
                self.need("GIVING")
                self.giving(steps, first, P(BINARY["/"], b, a))
            else:
                targets, rounded = self.targets()
                self.result(steps, first, P("Divide {0} by {1}", listed(targets), a), rounded)
        else:
            self.need("BY")
            b = self.operand()
            self.need("GIVING")
            self.giving(steps, first, P(BINARY["/"], a, b))
        self.outcomes(steps, "END-DIVIDE")

    def do_compute(self, first, steps):
        targets, rounded = [], False
        while not self.at("=", "EQUAL"):
            targets.append(self.name())
            rounded |= bool(self.take("ROUNDED"))
            if self.take("MODE"):
                self.skip("IS")
                self.word()
        self.i += 1
        if not targets:
            raise Stuck("compute")
        value = self.expression()
        self.result(steps, first, P("Set {0} to {1}", listed(targets), value), rounded)
        self.outcomes(steps, "END-COMPUTE")

    def do_move(self, first, steps):
        if self.take("CORRESPONDING", "CORR"):
            a = self.name()
            self.need("TO")
            targets, _ = self.targets()
            return self.step(steps, "Action", P("Copy every field of {0} into the field of the same name in {1}", a, listed(targets)), first)
        value = self.operand()
        self.need("TO")
        targets, _ = self.targets()
        self.step(steps, "Action", P("Set {0} to {1}", listed(targets), value), first)

    def do_initialize(self, first, steps):
        targets = self.values("REPLACING", "WITH", "ALL", "THEN", "TO")
        if self.at("WITH", "ALL", "TO"):
            raise Stuck("initialize")
        if not self.take("REPLACING"):
            return self.step(steps, "Action", P("Reset {0} to blanks and zeros", listed(targets)), first)
        found = []
        while self.now.up in FIELD_KINDS:
            words = FIELD_KINDS[self.next().up]
            self.skip("DATA")
            self.need("BY")
            found.append(P(words, listed(targets), self.operand()))
        if not found:
            raise Stuck("initialize")
        for words in found:
            self.step(steps, "Action", words, first)

    def do_set(self, first, steps):
        targets = []
        if self.at("ADDRESS") and self.ahead().up == "OF":
            self.i += 2
            item = self.name()
            self.need("TO")
            where = self.operand()
            return self.step(steps, "Action", P("Let {0} stand for the memory at {1}", item, where), first)
        while not self.at("TO", "UP", "DOWN"):
            targets.append(self.operand())
            if len(targets) > 30:
                raise Stuck("set")
        if not targets:
            raise Stuck("set")
        if self.take("TO"):
            if self.take("ENTRY"):
                return self.step(steps, "Action", P("Set {0} to {1}", listed(targets), P("the address of the program {0}", self.operand())), first)
            if self.take("TRUE", "FALSE"):
                truth = self.ahead(-1).up
                for target in targets:
                    named = isinstance(target, str) and self.names.get(target.upper())
                    if truth == "TRUE" and isinstance(named, tuple) and named[0]:
                        self.step(steps, "Action", P("Make {0} true by setting {1} to {2}", target, named[0], named[1]), first)
                    else:
                        self.step(steps, "Action", P("Set {0} to {1}", target, P("true" if truth == "TRUE" else "false")), first)
                return
            if self.at("ON", "OFF"):
                return self.step(steps, "Action", P("Switch {0} on" if self.next().up == "ON" else "Switch {0} off", listed(targets)), first)
            value = self.expression()
            return self.step(steps, "Action", P("Set {0} to {1}", listed(targets), value), first)
        word = self.next().up
        self.need("BY")
        value = self.operand()
        self.step(steps, "Action", P("Add {1} to {0}" if word == "UP" else "Subtract {1} from {0}", listed(targets), value), first)

    def screen(self, words):
        """Where on the screen, and how: AT 0201, LINE n COLUMN n, WITH …"""
        while True:
            if self.take("AT"):
                if self.now.kind == "number" and len(self.now.text) in (4, 6) and self.now.text.isdecimal():
                    at = self.next().text
                    half = len(at) // 2
                    words = P("{0}, at row {1}, column {2}", words, str(int(at[:half])), str(int(at[half:])))
                elif not self.at("LINE", "COLUMN", "COL"):
                    words = P("{0}, at the screen position {1}", words, self.operand())
            elif self.at("LINE", "COLUMN", "COL"):
                what = self.next().up
                self.skip("NUMBER", "IS")
                words = P("{0}, on row {1}" if what == "LINE" else "{0}, in column {1}", words, self.expression())
            elif self.at("WITH") and self.ahead().up == "NO" or self.at("NO") and self.ahead().up == "ADVANCING":
                self.skip("WITH", "NO", "ADVANCING")
                words = P("{0}, staying on the same line", words)
            elif self.take("WITH") or self.now.up in SCREEN_OPTIONS:
                if self.now.up not in SCREEN_OPTIONS:
                    raise Stuck(self.now.text)
                pattern = SCREEN_OPTIONS[self.next().up]
                if "{1}" in pattern:
                    self.skip("IS")
                    words = P(pattern, words, self.operand())
                else:
                    words = P(pattern, words)
            else:
                return words

    def do_allocate(self, first, steps):
        size = item = None
        value = self.expression()
        if self.take("CHARACTERS"):
            size = value
        else:
            item = value
        zeroed = self.take("INITIALIZED")
        if zeroed and self.take("TO"):
            raise Stuck("allocate")
        pointer = self.name() if self.take("RETURNING") else None
        words = P("Reserve {0} bytes of new memory", size) if item is None else P("Reserve new memory for {0}", item)
        if zeroed:
            words = P("{0}, filled with starting values", words)
        if pointer is not None:
            words = P("{0}, and set {1} to its address", words, pointer)
        self.step(steps, "Action", words, first)

    def do_free(self, first, steps):
        self.step(steps, "Action", P("Give back the memory of {0}", listed(self.values())), first)

    def do_display(self, first, steps):
        stop = ("UPON", "WITH", "NO", "END-DISPLAY", "AT", "LINE", "COLUMN", "COL", *SCREEN_OPTIONS)
        values = self.values(*stop)
        upon = None
        text = values[0]
        for v in values[1:]:
            text = P("{0} then {1}", text, v)
        words = self.screen(P("Print {0}", text))
        # Several things may be placed one after the other in one DISPLAY.
        more = []
        while not self.boundary() and not self.at("UPON"):
            more.append(self.screen(P("Print {0}", self.operand())))
        if self.take("UPON"):
            upon = self.word()
        words = self.screen(words) if not more else words
        if upon:
            words = P("{0}, sending it to {1}", words, upon)
        for w in [words, *more]:
            self.step(steps, "Action", w, first)
        self.outcomes(steps, "END-DISPLAY")

    def do_accept(self, first, steps):
        if self.take("OMITTED"):
            words = self.screen(P("Wait until Enter is pressed, and keep nothing of what was typed"))
            self.step(steps, "Action", words, first)
            return self.outcomes(steps, "END-ACCEPT")
        target = self.name()
        words = P("Read a line that is typed in into {0}", target)
        if self.take("FROM"):
            source = self.word().upper()
            form = self.take("YYYYMMDD", "YYYYDDD")
            key = (source, form.up) if form else (source,)
            if key in ACCEPTED:
                words = P(ACCEPTED[key], target)
            elif source == "ENVIRONMENT":
                words = P("Set {0} to {1}", target, P("the system setting {0}", self.operand()))
            elif source in ("CONSOLE", "SYSIN"):
                words = P("Read a line that is typed in into {0}", target)
            else:
                raise Stuck(source)
        words = self.screen(words)
        self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-ACCEPT")

    def do_continue(self, first, steps):
        self.step(steps, "Prepare", P("Do nothing here"), first)

    def do_next(self, first, steps):
        self.need("SENTENCE")
        self.step(steps, "Exit", P("Jump to just after the next period"), first)

    def do_exit(self, first, steps):
        if self.take("PROGRAM"):
            # In a program that nothing hands data to, this may be the main program, where it does nothing.
            if not self.given:
                return self.step(steps, "Prepare", P("If another program ran this one, go back to it"), first)
            words = P("Leave this program and go back to the one that ran it")
        elif self.take("PARAGRAPH"):
            words = P("Leave this part early")
        elif self.take("SECTION"):
            words = P("Leave this section early")
        elif self.take("PERFORM"):
            words = P("Skip to the next loop round") if self.take("CYCLE") else P("Leave the loop")
        elif self.take("FUNCTION"):
            words = P("Leave this function")
        else:
            return self.step(steps, "Prepare", P("Do nothing here"), first)
        self.step(steps, "Exit", words, first)

    def do_goback(self, first, steps):
        words = P("Leave this program and go back to whatever ran it")
        if self.take("GIVING", "RETURNING"):
            words = P("Leave this program and go back to whatever ran it, giving {0}", self.operand())
        self.step(steps, "Return", words, first)

    def do_stop(self, first, steps):
        if self.take("RUN"):
            words = P("Stop the program")
            if self.take("RETURNING", "GIVING"):
                words = P("Stop the program with the code {0}", self.operand())
            elif self.take("WITH"):
                raise Stuck("stop")
        else:
            words = P("Show {0} and wait for the operator", self.operand())
        self.step(steps, "Exit", words, first)

    def procedure(self):
        """The name of a paragraph or section, as it is meant by PERFORM and GO TO."""
        if self.now.kind not in ("word", "number") or self.now.up in BOUNDARY:
            raise Stuck(self.now.text)
        t = self.next()
        name = self.paragraphs.get(t.up, t.text)
        if self.at("OF", "IN"):
            self.i += 1
            return name, P("{1} of {0}", self.procedure()[0], name)
        return name, name

    def call_part(self, name, line):
        self.calls.append(dict(name=name, line=line, usr=None, wanted=[name], args=0))

    def do_go(self, first, steps):
        self.skip("TO")
        if self.boundary():
            raise Stuck("go")
        names = []
        while not self.boundary() and not self.at("DEPENDING"):
            line = self.now.line
            name, shown = self.procedure()
            self.call_part(name, line)
            names.append(shown)
            self.take(",")
        if self.take("DEPENDING"):
            self.skip("ON")
            value = self.name()
            return self.step(steps, "Exit", P("Continue at one of the parts {0}: the first if {1} is 1, the second if it is 2, and so on", listed(names), value), first)
        if len(names) != 1:
            raise Stuck("go")
        self.step(steps, "Exit", P("Continue at the part called {0}", names[0]), first)

    def do_alter(self, first, steps):
        name = self.procedure()[1]
        self.need("TO")
        self.skip("PROCEED")
        self.skip("TO")
        self.step(steps, "Action", P("Change the jump in the part {0} so that it goes to {1}", name, self.procedure()[1]), first)

    def do_if(self, first, steps):
        self.branch(first, steps, False)

    def branch(self, first, steps, otherwise):
        start = self.i
        try:
            test = self.condition()
        except Stuck:
            self.i = start
            while not self.boundary():
                self.i += 1
            steps.unknown((first, max(first, self.last())))
            test = None
        self.take("THEN")
        if test is None:
            label = P("When the condition above holds")
        else:
            label = P("Otherwise, if {0}", test) if otherwise else P("If {0}", test)
            steps.add("Else" if otherwise else "Check", label, (first, max(first, self.last())), test=otherwise)
        self.body(steps, label, first)
        if self.at("ELSE"):
            line = self.next().line
            if self.now.up == "IF" and self.lone_if():
                self.i += 1
                self.deeper()
                self.branch(line, steps, True)
                return self.close("END-IF")  # the word that ends the outer one
            label = P("Otherwise")
            self.step(steps, "Else", label, line, line)
            self.body(steps, label, line)
        self.close("END-IF")

    def body(self, steps, label, line):
        with steps.inside(label):
            if self.at("NEXT", "CONTINUE") or not (self.at("ELSE", "END-IF") or self.now.kind == "period" or self.now is self.done):
                self.statements(steps)
            else:
                self.r.doubt()
                steps.unknown((line, line))

    def lone_if(self):
        """Whether the IF after ELSE is all there is in that ELSE: then it reads as "Otherwise, if"."""
        depth, j = 0, self.i
        while j < len(self.t):
            t = self.t[j]
            if t.kind == "period":
                return True
            if t.up == "IF" and t.kind == "word":
                depth += 1
            elif t.up == "END-IF":
                depth -= 1
                if not depth:
                    after = self.t[j + 1] if j + 1 < len(self.t) else self.done
                    return after is self.done or after.kind == "period" or after.up == "END-IF"
            j += 1
        return True

    def do_evaluate(self, first, steps):
        def subject():
            if self.take("TRUE"):
                return True
            if self.take("FALSE"):
                return False
            if self.at("(") and self.is_condition():
                return ("test", self.condition())
            start = self.i
            value = self.expression()
            if self.relation() or self.at("AND", "OR") or self.now.up in CLASSES or self.at("IS", "NOT"):
                self.i = start
                return ("test", self.condition())
            return value

        subjects = [subject()]
        while self.take("ALSO"):
            subjects.append(subject())
        if all(s is True for s in subjects):
            label = P("Choose the first case below that is true")
        else:
            shown = [P("true") if s is True else P("false") if s is False else s[1] if isinstance(s, tuple) else s for s in subjects]
            label = P("Choose a case using {0}", listed(shown))
        steps.add("Branch", label, (first, max(first, self.last())))
        waiting, line = [], None
        with steps.inside():
            while self.at("WHEN"):
                at = self.next().line
                line = line or at
                if self.take("OTHER"):
                    waiting.append(None)
                else:
                    start = self.i
                    try:
                        waiting.append(self.case(subjects))
                        if not self.boundary() and self.now.kind not in ("word", "exec"):
                            raise Stuck(self.now.text)
                    except Stuck:  # only this case is not understood; its steps still are
                        self.i = start
                        while not self.boundary():
                            self.i += 1
                        steps.unknown((at, max(at, self.last())))
                        waiting.append(False)
                if self.at("WHEN"):
                    continue
                tests = [w for w in waiting if w is not None and w is not False]
                if False in waiting:
                    text = P("When the condition above holds")
                elif None in waiting:
                    text = P("If no case matches")
                else:
                    text = tests[0]
                    for more in tests[1:]:
                        text = P("{0} or {1}", text, more)
                    text = P("Case {0}", text)
                self.step(steps, "Case", text, line)
                waiting, line = [], None
                with steps.inside(text):
                    if self.at("END-EVALUATE") or self.now.kind == "period" or self.now is self.done:
                        self.step(steps, "Prepare", P("Do nothing here"), self.ahead(-1).line)
                    else:
                        self.block(steps, "WHEN", "END-EVALUATE")
        self.close("END-EVALUATE")

    def case(self, subjects):
        """What stands after one WHEN, said for each of the values the choice is about."""
        found = []
        for i, s in enumerate(subjects):
            if i:
                self.need("ALSO")
            if self.take("ANY"):
                continue
            if isinstance(s, bool):
                if self.at("TRUE", "FALSE"):
                    raise Stuck("when true")
                test = self.condition()
                found.append(test if s else unary("not", self.grouped(test, None)))
            elif isinstance(s, tuple):
                if not self.at("TRUE", "FALSE"):
                    raise Stuck("when")
                found.append(s[1] if self.next().up == "TRUE" else unary("not", self.grouped(s[1], None)))
            else:
                op = self.relation()
                if op:  # WHEN < 0
                    found.append(self.compare(s, op, self.expression()))
                    continue
                turned = bool(self.take("NOT"))
                value = self.expression()
                if self.take("THRU", "THROUGH"):
                    words = P("{0} is not from {1} to {2}" if turned else "{0} is from {1} to {2}", s, value, self.expression())
                else:
                    words = P(BINARY["!=" if turned else "=="], self.wrap(s), value)
                found.append(words)
        if not found:
            return P("anything")
        text = found[0]
        for more in found[1:]:
            text = P("{0} and {1}", self.grouped(text, "{0} and {1}"), self.grouped(more, None))
        return text

    def do_perform(self, first, steps):
        name = shown = through = None
        t, after = self.now, self.ahead()
        inline = t.up in VERBS or t.kind == "exec" or t.up in ("UNTIL", "VARYING", "WITH", "TEST", "END-PERFORM", "FOREVER") or after.up == "TIMES"
        if not inline:
            name, shown = self.procedure()
            self.call_part(name, t.line)
            if self.take("THRU", "THROUGH"):
                line = self.now.line
                through, last = self.procedure()
                self.call_part(through, line)
        if through:
            self.ranges.append((name, through))
        elif name:
            self.alone.add(name)
        if name:
            run = P("Run the parts from {0} to {1}", shown, last) if through else P("Run the section {0}" if name.upper() in self.sections else "Run the part {0}", shown)
        loops, test_after = [], False
        self.skip("WITH")
        if self.take("TEST"):
            test_after = self.next().up == "AFTER"
        if self.take("FOREVER"):
            loops.append(P("Repeat forever"))
        elif self.take("VARYING"):
            while True:
                index = self.name()
                self.need("FROM")
                start = self.expression()
                self.need("BY")
                by = self.expression()
                self.need("UNTIL")
                until = self.condition()
                loops.append(P("Count with {0} from {1} in steps of {2}, until {3}", index, self.wrap(start), self.wrap(by), until))
                if not self.take("AFTER"):
                    break
            if test_after:
                loops = [P("{0}, testing only after each round", loop) for loop in loops]
        elif self.take("UNTIL"):
            if self.take("EXIT"):
                loops.append(P("Repeat forever"))
            else:
                test = self.condition()
                loops.append(P("Do the following, then repeat until {0}" if test_after else "Repeat until {0}", test))
        elif self.ahead().up == "TIMES" and self.now.kind in ("number", "word"):
            count = self.operand()
            self.i += 1
            loops.append(P("Repeat {0} times", count))
        if not loops and not name:
            # PERFORM … END-PERFORM with nothing to repeat: the statements simply run once.
            loops.append(P("Do the following once"))
        header = max(first, self.last())

        def wrap(k):
            if k < len(loops):
                steps.add("Loop", loops[k], (first, header))
                with steps.inside(loops[k]):
                    wrap(k + 1)
            elif name:
                self.step(steps, "Action", run, first, header)
            else:
                self.block(steps, "END-PERFORM")
                if not self.close("END-PERFORM"):
                    steps.unknown((first, first))

        wrap(0)

    def do_call(self, first, steps):
        t = self.now
        if t.kind == "string":
            self.i += 1
            target = t.text[1:-1] if t.text[0] in "\"'" else None
            if target is None:
                raise Stuck(t.text)
            words = P("Run the program {0}", q(target))
            self.calls.append(dict(name=target, line=t.line, usr=None, wanted=[target], args=0))
        else:
            words = P("Run the program named in {0}", self.name())
        given, how = [], None
        if self.take("USING"):
            while not self.boundary() and not self.at("RETURNING", "GIVING"):
                if self.at("BY") or self.at("REFERENCE", "CONTENT", "VALUE"):
                    self.skip("BY")
                    how = self.need("REFERENCE", "CONTENT", "VALUE").up
                    continue
                if self.take("OMITTED"):
                    given.append(P("nothing (null)"))
                else:
                    value = self.operand()
                    given.append(P("a copy of {0}", value) if how in ("CONTENT", "VALUE") else value)
                self.take(",")
            args = few(given, 12)
            words = P("Run the program {0} with {1}", words.parts[0], args) if words.key == "Run the program {0}" else P("Run the program named in {0}, with {1}", words.parts[0], args)
        if self.take("RETURNING", "GIVING"):
            words = P("{0}, and set {1} to what it gives back", words, self.name())
        self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-CALL")

    def do_cancel(self, first, steps):
        values = self.values()
        self.step(steps, "Action", P("Unload the program {0}, so that it starts afresh next time", listed(values)), first)

    def do_entry(self, first, steps):
        name = self.operand()
        given = []
        if self.take("USING"):
            while not self.boundary():
                self.skip("BY", "REFERENCE", "VALUE", "CONTENT")
                given.append(self.name())
        words = P("Another place where the program can be started from outside, called {0}", name)
        self.step(steps, "Prepare", P("{0}, which is handed {1}", words, listed(given)) if given else words, first)

    def do_open(self, first, steps):
        found = []
        while self.now.up in OPEN_MODES:
            mode = self.next().up
            self.skip("SHARING", "WITH", "ALL", "OTHER", "LOCK", "REVERSED")
            files = []
            while self.now.kind == "word" and self.now.up not in OPEN_MODES and not self.boundary():
                files.append(self.word())
                self.skip("WITH", "NO", "REWIND", "LOCK")
                self.take(",")
            if not files:
                raise Stuck("open")
            found.append(P(OPEN_MODES[mode], P("the file {0}", listed(files))))
        if not found:
            raise Stuck("open")
        for words in found:
            self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-OPEN")

    def do_close(self, first, steps):
        files = []
        while not self.boundary():
            files.append(self.word())
            self.skip("WITH", "LOCK", "NO", "REWIND", "REEL", "UNIT")
            self.take(",")
        self.step(steps, "Action", P("Close {0}", P("the file {0}", listed(files))), first)

    def do_read(self, first, steps):
        file = P("the file {0}", self.word())
        which = self.take("NEXT", "PREVIOUS")
        self.skip("RECORD")
        lock = None
        into = key = None
        while True:
            if self.take("INTO"):
                into = self.name()
            elif self.take("KEY"):
                self.skip("IS")
                key = self.name()
            elif self.at("WITH") and self.ahead().up in ("NO", "LOCK", "KEPT"):
                self.i += 1
                lock = self.take("NO") is None
                self.skip("KEPT", "LOCK")
            else:
                break
        if which:
            words = P("Read the next record of {0}" if which.up == "NEXT" else "Read the previous record of {0}", file)
        else:
            words = P("Read a record of {0}", file)
        if key:
            words = P("{0}, looked up by {1}", words, key)
        if into:
            words = P("{0}, and copy it into {1}", words, into)
        if lock is not None:
            words = P("{0}, holding the record for this program" if lock else "{0}, without holding the record", words)
        self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-READ")

    def do_write(self, first, steps):
        record = self.name()
        source = self.operand() if self.take("FROM") else None
        words = P("Copy {0} into {1}, then write it as a new record", source, record) if source is not None else P("Write {0} as a new record", record)
        if self.at("BEFORE", "AFTER"):
            before = self.next().up == "BEFORE"
            self.skip("ADVANCING")
            if self.take("PAGE"):
                words = P("{0}, then start a new page" if before else "{0}, at the top of a new page", words)
            else:
                lines = self.operand()
                self.skip("LINE", "LINES")
                words = P("{0}, then move down {1} lines" if before else "{0}, after moving down {1} lines", words, lines)
        self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-WRITE")

    def do_rewrite(self, first, steps):
        record = self.name()
        source = self.operand() if self.take("FROM") else None
        words = P("Copy {0} into {1}, then save it over the old record", source, record) if source is not None else P("Save {0} over the old record", record)
        self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-REWRITE")

    def do_delete(self, first, steps):
        file = self.word()
        self.skip("RECORD")
        self.step(steps, "Action", P("Delete the current record of {0}", P("the file {0}", file)), first)
        self.outcomes(steps, "END-DELETE")

    def do_start(self, first, steps):
        file = P("the file {0}", self.word())
        words = P("Move to a starting place in {0}", file)
        if self.take("FIRST"):
            words = P("Move to the first record of {0}", file)
        elif self.take("LAST"):
            words = P("Move to the last record of {0}", file)
        elif self.take("KEY"):
            self.skip("IS")
            op = self.relation()
            if not op:
                raise Stuck("start")
            words = P("Move to the first record of {0} where {1}", file, self.compare(P("the key"), op, self.name()))
        self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-START")

    def do_return(self, first, steps):
        file = self.word()
        self.skip("RECORD")
        into = self.name() if self.take("INTO") else None
        words = P("Take the next sorted record from {0}", file)
        self.step(steps, "Action", P("{0}, and copy it into {1}", words, into) if into else words, first)
        self.outcomes(steps, "END-RETURN")

    def do_release(self, first, steps):
        record = self.name()
        source = self.operand() if self.take("FROM") else None
        words = P("Copy {0} into {1}, then hand it to the sort", source, record) if source is not None else P("Hand {0} to the sort", record)
        self.step(steps, "Action", words, first)

    def do_sort(self, first, steps, merge=False):
        what = self.name()
        keys = []
        while self.at("ON", "ASCENDING", "DESCENDING"):
            self.skip("ON")
            down = self.need("ASCENDING", "DESCENDING").up == "DESCENDING"
            self.skip("KEY", "IS")
            found = []
            while self.now.kind == "word" and not self.at("ON", "ASCENDING", "DESCENDING", "WITH", "DUPLICATES", "COLLATING", "SEQUENCE", "USING", "INPUT", "GIVING", "OUTPUT") and not self.boundary():
                found.append(self.name())
                self.take(",")
            keys += [P("{0} from high to low", k) if down else k for k in found]
        self.skip("WITH", "DUPLICATES", "IN", "ORDER")
        if self.at("COLLATING", "SEQUENCE"):
            raise Stuck("collating")
        words = P("Sort {0} by {1}", what, listed(keys)) if keys else P("Sort {0}", what)
        self.step(steps, "Action", words, first)
        while True:
            line = self.now.line
            if self.take("USING", "GIVING"):
                using = self.ahead(-1).up == "USING"
                files = []
                while self.now.kind == "word" and not self.at("GIVING", "OUTPUT", "INPUT") and not self.boundary():
                    files.append(self.word())
                    self.take(",")
                self.step(steps, "Action", P("Take the records to sort from {0}" if using else "Write the sorted records to {0}", P("the file {0}", listed(files))), line)
            elif self.at("INPUT", "OUTPUT"):
                into = self.next().up == "INPUT"
                self.need("PROCEDURE")
                self.skip("IS")
                name, shown = self.procedure()
                self.call_part(name, line)
                if self.take("THRU", "THROUGH"):
                    other, last = self.procedure()
                    self.call_part(other, line)
                    run = P("Run the parts from {0} to {1}", shown, last)
                else:
                    run = P("Run the part {0}", shown)
                self.step(steps, "Action", P("{0}, to hand the records to the sort" if into else "{0}, to receive the sorted records", run), line)
            else:
                break

    do_merge = do_sort

    def do_search(self, first, steps):
        sorted_ = bool(self.take("ALL"))
        table = self.name()
        index = self.name() if self.take("VARYING") else None
        words = P("Look up in the sorted list {0} the item that fits below" if sorted_ else "Go through the list {0} item by item, until a case below fits", table)
        if index:
            words = P("{0}, counting along in {1}", words, index)
        steps.add("Loop", words, (first, max(first, self.last())))
        with steps.inside(words):
            if self.at("AT", "END"):
                line = self.now.line
                self.skip("AT")
                self.need("END")
                label = P("If nothing is found")
                self.step(steps, "Check", label, line)
                self.nested(steps, label, line)
            while self.at("WHEN"):
                line = self.next().line
                label = P("Case {0}", self.condition())
                self.step(steps, "Case", label, line)
                self.nested(steps, label, line)
        self.close("END-SEARCH")

    def do_string(self, first, steps):
        pieces = []
        while not self.at("INTO"):
            group = [self.operand()]
            self.take(",")
            while not self.at("DELIMITED", "INTO") and len(group) < 200:
                group.append(self.operand())
                self.take(",")
            if self.take("DELIMITED"):
                self.skip("BY")
                if not self.take("SIZE"):
                    mark = self.mark()
                    group = [P("{0} up to the first space", closed(g)) if mark == "a space" else P("{0} up to the first {1}", closed(g), mark) for g in group]
            pieces += group
        self.need("INTO")
        target = self.name()
        if len(pieces) > 1:
            pieces = [P("({0})", p) if isinstance(p, Phrase) and p.key.startswith("{0} up to") else p for p in pieces]
        words = P("Write into {0}, one after the other: {1}", target, few(pieces, 12))
        if self.at("WITH", "POINTER"):
            self.skip("WITH")
            self.need("POINTER")
            words = P("{0}, starting at the position in {1}, which moves along", words, self.name())
        self.step(steps, "Action", words, first)
        self.outcomes(steps, "END-STRING")

    def do_unstring(self, first, steps):
        source = self.operand()
        marks = []
        if self.take("DELIMITED"):
            self.skip("BY")
            while True:
                every = self.take("ALL")
                mark = self.mark()
                marks.append(P("each run of {0}", mark) if every else mark)
                if not self.take("OR"):
                    break
        self.need("INTO")
        targets, extra = [], []
        while self.now.kind == "word" and not self.at("WITH", "POINTER", "TALLYING") and not self.boundary():
            targets.append(self.name())
            if self.take("DELIMITER"):
                self.skip("IN")
                extra.append(P("Note in {0} what ended that part", self.name()))
            if self.take("COUNT"):
                self.skip("IN")
                extra.append(P("Note in {0} how long that part is", self.name()))
            self.take(",")
        if not targets:
            raise Stuck("unstring")
        words = P("Split {0} at {1}, putting the parts into {2}", source, self.either(marks), listed(targets)) if marks else P("Split {0} by size, putting the parts into {1}", source, listed(targets))
        if self.at("WITH", "POINTER"):
            self.skip("WITH")
            self.need("POINTER")
            words = P("{0}, starting at the position in {1}, which moves along", words, self.name())
        if self.take("TALLYING"):
            self.skip("IN")
            extra.append(P("Add to {0} the number of parts filled", self.name()))
        self.step(steps, "Action", words, first)
        for more in extra:
            self.step(steps, "Action", more, first)
        self.outcomes(steps, "END-UNSTRING")

    def either(self, parts):
        text = parts[0]
        for p in parts[1:]:
            text = P("{0} or {1}", text, p)
        return text

    def mark(self):
        """A value looked for in a text: there SPACE is one space, not a field full of them."""
        if self.now.up in ("SPACE", "SPACES"):
            self.i += 1
            return P("a space")
        return self.operand()

    def limits(self, words):
        """BEFORE/AFTER INITIAL x: only a part of the text is looked at."""
        while self.at("BEFORE", "AFTER"):
            before = self.next().up == "BEFORE"
            self.skip("INITIAL")
            words = P("{0}, only before the first {1}" if before else "{0}, only after the first {1}", words, self.mark())
        return words

    def do_inspect(self, first, steps):
        text = self.name()
        done = False
        while self.at("TALLYING", "REPLACING", "CONVERTING"):
            done = True
            verb = self.next().up
            if verb == "CONVERTING":
                old = self.operand()
                self.need("TO")
                words = P("In {0}, change each character found in {1} into the one at the same place in {2}", text, old, self.operand())
                self.step(steps, "Action", self.limits(words), first)
                continue
            count, mode = None, None
            while not self.boundary() and not self.at("REPLACING", "TALLYING", "CONVERTING"):
                if verb == "TALLYING" and not self.at("CHARACTERS", "ALL", "LEADING", "TRAILING"):
                    start = self.i
                    found = self.name()
                    if self.take("FOR"):
                        count = found
                        continue
                    self.i = start
                if self.take("CHARACTERS"):
                    if verb == "TALLYING":
                        words = P("Add to {0} the number of characters in {1}", count, text)
                    else:
                        self.need("BY")
                        words = P("In {0}, replace every character with {1}", text, self.operand())
                    self.step(steps, "Action", self.limits(words), first)
                    continue
                if self.at("ALL", "LEADING", "FIRST", "TRAILING"):
                    mode = self.next().up
                if not mode:
                    raise Stuck("inspect")
                what = self.mark()
                if verb == "TALLYING":
                    words = {"ALL": "Add to {0} how often {1} occurs in {2}", "LEADING": "Add to {0} how often {1} is repeated at the start of {2}",
                             "TRAILING": "Add to {0} how often {1} is repeated at the end of {2}"}[mode]
                    words = P(words, count, what, text)
                else:
                    self.need("BY")
                    words = {"ALL": "In {0}, replace every {1} with {2}", "LEADING": "In {0}, replace each {1} at the start with {2}", "FIRST": "In {0}, replace the first {1} with {2}",
                             "TRAILING": "In {0}, replace each {1} at the end with {2}"}[mode]
                    words = P(words, text, what, self.mark())
                self.step(steps, "Action", self.limits(words), first)
                self.take(",")
        if not done:
            raise Stuck("inspect")

    def do_initiate(self, first, steps):
        self.step(steps, "Action", P("Start the report {0}", listed(self.values())), first)

    def do_generate(self, first, steps):
        self.step(steps, "Action", P("Add to the report: {0}", self.name()), first)

    def do_terminate(self, first, steps):
        self.step(steps, "Action", P("Finish the report {0}", listed(self.values())), first)

    def do_copy(self, first, steps):
        t = self.next()
        if t.kind not in ("word", "string"):
            raise Stuck(t.text)
        name = t.text if t.kind == "word" else t.text[1:-1]
        words = P("Put the contents of the file {0} in here", name)
        if self.take("OF", "IN"):
            words = P("{0}, taken from the library {1}", words, self.next().text)
        self.skip("SUPPRESS", "PRINTING")
        if self.take("REPLACING"):
            words = P("{0}, replacing {1} in it", words, few(self.replacements(), 6))
        self.step(steps, "Prepare", words, first)
        if self.at(".") and (self.ahead().up in ENDERS or self.ahead().up in ("ELSE", "WHEN")):
            self.i += 1

    def replacements(self):
        found = []

        def part():
            self.skip("LEADING", "TRAILING")
            t = self.now
            if t.kind == "pseudo":
                self.i += 1
                return code(t.text[2:-2].strip(), 60) if t.text[2:-2].strip() else P("nothing")
            return self.operand()

        while self.now.kind == "pseudo" or not self.boundary():
            old = part()
            self.need("BY")
            found.append(P("{0} with {1}", old, part()))
        if not found:
            raise Stuck("replacing")
        return found

    def do_replace(self, first, steps):
        if self.take("OFF"):
            return self.step(steps, "Prepare", P("From here on, replace nothing in the code any more"), first)
        self.step(steps, "Prepare", P("From here on in the code, replace {0}", few(self.replacements(), 6)), first)

    def build_test(self, text):
        if m := re.match(r"([\w-]+)\s+(?:IS\s+)?(NOT\s+)?(?:DEFINED|SET)$", text, re.I):
            return P("{0} is not set for building" if m[2] else "{0} is set for building", m[1])
        if m := re.match(r'([\w-]+)\s*(?:IS\s+)?(NOT\s+)?(=|EQUAL(?:\s+TO)?|<>|>=|<=|>|<)\s*([\w"\'-]+)$', text, re.I):
            op = {"=": "==", "<>": "!="}.get(m[3], m[3]) if m[3][0] in "=<>" else "=="
            return P(BINARY[AGAINST[op] if m[2] else op], m[1], m[4])
        raise Stuck(text)

    def do_invoke(self, first, steps):
        raise Stuck("invoke")

    def directive(self, t, steps):
        up = t.up
        order = re.sub(r"\s*\*>.*", "", t.text).strip()
        if m := re.match(r">>\s*(IF|ELIF|ELSE-IF)\s+(.*)", order, re.I):
            test = self.build_test(m[2])
            words = P("Use the lines below only if {0}" if m[1].upper() == "IF" else "Otherwise, use the lines below only if {0}", test)
        elif re.match(r">>\s*ELSE\s*$", order, re.I):
            words = P("Otherwise, use the lines below")
        elif re.match(r">>\s*END-IF", order, re.I):
            words = P("The lines that depend on this end here")
        elif m := re.match(r">>\s*DEFINE\s+(?:CONSTANT\s+)?([\w-]+)\s+(?:AS\s+)?(\S.*?)(\s+OVERRIDE)?$", order, re.I):
            words = P("For building the program, {0} is {1}", m[1], m[2])
        elif m := re.match(r">>\s*SET\s+(\S.*)", order, re.I):
            words = P("Set the building option {0}", code(m[1], 60))
        elif re.match(r"(?:CBL|PROCESS)\b", up):
            words = P("Options for the program that builds this one: {0}", code(t.text.split(None, 1)[-1], 80))
        elif re.match(r">>\s*SOURCE|\$SET\s+SOURCEFORMAT", up):
            words = P("The code is written in free form" if "FREE" in up else "The code is written in fixed columns")
        elif re.match(r"(?:EJECT|SKIP[123])\b|TITLE\b", up):
            words = P("Only changes how the printed listing of the code looks")
        else:
            words = P("An order to the program that builds this one: {0}", code(t.text, 80))
            self.r.doubt()
        steps.add("Prepare", words, (t.line, t.line))



# ---- The file as a whole: divisions, data, paragraphs, database and screen work ----
NOTES = {"AUTHOR": "Written by {0}", "INSTALLATION": "Installed at {0}", "DATE-WRITTEN": "Written on {0}", "DATE-COMPILED": "Built on {0}",
         "SECURITY": "Note on security: {0}", "REMARKS": "Note: {0}"}
DIVISIONS = {"IDENTIFICATION", "ID", "ENVIRONMENT", "DATA", "PROCEDURE"}
# A row with one of these wordings is where the code does not go on to what follows.
JUMPS = ("Continue at the part called {0}", "Continue at one of the parts {0}: the first if {1} is 1, the second if it is 2, and so on")
HARD = {"Stop the program", "Leave this program and go back to the one that ran it", "Stop the program with the code {0}", "Leave this program and go back to whatever ran it", "Leave this program and go back to whatever ran it, giving {0}",
        "Continue at the part called {0}", "Leave this program and hand control back to the system", "Hand over to the program {0}, without coming back", "Stop the program with an abnormal end"}


class Program(Cobol):
    def __init__(self, reading, found, free):
        super().__init__(reading, found, free)
        self.calls = []
        self.parts = []  # (name, record) of the paragraphs and sections, in order
        self.ranges = []  # (first part, last part) run by one PERFORM
        self.alone = set()  # parts run by name
        self.top = Steps(reading, "the program")
        self.sql = {}

    def starts(self, t):
        """Whether this word can begin a heading: in fixed form those stand in the first columns after the number."""
        return self.free or t.col <= 11

    def division(self):
        return self.now.up in DIVISIONS and self.ahead().up == "DIVISION"

    def period(self):
        """Read on past the period that ends an entry; whatever stands before it is not explained."""
        first, start = self.now.line, self.i
        while self.now is not self.done and self.now.kind != "period" and not self.division() and not (self.i > start and self.now.up in VERBS and self.now.line > self.ahead(-1).line):
            self.i += 1
        if self.i > start:
            self.top.unknown((first, max(first, self.last())))
        self.take(".")

    def conditions_in_use(self):
        """A name that is set to TRUE, or is a whole test by itself, is a condition name, also when its data lies in a copybook."""
        for j, t in enumerate(self.t):
            if t.up == "TRUE" and j and self.t[j - 1].up == "TO":
                k = j - 2
                while k > 0 and self.t[k].kind == "word" and self.t[k].up != "SET":
                    self.names.setdefault(self.t[k].up, (None, None))
                    k -= 1
            elif t.up in ("IF", "UNTIL", "WHEN") and j + 2 < len(self.t):
                k = j + 1 + (self.t[j + 1].up == "NOT")
                name, after = self.t[k], self.t[k + 1] if k + 1 < len(self.t) else self.done
                if name.kind == "word" and name.up not in BOUNDARY and name.up not in FIGURATIVE and name.up not in ("TRUE", "FALSE", "OTHER", "ANY") and after.kind == "word" and (after.up in VERBS or after.up == "WHEN"):
                    self.names.setdefault(name.up, (None, None))

    def read(self):
        self.conditions_in_use()
        while self.now is not self.done:
            start = self.i
            t = self.now
            if self.division():
                self.i += 2
                kind = "IDENTIFICATION" if t.up == "ID" else t.up
                self.in_data = kind == "DATA"
                if kind == "PROCEDURE":
                    self.procedures(t.line)
                else:
                    self.step(self.top, "Prepare", P({"IDENTIFICATION": "What follows names the program", "ENVIRONMENT": "What follows says what the program needs from the computer",
                                                      "DATA": "What follows describes the data the program works with"}[kind]), t.line)
                    self.period()
            else:
                self.entry_or_code()
            if self.i == start:
                self.i += 1
                self.top.unknown((t.line, t.line))

    def entry_or_code(self):
        t, up, after = self.now, self.now.up, self.ahead().up
        if t.kind == "period":
            self.i += 1
        elif t.kind == "directive":
            self.i += 1
            self.directive(t, self.top)
        elif up in ("PROGRAM-ID", "FUNCTION-ID") or up in NOTES:
            self.identification()
        elif up in ("CONFIGURATION", "INPUT-OUTPUT") and after == "SECTION" or up in ("FILE-CONTROL", "I-O-CONTROL"):
            self.i += 2 if after == "SECTION" else 1
            self.take(".")
            if up == "INPUT-OUTPUT" and self.now.up in ("FILE-CONTROL", "I-O-CONTROL"):  # one heading in two lines
                self.i += 1
            self.step(self.top, "Prepare", P("Settings for the computer are below" if up == "CONFIGURATION" else "The files the program uses are set up below"), t.line)
            self.take(".")
        elif up in ("SOURCE-COMPUTER", "OBJECT-COMPUTER"):
            self.computer()
        elif up == "REPOSITORY":
            self.repository()
        elif up == "SPECIAL-NAMES":
            self.special_names()
        elif up == "SELECT":
            self.select()
        elif up in LEVEL_NOTES and after == "SECTION":
            self.i += 2
            self.step(self.top, "Prepare", LEVEL_NOTES[up], t.line)
            self.period()
        elif up in ("FD", "SD"):
            self.file_entry()
        elif t.kind == "number" and t.text.isdecimal() and (1 <= int(t.text) <= 49 or int(t.text) in (66, 77, 78, 88)):
            self.data_items()
        elif up == "END" and after in ("PROGRAM", "FUNCTION"):
            self.i += 2
            name = self.next().text.strip("\"'.")
            self.step(self.top, "Prepare", P("The program {0} ends here", name), t.line)
            self.take(".")
        elif t.kind == "exec" and not self.code_follows():
            self.i += 1
            self.exec_block(t, self.top)
            self.take(".")
        elif up == "COPY" and not self.code_follows():
            self.statement(self.top)
            self.take(".")
        elif t.kind == "exec" or up in VERBS or t.kind in ("word", "number") and (after == "SECTION" or self.ahead().kind == "period"):
            self.procedures(None)
        else:
            first = t.line
            self.i += 1
            while self.now is not self.done and self.ahead(-1).kind != "period" and not self.division():
                self.i += 1
            self.top.unknown((first, max(first, self.last())))

    def code_follows(self):
        """In a file that is only a piece of a program: whether what comes is steps and not data."""
        if self.in_data:
            return False
        for t in self.t[self.i + 1 : self.i + 200]:
            if t.up in ("DIVISION", "SECTION", "FD") or t.kind == "number" and t.text in ("01", "77"):
                return False
            if t.kind == "word" and t.up in VERBS - {"COPY", "REPLACE"}:
                return True
        return False

    # ---- Names of the program ----
    def identification(self):
        t = self.next()
        self.take(".")
        if t.up in NOTES:
            # Free text up to the next heading: taken from the lines as they are.
            texts, first = [], t.line
            while self.now is not self.done and not self.division() and self.now.up not in NOTES and self.now.up not in ("PROGRAM-ID", "FUNCTION-ID"):
                self.i += 1
            last = max(first, self.last())
            for n in range(first, last + 1):
                line = self.r.code[n - 1].expandtabs(8)
                line = line if self.free else line[7:72] if line[6:7] not in ("*", "/") else ""
                if n == first:
                    line = line[line.upper().find(t.up) + len(t.up):].lstrip(" .")
                if line.strip() and not line.strip().startswith("*"):
                    texts.append(line.strip())
            self.r.trouble = [n for n in self.r.trouble if not first <= n <= last]
            text = " ".join(texts).rstrip(" .")
            return self.step(self.top, "Prepare", P(NOTES[t.up], q(text) if text else P("nothing")), first, last)
        name = self.next().text.strip("\"'")
        self.program = name
        words = P("This program is called {0}", name)
        self.skip("IS")
        while self.at("INITIAL", "RECURSIVE", "COMMON"):
            words = P({"INITIAL": "{0}, and it starts afresh every time it is run", "RECURSIVE": "{0}, and it may run itself",
                       "COMMON": "{0}, and the programs around it may run it too"}[self.next().up], words)
        self.skip("PROGRAM")
        self.step(self.top, "Prepare", words, t.line)
        if self.now.up not in NOTES:  # the period after the name is sometimes left out
            self.period()

    def computer(self):
        t = self.next()
        self.take(".")
        if self.now.kind == "word" and not self.division() and self.now.up not in ("SPECIAL-NAMES", "OBJECT-COMPUTER", "INPUT-OUTPUT"):
            name = self.next().text
            words = P("The program is built on the computer {0}" if t.up == "SOURCE-COMPUTER" else "The program runs on the computer {0}", name)
            self.skip("WITH")
            if self.take("DEBUGGING"):
                self.skip("MODE")
                words = P("{0}, with debugging switched on", words)
            self.step(self.top, "Prepare", words, t.line)
            self.period()
        else:
            self.step(self.top, "Prepare", P("Settings for the computer are below"), t.line)

    def repository(self):
        """Which function names may be written without the word FUNCTION."""
        t = self.next()
        self.take(".")
        self.step(self.top, "Prepare", P("Names from outside that the program may use are set below"), t.line)
        while self.take("FUNCTION"):
            first = self.last()
            names = []
            while self.now.kind == "word" and self.now.up not in ("INTRINSIC", "FUNCTION", "AS"):
                names.append(self.next().up)
            if self.take("INTRINSIC"):
                every = names == ["ALL"]
                self.intrinsic = INTRINSICS if every else self.intrinsic | set(names)
                words = P("The built-in functions may be named without the word FUNCTION") if every else P("The built-in functions {0} may be named without the word FUNCTION", listed(names))
                self.step(self.top, "Prepare", words, first)
            else:
                self.top.unknown((first, self.last()))
            self.take(".")

    def special_names(self):
        t = self.next()
        self.step(self.top, "Prepare", P("Special names and ways of writing are set below"), t.line)
        self.take(".")
        while self.now is not self.done and not self.division() and self.now.up not in ("INPUT-OUTPUT", "FILE-CONTROL", "I-O-CONTROL"):
            if self.take("."):
                continue
            first, start = self.now.line, self.i
            try:
                if self.take("DECIMAL-POINT"):
                    self.skip("IS")
                    self.need("COMMA")
                    words = P("Write numbers with a comma before the decimals")
                elif self.take("ALPHABET"):
                    name = self.word()
                    self.skip("IS")
                    if self.now.kind == "string":
                        words = P("{0} is the name of the character order {1}", name, self.operand())
                        self.step(self.top, "Prepare", words, first)
                        continue
                    order = self.need("NATIVE", "STANDARD-1", "STANDARD-2", "EBCDIC", "ASCII").up
                    words = P("{0} is the name of the character order {1}", name, order)
                elif self.take("CURRENCY"):
                    self.skip("SIGN", "IS")
                    words = P("Use {0} as the money sign", self.operand())
                elif self.at("CRT", "CURSOR") and self.ahead().up in ("STATUS", "IS"):
                    what = self.next().up
                    self.skip("STATUS", "IS")
                    words = P("Note in {0} which key ended the screen input" if what == "CRT" else "Note in {0} where the cursor is", self.name())
                elif self.now.kind == "word" and self.ahead().up == "IS" and self.ahead(2).kind == "word" and self.now.up != "CLASS":
                    old = self.next().text
                    self.i += 1
                    words = P("{0} is another name for {1}", self.next().text, old)
                else:
                    raise Stuck(self.now.text)
                self.step(self.top, "Prepare", words, first)
            except Stuck:
                self.i = start
                self.period()

    def select(self):
        first, start = self.next().line, self.i
        try:
            optional = self.take("OPTIONAL")
            file = self.word()
            words = None
            while not self.take("."):
                if self.take("ASSIGN"):
                    self.skip("TO")
                    if self.take("DYNAMIC"):
                        where = P("the file named in {0}", self.name())
                    else:
                        self.take("EXTERNAL")
                        where = self.operand() if self.now.kind == "string" else self.word()
                        while self.now.kind in ("word", "string") and self.now.up not in ("ORGANIZATION", "ACCESS", "RECORD", "FILE", "STATUS", "ALTERNATE", "RELATIVE", "SEQUENTIAL", "INDEXED", "LINE", "SHARING", "LOCK", "SELECT", "RESERVE"):
                            where = P("{0} {1}", where, self.next().text)
                    words = P("Use the file {1}, calling it {0}", file, where)
                    continue
                if words is None:
                    raise Stuck("select")
                self.skip("ORGANIZATION", "IS")
                if self.take("LINE"):
                    self.need("SEQUENTIAL")
                    words = P("{0}, a file of text lines", words)
                elif self.take("INDEXED"):
                    words = P("{0}, with records found by a key", words)
                elif self.take("SEQUENTIAL"):
                    words = P("{0}, with records one after the other", words)
                elif self.at("RELATIVE") and self.ahead().up not in ("KEY",):
                    self.i += 1
                    words = P("{0}, with records found by their number", words)
                elif self.take("ACCESS"):
                    self.skip("MODE", "IS")
                    mode = self.need("SEQUENTIAL", "RANDOM", "DYNAMIC").up
                    words = P({"SEQUENTIAL": "{0}, used from start to end", "RANDOM": "{0}, used by picking single records", "DYNAMIC": "{0}, used in order or by picking records"}[mode], words)
                elif self.take("ALTERNATE"):
                    self.skip("RECORD", "KEY", "IS")
                    words = P("{0}, with {1} as a second key", words, self.name())
                    if self.take("WITH") or self.at("DUPLICATES"):
                        self.need("DUPLICATES")
                        words = P("{0}, which several records may share", words)
                elif self.at("RECORD", "RELATIVE"):
                    relative = self.next().up == "RELATIVE"
                    self.skip("KEY", "IS")
                    words = P("{0}, with the record number in {1}" if relative else "{0}, with {1} as the key of each record", words, self.name())
                elif self.at("FILE", "STATUS"):
                    self.skip("FILE")
                    self.need("STATUS")
                    self.skip("IS")
                    words = P("{0}, putting the outcome of each use into {1}", words, self.name())
                    if self.now.kind == "word" and self.now.up not in ("ORGANIZATION", "ACCESS", "RECORD", "FILE", "STATUS", "ALTERNATE", "RELATIVE", "SELECT"):
                        words = P("{0} and {1}", words, self.name())
                else:
                    raise Stuck(self.now.text)
            if words is None:
                raise Stuck("select")
            if optional:
                words = P("{0}, and the file may be missing", words)
            self.step(self.top, "Prepare", words, first)
        except Stuck:
            self.i = start
            while self.now is not self.done and not self.take(".") and self.now.up != "SELECT" and not self.division():
                self.i += 1
            self.top.unknown((first, max(first, self.last())))

    def file_entry(self):
        t = self.next()
        start = self.i
        try:
            name = self.word()
            words = P("The records of the file {0} are laid out below" if t.up == "FD" else "The records of the sort file {0} are laid out below", name)
            while not self.take("."):
                if self.take("BLOCK"):
                    self.skip("CONTAINS")
                    size = self.operand()
                    if self.take("TO"):
                        size = P("{0} to {1}", size, self.operand())
                    words = P("{0}, stored in blocks of {1} characters" if self.take("CHARACTERS") else "{0}, stored in blocks of {1} records", words, size)
                    self.skip("RECORDS")
                elif self.take("REPORT", "REPORTS"):
                    self.skip("IS", "ARE")
                    reports = []
                    while self.now.kind == "word" and self.now.up not in ("BLOCK", "RECORD", "LABEL", "DATA", "VALUE", "IS", "GLOBAL", "EXTERNAL", "RECORDING"):
                        reports.append(self.next().text)
                    words = P("{0}, which holds the report {1}", words, listed(reports))
                elif self.take("VALUE"):
                    self.need("OF")
                    while True:
                        label = self.name()
                        self.skip("IS")
                        words = P("{0}, with the label field {1} set to {2}", words, label, self.operand())
                        if self.now.kind != "word" or self.ahead().up != "IS":
                            break
                elif self.take("RECORDING"):
                    self.skip("MODE", "IS")
                    mode = self.need("F", "V", "U", "S").up
                    words = P("{0}, all records of one length" if mode == "F" else "{0}, records of different lengths", words)
                elif self.take("RECORD"):
                    self.skip("CONTAINS", "IS")
                    if self.take("VARYING"):
                        self.skip("IN", "SIZE", "FROM")
                        low = None if self.at("CHARACTERS", "DEPENDING") else self.operand()
                        high = self.operand() if self.take("TO") else None
                        self.skip("CHARACTERS")
                        words = P("{0}, records of {1} to {2} characters", words, low, high) if low is not None and high is not None else P("{0}, records of different lengths", words)
                        if self.take("DEPENDING"):
                            self.skip("ON")
                            words = P("{0}, with the length in {1}", words, self.name())
                    else:
                        size = self.operand()
                        if self.take("TO"):
                            size = P("{0} to {1}", size, self.operand())
                        self.skip("CHARACTERS")
                        words = P("{0}, records of {1} characters", words, size)
                elif self.take("LABEL"):
                    self.skip("RECORDS", "RECORD", "ARE", "IS")
                    self.need("STANDARD", "OMITTED")
                elif self.take("DATA"):
                    self.skip("RECORDS", "RECORD", "ARE", "IS")
                    while self.now.kind == "word" and self.now.up not in ("BLOCK", "RECORD", "LABEL", "RECORDING"):
                        self.i += 1
                elif self.at("IS", "GLOBAL", "EXTERNAL"):
                    self.skip("IS")
                    words = P("{0}, also seen by programs inside this one" if self.need("GLOBAL", "EXTERNAL").up == "GLOBAL" else "{0}, shared with other programs", words)
                else:
                    raise Stuck(self.now.text)
            self.step(self.top, "Prepare", words, t.line)
        except Stuck:
            self.i = start
            self.period()

    # ---- Data ----
    def data_items(self):
        stack, parent, record = [], None, None

        def close_record():
            if record and record[2]:
                self.r.type(record[0], (record[1], record[3]), record[2])

        while self.now.kind == "number" and self.now.text.isdecimal():
            level = int(self.now.text)
            if not (1 <= level <= 49 or level in (66, 77, 78, 88)):
                break
            first, start = self.next().line, self.i
            if level == 88:
                depth = len(stack)
            elif level in (66, 77, 78):
                depth, stack = 0 if level != 66 else min(1, len(stack)), [] if level != 66 else stack
            else:
                while stack and stack[-1] >= level:
                    stack.pop()
                depth = len(stack)
                stack.append(level)
            self.top.depth = min(depth, 12)
            try:
                name, words, kind = self.entry(level, parent)
                self.step(self.top, "Prepare", words, first)
                if level == 1 or level == 77:
                    close_record()
                    record = [name, first, [], self.last()] if level == 1 and isinstance(name, str) else None
                elif record and level not in (66, 88) and depth >= 1:
                    record[3] = self.last()
                    if depth == 1 and isinstance(name, str):
                        record[2].append((name, str(kind), (first, self.last())))
                elif record:
                    record[3] = self.last()
                if level != 88:
                    parent = name
            except (Stuck, IndexError, AttributeError, KeyError, TypeError, ValueError, RecursionError) as e:
                if not isinstance(e, Stuck):
                    self.r.faults.append(f"line {first}, data: {type(e).__name__}: {e}")
                self.i = start
                while self.now is not self.done and not self.take("."):
                    if self.division() or self.now.kind == "number" and self.now.line > self.ahead(-1).line and self.ahead().kind == "word":
                        break
                    self.i += 1
                self.top.unknown((first, max(first, self.last())))
        self.top.depth = 0
        close_record()

    def ends_entry(self):
        t = self.now
        return t is self.done or self.division() or t.kind == "number" and t.line > self.ahead(-1).line and (self.ahead().kind == "word" or self.ahead().kind == "period") and len(t.text) == 2

    def literals(self):
        """The values of a condition name: single ones and ranges."""
        found, single = [], True
        while not self.ends_entry() and not self.at(".", "WHEN"):
            value = self.operand()
            if self.take("THRU", "THROUGH"):
                value = P("from {0} to {1}", value, self.operand())
                single = False
            found.append(value)
            self.take(",")
        return found, single and len(found) == 1

    def entry(self, level, parent):
        """One data description: its name, the sentence, and what kind of thing it is."""
        name = None
        if self.now.kind == "word" and self.now.up not in ("PIC", "PICTURE", "REDEFINES", "VALUE", "OCCURS", "USAGE", "FILLER") and self.now.up not in USAGES and self.now.up not in ALONE:
            name = self.next().text
        else:
            self.take("FILLER")
        shown = name if name else P("an unnamed part")
        if level == 88:
            self.need("VALUE", "VALUES")
            self.skip("IS", "ARE")
            values, single = self.literals()
            if not values or not name:
                raise Stuck("88")
            of = parent if parent else P("the item above")
            words = P("{0} means that {1} is {2}", name, of, values[0]) if len(values) == 1 else P("{0} means that {1} is one of {2}", name, of, few(values, 12))
            if self.take("WHEN"):
                self.skip("SET", "TO")
                self.need("FALSE")
                self.skip("IS")
                words = P("{0}. Setting it to false stores {1}", words, self.operand())
            # Two condition names of the same spelling: which one is meant cannot be told, so none of them is spelled out.
            self.names[name.upper()] = (of, values[0]) if single and name.upper() not in self.defined else (None, None)
            self.defined.add(name.upper())
            self.take(".")
            return name, words, ""
        if level == 66:
            self.need("RENAMES")
            old = self.name()
            words = P("{0} is another name for {1} to {2}", shown, old, self.name()) if self.take("THRU", "THROUGH") else P("{0} is another name for {1}", shown, old)
            self.take(".")
            return shown, words, ""
        if level == 78:
            self.skip("VALUE", "IS")
            words = P("The fixed value {0} is {1}", shown, self.operand())
            self.take(".")
            return shown, words, ""
        if name:
            self.names[name.upper()] = True  # a data item, whatever its use elsewhere suggested
        kind = usage = value = sign = None
        extras = []  # (wording, values) added behind the description
        binary_bytes = False
        while not self.take("."):
            if self.ends_entry():
                break
            self.skip("IS")
            t = self.next()
            up = t.up
            if up == "ANY":
                self.need("LENGTH")
                extras.append(("{0}, as long as what is handed over", ()))
                continue
            if up in SIZES:
                size = SIZES[up]
                kind = P("a whole number in one byte, stored in binary") if size == 1 else P("a whole number in {0} bytes, stored in binary", str(size))
                sign = True
                continue
            if up in ("SIGNED", "UNSIGNED"):
                sign = up == "SIGNED"
                continue
            if up == "BASED":
                extras.append(("{0}, with no memory of its own until some is given to it", ()))
                continue
            if up == "CONSTANT":
                self.skip("IS", "GLOBAL", "AS", "VALUE")
                words = P("The fixed value {0} is {1}", shown, self.expression())
                self.take(".")
                return shown, words, ""
            if up in ("COMP-X", "COMP-N", "COMPUTATIONAL-X", "COMPUTATIONAL-N"):
                usage, binary_bytes = "{0}, stored in binary", True
                continue
            if up in ("PIC", "PICTURE"):
                pic = self.next()
                if pic.kind != "picture":
                    raise Stuck("picture")
                kind = picture(pic.text)
            elif up == "USAGE":
                self.skip("IS")
            elif up in USAGES:
                usage = USAGES[up]
            elif up in ALONE:
                kind = P(ALONE[up])
            elif up in ("VALUE", "VALUES"):
                self.skip("IS", "ARE")
                value = self.operand()
            elif up == "OCCURS":
                low = self.operand()
                high = self.operand() if self.take("TO") else None
                self.skip("TIMES")
                if self.take("DEPENDING"):
                    self.skip("ON")
                    on = self.name()
                    extras.append(("{0}, repeated {1} to {2} times, as many as {3} says", (low, high, on)) if high is not None else ("{0}, repeated up to {1} times, as many as {2} says", (low, on)))
                elif high is not None:
                    extras.append(("{0}, repeated {1} to {2} times", (low, high)))
                else:
                    extras.append(("{0}, repeated {1} times", (low,)))
            elif up in ("ASCENDING", "DESCENDING"):
                self.skip("KEY", "IS")
                keys = [self.name()]
                while self.now.kind == "word" and self.now.up not in ("ASCENDING", "DESCENDING", "INDEXED", "PIC", "PICTURE", "VALUE", "DEPENDING"):
                    keys.append(self.name())
                extras.append(("{0}, kept in rising order of {1}" if up == "ASCENDING" else "{0}, kept in falling order of {1}", (listed(keys),)))
            elif up == "INDEXED":
                self.skip("BY")
                index = [self.word()]
                while self.now.kind == "word" and self.now.up not in ("ASCENDING", "DESCENDING", "PIC", "PICTURE", "VALUE", "OCCURS"):
                    index.append(self.word())
                extras.append(("{0}, with positions in it held in {1}", (listed(index),)))
            elif up == "REDEFINES":
                extras.append(("{0}, sharing the memory of {1}", (self.name(),)))
            elif up in ("SYNC", "SYNCHRONIZED"):
                self.skip("LEFT", "RIGHT")
                extras.append(("{0}, lined up in memory", ()))
            elif up in ("JUST", "JUSTIFIED"):
                self.skip("RIGHT")
                extras.append(("{0}, filled in from the right", ()))
            elif up == "BLANK":
                self.skip("WHEN")
                self.need("ZERO", "ZEROS", "ZEROES")
                extras.append(("{0}, left blank when it is zero", ()))
            elif up in ("SIGN", "LEADING", "TRAILING"):
                if up == "SIGN":
                    self.skip("IS")
                    up = self.need("LEADING", "TRAILING").up
                if self.take("SEPARATE"):
                    self.skip("CHARACTER")
                    extras.append(("{0}, with the sign as a character of its own in front" if up == "LEADING" else "{0}, with the sign as a character of its own behind", ()))
                else:
                    extras.append(("{0}, with the sign stored in the first digit" if up == "LEADING" else "{0}, with the sign stored in the last digit", ()))
            elif up in ("GLOBAL", "EXTERNAL"):
                extras.append(("{0}, also seen by programs inside this one" if up == "GLOBAL" else "{0}, shared with other programs", ()))
            else:
                raise Stuck(t.text)
        if usage and binary_bytes and kind is not None and kind.key in ("text of {0} characters", "one character of text"):
            usage = None
            kind = P("a number in {0} bytes, stored in binary", kind.parts[0]) if kind.parts else P("a number in one byte, stored in binary")
        if sign is not None and kind is not None:
            kind = P("{0}, which may be negative" if sign else "{0}, which is never negative", kind)
        if kind is None and any(words.startswith("{0}, as long") for words, _ in extras):
            raise Stuck("any length")
        if kind is None:
            if self.now.kind == "number" and self.now.text.isdecimal() and level < int(self.now.text) <= 49 or self.now.text == "88" or self.now.up == "COPY" or self.now.kind == "exec":
                kind = P("a group of the items below")
            else:
                raise Stuck("no picture")
        described = P(usage, kind) if usage else kind
        for words, values in extras:
            described = P(words, described, *values)
        if value is not None:
            described = P("{0}, starting as {1}", described, value)
        return shown, P("{0}: {1}", shown, described), described

    # ---- Paragraphs and sections ----
    def heading(self):
        """(name, whether a section) if a paragraph or section begins here."""
        t = self.now
        if t.kind not in ("word", "number") or t.up in BOUNDARY or not self.starts(t):
            return None
        if self.ahead().up == "SECTION" and (self.ahead(2).kind == "period" or self.ahead(2).kind == "number" and self.ahead(3).kind == "period"):
            return t.text, True
        if self.ahead().kind == "period" and t.up != "DECLARATIVES":
            return t.text, False
        return None

    def survey(self):
        """The names of all paragraphs and sections, known before the statements that name them."""
        kept, section = self.i, None
        for j in range(self.i, len(self.t)):
            if j and self.t[j - 1].kind in ("period", "directive"):
                self.i = j
                if self.division():
                    break
                found = self.heading()
                if found:
                    self.paragraphs.setdefault(found[0].upper(), found[0])
                    if found[1]:
                        section = self.sections.setdefault(found[0].upper(), [])
                    elif section is not None:
                        section.append(found[0])
        self.i = kept

    def procedures(self, header):
        given = []
        first_line = header or self.now.line
        if header:
            words = P("What follows are the steps of the program")
            if self.take("USING", "CHAINING"):
                while not self.at(".", "RETURNING") and self.now.kind == "word" and self.now.up not in BOUNDARY:
                    self.skip("BY", "REFERENCE", "VALUE", "OPTIONAL")
                    if self.now.kind != "word" or self.now.up in BOUNDARY:
                        break
                    given.append(self.word())
                if given:
                    words = P("{0}. Whatever runs it hands over {1}", words, listed(given))
                    self.given = given
            if self.take("RETURNING"):
                words = P("{0}. It gives back {1}", words, self.word())
            self.step(self.top, "Prepare", words, header)
            self.period()
        self.survey()
        parts, self.calls = [], []
        name, section, is_section = None, False, False
        steps = Steps(self.r, "the program")
        begin, comment = self.now.line, None
        started = False

        declaring = False

        def finish():
            nonlocal steps, started
            if name is None and not steps.rows:
                return
            last = max(begin, self.last())
            if name is None and not header:
                for row in steps.rows:
                    self.top.rows.append(row)
                self.top_calls += self.calls
            else:
                if name is None:
                    title, params = self.program or "the program", given
                else:
                    title, params = name, given if not started and not declaring else []
                members = self.sections.get(name.upper()) if is_section else None
                if members and not steps.rows:
                    steps.add("Prepare", P("This section is made of the parts {0}", few(members, 12)), (begin, begin))
                    self.calls += [dict(name=m, line=begin, usr=None, wanted=[m], args=0) for m in members]
                start = bool(header) and not declaring and not started
                started = started or start
                record = self.r.function(title, (begin, max(last, begin)), steps, params, f"{title}({', '.join(params)})" if params else title, comment, None, None, start)
                record["calls"] = self.calls
                if not declaring:
                    parts.append((title, record, is_section))
            self.calls = []
            steps = Steps(self.r, "the program")

        while self.now is not self.done:
            start = self.i
            t = self.now
            if self.division() or t.up in ("PROGRAM-ID", "FUNCTION-ID") or t.up == "END" and self.ahead().up in ("PROGRAM", "FUNCTION"):
                break
            found = self.heading() if not self.i or self.ahead(-1).kind in ("period", "directive") or t.line > self.ahead(-1).line else None
            if t.kind == "period":
                self.i += 1
            elif t.up == "DECLARATIVES" or t.up == "END" and self.ahead().up == "DECLARATIVES":
                closing = t.up == "END"
                finish()
                name, is_section, begin, declaring = None, False, t.line, not closing
                self.i += 2 if closing else 1
                self.step(self.top, "Prepare", P("The parts that handle failures end here" if closing else "The parts that handle failures begin here"), t.line)
                self.take(".")
            elif found:
                finish()
                name, is_section = found
                begin, comment = t.line, self.comment_above(t.line)
                while self.now is not self.done and self.now.kind != "period":
                    self.i += 1
                self.take(".")
                self.r.cover(begin, self.last())
            elif t.up == "USE" and t.kind == "word":
                self.use(steps)
            else:
                self.statement(steps)
                if self.now.up in ENDERS or self.now.up in ("ELSE", "WHEN", "THEN") or self.now.up in PHRASE_STARTS and self.phrase_ahead() is not None:
                    line = self.next().line
                    if self.now.up in ("KEY", "ERROR", "END", "ON"):
                        self.i += 1
                    self.r.trouble.append(line)
                    steps.unknown((line, line))
            if self.i == start:
                self.i += 1
                steps.unknown((t.line, t.line))
        finish()
        self.flow(parts, header)
        self.entrance(parts, header)

    def comment_above(self, line):
        found, n = [], line - 2
        while n >= 0 and len(found) < 12:
            text = self.r.code[n].expandtabs(8).strip() if self.free else self.r.code[n].expandtabs(8)[6:72].strip()
            if not text.startswith("*"):
                break
            found.insert(0, text.lstrip("*> ").rstrip("* "))
            n -= 1
        text = " ".join(f for f in found if any(c.isalnum() for c in f))
        return one_line(text, 200) if text and not re.search(r"Copyright|ORIGINAL SOFTWARE|Licensed", text) else None

    def use(self, steps):
        first = self.next().line
        start = self.i
        try:
            self.skip("GLOBAL")
            self.need("AFTER")
            self.skip("STANDARD")
            self.need("ERROR", "EXCEPTION")
            self.need("PROCEDURE")
            self.skip("ON")
            if self.at(*OPEN_MODES):
                what = P("a file opened as {0}", self.next().text)
            else:
                what = P("the file {0}", self.word())
            self.step(steps, "Prepare", P("This section runs when work with {0} fails", what), first)
            self.take(".")
        except Stuck:
            self.i = start
            while self.now is not self.done and not self.take("."):
                self.i += 1
            steps.unknown((first, max(first, self.last())))

    def hard(self, rows, at, depth):
        """Whether the steps in rows[:at] at this depth never go on to what follows."""
        j = at - 1
        # What stands behind a jump as "do nothing" (an EXIT) does not make the jump go on.
        while j >= 0 and (rows[j]["depth"] > depth or rows[j]["depth"] == depth and self.r.said.get(rows[j]["body"], [""])[0] == "Do nothing here"):
            j -= 1
        if j < 0 or rows[j]["depth"] < depth or depth > DEEPEST:
            return False
        row = rows[j]
        if row["tag"] in ("Exit", "Return", "Action"):
            tree = self.r.said.get(row["body"])
            while tree and isinstance(tree, list):
                if tree[0] in HARD:
                    return True
                tree = tree[1] if tree[0].startswith("{0}, ") and len(tree) > 1 else None
            return False
        if row["tag"] == "Else":
            end = at
            while j >= 0 and rows[j]["depth"] >= depth:
                if rows[j]["depth"] == depth:
                    if rows[j]["tag"] not in ("Else", "Check") or not self.hard(rows, end, depth + 1):
                        return False
                    if rows[j]["tag"] == "Check":
                        return True
                    end = j
                j -= 1
            return False
        if row["tag"] == "Branch":
            cases = [k for k in range(j + 1, at) if rows[k]["depth"] == depth + 1 and rows[k]["tag"] == "Case"]
            if not any(self.r.said.get(rows[k]["body"], [""])[0] == "If no case matches" for k in cases):
                return False
            return all(self.hard(rows, end, depth + 2) for end in [*cases[1:], at])
        return False

    def entrance(self, parts, header):
        """CALL "NAME" in another file names the program, not its first part: the program gets a place of that name."""
        if not header or not self.program or not parts or any(name.upper() == self.program.upper() for name, _, _ in parts):
            return
        name, record, _ = parts[0]
        steps = Steps(self.r, self.program)
        steps.rows.append(dict(line=header, end=header, tag="Action", body=self.r.keep(P("Then go straight on into the part below, {0}", name)), depth=0, when=""))
        program = self.r.function(self.program, (header, header), steps, record["params"], None, None, None, None, record.pop("start", False))
        program["calls"] = [dict(name=name, line=header, usr=record["usr"], wanted=[name], args=0)]

    def flow(self, parts, header):
        """Say where a paragraph runs on into the next one, which nothing in the code writes down."""
        if not header or len(parts) < 2:
            return
        place = {}
        for i, (name, _, _) in enumerate(parts):
            place.setdefault(name.upper(), i)
        hard = [self.hard(r["rows"], len(r["rows"]), 0) for _, r, _ in parts]
        jumps, performed, inside = [set() for _ in parts], set(), set()
        for i, (_, record, _) in enumerate(parts):
            for row in record["rows"]:
                tree = self.r.said.get(row["body"])
                if row["tag"] == "Exit" and tree and len(tree) > 1 and tree[0] in JUMPS:
                    jumps[i] |= {place[c["wanted"][0].upper()] for c in record["calls"] if c["line"] >= row["line"] and c["line"] <= row["end"] and c["wanted"][0].upper() in place}
        for first, last in self.ranges:
            a, b = place.get(first.upper()), place.get(last.upper())
            if a is not None and b is not None and a <= b:
                inside.update(range(a, b))
                performed.add(b)
        for name in self.alone:
            i = place.get(name.upper())
            if i is None:
                continue
            members = self.sections.get(name.upper())
            if members:
                end = i + len(members)
                inside.update(range(i, end))
                performed.add(end)
            else:
                performed.add(i)
        flows, waiting = set(), [0]
        while waiting:
            i = waiting.pop()
            if i in flows or i >= len(parts):
                continue
            flows.add(i)
            waiting.extend(jumps[i])
            if not hard[i]:
                waiting.append(i + 1)
        for i, (name, record, _) in enumerate(parts):
            if hard[i] or i not in flows and i not in inside:
                continue
            if i + 1 == len(parts):
                if i in performed or i not in flows:
                    continue
                words = P("Reaching this point ends the program")
            elif i in performed and i not in inside:
                words = P("Unless another place ran just this part, go straight on into the part below, {0}", parts[i + 1][0])
            else:
                words = P("Then go straight on into the part below, {0}", parts[i + 1][0])
            end = record["end"]
            record["rows"].append(dict(line=end, end=end, tag="Exit", body=self.r.keep(words), depth=0, when=""))

    # ---- Database and screen work ----
    def exec_block(self, t, steps):
        found, text = t.inner if t.inner else (None, "")
        span = (t.line, t.last)
        kind = found[0].up if found else ""
        if kind == "SQL":
            return self.sql_block(found[1:], re.sub(r"^\s*SQL\b", "", text, flags=re.I).strip(), span, steps)
        if kind == "CICS":
            kept = self.t, self.i, self.calculating
            self.t, self.i = found[1:], 0
            try:
                words, tag = self.cics(t)
                for w in words:
                    steps.add(tag, w, span)
                return
            except (Stuck, IndexError, KeyError, AttributeError, TypeError, ValueError):
                pass
            finally:
                self.t, self.i, self.calculating = kept
        steps.unknown(span)

    def sql_block(self, found, text, span, steps):
        up = [t.up for t in found]
        words = None
        if up[:1] == ["INCLUDE"] and len(up) == 2:
            words = P("Put the contents of the file {0} in here", found[1].text)
        elif len(up) > 2 and up[0] == "DECLARE" and up[2] == "TABLE":
            words = P("Describe the database table {0} for the program", found[1].text)
        elif up[:3] in (["BEGIN", "DECLARE", "SECTION"], ["END", "DECLARE", "SECTION"]):
            words = P("The values shared with the database are declared from here" if up[0] == "BEGIN" else "The values shared with the database end here")
        elif up[:1] == ["WHENEVER"] and len(up) > 2:
            rest = " ".join(up[1:])
            found_ = re.fullmatch(r"(SQLERROR|NOT FOUND|SQLWARNING) (CONTINUE|(?:GO TO|GOTO) :? ?([\w-]+))", rest)
            if found_:
                when = P({"SQLERROR": "database work fails", "NOT FOUND": "the database finds nothing", "SQLWARNING": "the database warns"}[found_[1]])
                words = P("From here on, go on as usual if {0}", when) if found_[2] == "CONTINUE" else P("From here on, continue at {0} if {1}", self.paragraphs.get(found_[3], found_[3]), when)
        if words is not None:
            return steps.add("Action", words, span)
        rows = self.sql_rows(text)
        if rows:
            for tag, body, depth in rows:
                steps.depth += depth
                steps.add(tag, body, span)
                steps.depth -= depth
        elif text:
            steps.add("Action", P("Database work (SQL): {0}", code(text, 200)), span)
        else:
            steps.unknown(span)

    def sql_rows(self, text):
        """The sentences of the SQL reader for one statement, or nothing when it does not understand all of it."""
        names = []

        def mark(m):
            names.append(m[1])
            return f":h{len(names) - 1}"

        marked = re.sub(r":\s*([A-Za-z0-9][\w-]*(?:\.[A-Za-z0-9][\w-]*)?)", mark, text)
        if len(marked) > 4000:
            return None
        if marked not in self.sql:
            import analyze_code, filetypes

            report = analyze_code.analyze((marked + ";\n").encode(), filetypes.LANGUAGES["sql"], "x")
            explained = report["build"].get("explained", [0, 1])
            rows = sorted((r for f in report["functions"] for r in f["rows"]), key=lambda r: r["line"])
            good = not report["issues"] and not report["build"].get("faults") and explained[0] == explained[1] and not any(r["tag"] == "Review" or "the code “" in r["body"] for r in rows)
            said = report.get("said", {})
            self.sql[marked] = [(r["tag"], said[r["body"]], r["depth"]) for r in rows if r["body"] in said and not re.match(r"In all|Takes ", said[r["body"]][0])] if good else None
        found = self.sql[marked]

        def build(tree):
            if isinstance(tree, list):
                return P(tree[0], *map(build, tree[1:]))
            return re.sub(r":h(\d+)", lambda m: names[int(m[1])] if int(m[1]) < len(names) else m[0], tree)

        return [(tag, build(tree), depth) for tag, tree, depth in found] if found else None

    def keyword(self):
        """A word of a CICS command: some of them are also COBOL verbs, such as RETURN and READ."""
        t = self.next()
        if t.kind != "word":
            raise Stuck(t.text)
        return t.up

    def cics_options(self):
        found = []
        while self.i < len(self.t):
            name = self.keyword()
            value = None
            if self.take("("):
                value = self.expression()
                self.need(")")
            found.append([name, value])
        return found

    def cics(self, t):
        """The sentences of one EXEC CICS command, and their tag. Anything it cannot place raises."""
        command = self.keyword()
        options = self.cics_options()
        given = dict(options)
        if len(given) != len({(n, str(v)) for n, v in options}):
            raise Stuck("twice")
        used = set()

        def has(*names):
            for name in names:
                if name in given:
                    used.add(name)
                    return name

        def value(*names):
            name = has(*names)
            if name and given[name] is None:
                raise Stuck(name)
            return given[name] if name else None

        def add(words, pattern, *names):
            found = value(*names)
            return P(pattern, words, found) if found is not None else words

        def file():
            found = value("DATASET", "FILE")
            if found is None:
                raise Stuck("file")
            return P("the file {0}", found)

        tag = "Action"
        if command == "SEND" and has("MAP"):
            words = add(P("Show the screen form {0}", value("MAP")), "{0}, filled with {1}", "FROM")
        elif command == "SEND" and (has("TEXT") or "FROM" in given):
            words = P("Show the text in {0} on the screen", value("FROM"))
        elif command == "RECEIVE" and has("MAP"):
            words = add(P("Read what was typed into the screen form {0}", value("MAP")), "{0}, and copy it into {1}", "INTO")
        elif command == "RECEIVE":
            words = P("Read what was typed into {0}", value("INTO"))
        elif command == "RETURN":
            tag = "Return"
            words = P("Leave this program and hand control back to the system")
            words = add(words, "{0}, to start the transaction {1} at the next input", "TRANSID")
            words = add(words, "{0}, keeping {1} for it", "COMMAREA")
        elif command in ("XCTL", "LINK"):
            program = value("PROGRAM")
            if program is None:
                raise Stuck("program")
            words = P("Hand over to the program {0}, without coming back" if command == "XCTL" else "Run the program {0}", program)
            tag = "Return" if command == "XCTL" else "Action"
            literal = re.fullmatch(r'"([\w-]+)\s*"', str(program))
            if literal:
                self.calls.append(dict(name=literal[1], line=t.line, usr=None, wanted=[literal[1]], args=0))
        elif command == "READ":
            words = P("Read a record of {0}", file())
            words = add(words, "{0}, looked up by {1}", "RIDFLD")
            words = add(words, "{0}, and copy it into {1}", "INTO")
        elif command in ("WRITE", "REWRITE"):
            record = value("FROM")
            words = P("Write {0} as a new record in {1}" if command == "WRITE" else "Save {0} over the old record in {1}", record, file())
            words = add(words, "{0}, looked up by {1}", "RIDFLD")
        elif command == "DELETE":
            words = add(P("Delete the current record of {0}", file()), "{0}, looked up by {1}", "RIDFLD")
        elif command in ("STARTBR", "RESETBR"):
            words = add(P("Start reading {0} in order", file()), "{0}, from the key {1}", "RIDFLD")
        elif command in ("READNEXT", "READPREV"):
            words = P("Read the next record of {0}" if command == "READNEXT" else "Read the previous record of {0}", file())
            words = add(words, "{0}, keeping its key in {1}", "RIDFLD")
            words = add(words, "{0}, and copy it into {1}", "INTO")
        elif command == "ENDBR":
            words = P("Stop reading {0} in order", file())
        elif command == "ASKTIME":
            words = add(P("Ask the system for the current time"), "{0}, and keep it in {1}", "ABSTIME")
        elif command == "FORMATTIME":
            when = value("ABSTIME")
            found = []
            for form, shown in (("YYYYMMDD", "year, month, day"), ("YYMMDD", "year, month, day"), ("MMDDYY", "month, day, year"), ("MMDDYYYY", "month, day, year"),
                                ("DDMMYY", "day, month, year"), ("DDMMYYYY", "day, month, year"), ("YYDDD", "year, day of the year"), ("YYYYDDD", "year, day of the year")):
                target = value(form)
                if target is not None:
                    found.append(P("Set {0} to the date in {1}, written as {2}", target, when, P(shown)))
            target = value("MILLISECONDS")
            if target is not None:
                found.append(P("Set {0} to the thousandths of a second in {1}", target, when))
            target = value("TIME")
            if target is not None:
                found.append(P("Set {0} to the time of day in {1}", target, when))
            if not found or when is None:
                raise Stuck("formattime")
            for name in ("DATESEP", "TIMESEP"):
                if has(name):
                    found[-1 if name == "TIMESEP" else 0] = P(CICS_EXTRAS[name], found[-1 if name == "TIMESEP" else 0], given[name] if given[name] is not None else P("a sign"))
            return [self.cics_extras(w, given, used) for w in found[:1]] + found[1:], tag
        elif command == "ABEND":
            tag = "Exit"
            words = P("Stop the program with an abnormal end")
        elif command == "SYNCPOINT":
            words = P("Undo all changes made since the last save point" if has("ROLLBACK") else "Keep all changes made so far")
        elif command == "HANDLE" and has("ABEND"):
            if has("CANCEL"):
                words = P("From here on, no longer catch a failure of the program")
            elif "LABEL" in given:
                label = value("LABEL")
                words = P("From here on, continue at {0} if something fails", label)
                self.calls.append(dict(name=str(label), line=t.line, usr=None, wanted=[str(label)], args=0))
            else:
                words = P("From here on, run the program {0} if this one fails", value("PROGRAM"))
        elif command in ("WRITEQ", "READQ") and has("TD", "TS"):
            queue = value("QUEUE", "QNAME")
            if command == "WRITEQ":
                words = P("Add {0} to the waiting list called {1}", value("FROM"), queue)
            else:
                words = P("Read the next entry of the waiting list called {0} into {1}", queue, value("INTO"))
        elif command == "ASSIGN":
            found = [P(shown, value(name)) for name, shown in (("APPLID", "Set {0} to the name of this application"), ("SYSID", "Set {0} to the name of this system"),
                                                              ("USERID", "Set {0} to the name of the signed-in user")) if name in given]
            if not found or len(used) != len(given):
                raise Stuck("assign")
            return found, tag
        elif command == "INQUIRE" and "PROGRAM" in given:
            words = P("Check whether the system knows the program {0}", value("PROGRAM"))
        elif command == "RETRIEVE":
            words = P("Set {0} to the data this task was started with", value("INTO"))
        else:
            raise Stuck(command)
        return [self.cics_extras(words, given, used)], tag

    def cics_extras(self, words, given, used):
        for name, found in given.items():
            if name in used:
                continue
            pattern = CICS_EXTRAS[name]
            if "{1}" in pattern:
                if found is None:
                    raise Stuck(name)
                words = P(pattern, words, found)
            elif found is None:
                words = P(pattern, words)
            else:
                raise Stuck(name)
        return words


def parse(reading):
    free = is_free(reading.code)
    found = words(reading, logical_lines(reading, free))
    reading.pieces = [(t.line, t.last, t.text) for t in found]
    reading.runs = False
    program = Program(reading, found, free)
    program.top_calls = []
    program.read()
    if program.top.rows:
        program.top.rows.sort(key=lambda r: r["line"])
        record = reading.top(program.top, False)
        record["calls"] = program.top_calls
    # A step on a line with signs that are no COBOL is a guess.
    bad = set(reading.trouble)
    for function in reading.functions:
        for row in function["rows"]:
            if row["tag"] != "Review" and row["line"] in bad:
                row.update(tag="Review", body=reading.keep(P("Not explained: {0}", code(reading.code[row["line"] - 1], 120))))
                reading.state[row["line"]] = 2
    used = sorted({t.up for t in found if t.kind == "word" and (t.up in VERBS or t.up in ENDERS or t.up in DIVISIONS or t.up in KEYWORDS)})
    return dict(words=used + [w.lower() for w in used])
