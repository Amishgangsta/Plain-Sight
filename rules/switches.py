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
"""Build switches in C and C#: #if … #else … #endif, and the other lines written for the compiler.

A parser sees one program, but such a file holds several. So those lines are read here and hidden from the parser, which
then reads the code on both sides of every switch. Where the two sides only make sense apart (each opens a brace, say),
the parser gets one of them and the other is read by itself afterwards."""
import bisect, re, time
from tree_sitter import Parser
from analyze_code import Steps
from phrases import P, code

# C: a backslash carries a comment on to the next line, and a quote that is never closed ends with its line.
# A sign inside a number, as in 1'000, is no quote. Spaces behind the backslash do not count.
JOIN = re.compile(rb"\\[ \t]*\n")
FOUND = re.compile(
    rb"""(?P<skip>(?<!\w)\.?\d(?:'?\w|\.)*|//(?:\\[ \t]*\n|[^\n])*|/\*.*?(?:\*/|\Z)|"(?:\\[ \t]*\n|\\.|[^"\\\n])*"?|'(?:\\[ \t]*\n|\\.|[^'\\\n])*'?)"""
    rb"""|^[ \t]*\#[ \t]*(?P<word>\w+)(?P<rest>(?:(?<=include)[ \t]*<[^>\n]*>|(?<=import)[ \t]*<[^>\n]*>|(?<!\w)\.?\d(?:'?\w|\.)*|\\[ \t]*\n|/\*.*?(?:\*/|\Z)|//(?:\\[ \t]*\n|[^\n])*|"(?:\\[ \t]*\n|\\.|[^"\\\n])*"?|'(?:\\[ \t]*\n|\\.|[^'\\\n])*'?|[^\n])*)""",
    re.S | re.M | re.X)
# C#: such a line ends with the line, whatever stands in it.
SHARP = re.compile(
    rb"""(?P<skip>//[^\n]*|/\*.*?(?:\*/|\Z)|(?:\$@|@\$?)"(?:[^"]|"")*"|\"{3,}.*?(?:\"{3,}|\Z)|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')"""
    rb"""|^[ \t]*\#[ \t]*(?P<word>\w+)(?P<rest>[^\n]*)""",
    re.S | re.M | re.X)
OPEN, NEXT = (b"if", b"ifdef", b"ifndef"), (b"elif", b"else", b"elifdef", b"elifndef")
# A name in capitals, perhaps with values, that is no code but a note for the compiler: in front of a type and a name;
# behind the head of a function; in (NAME *pointer); between a type and the name of a function.
MARK = re.compile(rb"""(?<=\n)[ \t]*(?:(?:extern|static|const)[ \t]+)?(?P<a>[A-Z_][A-Z0-9_]{2,}|__\w+)\b(?:[ \t]*\([^()\n]*\))?(?=\s+[A-Za-z_][\w\s*]*[\s*(]\w)
    |(?<=\))\s*(?P<b>[A-Z_][A-Z0-9_]{2,}|__\w+)\b(?:[ \t]*\([^()\n]*\))?(?=\s*[;{\n])
    |(?<=\()[ \t]*(?P<c>[A-Z_][A-Z0-9_]{2,}|__\w+)(?=[ \t]*\*|[ \t]+(?:const|unsigned|signed|struct|char|int)\b)|(?<=[\w*])[ \t]+(?P<d>[A-Z_][A-Z0-9_]{2,}|__\w+)(?=[ \t]+\w+[ \t]*\()
    |(?<=\n)(?P<e>(?!(?:static|const|unsigned|signed|struct|enum|union|extern|inline|volatile|long|short|register|typedef|return|else|case|goto|do)\b)[a-z_]\w+)(?=[ \t]+(?:(?:const|unsigned|struct|static)[ \t]+)*\w+[\s*]+\w+[ \t]*\()""", re.X)
# What a shortcut is handed that is no value: a sign, or a type of several words. cast(char *, p), intop(+, a, b)
ODD = re.compile(rb"(?<=[(,])(?P<space>\s*)(?P<odd>[-+*/%&|^<>=]{1,3}|(?:[A-Za-z_]\w*[ \t]+)*[A-Za-z_]\w*[ \t]*\*+|(?:[A-Za-z_]\w*[ \t]+)+[A-Za-z_]\w*)(?=\s*[,)])")
STATEMENT = re.compile(rb"\s*(?:if|else|while|for|do|switch|case|return)\b")


def marks(data):
    """(name, start, end) of every such note."""
    for m in MARK.finditer(data):
        if m["b"] and STATEMENT.match(data, max(data.rfind(c, 0, m.start()) for c in (b";", b"{", b"}", b"\n\n")) + 1):
            continue  # if (x) NAME; is a step, not a note
        kind = m.lastgroup
        yield m[kind], m.start(kind), m.end()


def near(wrong, reach=300):
    """A quick test for whether a place lies in or close to one of these (start, end)."""
    starts, ends = [], []
    for a, b in sorted(wrong):
        if ends and a - reach <= ends[-1]:
            ends[-1] = max(ends[-1], b + reach)
        else:
            starts.append(a - reach)
            ends.append(b + reach)

    def test(place):
        i = bisect.bisect_right(starts, place) - 1
        return i >= 0 and place <= ends[i]

    return test


ALONE = re.compile(rb"(?:(?<=[;{}\n):])[ \t]*\n|\A\s*)[ \t]*(?P<name>[A-Z_][A-Z0-9_]+)[ \t]*(?:(?P<given>\((?:[^;{}()]|\([^()]*\))*\))[ \t]*(?=\n(?!\s*[{|&+=?:,]))|[ \t]*(?=\n(?!\s*[|&+=?:,(])))")
BUSY = 4  # seconds spent at most on trying which side of a switch reads best


class Branch:
    def __init__(self, line, start, outer):
        self.line, self.start, self.outer = line, start, outer
        self.last = self.end = None


class Switches:
    """The lines for the compiler in one file, and the code between them."""

    def __init__(self, reading, loose=False):
        self.loose = loose  # the language has shortcuts (#define) that can stand anywhere
        self.r, self.found, self.groups, self.asides, self.alone = reading, [], [], [], []
        data, at, line, open_ = reading.data, 0, 1, []
        for m in (FOUND if loose else SHARP).finditer(data):
            if not m["word"]:
                continue
            line += data.count(b"\n", at, m.start())
            at = m.start()
            last = line + data.count(b"\n", m.start(), m.end())
            word, branch = m["word"], None
            if word in OPEN:
                branch = Branch(last, m.end(), open_[-1] if open_ else None)
                open_.append([branch])
                self.groups.append(open_[-1])
            elif word in NEXT and open_:
                open_[-1][-1].last, open_[-1][-1].end = line - 1, m.start()
                branch = Branch(last, m.end(), open_[-1][0].outer)
                open_[-1].append(branch)
            elif word == b"endif" and open_:
                group = open_.pop()
                group[-1].last, group[-1].end = line - 1, m.start()
            rest = m["rest"]
            if loose:
                rest = re.sub(rb"""(\A[ \t]*<[^>\n]*>|(?<!\w)\.?\d(?:'?\w|\.)*|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|/\*.*?(?:\*/|\Z)|(?<!:)//[^\n]*""", lambda c: c[1] or b" ", JOIN.sub(b" ", rest), flags=re.S)
            elif word not in (b"region", b"endregion", b"error", b"warning"):
                rest = re.sub(rb"/\*.*?\*/|(?<!:)//.*", b" ", rest)
            self.found.append((line, last, word.decode(), " ".join(rest.decode("utf-8", "replace").split()), branch, m.start(), m.end()))
        for group in open_:  # never closed: up to the end of the file
            group[-1].last, group[-1].end = len(reading.code), len(data)

    @staticmethod
    def blank(data, first, last):
        data[first:last] = re.sub(rb"[^\n]", b" ", bytes(data[first:last]))

    def balance(self, data):
        """How many braces this code opens more than it closes."""
        bare = (FOUND if self.loose else SHARP).sub(b"", data)
        return bare.count(b"{") - bare.count(b"}")

    def keep(self, data, group, kept):
        for branch in group:
            if branch is not kept:
                self.blank(data, branch.start, branch.end)
                if self.r.data[branch.start : branch.end].strip():
                    self.asides.append(branch)

    def prepare(self, grammar):
        """The file for the parser: the same length, without the lines for the compiler."""
        data = bytearray(self.r.data)
        for *_, first, last in self.found:
            self.blank(data, first, last)
        if self.loose and b"\\" in self.r.data:  # a line with only a backslash says nothing; in a text or comment it stays
            held = [m.span() for m in FOUND.finditer(self.r.data) if m["skip"] and b"\\" in m["skip"]]
            for m in re.finditer(rb"^[ \t]*\\[ \t]*$", self.r.data, re.M):
                if not any(a < m.end() and m.start() < b for a, b in held):
                    self.blank(data, m.start(), m.end())
        for m in FOUND.finditer(self.r.data) if self.loose and (b"/*" in self.r.data or b"\\" in self.r.data) else ():
            if m["skip"] and m["skip"][:1] == b"'" and b"/*" in m["skip"]:  # it's in src/* begins no comment, but the parser would see one
                data[m.start() : m.end()] = data[m.start() : m.end()].replace(b"/*", b"/ ")
            elif m["skip"] and m["skip"][:2] == b"//" and b"\n" in m["skip"]:  # a comment carried on: its further lines get a sign of their own
                data[m.start() : m.end()] = re.sub(rb"\n[^\n]{2}", b"\n//", m["skip"])
        parser = Parser(grammar)
        self.parser = parser
        # Two sides that each open (or close) a brace cannot both stand in one program: the first one is taken.
        for group in reversed(self.groups):
            if len(group) > 1 and any(self.balance(bytes(data[b.start : b.end])) for b in group):
                self.keep(data, group, group[0])
        wrong = self.errors(parser, data) if self.groups or self.loose else None
        if not wrong:
            return bytes(data)
        until = time.monotonic() + BUSY
        if self.loose:
            data, wrong = self.without_marks(parser, data, wrong, until)
        for group in self.groups:
            if not wrong:
                break
            if not any(a < group[-1].end and b >= group[0].start for a, b in wrong) or any(b in self.asides for b in group):
                continue
            best = None
            for keep in [*group, None]:  # one side at a time, or none of them
                if len(group) == 1 and keep:
                    continue
                trial, hidden = bytearray(data), 0
                for branch in group:
                    if branch is not keep:
                        hidden += len(b"".join(bytes(data[branch.start : branch.end]).split()))
                        self.blank(trial, branch.start, branch.end)
                left = self.errors(parser, trial)
                cost = self.size(left) + hidden  # hiding half the file to be rid of one error is no gain
                if cost < (best[0] if best else self.size(wrong)):
                    best = cost, left, trial, keep
                if not left or time.monotonic() > until:
                    break
            if best:
                _, wrong, data, keep = best
                self.keep(data, group, keep)
            if time.monotonic() > until:
                break
        return bytes(self.without_marks(parser, data, wrong, until)[0] if self.loose and wrong else data)

    def without_marks(self, parser, data, wrong, until):
        """Shortcuts the parser stumbles over are hidden from it, where that helps: notes for the compiler, such as
        LIB_API int f(void), and shortcuts alone on their line without an end, such as LIBM_DD(acos)."""
        trial, close = bytearray(data), near(wrong)
        for m in ODD.finditer(bytes(data)):
            if close(m.start("odd")):
                trial[m.start("odd") : m.end("odd")] = re.sub(rb"[^\w\n]", b"_", m["odd"])  # one word for the parser; the text shown stays
        if trial != data:
            left = self.errors(parser, trial)
            if self.size(left) < self.size(wrong):
                data, wrong, close = trial, left, near(left)
        found = {}
        for name, start, end in marks(bytes(data)):
            found.setdefault((name, False), []).append((start, end, None))
        for m in ALONE.finditer(data):
            found.setdefault((m["name"], True), []).append((m.start("name"), m.end(), m))
        # A line of its own without an end is never plain C: all of those at once first, then name by name.
        every = [place for (_, alone), places in found.items() if alone for place in places]
        for places in ([every] if every else []) + sorted(found.values(), key=len, reverse=True):
            if places[0][2] in self.alone:
                continue
            if not any(close(start) for start, _, _ in places):
                continue
            trial = bytearray(data)
            for start, end, _ in places:
                self.blank(trial, start, end)
            left = self.errors(parser, trial)
            if self.size(left) < self.size(wrong):
                data, wrong, close = trial, left, near(left)
                self.alone += [m for *_, m in places if m]
            if not wrong or time.monotonic() > until:
                break
        return data, wrong

    @staticmethod
    def size(wrong):
        return sum(b - a + 1 for a, b in wrong)

    @staticmethod
    def errors(parser, data):
        """Where the parser could not make sense of this, as (start, end)."""
        root, out = parser.parse(bytes(data)).root_node, []
        stack = [root] if root.has_error else []
        while stack:
            n = stack.pop()
            if n.is_missing or n.is_error and not n.children:
                out.append((n.start_byte, n.end_byte))
            elif n.is_error:  # what stands in it by itself is lost; whole parts inside it were understood
                out += [(c.start_byte, c.end_byte) for c in n.children if not c.children] or [(n.start_byte, n.start_byte)]
                stack.extend(c for c in n.children if c.children)
            elif n.has_error:
                stack.extend(n.children)
        return out

    def explain(self, rules, describe):
        """After the program itself: the sides left out above, then every line for the compiler."""
        for m in self.alone:
            line = self.r.data.count(b"\n", 0, m.start("name")) + 1
            name, given = m["name"].decode(), " ".join(m["given"].decode("utf-8", "replace").strip("() ").split()) if m["given"] else ""
            self.r.note(line, line + bytes(m[0]).strip().count(b"\n"), P("Use the shortcut {0} with {1}", name, given) if given else P("Use the shortcut {0}", name))
        for branch in self.asides:
            data = bytearray(self.r.data[branch.start : branch.end])
            for *_, first, last in self.found:
                if branch.start <= first and last <= branch.end:
                    self.blank(data, first - branch.start, last - branch.start)
            left_open = max(0, self.balance(bytes(data)))  # a side that opens a block is read as if it ended here
            with self.r.instead(b"\n" * (branch.line - 1) + bytes(data) + b"}" * left_open + b"\n") as part:
                root = self.parser.parse(part).root_node
                for m in FOUND.finditer(bytes(data)):
                    if m[0][:1] == b"/":
                        self.blank(data, *m.span())
                self.r.spare += [n for n, line in enumerate(bytes(data).split(b"\n"), branch.line) if re.search(rb"\w", line)]
                if root.has_error or not root.named_children:
                    continue
                steps = Steps(self.r, P("the program"))
                rules.cut = left_open > 0
                rules.block_of(root, steps)
                rules.cut = False
                self.r.asides.append(steps.rows)
        # #ifndef X, #define X at the top and #endif at the very end only keep the file from being taken in twice.
        guard, top = (), [f for f in self.found if f[2] != "pragma"][:2]
        if len(top) == 2 and top[0][2] in ("ifndef", "if") and top[1][2] == "define" and top[0][3].strip("!() ").replace("defined", "").strip("( ") == top[1][3] \
                and self.found[-1][2] == "endif" and self.groups[0][-1].last == self.found[-1][0] - 1 and len(self.groups[0]) == 1:
            guard = self.found.index(top[0]), self.found.index(top[1])
        for number, (line, last, word, rest, branch, *at) in enumerate(self.found):
            if number in guard:
                words = P("Take this file in only once") if number == guard[0] else None
            else:
                words = self.words(word, rest, branch) if branch else describe(word, rest, line, last, *at)
            if isinstance(words, list):
                self.r.asides.append(words)
            else:
                self.r.note(line, last, words)

    def words(self, word, rest, branch):
        first, last = branch.line + 1, branch.last
        lines = P("lines {0} to {1}", first, last) if last > first else P("line {0}", first)
        if word == "else":
            return P("Otherwise: {0}", lines)
        plain = re.fullmatch(r"(!?)\s*(?:defined\s*\(?\s*)?([A-Za-z_]\w*)\s*\)?", rest)
        other = word.startswith("elif")
        if not plain:
            return P("Otherwise, only when this holds while the program is built, {0}: {1}" if other else "Only when this holds while the program is built, {0}: {1}", code(rest), lines)
        if word in ("ifndef", "elifndef") or plain[1]:
            return P("Otherwise, only when the program is built without {0}: {1}" if other else "Only when the program is built without {0}: {1}", plain[2], lines)
        return P("Otherwise, only when the program is built with {0}: {1}" if other else "Only when the program is built with {0}: {1}", plain[2], lines)
