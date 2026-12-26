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
"""PowerShell (Windows PowerShell 5.1 and PowerShell 7). The bundled parser stumbles over everyday code (a comma after a
command, an empty { }, a path written after a variable), so this file reads the text itself: first into a small tree,
then into everyday steps. What it cannot read is marked, never guessed."""
import bisect, re
from analyze_code import Steps
from phrases import CALLS, FUNCTIONS, P, Phrase, Act, as_step, assign, bare, call, capital, closed, few, inside, item, listed, member, new, q, sentences, set_to, THIS
from rules.common import YES_OR_NO, Common
from rules.powershell_words import (ALIASES, ARITHMETIC, AUTOMATIC, NOT_SWITCHES, OPPOSITES, POSITIONS, PROGRAMS, SCOPES, SWITCHES, TESTING, TEST_WORDS,
                                    TYPES, sentence)


class Bad(Exception):
    """This statement could not be read."""


class N:
    """A part of the file: its kind, where it begins and ends, and what it holds."""

    def __init__(self, kind, s, e, **more):
        self.kind, self.s, self.e = kind, s, e
        self.__dict__.update(more)


# PowerShell takes the typographic quotes and dashes a word processor writes for the plain ones.
SINGLE, DOUBLE, DASH = "'‘’‚‛", '"“”„', "-–—―"
BLANK = re.compile(r"(?:[ \t\f\v\xa0\ufeff]+|`\n|`(?=[ \t]))*")
WORD = re.compile(r"[A-Za-z_][\w-]*")
VARIABLE = re.compile(r"\$(?:\{(?:`.|[^}`])*\}|(?:\w+:(?!:))?[\w?]+|[$^?])")
INSIDE = re.compile(r"\$(?:\{(?:`.|[^}`])*\}|(?:\w+:(?=[\w?]))?[\w?]+|[$^?])")  # a variable inside a text
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "e": "\x1b"}
BLANK_HERE = re.compile(r"[ \t]*")
STEPPED = re.compile(r"(?:\+\+|--)(?=[ \t]*(?:[;)}\n\r|#]|$))")
SPLAT = re.compile(r"@(?:\w+:)?\w+")
NUMBER = re.compile(r"(?:0[xX][0-9a-fA-F]+|0[bB][01]+|(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?)(?:[uU]?[lLsSyY]|[uU]|[dDnN])?(?:[kKmMgGtTpP][bB])?")
OPERATOR = re.compile("[%s]([A-Za-z]+)" % DASH)
REDIRECT = re.compile(r"([1-6*])?(>>?)(&[12])?|<")
PARAMETER = re.compile("[%s](?=[A-Za-z_?])([A-Za-z_?][\\w?-]*)(:)?" % DASH)
MEMBER = re.compile(r"\w+")
LABEL = re.compile(r":(\w+)")
COMMAND = re.compile(r"[^\s{}();,|&<>'\"`=$][^\s{}();,|&<>'\"`]*")
NAMED_WORD = re.compile(r"[^\s(){};,|&]+")
ASSIGNING = re.compile(r"(\+|-|\*|/|%|\?\?)?=")
BASE_NAME = re.compile(r"[\w.]+(?:\[[^\]\n{]*\])?")
MODIFIER = re.compile(r"(static|hidden)\b", re.I)
ATTRIBUTE = re.compile(r"\[\s*([A-Za-z_][\w.]*)\s*\(")
TABLE_KEY = re.compile(r"[\w.-]+(?=\s*=)")
STRUCTURE = set("if while do for foreach switch try trap throw return exit break continue function filter workflow class enum data param begin process end clean dynamicparam using else elseif catch finally".split())


def bare_name(written):
    """The name of a variable without its $ and the braces that allow any sign in it."""
    name = written[1:]
    return name[1:-1].replace("`", "") if name.startswith("{") else name


def keyword(word):
    return re.compile(word + r"\b", re.I)


TYPED = keyword("(?:class|enum)")
ELSEIF, ELSE, IN, CATCH, FINALLY, PARAM, BASE, UNTIL = map(keyword, ("elseif", "else", "in", "catch", "finally", "param", "base", "(while|until)"))

LOGICAL = {"and", "or", "xor"}
BITS = {"band", "bor", "bxor"}
# Every comparison can be written with c (capitals count) or i (they do not) in front.
PLAIN_COMPARE = "eq ne gt ge lt le like notlike match notmatch contains notcontains in notin replace split".split()
COMPARE = {*PLAIN_COMPARE, *("c" + x for x in PLAIN_COMPARE), *("i" + x for x in PLAIN_COMPARE), "join", "is", "isnot", "as", "shl", "shr"}
PREFIX = {"not", "bnot", "split", "join", "csplit", "isplit"}


class Parser:
    def __init__(self, text, trouble):
        self.t, self.n, self.i = text, len(text), 0
        self.trouble, self.depth = trouble, 0
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]
        self.comments = {}  # start -> end
        self.commands = []  # every command and method call, for the links

    def line(self, at):
        return bisect.bisect_right(self.starts, at)

    # ---- Signs ----
    def at(self, k=0):
        j = self.i + k
        return self.t[j] if j < self.n else ""

    def has(self, s):
        return self.t.startswith(s, self.i)

    def skip(self, lines=False):
        """Over blanks and comments; with `lines`, over line ends too."""
        t = self.t
        while True:
            self.i = BLANK.match(t, self.i).end()
            c = t[self.i] if self.i < self.n else ""
            if c == "#":
                end = t.find("\n", self.i)
                end = self.n if end < 0 else end
                self.comments[self.i] = end
                self.i = end
            elif c == "<" and t.startswith("<#", self.i):
                end = t.find("#>", self.i + 2)
                if end < 0:
                    raise Bad()
                self.comments[self.i] = end + 2
                self.i = end + 2
            elif lines and c == "\n":
                self.i += 1
            else:
                return

    def need(self, s, lines=True):
        self.skip(lines)
        if not self.has(s):
            raise Bad()
        self.i += len(s)

    def ahead(self, pattern, lines=True):
        """A look past blank lines; the place is kept only when the pattern is there."""
        kept = self.i
        self.skip(lines)
        m = pattern.match(self.t, self.i)
        if m:
            self.i = m.end()
            return m
        self.i = kept

    def deeper(self):
        self.depth += 1
        if self.depth > 150:
            raise RecursionError

    # ---- Statements ----
    def statements(self, close=""):
        out = []
        while True:
            start, depth = self.i, self.depth
            try:
                self.skip(True)
                c = self.at()
                if not c:
                    if close:
                        raise Bad()
                    return out
                if c == close:
                    return out
                if c == ";":
                    self.i += 1
                    continue
                start = self.i
                if c in ")}":
                    raise Bad()
                node = self.statement()
                self.skip()
                closed_block = node.kind in BRACED and self.t[node.e - 1] == "}"
                if node.kind != "param" and not closed_block and self.at() not in ("", "\n", ";", "}", ")", "&"):
                    raise Bad()
                out.append(node)
            except Bad:
                if close and self.i >= self.n:
                    raise
                self.depth = depth
                out.append(self.recover(start, close))

    def recover(self, start, close):
        """Pass over what could not be read: to the end of its line, or past the braces opened on it."""
        t, i, depth = self.t, start, 0
        while i < self.n:
            c = t[i]
            if c == "#" and (i == 0 or t[i - 1] in " \t\n;({"):
                j = t.find("\n", i)
                i = self.n if j < 0 else j
                continue
            if c in SINGLE + DOUBLE:
                j = t.find(c, i + 1)
                if j > 0 and "\n" not in t[i:j]:
                    i = j
            elif c == "`":
                i += 1
            elif c in "{(":
                depth += 1
            elif c in "})":
                if depth == 0:
                    if c == close:
                        break
                else:
                    depth -= 1
            elif c == "\n" and depth == 0 and i > start:
                break
            i += 1
        self.i = max(i, start + 1)
        end = start + 1
        k = self.i - 1
        while k > start and t[k] in " \t\n":
            k -= 1
        end = max(end, k + 1)
        self.trouble.append(self.line(start))
        return N("bad", start, end)

    def block(self):
        self.need("{")
        start = self.i - 1
        self.deeper()
        body = self.statements("}")
        self.depth -= 1
        self.need("}")
        return N("block", start, self.i, body=body)

    def statement(self):
        start = self.i
        label = None
        if self.at() == ":":
            m = LABEL.match(self.t, self.i)
            if not m:
                raise Bad()
            label, self.i = m[1], m.end()
            self.skip(True)
        m = WORD.match(self.t, self.i)
        if m and m[0].lower() in STRUCTURE and self.t[m.end() : m.end() + 1] not in (".", "\\", "/", ":", "="):
            kept, self.i = self.i, m.end()
            read = getattr(self, "st_" + m[0].lower(), None)
            node = read and read(start)
            if node:
                if label:
                    node.label = label
                return node
            self.i = kept
        if label:
            raise Bad()
        if self.at() == "[":
            node = self.attributed(start)
            if node:
                return node
        return self.chain()

    def condition(self):
        self.need("(")
        self.skip(True)
        out = self.chain()
        self.need(")")
        return out

    def st_if(self, start):
        arms = [(start, self.condition(), self.block())]
        other = None
        while True:
            if self.ahead(ELSEIF):
                s = self.i - 6
                arms.append((s, self.condition(), self.block()))
            elif self.ahead(ELSE):
                s = self.i - 4
                other = (s, self.block())
                break
            else:
                break
        return N("if", start, self.i, arms=arms, other=other)

    def st_else(self, start):
        raise Bad()

    st_elseif = st_catch = st_finally = st_else

    def st_while(self, start):
        test = self.condition()
        body = self.block()
        return N("while", start, self.i, test=test, body=body, label=None)

    def st_do(self, start):
        body = self.block()
        m = self.ahead(UNTIL)
        if not m:
            raise Bad()
        test = self.condition()
        return N("do", start, self.i, body=body, test=test, until=m[1].lower() == "until", label=None)

    def st_for(self, start):
        self.need("(")
        parts = [None, None, None]
        k = 0
        while True:
            self.skip(True)
            if self.at() == ")":
                self.i += 1
                break
            if self.at() == ";":
                self.i += 1
                k += 1
                continue
            if k > 2 or parts[k] is not None:
                k += 1
                if k > 2:
                    raise Bad()
            parts[k] = self.chain()
        body = self.block()
        return N("for", start, self.i, init=parts[0], test=parts[1], step=parts[2], body=body, label=None)

    def st_foreach(self, start):
        parallel = False
        while True:
            self.skip()
            m = PARAMETER.match(self.t, self.i)
            if not m:
                break
            parallel = True
            self.i = m.end()
            self.skip()
            if self.at().isdigit():
                self.primary()
        if self.at() != "(":
            return None
        self.i += 1
        self.skip(True)
        m = VARIABLE.match(self.t, self.i)
        if not m:
            raise Bad()
        var = N("var", self.i, m.end(), name=bare_name(m[0]))
        self.i = m.end()
        if not self.ahead(IN):
            raise Bad()
        self.skip(True)
        of = self.chain()
        self.need(")")
        body = self.block()
        return N("foreach", start, self.i, var=var, of=of, body=body, label=None, parallel=parallel)

    def st_switch(self, start):
        flags, path, subject = [], None, None
        while True:
            self.skip(True)
            m = PARAMETER.match(self.t, self.i)
            if not m:
                break
            self.i = m.end()
            flags.append(m[1].lower())
            if m[1].lower() == "file":
                self.skip()
                path = self.argument()
        if path is None:
            subject = self.condition()
        self.need("{")
        clauses = []
        while True:
            self.skip(True)
            if self.at() == ";":
                self.i += 1
                continue
            if self.at() == "}":
                self.i += 1
                break
            s = self.i
            if not self.at():
                raise Bad()
            test = self.scriptblock() if self.at() == "{" else self.argument()
            body = self.block()
            clauses.append((s, test, body))
        return N("switch", start, self.i, flags=flags, path=path, subject=subject, clauses=clauses, label=None)

    def st_try(self, start):
        body = self.block()
        catches, final = [], None
        while True:
            if self.ahead(CATCH):
                s = self.i - 5
                kinds = []
                while True:
                    self.skip(True)
                    if self.at() != "[":
                        break
                    kinds.append(self.type_literal())
                    self.skip(True)
                    if self.at() == ",":
                        self.i += 1
                catches.append((s, kinds, self.block()))
            elif self.ahead(FINALLY):
                s = self.i - 7
                final = (s, self.block())
                break
            else:
                break
        if not catches and not final:
            raise Bad()
        return N("try", start, self.i, body=body, catches=catches, final=final)

    def st_trap(self, start):
        self.skip(True)
        kind = self.type_literal() if self.at() == "[" else None
        body = self.block()
        return N("trap", start, self.i, type=kind, body=body)

    def flow(self, kind, start):
        end = self.i
        self.skip()
        value = None
        if self.at() not in ("", "\n", ";", "}", ")"):
            value = self.statement()
            end = self.i
        return N(kind, start, end, value=value)

    def st_throw(self, start):
        return self.flow("throw", start)

    def st_return(self, start):
        return self.flow("return", start)

    def st_exit(self, start):
        return self.flow("exit", start)

    def jump(self, kind, start):
        end = self.i
        self.skip()
        label = None
        if self.at() not in ("", "\n", ";", "}", ")"):
            m = MEMBER.match(self.t, self.i)
            if not m:
                raise Bad()
            label, self.i, end = m[0], m.end(), m.end()
        return N(kind, start, end, label=label)

    def st_break(self, start):
        return self.jump("break", start)

    def st_continue(self, start):
        return self.jump("continue", start)

    def st_function(self, start, kind="function"):
        self.skip()
        m = NAMED_WORD.match(self.t, self.i)
        if not m:
            raise Bad()
        name, self.i = m[0], m.end()
        name = re.sub(r"^(?:global|script|local|private):", "", name, flags=re.I)
        self.skip(True)
        params = self.parameters() if self.at() == "(" else []
        body = self.block()
        return N("function", start, self.i, name=name, params=params, body=body, what=kind)

    def st_filter(self, start):
        return self.st_function(start, "filter")

    st_workflow = st_function

    def st_class(self, start):
        self.skip()
        m = WORD.match(self.t, self.i)
        if not m:
            return None
        name, self.i = m[0], m.end()
        bases = []
        self.skip(True)
        if self.at() == ":":
            self.i += 1
            while True:
                self.skip(True)
                m = BASE_NAME.match(self.t, self.i)
                if not m:
                    raise Bad()
                bases.append(m[0])
                self.i = m.end()
                self.skip(True)
                if self.at() != ",":
                    break
                self.i += 1
        self.need("{")
        members = []
        while True:
            self.skip(True)
            if self.at() == ";":
                self.i += 1
                continue
            if self.at() == "}":
                self.i += 1
                break
            if not self.at():
                raise Bad()
            s, depth = self.i, self.depth
            try:
                members.append(self.class_member(name))
            except Bad:
                self.depth = depth
                members.append(self.recover(s, "}"))
        return N("class", start, self.i, name=name, bases=bases, members=members)

    def class_member(self, owner):
        start = self.i
        static = hidden = False
        kind, attributes = None, []
        while True:
            self.skip(True)
            m = MODIFIER.match(self.t, self.i)
            if m:
                static = static or m[1].lower() == "static"
                hidden = hidden or m[1].lower() == "hidden"
                self.i = m.end()
            elif self.at() == "[":
                found = self.bracketed_part()
                if found.kind == "attribute":
                    attributes.append(found)
                else:
                    kind = found
            else:
                break
        m = VARIABLE.match(self.t, self.i)
        if m:
            self.i = m.end()
            default, end = None, self.i
            self.skip()
            if self.at() == "=":
                self.i += 1
                self.skip(True)
                default = self.chain()
                end = self.i
            return N("property", start, end, name=bare_name(m[0]), type=kind, default=default, static=static, hidden=hidden, attributes=attributes)
        m = WORD.match(self.t, self.i)
        if not m:
            raise Bad()
        name, self.i = m[0], m.end()
        self.skip()
        if self.at() != "(":
            raise Bad()
        params = self.parameters()
        base = None
        self.skip(True)
        if self.at() == ":":
            self.i += 1
            if not self.ahead(BASE):
                raise Bad()
            self.skip(True)
            base = self.arguments("(", ")")
        body = self.block()
        return N("method", start, self.i, name=name, params=params, body=body, type=kind, static=static, base=base, constructor=name.lower() == owner.lower())

    def st_enum(self, start):
        self.skip()
        m = WORD.match(self.t, self.i)
        if not m:
            return None
        name, self.i = m[0], m.end()
        self.skip(True)
        if self.at() == ":":
            self.i += 1
            self.skip(True)
            m = MEMBER.match(self.t, self.i)
            self.i = m.end() if m else self.i
        self.need("{")
        members = []
        while True:
            self.skip(True)
            if self.at() == ";":
                self.i += 1
                continue
            if self.at() == "}":
                self.i += 1
                break
            m = WORD.match(self.t, self.i)
            if not m:
                raise Bad()
            s, self.i = self.i, m.end()
            value, end = None, self.i
            self.skip()
            if self.at() == "=":
                self.i += 1
                self.skip(True)
                value = self.expression()
                end = self.i
            members.append(N("choice", s, end, name=m[0], value=value))
        return N("enum", start, self.i, name=name, members=members)

    def st_param(self, start):
        self.skip(True)
        if self.at() != "(":
            return None
        params = self.parameters()
        return N("param", start, self.i, params=params, attributes=[])

    def named(self, start):
        word = WORD.match(self.t, start)[0].lower()
        kept = self.i
        self.skip(True)
        if self.at() != "{":
            self.i = kept
            return None
        body = self.block()
        return N("named", start, self.i, word=word, body=body)

    st_begin = st_process = st_end = st_clean = st_dynamicparam = named

    def st_using(self, start):
        m = re.compile(r"[ \t]+(namespace|module|assembly)[ \t]+", re.I).match(self.t, self.i)
        if not m:
            return None
        self.i = m.end()
        of = self.argument()
        return N("using", start, self.i, what=m[1].lower(), of=of)

    def attributed(self, start):
        """[CmdletBinding()] param(…): attributes before the parameters of a script or function."""
        kept, found, depth = self.i, [], self.depth
        try:
            while self.at() == "[":
                part = self.bracketed_part()
                if part.kind != "attribute":
                    break
                found.append(part)
                self.skip(True)
            if found and self.ahead(PARAM):
                node = self.st_param(start)
                if node:
                    node.attributes = found
                    return node
            elif found:
                m = self.ahead(TYPED)
                node = m and getattr(self, "st_" + m[0].lower())(self.i - len(m[0]))
                if node:
                    node.attributes, node.s = found, start
                    return node
                self.skip(True)
                if self.at() == "$":  # [Attribute()] $x = …
                    node = self.chain()
                    node.attributes = found
                    return node
        except Bad:
            self.depth = depth
        self.i = kept

    # ---- Types, attributes and parameters ----
    def brackets(self):
        """The text between [ and its ], with the brackets inside it."""
        start, depth = self.i, 0
        t = self.t
        while self.i < self.n:
            c = t[self.i]
            if c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if not depth:
                    self.i += 1
                    return t[start + 1 : self.i - 1]
            elif c in "{};$" or self.i - start > 300:
                break
            self.i += 1
        raise Bad()

    def type_literal(self):
        start = self.i
        inner = self.brackets().strip()
        if not re.fullmatch(r"[A-Za-z_][\w.+`]*(?:\s*\[[\w.+`,\s\[\]]*\])?", inner):
            raise Bad()
        return N("type", start, self.i, name=re.sub(r"\s+", "", inner))

    def bracketed_part(self):
        """[int], [string[]] or [Parameter(Mandatory = $true)]."""
        start = self.i
        m = ATTRIBUTE.match(self.t, self.i)
        if not m:
            return self.type_literal()
        self.i = m.end()
        args = []
        while True:
            self.skip(True)
            if self.at() == ")":
                self.i += 1
                break
            if self.at() == ",":
                self.i += 1
                continue
            if not self.at():
                raise Bad()
            key = WORD.match(self.t, self.i)
            if key:
                self.i = key.end()
                self.skip(True)
                if self.at() == "=":
                    self.i += 1
                    self.skip(True)
                    args.append((key[0], self.expression(commas=False)))
                else:
                    args.append((key[0], None))
            else:
                args.append((None, self.expression(commas=False)))
        self.need("]")
        return N("attribute", start, self.i, name=m[1], args=args)

    def parameters(self):
        self.need("(")
        out = []
        while True:
            self.skip(True)
            if self.at() == ")":
                self.i += 1
                return out
            if self.at() == ",":
                self.i += 1
                continue
            start = self.i
            attributes, kind = [], None
            while self.at() == "[":
                part = self.bracketed_part()
                if part.kind == "attribute":
                    attributes.append(part)
                else:
                    kind = part
                self.skip(True)
            m = VARIABLE.match(self.t, self.i)
            if not m:
                raise Bad()
            self.i = m.end()
            default, end = None, self.i
            self.skip(True)
            if self.at() == "=":
                self.i += 1
                self.skip(True)
                default = self.expression(commas=False)
                end = self.i
                self.skip(True)
            out.append(N("parameter", start, end, name=bare_name(m[0]), type=kind, default=default, attributes=attributes))
            if self.at() not in (",", ")"):
                raise Bad()

    # ---- Pipelines ----
    def chain(self):
        start = self.i
        first = self.pipeline()
        count = 0
        while True:
            kept = self.i
            self.skip()
            if self.has("&&") or self.has("||"):
                count += 1
                if count > 20:
                    raise RecursionError
                op = self.t[self.i : self.i + 2]
                self.i += 2
                self.skip(True)
                first = N("andor", start, 0, op=op, a=first, b=self.pipeline())
                first.e = self.i
            elif self.at() == "&":
                self.i += 1
                return N("background", start, self.i, of=first)
            else:
                self.i = kept
                return first

    def pipeline(self):
        start = self.i
        first = self.element()
        if first.kind != "command":
            kept = self.i
            self.skip()
            if first.kind in ("var", "member", "index") and (self.has("++") or self.has("--")):
                up = self.at() == "+"
                self.i += 2
                return N("step", start, self.i, of=first, up=up)
            m = ASSIGNING.match(self.t, self.i)
            if first.kind == "paren" and first.of.kind == "array":
                first = first.of
            if m and first.kind in ("var", "member", "index", "cast", "array", "static"):
                self.i = m.end()
                self.skip(True)
                self.deeper()
                value = self.statement()
                self.depth -= 1
                return N("assign", start, self.i, op=m[1] or "=", target=first, value=value)
            self.i = kept
        stages = [first]
        while True:
            kept = self.i
            self.skip(True)
            if self.at() == "|" and self.at(1) != "|":
                self.i += 1
                self.skip(True)
                stages.append(self.element(stage=True))
                if stages[-1].kind != "command":
                    raise Bad()
            else:
                self.i = kept
                break
        return first if len(stages) == 1 else N("pipeline", start, self.i, stages=stages)

    def starts_value(self):
        c = self.at()
        if not c:
            return False
        if c in "$([{,!@" + SINGLE + DOUBLE:
            return True
        if c.isdigit() or c == "." and self.at(1).isdigit():
            m = NUMBER.match(self.t, self.i)
            return bool(m) and self.t[m.end() : m.end() + 1] in ("", " ", "\t", "\n", ";", ")", "}", "|", ",", ".", "+", "-", "*", "/", "%", "=", "]", "&", ">", "`", "#", "?", ":")
        if c in DASH:
            m = OPERATOR.match(self.t, self.i)
            if m:
                return m[1].lower() in PREFIX
            return self.at(1).isdigit() or bool(re.compile(r"[ \t]+[($]").match(self.t, self.i + 1)) or bool(self.at(1)) and self.at(1) in "$(@{\"'" + DASH
        return c == "+"

    def element(self, stage=False):
        start = self.i
        if not stage and self.starts_value():
            value = self.expression()
            redirects = []
            while True:
                kept = self.i
                self.skip()
                r = self.redirection()
                if not r:
                    self.i = kept
                    break
                redirects.append(r)
            return N("redirected", start, self.i, of=value, redirects=redirects) if redirects else value
        return self.command()

    def redirection(self):
        m = REDIRECT.match(self.t, self.i)
        if not m or m[0] == "<":
            return None
        self.i = m.end()
        if m[3]:
            return (m[1] or "1", m[2], "&" + m[3][1], None)
        self.skip()
        return (m[1] or "1", m[2], None, self.argument())

    def command(self):
        start = self.i
        invoke = None
        if self.at() == "&" and self.at(1) != "&" or self.at() == "." and self.at(1) and self.at(1) in " \t$('\"":
            invoke, self.i = self.at(), self.i + 1
            self.skip()
        if not self.at() or self.at() in "\n;|&)}<>,=":
            raise Bad()
        if invoke:
            name = self.argument()
        else:
            m = COMMAND.match(self.t, self.i)
            # A name made of signs only (// or */) is no command: the text is something else.
            if not m or m[0] not in ("?", "%") and not any(c.isalnum() for c in m[0]):
                raise Bad()
            self.i = m.end()
            name = N("bare", start, self.i, text=m[0], pieces=None)
        args = []
        end = self.i
        redirects = []
        while True:
            self.skip()
            c = self.at()
            if not c or c in "\n;|)}&":
                break
            if c in "<>123456*":
                r = self.redirection()
                if r:
                    redirects.append(r)
                    end = self.i
                    continue
                if c in "<>":
                    raise Bad()
            if self.has("--%"):
                stop = self.t.find("\n", self.i)
                stop = self.n if stop < 0 else stop
                args.append(("value", N("bare", self.i, stop, text=self.t[self.i + 3 : stop].strip(), pieces=None)))
                self.i = end = stop
                break
            m = PARAMETER.match(self.t, self.i)
            if m and (m[2] or self.t[m.end() : m.end() + 1] in ("", " ", "\t", "\n", ";", ")", "}", "|", "{", "(", "$", '"', "'", "`", ",")):
                self.i = m.end()
                value = None
                if m[2]:
                    self.skip()
                    value = self.listed_argument()
                args.append(("parameter", m[1], value))
                end = self.i
                continue
            args.append(("value", self.listed_argument()))
            end = self.i
            if len(args) > 200:
                raise Bad()
        self.i = end
        node = N("command", start, end, name=name, invoke=invoke, args=args, redirects=redirects)
        self.commands.append(node)
        return node

    def listed_argument(self):
        """a, b, c handed to a command is one list."""
        start = self.i
        items = [self.argument()]
        while True:
            kept = self.i
            self.skip()
            if self.at() != ",":
                self.i = kept
                break
            self.i += 1
            self.skip(True)
            items.append(self.argument())
        return items[0] if len(items) == 1 else N("array", start, self.i, items=items)

    def argument(self):
        """One value written after a command: words need no quotation marks there."""
        start = self.i
        c = self.at()
        if not c or c in "\n;|&)},<>":
            raise Bad()
        node = None
        if c == "{":
            node = self.scriptblock()
            return self.postfix(node) if self.at() == "." and self.at(1).isalpha() else node
        if c == "$" and (VARIABLE.match(self.t, self.i) or self.at(1) == "(") or c in SINGLE + DOUBLE or c == "(" or c == "@":
            if c == "@":
                m = SPLAT.match(self.t, self.i)
                if m:
                    self.i = m.end()
                    return N("splat", start, self.i, name=m[0][1:])
            node = self.postfix(self.primary())
        if node is not None and (not self.at() or self.at() in " \t\n;|&){},<>" or self.has("`\n")):
            return node
        # A word, which may hold variables: C:\logs\$name.txt
        t = self.t
        while self.i < self.n:
            c = t[self.i]
            if c in " \t\n{}();,|&<>":
                break
            if c == "`":
                if t.startswith("`\n", self.i):
                    break
                self.i += 2
            elif c == "$" and self.at(1) == "(":
                self.primary()
            elif c == "$" and self.at(1) == "{":
                m = VARIABLE.match(t, self.i)
                self.i = m.end() if m else self.i + 1
            elif c in SINGLE + DOUBLE:
                self.string()
            else:
                self.i += 1
        if self.i == start:
            raise Bad()
        text = t[start : self.i]
        if NUMBER.fullmatch(text.lstrip("+-")):
            return N("number", start, self.i, text=text)
        pieces = None
        if "$" in text and not any(c in SINGLE + DOUBLE for c in text):
            stop, self.i = self.i, start
            pieces = self.interpolated(end=stop)
            self.i = stop
        return N("bare", start, self.i, text=text, pieces=pieces)

    def scriptblock(self):
        block = self.block()
        return N("scriptblock", block.s, block.e, body=block)

    # ---- Expressions ----
    def expression(self, commas=True):
        self.deeper()
        start = self.i
        test = self.binary(0, commas)
        kept = self.i
        self.skip()
        if self.at() == "?" and self.at(1) not in ("?", ".", "["):
            self.i += 1
            self.skip(True)
            a = self.expression(commas)
            self.need(":")
            self.skip(True)
            b = self.expression(commas)
            test = N("ternary", start, self.i, test=test, a=a, b=b)
        else:
            self.i = kept
        self.depth -= 1
        return test

    def operator(self, level):
        if STEPPED.match(self.t, self.i + len(BLANK_HERE.match(self.t, self.i)[0])):
            return None  # "$x ++" counts x up; it adds nothing
        """The operator of this strength that stands next, or nothing (and the place is kept)."""
        kept = self.i
        self.skip()
        c, op = self.at(), None
        if level <= 2:
            m = OPERATOR.match(self.t, self.i)
            if m and m[1].lower() in (LOGICAL, BITS, COMPARE)[level]:
                op, self.i = m[1].lower(), m.end()
        elif level == 3:
            if self.has("??") and self.at(2) != "=":
                op, self.i = "??", self.i + 2
        elif level == 4:
            if c and (c == "+" or c in DASH) and self.at(1) != "=" and not OPERATOR.match(self.t, self.i):
                op, self.i = "+" if c == "+" else "-", self.i + 1
        elif level == 5:
            if c and c in "*/%" and self.at(1) not in ("=", ">"):
                op, self.i = c, self.i + 1
        elif level == 6:
            m = OPERATOR.match(self.t, self.i)
            if m and m[1].lower() == "f":
                op, self.i = "f", m.end()
        elif self.has(".."):
            op, self.i = "..", self.i + 2
        if op is None:
            self.i = kept
        return op

    def binary(self, level, commas):
        if level > 7:
            return self.comma() if commas else self.unary()
        start = self.i
        left = self.binary(level + 1, commas)
        count = 0
        while True:
            op = self.operator(level)
            if not op:
                return left
            count += 1
            if count > 40:
                raise RecursionError
            self.skip(True)
            right = self.binary(level + 1, commas)
            extra = None
            if level == 2 and op.endswith(("replace", "split")) and right.kind == "array":
                right, extra = right.items[0], right.items[1:]
            left = N("binary", start, self.i, op=op, a=left, b=right, extra=extra)

    def comma(self):
        start = self.i
        first = self.unary()
        items = [first]
        while True:
            kept = self.i
            self.skip()
            if self.at() != ",":
                self.i = kept
                break
            self.i += 1
            self.skip(True)
            items.append(self.unary())
        return first if len(items) == 1 else N("array", start, self.i, items=items)

    def unary(self):
        start = self.i
        c = self.at()
        op = None
        m = OPERATOR.match(self.t, self.i)
        if m and m[1].lower() in PREFIX:
            op, self.i = m[1].lower(), m.end()
        elif c == "!":
            op, self.i = "not", self.i + 1
        elif c == ",":
            op, self.i = ",", self.i + 1
        elif c and c in DASH + "+" and self.at(1) == c:
            op, self.i = "++" if c == "+" else "--", self.i + 2
        elif c and (c == "+" or c in DASH) and not m:
            op, self.i = "+" if c == "+" else "-", self.i + 1
        if op:
            self.skip(True)
            self.deeper()
            of = self.unary()
            self.depth -= 1
            if op == "-" and of.kind == "number" and not of.text.startswith("-"):
                return N("number", start, self.i, text="-" + of.text)
            return N("unary", start, self.i, op=op, of=of)
        if c == "[":
            part = self.bracketed_part()
            if part.kind == "attribute" or not self.has("::"):
                kept = self.i
                self.skip()
                if self.starts_value() and self.at() not in (",", "+") and (self.at() not in DASH or self.at(1).isdigit() or OPERATOR.match(self.t, self.i)):
                    self.deeper()
                    of = self.unary()
                    self.depth -= 1
                    return N("cast", start, self.i, type=part, of=of)
                self.i = kept
                if part.kind == "attribute":
                    raise Bad()
            return self.postfix(part)
        return self.postfix(self.primary())

    def primary(self):
        start = self.i
        c = self.at()
        if c == "$":
            if self.at(1) == "(":
                self.i += 2
                self.deeper()
                body = self.statements(")")
                self.depth -= 1
                self.need(")")
                return N("sub", start, self.i, body=body)
            m = VARIABLE.match(self.t, self.i)
            if not m:
                raise Bad()
            self.i = m.end()
            return N("var", start, self.i, name=bare_name(m[0]))
        if c == "(":
            self.i += 1
            self.deeper()
            self.skip(True)
            of = self.chain()
            self.depth -= 1
            self.need(")")
            return N("paren", start, self.i, of=of)
        if c == "@":
            n = self.at(1)
            if n == "(":
                self.i += 2
                self.deeper()
                body = self.statements(")")
                self.depth -= 1
                self.need(")")
                return N("collect", start, self.i, body=body)
            if n == "{":
                return self.table()
            if n and n in SINGLE + DOUBLE:
                return self.here()
            m = SPLAT.match(self.t, self.i)
            if m:
                self.i = m.end()
                return N("splat", start, self.i, name=m[0][1:])
            raise Bad()
        if c and c in SINGLE + DOUBLE:
            return self.string()
        if c == "{":
            return self.scriptblock()
        if c == "[":
            return self.type_literal()
        m = NUMBER.match(self.t, self.i)
        if m:
            self.i = m.end()
            return N("number", start, self.i, text=m[0])
        raise Bad()

    def postfix(self, of):
        start, count = of.s, 0
        while True:
            c = self.at()
            count += 1
            if count > 40:
                raise RecursionError
            if c == "." and self.at(1) != "." or self.has("::") or self.has("?."):
                static = c == ":"
                kept = self.i
                self.i += 1 if c == "." else 2
                self.skip(True)
                m = MEMBER.match(self.t, self.i)
                if m:
                    name, self.i = m[0], m.end()
                elif self.at() and self.at() in SINGLE + DOUBLE + "$(":
                    name = self.primary()
                else:
                    self.i = kept
                    return of
                safe = c == "?"
                if self.at() == "(":
                    args = self.arguments("(", ")")
                    of = N("method", start, self.i, of=of, name=name, args=args, static=static, safe=safe)
                    self.commands.append(of)
                elif self.at() == "{" and isinstance(name, str) and name.lower() in ("where", "foreach"):
                    args = [self.scriptblock()]
                    of = N("method", start, self.i, of=of, name=name, args=args, static=static, safe=safe)
                else:
                    of = N("static" if static else "member", start, self.i, of=of, name=name, safe=safe)
            elif c == "[" or self.has("?["):
                safe = c == "?"
                self.i += 2 if safe else 1
                self.skip(True)
                key = self.expression()
                self.need("]")
                of = N("index", start, self.i, of=of, key=key, safe=safe)
            elif self.has("++") or self.has("--"):
                self.i += 2
                return N("step", start, self.i, of=of, up=c == "+")
            else:
                return of

    def arguments(self, open, close):
        self.need(open)
        out = []
        while True:
            self.skip(True)
            if self.at() == close:
                self.i += 1
                return out
            out.append(self.expression(commas=False))
            self.skip(True)
            if self.at() == ",":
                self.i += 1
            elif self.at() != close:
                raise Bad()

    def table(self):
        start = self.i
        self.i += 2
        entries = []
        self.deeper()
        while True:
            self.skip(True)
            c = self.at()
            if c == ";":
                self.i += 1
                continue
            if c == "}":
                self.i += 1
                break
            if not c:
                raise Bad()
            s = self.i
            m = TABLE_KEY.match(self.t, self.i)
            if m:
                self.i = m.end()
                key = N("bare", s, self.i, text=m[0], pieces=None)
            else:
                key = self.unary()
            self.need("=", lines=False)
            self.skip(True)
            value = self.statement()
            entries.append(N("entry", s, self.i, key=key, value=value))
            self.skip()
            if self.at() not in (";", "\n", "}"):
                raise Bad()
        self.depth -= 1
        return N("table", start, self.i, entries=entries)

    def interpolated(self, end=None, marks=""):
        """What a text is put together from: pieces of text and values. To `end`, or to the closing quotation mark."""
        t, out, piece = self.t, [], []

        def add(value):
            if piece:
                out.append("".join(piece))
                piece.clear()
            out.append(value)

        while end is None or self.i < end:
            if self.i >= self.n:
                raise Bad()
            c = t[self.i]
            if c in marks:
                if self.i + 1 < self.n and t[self.i + 1] in marks:
                    piece.append(c)
                    self.i += 2
                    continue
                self.i += 1
                break
            if c == "`" and self.i + 1 < self.n:
                x = t[self.i + 1]
                piece.append(ESCAPES.get(x, "`u" if x == "u" else x))
                self.i += 2
            elif c == "$" and self.at(1) == "(":
                add(self.primary())
            elif c == "$" and (m := INSIDE.match(t, self.i)):
                add(N("var", self.i, m.end(), name=bare_name(m[0])))
                self.i = m.end()
            else:
                piece.append(c)
                self.i += 1
        if piece:
            out.append("".join(piece))
        return out

    def string(self):
        start, t = self.i, self.t
        double = t[self.i] in DOUBLE
        marks = DOUBLE if double else SINGLE
        self.i += 1
        if double:
            pieces = self.interpolated(marks=marks)
            text = t[start + 1 : self.i - 1]
            for mark in marks:
                text = text.replace(mark + mark, mark)
            return N("string", start, self.i, text=text, double=True, pieces=pieces, dollar=False)
        out = []
        while True:
            if self.i >= self.n:
                raise Bad()
            c = t[self.i]
            if c in marks:
                if self.i + 1 < self.n and t[self.i + 1] in marks:
                    out.append(c)
                    self.i += 2
                    continue
                self.i += 1
                break
            out.append(c)
            self.i += 1
        text = "".join(out)
        return N("string", start, self.i, text=text, double=False, pieces=[text], dollar="$" in text)

    def here(self):
        start, t = self.i, self.t
        double = t[self.i + 1] in DOUBLE
        marks = DOUBLE if double else SINGLE
        m = re.compile(r"[ \t]*\n").match(t, self.i + 2)
        if not m:
            raise Bad()
        end = re.compile("\n[%s]@" % marks).search(t, m.end() - 1)
        if not end:
            raise Bad()
        text = t[m.end() : end.start()]
        pieces = [text]
        if double:
            self.i = m.end()
            pieces = self.interpolated(end=end.start())
            if self.i > end.start():
                raise Bad()
        self.i = end.end()
        return N("string", start, self.i, text=text, double=double, pieces=pieces, dollar="$" in text)


# ---------------------------------------------------------------------------------------------------------------------
# The words

def fixed(x):
    """A plain word or a text with no values in it."""
    return x.kind in ("bare", "string") and all(isinstance(p, str) for p in x.pieces or ())


def upper(text):
    """A capital for a sentence that begins with what another sentence begins with: "{0}, then …"."""
    if not isinstance(text, Phrase):
        return text
    if text.key.startswith("{0}"):
        return type(text)(text.key, upper(text.parts[0]), *text.parts[1:])
    return capital(text) if text.key[:1].islower() else text


# Statements after whose closing brace the next may follow at once.
BRACED = {"if", "while", "for", "foreach", "switch", "try", "trap", "function", "class", "enum", "named"}
# What only gives a value.
VALUES = {"var", "member", "static", "index", "number", "string", "binary", "unary", "ternary", "cast", "array", "paren"}
# Statements that are more than a value or a command: they get rows of their own.
STATEMENTS = {"if", "while", "do", "for", "foreach", "switch", "try", "trap", "throw", "return", "exit", "break", "continue", "function", "class", "enum", "param", "named", "using", "bad"}


def nodes(x):
    """The nodes directly inside a node."""
    stack = list(vars(x).values())
    while stack:
        v = stack.pop()
        if isinstance(v, N):
            yield v
        elif isinstance(v, (list, tuple)):
            stack.extend(v)


class PowerShell:
    def __init__(self, reading, parser):
        self.r, self.p = reading, parser
        self.functions = {}  # small letters -> the name as written
        self.classes = {}  # small letters -> (name, usr, {method in small letters: name})
        self.holds = {}  # variable -> the class of this file it holds
        self.where = []  # "function", "catch", "try", "switch", "loop", "pipe" around the current step
        self.name = P("the program")
        self.owner_name = None
        self.deep = 0
        self.common = Common.__new__(Common)  # for the way comments are tidied
        self.ends = {end: start for start, end in parser.comments.items()}
        self.defined, self.ordered, self.places = [], [], []

    def span(self, n):
        first = self.p.line(n.s)
        return first, max(first, self.p.line(max(n.s, n.e - 1)))

    def source(self, n):
        return self.p.t[n.s : n.e]

    def unknown(self, n):
        self.r.doubt()
        return P("the code {0}", "“" + " ".join(self.p.t[n.s : min(n.e, n.s + 200)].split())[:80] + "”")

    def fault(self, n, e):
        self.r.faults.append(f"line {self.span(n)[0]}, {n.kind}: {type(e).__name__}: {e}")

    # ---- Values ----
    def say(self, n):
        method = getattr(self, "say_" + n.kind, None)
        if not method or self.deep > 30:
            return self.unknown(n)
        kept = len(self.r.later)
        self.deep += 1
        try:
            return method(n)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            self.fault(n, e)
            del self.r.later[kept:]
            return self.unknown(n)
        finally:
            self.deep -= 1

    def compound(self, n):
        """A value made of parts that the words around it could be taken to belong to."""
        k = n.kind
        if k == "paren":
            return self.compound(n.of)
        if k == "sub":
            return len(n.body) == 1 and self.compound(n.body[0])
        if k == "command":
            return bool(n.args or n.redirects)
        if k == "method":
            return True
        if k == "member":
            return n.of.kind not in ("var", "type")
        return k in ("binary", "ternary", "pipeline", "andor", "cast", "array", "assign", "step", "unary", "redirected")

    def part(self, n):
        """A value in the middle of a sentence, with brackets when it has parts of its own."""
        text = self.say(n)
        key = getattr(text, "key", "")
        if key != "({0})" and isinstance(text, Phrase) and " " in text and (self.compound(n) or n.kind == "scriptblock" or key.endswith(", as a list") or key in FUNCTIONS or key.startswith("{0}, then ") or key == "the text {0}" and n.kind in ("string", "bare") or key in ("the list {0}", "a group with {0}")):
            return P("({0})", text)
        return text

    def value(self, n):
        """A value that is stored, handed over or returned: a test says "whether"."""
        text = self.say(n)
        inner = bare(text)
        if isinstance(inner, Phrase) and (inner.key in TESTING or inner.key in ("{0} and {1}", "{0} or {1}") and self.node_is_test(n)):
            return P("whether {0}", text)
        return text

    def node_is_test(self, n):
        while n.kind == "paren":
            n = n.of
        return n.kind == "binary" and (n.op in LOGICAL or n.op in TEST_WORDS or n.op[1:] in TEST_WORDS) or n.kind == "unary" and n.op == "not"

    def say_number(self, n):
        return n.text

    def say_bare(self, n):
        if n.pieces:
            if any(not isinstance(p, str) for p in n.pieces):
                return self.put_together(n)
            return q("".join(n.pieces))
        return q(n.text) if "$" not in n.text else P("the text {0}, with what its $( ) parts give", q(n.text))

    def say_string(self, n):
        if any(not isinstance(p, str) for p in n.pieces):
            return self.put_together(n)
        text = "".join(n.pieces)
        if "$" in text and (n.dollar or n.double):
            return P("the text {0}, exactly as written", q(text))
        return q(text)

    def put_together(self, n):
        """A text with values in it: what goes into it, from left to right."""

        def said(p):
            if isinstance(p, str):
                return q(p)
            text = self.part(p)
            if self.node_is_test(p):
                return P("({0})", P("whether {0}", text))
            several = isinstance(text, Phrase) and " " in text and text.key != "({0})"
            return P("({0})", text) if several else text

        first, last = self.span(n)
        if len(n.pieces) > 14 and last > first:
            def below(steps):
                for p in n.pieces:
                    steps.add("Prepare", P("Part of the text: {0}", said(p)), (first, last))
            self.r.apart((first, last), below)
            return P("a text put together from {0} parts, listed below", len(n.pieces))
        parts = [said(p) for p in n.pieces]
        if len(parts) == 1:
            return P("{0} as text", parts[0])
        text = parts[0]
        for p in parts[1:]:
            text = P("{0} then {1}", text, p)
        return P("the text {0}", text)

    def say_var(self, n):
        name = n.name
        low = name.lower()
        if low in ("_", "psitem"):
            caught = "catch" in self.where and self.where[::-1].index("catch") < (self.where[::-1].index("pipe") if "pipe" in self.where else len(self.where))
            return P("the error that was caught") if caught else P("the current item")
        if low in AUTOMATIC:
            return P(AUTOMATIC[low])
        if low == "?":
            return P("whether the last command succeeded")
        if low == "args":
            return P("the extra values given to this function") if "function" in self.where else P("the values the program was started with")
        if low == "this":
            return THIS
        scope, colon, rest = name.partition(":")
        if colon:
            s = scope.lower()
            if s == "env":
                return P("the system setting {0}", rest)
            if s == "function":
                return P("the function {0}", rest)
            if s == "variable":
                return rest
            if s in SCOPES:
                return P(SCOPES[s], rest)
        return name

    def say_splat(self, n):
        return P("each value held in {0}", n.name)

    def say_paren(self, n):
        x = n.of
        if x.kind == "assign":
            return P("{0} (now set to {1})", self.say(x.target), self.value_of(x.value))
        if x.kind == "background":
            return self.unknown(n)
        return self.say(x)

    def say_sub(self, n):
        return self.collected(n.body, n, False)

    def say_collect(self, n):
        return self.collected(n.body, n, True)

    def collected(self, body, n, as_list):
        """$( … ) and @( … ): what the statements inside give."""
        if not body:
            return P("an empty list") if as_list else P("nothing (null)")
        if len(body) == 1 and body[0].kind not in STATEMENTS:
            x = body[0]
            if x.kind == "array" and as_list:
                return self.say(x)
            text = self.value_of(x)
            if not as_list:
                return text
            return P("{0}, as a list", P("({0})", text) if " " in text and self.compound(x) else closed(text))
        if as_list and all(x.kind in ("string", "number", "var") for x in body):
            return self.listing(body)
        self.r.apart(self.span(n), lambda steps: self.nested(body, steps))
        return P("a list of what the steps below give") if as_list else P("what the steps below give")

    def nested(self, body, steps):
        with steps.inside():
            self.run(body, steps)

    def say_array(self, n):
        return self.listing(n.items)

    def listing(self, items):
        if len(items) > 6:
            return P("a list of {0} values, starting with {1}", len(items), listed(self.part(e) for e in items[:3]))
        return P("the list {0}", few(self.part(e) for e in items))

    def say_unary(self, n):
        op, of = n.op, n.of
        if op == "not":
            return self.negate(of)
        words = {",": "a list with only {0}", "join": "the items of {0} joined together", "split": "{0} split at spaces", "isplit": "{0} split at spaces",
                 "csplit": "{0} split at spaces", "bnot": "{0} with every bit flipped", "-": "negative {0}", "+": "{0} as a number",
                 "++": "{0} after adding one", "--": "{0} after taking away one"}[op]
        return P(words, self.part(of))

    def say_step(self, n):
        return P("{0}, which then goes up by one" if n.up else "{0}, which then goes down by one", self.part(n.of))

    def negate(self, of):
        text = self.test(of)
        inner = bare(text)
        if isinstance(inner, Phrase) and inner.key in OPPOSITES:
            return P(OPPOSITES[inner.key], *inner.parts)
        return P("not ({0})", inner)

    def plain(self, n):
        while n.kind == "paren" and n.of.kind != "assign":
            n = n.of
        return n

    def test(self, n):
        """A value used as a condition: "done" becomes "done is set"."""
        n = self.plain(n)
        if n.kind == "binary" and n.op in LOGICAL:
            words = {"and": "{0} and {1}", "or": "{0} or {1}", "xor": "either {0} or {1}, but not both"}[n.op]
            sides = []
            for i, x in enumerate((n.a, n.b)):
                y = self.plain(x)
                text = self.test(y)
                # -and and -or are equally strong: only a chain of the same one reads rightly without brackets.
                if y.kind == "binary" and y.op in LOGICAL and (i or y.op != n.op or n.op == "xor"):
                    text = P("({0})", text)
                sides.append(text)
            return P(words, *sides)
        text = self.say(n)
        inner = bare(text)
        if isinstance(inner, Phrase) and (inner.key in TESTING or inner.key.startswith("whether ")):
            return text
        if n.kind == "var" and n.name.lower() in ("true", "false"):
            return text
        if n.kind == "var" and n.name == "?":
            return P("the last command succeeded")
        if n.kind == "member" and isinstance(n.name, str) and n.name.lower() in ("count", "length"):
            return P("{0} is not zero", self.part(n))
        if n.kind in ("binary", "cast", "number", "unary"):
            return P("{0} is not zero or empty", self.part(n))
        name = self.command_name(n) if n.kind == "command" else getattr(n, "name", "")
        name = name if isinstance(name, str) else ""
        yes = bool(name) and YES_OR_NO.match(re.split(r"\W", name)[-1]) is not None
        if n.kind == "command" and name.lower().startswith("test-"):
            yes = True
        return P("{0} is true" if yes else "{0} is set", self.part(n))

    def say_binary(self, n):
        op = n.op
        if op in LOGICAL:
            return self.test(n)
        base, note = op, False
        if op not in TEST_WORDS and op not in ARITHMETIC and op[0] in "ci":
            base, note = op[1:], op[0] == "c"
        a, b = n.a, n.b
        nothing = lambda x: x.kind == "var" and x.name.lower() == "null"
        # Only with $null first is this a test of a list too; the other way round it picks out entries.
        if base in ("eq", "ne") and nothing(a):
            return P("{0} is not set" if base == "eq" else "{0} is set", self.part(b))
        if base in TEST_WORDS:
            text = P(TEST_WORDS[base], self.part(a), self.say_kind(b) if base in ("is", "isnot") else self.part(b))
        elif base == "replace":
            if n.extra:
                new_text = n.extra[0]
                by = None
                if fixed(new_text) and re.search(r"\$[\d{&]", "".join(new_text.pieces or [new_text.text])):
                    by = P("{0}, where $1, $2 … stand for what the pattern captured", q("".join(new_text.pieces or [new_text.text])))
                text = P("{0} with every match of the pattern {1} replaced by {2}", self.part(a), self.part(b), by or self.part(new_text))
            else:
                text = P("{0} with every match of the pattern {1} removed", self.part(a), self.part(b))
        elif base == "split":
            plain = b.kind == "string" and not re.search(r"[\\^$.|?*+()\[\]{}]", b.text)
            text = P("{0} split at each {1}" if plain else "{0} split wherever the pattern {1} matches", self.part(a), self.part(b))
            if n.extra:
                text = P("{0}, into at most {1} parts", text, self.part(n.extra[0]))
        elif base == "join":
            text = P("the items of {0} joined with {1}", self.part(a), self.part(b))
        elif base == "as":
            text = P(ARITHMETIC["as"], self.part(a), self.say_kind(b))
        else:
            # a + b + c reads from left to right without brackets.
            left = self.say(a) if a.kind == "binary" and a.op == op and op in ("+", "*") else self.part(a)
            text = P(ARITHMETIC[base], left, self.part(b))
        return P("{0} (capital letters count)", text) if note else text

    def say_kind(self, n):
        return self.kind_word(n.name) if n.kind == "type" else self.part(n)

    def kind_word(self, name):
        low = name.lower().removeprefix("system.")
        return P(TYPES[low]) if low in TYPES else name

    def say_type(self, n):
        return P("the type {0}", n.name)

    def say_ternary(self, n):
        return P("{0} if {1}, otherwise {2}", self.part(n.a), self.test(n.test), self.part(n.b))

    def say_cast(self, n):
        if n.type.kind != "type":
            return self.unknown(n)
        name = n.type.name.lower()
        if name == "void":
            return P("{0}, ignoring the outcome", self.part(n.of))
        if name == "ref":
            return P("{0}, so that the call can change it", self.part(n.of))
        if n.of.kind == "table" and name in ("pscustomobject", "psobject"):
            return self.say_table(n.of, "object")
        if n.of.kind == "table" and name == "ordered":
            return self.say_table(n.of, "ordered")
        of = self.part(n.of)
        if n.of.kind == "table" and n.of.entries:
            of = P("({0})", of)
        return P("{0} converted to {1}", of, self.kind_word(n.type.name))

    def say_scriptblock(self, n):
        body = n.body.body
        params = [x for x in body if x.kind == "param"]
        rest = [x for x in body if x.kind != "param"]
        given = listed(p.name for x in params for p in x.params)
        if not rest and not any(p.default is not None or p.attributes for x in params for p in x.params):
            for x in params:
                self.r.cover(*self.span(x))
            return P("a small function: given {0}, it does this: {1}", given, P("do nothing")) if given else P("a function that does nothing")
        simple = len(rest) == 1 and rest[0].kind not in STATEMENTS and not any(p.default is not None or p.attributes for x in params for p in x.params)
        if simple and n.e - n.s < 160:
            where, self.where = self.where, [*self.where, "function"]
            for x in params:
                self.r.cover(*self.span(x))
            x = rest[0]
            if x.kind in ("command", "pipeline", "assign", "andor", "background", "step", "redirected", "method"):
                did = inside(self.action(x))
                text = P("a small function: given {0}, it does this: {1}", given, did) if given else P("a small function that does this: {0}", did)
            else:
                text = P("a small function: given {0}, it gives {1}", given, self.value(x)) if given else P("a small function that gives {0}", self.value(x))
            self.where = where
            return text
        self.r.apart(self.span(n), lambda steps: self.shown_below(n, given, body, steps))
        return P("a function given {0}, shown below", given) if given else P("a function, shown below")

    def shown_below(self, n, given, body, steps):
        label = P("The function given {0}", given) if given else P("The function used here")
        steps.add("Function", label, self.span(n), self.body_span(n.body))
        where, name, self.where, self.name = self.where, self.name, [*self.where, "function"], P("this function")
        with steps.inside(label):
            self.run(body, steps)
        self.where, self.name = where, name

    def say_member(self, n):
        of = self.part(n.of)
        if not isinstance(n.name, str):
            text = P("the property of {1} named by {0}", self.part(n.name), of)
        elif n.name.lower() == "count":
            text = P("the number of items in {0}", of)
        elif n.name.lower() == "length":
            text = P("the length of {0}", of)
        else:
            text = member(n.name, of)
        return P("{0}, if available", text) if n.safe else text

    def say_static(self, n):
        kind = n.of.name if n.of.kind == "type" else None
        if not isinstance(n.name, str):
            return P("the property of {1} named by {0}", self.part(n.name), kind or self.part(n.of))
        if kind and kind.lower() in ("math", "system.math") and n.name.lower() == "pi":
            return P("the number pi")
        return member(n.name, kind or self.part(n.of))

    def say_index(self, n):
        of, key = self.part(n.of), n.key
        if key.kind == "number" and key.text.startswith("-"):
            text = P("the last item of {0}", of) if key.text == "-1" else P("item {1} from the end of {0}", of, key.text[1:])
        elif key.kind == "number":
            text = item(key.text, of, True)
        elif key.kind == "binary" and key.op == ".." or key.kind == "array":
            text = P("the items of {0} at the positions {1}", of, self.part(key))
        else:
            text = item(self.part(key), of)
        return P("{0}, if available", text) if n.safe else text

    def say_table(self, n, kind=""):
        entries = n.entries
        if not entries:
            return P("an object with nothing in it") if kind == "object" else P("an empty group that keeps its order") if kind == "ordered" else P("an empty group")
        first, last = self.span(n)
        if len(entries) > 1 and last - first >= 2 or last > first and any(e.value.kind == "table" and e.value.entries for e in entries):
            self.r.apart((first, last), lambda steps: self.entries(entries, steps))
            words = {"object": "an object with {0} parts, listed below", "ordered": "a group with {0} entries, listed below, kept in this order"}.get(kind, "a group with {0} entries, listed below")
            return P(words, len(entries))
        if len(entries) > 12:
            return self.unknown(n)
        text = P("a group with {0}", few((set_to(self.key(e.key), self.entry_value(e.value)) for e in entries), 12))
        if kind == "object":
            return P("an object made from {0}", P("({0})", text))
        return P("{0}, kept in this order", text) if kind == "ordered" else text

    def key(self, k):
        return k.text if k.kind == "bare" else self.part(k)

    def entry_value(self, v):
        if v.kind in STATEMENTS:
            self.r.apart(self.span(v), lambda steps: self.nested([v], steps))
            return P("what the steps below give")
        text = self.value_of(v)
        return P("({0})", text) if isinstance(text, Phrase) and " " in text and (self.compound(v) or v.kind == "table") else text

    def entries(self, entries, steps):
        with steps.inside():
            for e in entries:
                value = e.value
                key = self.key(e.key)
                if value.kind == "table" and value.entries:
                    words = "{0} is a group of one setting" if len(value.entries) == 1 else "{0} is a group of {1} settings"
                    steps.add("Prepare", P(words, key, len(value.entries)), self.span(e), (self.span(value.entries[0])[0], self.span(e)[1]))
                    self.entries(value.entries, steps)
                elif value.kind in STATEMENTS:
                    steps.add("Prepare", set_to(key, P("what the steps below give")), self.span(e))
                    self.nested([value], steps)
                else:
                    steps.add("Prepare", set_to(key, self.value_of(value)), self.span(e))

    # ---- Commands ----
    def command_name(self, n):
        """The name a command is called by, when it is written out."""
        x = n.name
        if x.kind == "bare" or x.kind == "string" and not x.dollar:
            return x.text
        return None

    def arguments(self, n, given=None):
        """The values and parameters of a command, in words: "-Name set to x"."""
        out, pending = [], None
        given = n.args if given is None else given
        for a in given:
            if a[0] == "parameter":
                if pending:
                    out.append(pending)
                    pending = None
                name = "-" + a[1]
                if a[2] is not None:
                    out.append(set_to(name, self.entry_value(a[2])))
                elif a[1].lower() in SWITCHES:
                    out.append(name)
                else:
                    pending = name
            else:
                # A small function that ends the call needs no brackets.
                text = self.say(a[1]) if a[1].kind == "scriptblock" and a is given[-1] else self.part(a[1])
                out.append(set_to(pending, text) if pending else text)
                pending = None
        if pending:
            out.append(pending)
        return out

    def bind(self, n, word):
        """(parameter in small letters -> node or True, parameters as written for those, values left without a place)."""
        found, written, loose = {}, {}, []
        args, i = n.args, 0
        while i < len(args):
            a = args[i]
            if a[0] == "parameter":
                low = a[1].lower()
                switch = low in SWITCHES and low not in NOT_SWITCHES.get(word, ())
                if a[2] is not None:
                    found[low] = a[2]
                elif not switch and i + 1 < len(args) and args[i + 1][0] == "value":
                    found[low] = args[i + 1][1]
                    i += 1
                else:
                    found[low] = True
                written[low] = a[1]
            else:
                loose.append(a[1])
            i += 1
        free = [p for p in POSITIONS[word] if p not in found]
        for p, v in zip(free, loose):
            found[p] = v
        return found, written, loose[len(free) :]

    def setting(self, word, name, v):
        """A wording for a setting that means the same everywhere (or on this command), else None."""
        if name in ("erroraction", "ea"):
            value = v.text.lower() if v is not True and v.kind in ("bare", "string") else ""
            return {"silentlycontinue": "{0}, going on without a message if it fails", "ignore": "{0}, going on without a message if it fails",
                    "stop": "{0}, stopping if it fails"}.get(value)
        if name == "confirm":
            return "{0}, without asking to confirm" if v is not True and v.kind == "var" and v.name.lower() == "false" else None
        if v is not True and not (v.kind == "var" and v.name.lower() == "true"):
            return None
        if name == "force":
            return {"get-childitem": "{0}, hidden ones too", "import-module": "{0}, loading it again if it is already loaded",
                    "remove-item": "{0}, hidden and read-only ones too"}.get(word, "{0}, forcing it past the usual safeguards")
        if name == "raw":
            return "{0}, as one single text" if word == "get-content" else None
        return {"recurse": "{0}, including everything inside the folders", "verbose": "{0}, reporting each step",
                "whatif": "{0}, only showing what would happen, without doing it", "passthru": "{0}, also handing back the result"}.get(name)

    def known(self, n, word, piped):
        """(sentence, whether it is something done) for a well-known command, or None. What it does not take into the
        sentence is added behind it, as written."""
        if any(a[0] == "value" and a[1].kind == "splat" for a in n.args):
            return None
        found, written, extra = self.bind(n, word)
        used = set()

        def shown(v):
            return self.say(v) if v.kind == "scriptblock" else self.part(v)  # it stands alone in these sentences

        def has(name):
            if name in found:
                used.add(name)
                return True
            return False

        def get(name):
            v = found.get(name)
            if v is None or v is True:
                return None
            used.add(name)
            return shown(v)

        def on(name):
            v = found.get(name)
            if v is True or v is not None and v.kind == "var" and v.name.lower() == "true":
                used.add(name)
                return True
            return False

        def path():
            return get("path") or get("literalpath")

        def plain(name, raw=False):
            """A value written as a plain word."""
            v = found.get(name)
            if v is None or v is True:
                return None
            if raw is None:
                return v
            if not fixed(v):
                return shown(v) if raw else None
            return v.text if raw else v.text.lower()

        text, done = sentence(word, has, get, on, path, piped, plain, self.part)
        if text is None:
            return None
        rest = []
        for k, v in found.items():
            if k in used:
                continue
            if k not in written:
                rest.append(shown(v))
            else:
                rest.append("-" + written[k] if v is True else set_to("-" + written[k], shown(v)))
        common = []
        for k, v in found.items():
            said = None if k in used else self.setting(word, k, v)
            if said:
                used.add(k)
                common.append(said)
                gone = "-" + written.get(k, k)
                rest = [r for r in rest if not (r == gone or getattr(r, "parts", None) and r.parts[0] == gone)]
        rest += [shown(v) for v in extra]
        if rest:
            text = (Act if done else P)("{0}, with the settings {1}", closed(text), listed(rest))
        for words in common:
            text = (Act if done else P)(words, closed(text))
        return text, done

    def stage(self, n, word, piped):
        """(sentence, done) of the commands that work on what comes through a pipe, or None."""
        if word == "where-object":
            return self.keep_those(n)
        if any(a[0] == "value" and a[1].kind == "splat" for a in n.args):
            return None
        found, _, extra = self.bind(n, word)
        # Blocks without names: the first runs before, the second for each one, the third afterwards.
        if word == "foreach-object" and len(extra) in (1, 2) and "begin" not in found and "end" not in found and all(x.kind == "scriptblock" for x in extra) and found.get("process") not in (None, True):
            found["begin"], found["process"] = found["process"], extra[0]
            if len(extra) == 2:
                found["end"] = extra[1]
            extra = []
        if extra:
            return None
        if word == "foreach-object":
            block = found.pop("process", None)
            begin, end = found.pop("begin", None), found.pop("end", None)
            name = found.pop("membername", None)
            if found or begin is True or end is True:
                return None
            named = name if name is not None else block
            if named is not None and named is not True and fixed(named):
                return Act("take the {0} of each one", named.text), True
            if block is None or block is True or block.kind != "scriptblock":
                return None
            if begin is None and end is None:
                return self.each_item(block), True
            parts = []
            if begin is not None:
                parts.append(P("first {0}", self.say(begin)))
            parts.append(self.each_item(block))
            if end is not None:
                parts.append(P("at the end {0}", self.say(end)))
            return Act("do this: {0}", listed(parts)), True
        prop = found.pop("property", None)
        shown = None if prop is None or prop is True else self.properties(prop)
        if word == "select-object":
            parts = [Act("keep only {0} of each one", shown)] if shown else []
            for key, words in (("expandproperty", "take the {0} of each one"), ("first", "keep the first {0}"), ("last", "keep the last {0}"),
                               ("skip", "leave out the first {0}"), ("skiplast", "leave out the last {0}"), ("excludeproperty", "leave out {0} of each one")):
                v = found.pop(key, None)
                if v is not None and v is not True:
                    parts.append(Act(words, self.part(v)))
            if found.pop("unique", None):
                parts.append(Act("drop the repeated ones"))
            if found or not parts:
                return None
            return (parts[0] if len(parts) == 1 else Act("{0} and {1}", listed(parts[:-1]), parts[-1])), True
        down = found.pop("descending", None)
        unique = found.pop("unique", None)
        if word == "sort-object":
            if found:
                return None
            if shown:
                text = Act("sort them by {0}, largest first", shown) if down else Act("sort them by {0}", shown)
            else:
                text = Act("sort them, largest first") if down else Act("sort them")
            return (Act("{0} and drop the repeated ones", text) if unique else text), True
        if down or unique:
            return None
        if word == "group-object":
            if found:
                return None
            return (Act("group them by {0}", shown) if shown else Act("group the equal ones together")), True
        sums = [w for k, w in (("sum", "the sum"), ("average", "the average"), ("maximum", "the largest"), ("minimum", "the smallest")) if found.pop(k, None)]
        counted = [w for w in ("line", "word", "character") if found.pop(w, None)]
        if found:
            return None
        if counted:
            return Act("count the lines, words or characters asked for: {0}", listed("-" + w for w in counted)), True
        if not sums:
            return (Act("count their {0}", shown) if shown else Act("count them")), True
        what = listed(P(w) for w in sums)
        return (Act("count them and work out {0} of {1}", what, shown) if shown else Act("count them and work out {0}", what)), True

    def properties(self, n):
        return listed(x.text if fixed(x) else self.part(x) for x in (n.items if n.kind == "array" else [n]))

    def each_item(self, block):
        inner = self.short_or_below(block, P("For each one"), "Loop")
        return Act("for each one: {0}", inner) if inner is not None else Act("for each one, do the steps shown below")

    def short_or_below(self, block, label, tag):
        """The one short thing a { } does, in words; otherwise its steps follow below and this gives nothing."""
        body = block.body.body
        where = [*self.where, "pipe"]
        kept, self.where = self.where, where
        try:
            if not body:
                return P("do nothing")
            if len(body) == 1 and body[0].kind not in STATEMENTS and block.e - block.s < 160:
                return inside(self.action(body[0]))

            def below(steps):
                steps.add(tag, label, self.span(block), self.body_span(block.body))
                before, self.where = self.where, where
                with steps.inside(label):
                    self.run(body, steps)
                self.where = before
            self.r.apart(self.span(block), below)
        finally:
            self.where = kept

    def keep_those(self, n):
        """Where-Object, written with a { } or with the name of a property and a comparison."""
        args = n.args
        block = None
        if len(args) == 1:
            a = args[0]
            block = a[1] if a[0] == "value" else a[2] if a[1].lower() == "filterscript" else None
        if block is not None and block.kind == "scriptblock":
            body = block.body.body
            if not body:
                return None
            where = [*self.where, "pipe"]
            kept, self.where = self.where, where
            try:
                if len(body) == 1 and body[0].kind not in STATEMENTS:
                    return Act("keep those for which {0}", self.test(body[0])), True

                def below(steps):
                    label = P("The test for each one")
                    steps.add("Function", label, self.span(block), self.body_span(block.body))
                    before, self.where = self.where, where
                    with steps.inside(label):
                        self.run(body, steps)
                    self.where = before
                self.r.apart(self.span(block), below)
                return Act("keep those for which the steps below give true"), True
            finally:
                self.where = kept
        args, named = list(args), {}
        for i in range(len(args) - 2, -1, -1):
            if args[i][0] == "parameter" and args[i][1].lower() in ("property", "value") and args[i][2] is None and args[i + 1][0] == "value":
                named[args[i][1].lower()] = args[i + 1]
                del args[i : i + 2]
        values = [a[1] for a in args if a[0] == "value"]
        ops = [a for a in args if a[0] == "parameter"]
        if named:
            if "property" not in named or values:
                return None
            values = [named[k][1] for k in ("property", "value") if k in named]
        if not values or values[0].kind not in ("bare", "string") or len(ops) > 1:
            return None
        name = values[0].text
        of = member(name, P("the current item"))
        yes = YES_OR_NO.match(name)
        if not ops:
            if len(values) != 1:
                return None
            return Act("keep those for which {0}", P("{0} is true" if yes else "{0} is set", of)), True
        op = ops[0][1].lower()
        if ops[0][2] is not None:
            return None
        if op == "not" and len(values) == 1:
            return Act("keep those for which {0}", P("{0} is not true" if yes else "{0} is not set", of)), True
        base = op[1:] if op not in TEST_WORDS and op[:1] in ("c", "i") else op
        if base not in TEST_WORDS or len(values) != 2:
            return None
        text = P(TEST_WORDS[base], of, self.part(values[1]))
        if op != base and op[0] == "c":
            text = P("{0} (capital letters count)", text)
        return Act("keep those for which {0}", text), True

    def word_of(self, n):
        """The command in small letters, an alias resolved; a function of this file keeps its own name."""
        name = self.command_name(n)
        if name is None:
            return None
        low = name.lower()
        return low if low in self.functions else ALIASES.get(low, low)

    def command(self, n, piped=False):
        """(sentence, whether it is something done). A value's sentence starts with a small letter."""
        if n.invoke:
            return self.invoked(n)
        name = self.command_name(n)
        word = self.word_of(n)
        kept = len(self.r.later)
        if word not in self.functions:
            if word in ("where-object", "foreach-object", "select-object", "sort-object", "group-object", "measure-object"):
                found = self.stage(n, word, piped)
            else:
                found = self.known(n, word, piped) if word in POSITIONS else None
            if found:
                return found
            del self.r.later[kept:]
        low = name.lower()
        if low in self.functions:
            return call(self.functions[low], None, self.arguments(n)), False
        kept_args, settings = list(n.args), []
        if "-" in name:
            i = 0
            while i < len(kept_args):
                a = kept_args[i]
                if a[0] == "parameter" and a[1].lower() in ("erroraction", "ea"):
                    value = a[2] if a[2] is not None else kept_args[i + 1][1] if i + 1 < len(kept_args) and kept_args[i + 1][0] == "value" else True
                    said = self.setting(word, "erroraction", value)
                    if said:
                        del kept_args[i : i + (1 if a[2] is not None else 2)]
                        settings.append(said)
                        continue
                i += 1
        args = self.arguments(n, kept_args)
        if settings:
            text = call(name, None, args)
            for words in settings:
                text = Act(words, closed(as_step(text) if isinstance(text, Phrase) and text.key in CALLS else text))
            return text, True
        path = "\\" in name or "/" in name
        if low.endswith((".exe", ".cmd", ".bat", ".com")) or low in PROGRAMS:
            shown = q(name) if path else name
            return (Act("run the program {0} with {1}", shown, listed(args)) if args else Act("run the program {0}", shown)), True
        if path or low.endswith(".ps1"):
            return (Act("run the file {0}, giving it {1}", q(name), listed(args)) if args else Act("run the file {0}", q(name))), True
        return call(name, None, args), False

    def invoked(self, n):
        """& x and . x: run what the value names or holds."""
        args = self.arguments(n)
        x = n.name
        name = self.command_name(n) if x.kind != "scriptblock" else None
        if name is None:
            target = self.part(x)
        else:
            target = q(name) if x.kind not in ("bare", "string") or fixed(x) else self.part(x)
        low = (name or "").lower()
        if n.invoke == ".":
            return (Act("take in the file {0}, giving it {1}", target, listed(args)) if args else Act("take in the file {0}", target)), True
        if low in self.functions:
            return call(self.functions[low], None, args), False
        if low in PROGRAMS or low.endswith((".exe", ".cmd", ".bat", ".com")):
            return (Act("run the program {0} with {1}", target, listed(args)) if args else Act("run the program {0}", target)), True
        return (Act("run {0}, giving it {1}", closed(target), listed(args)) if args else Act("run {0}", target)), True

    def say_command(self, n):
        text, done = self.command(n)
        if n.redirects:
            return P("what comes out of this: {0}", inside(self.redirected(text, n.redirects, done)))
        return P("what comes out of this: {0}", inside(text)) if done else text

    def redirected(self, text, redirects, done):
        """The sentence with what is said about where the output and the errors go."""
        if not done:
            text = as_step(text)
        for stream, mode, merge, to in redirects:
            if merge:
                if merge == "&1" and stream == "2":
                    text = Act("{0}, with its error messages added to what it prints", inside(text))
                elif merge == "&1" and stream == "*":
                    text = Act("{0}, with all its messages added to what it prints", inside(text))
                else:
                    text = Act("{0}, sending stream number {1} along with stream number {2}", inside(text), stream, merge[1:])
                continue
            if to.kind == "var" and to.name.lower() == "null":
                words = {"1": "{0}, throwing away what it prints", "2": "{0}, throwing away its error messages", "*": "{0}, throwing away everything it prints"}.get(stream)
                text = Act(words, inside(text)) if words else Act("{0}, throwing away the messages of stream number {1}", inside(text), stream)
                continue
            file = self.part(to)
            if stream == "1":
                words = "{0}, adding what it prints to the end of the file {1}" if mode == ">>" else "{0}, writing what it prints to the file {1}"
            elif stream == "2":
                words = "{0}, adding its error messages to the end of the file {1}" if mode == ">>" else "{0}, writing its error messages to the file {1}"
            elif stream == "*":
                words = "{0}, adding everything it prints to the end of the file {1}" if mode == ">>" else "{0}, writing everything it prints to the file {1}"
            else:
                text = Act("{0}, writing stream number {1} to the file {2}", inside(text), stream, file)
                continue
            text = Act(words, inside(text), file)
        return capital(text)

    def say_redirected(self, n):
        x = n.of
        while x.kind == "paren":
            x = x.of
        if x.kind in ("command", "pipeline", "method"):
            return P("what comes out of this: {0}", inside(self.redirected(self.action(x), n.redirects, True)))
        return P("what comes out of this: {0}", inside(self.redirected(Act("send {0} on as output", self.part(n.of)), n.redirects, True)))

    def say_method(self, n):
        name = n.name
        if not isinstance(name, str):
            return call(self.part(name), self.part(n.of), [self.part(a) for a in n.args])
        low = name.lower()
        args = n.args
        kind = n.of.name if n.of.kind == "type" else None
        if low in ("where", "foreach") and len(args) == 1 and args[0].kind == "scriptblock" and not n.static:
            body = args[0].body.body
            of = self.part(n.of)
            if low == "foreach":
                if len(body) == 1 and body[0].kind in VALUES:
                    kept, self.where = self.where, [*self.where, "pipe"]
                    changed = self.value(body[0])
                    self.where = kept
                    return P("{0}, each item turned into {1}", of, changed)
                inner = self.short_or_below(args[0], P("For each one"), "Loop")
                return Act("for each item of {0}: {1}", of, inner) if inner is not None else Act("for each item of {0}, run the steps below", of)
            if len(body) == 1 and body[0].kind not in STATEMENTS:
                kept, self.where = self.where, [*self.where, "pipe"]
                test = self.test(body[0])
                self.where = kept
                return P("the items of {0} for which {1}", of, test)
        found = self.static_call(kind, low, args) if kind is not None else self.text_method(n, low, args)
        if found is not None:
            return found
        values = [self.part(a) for a in args]
        if low == "new" and kind is not None and n.static:
            return new(kind, values)
        text = call(name, kind if kind is not None else self.part(n.of), values)
        return P("{0}, if available", text) if n.safe else text

    def static_call(self, kind, low, args):
        kind = kind.lower().removeprefix("system.")
        count = len(args)
        one = {("math", "floor"): "{0} rounded down", ("math", "ceiling"): "{0} rounded up", ("math", "round"): "{0} rounded to a whole number",
               ("math", "abs"): "{0} without its sign", ("math", "sqrt"): "the square root of {0}", ("string", "isnullorempty"): "{0} is empty or not set",
               ("string", "isnullorwhitespace"): "{0} is empty or only spaces", ("io.file", "readalltext"): "all text in the file {0}",
               ("io.file", "readalllines"): "the lines of the file {0}", ("io.file", "exists"): "the file {0} exists", ("io.directory", "exists"): "the folder {0} exists",
               ("environment", "getenvironmentvariable"): "the system setting {0}"}.get((kind, low))
        if one and count == 1:
            return P(one, self.part(args[0]))
        if kind == "math" and count == 2 and low in ("max", "min"):
            return P("the largest of {0}" if low == "max" else "the smallest of {0}", listed(self.part(a) for a in args))
        if kind == "math" and count == 2 and low in ("round", "pow"):
            return P("{0} rounded to {1} decimal places" if low == "round" else "{0} to the power of {1}", self.part(args[0]), self.part(args[1]))
        if kind == "console" and low == "writeline" and count < 2:
            return Act("print {0}", self.part(args[0])) if count else Act("print an empty line")
        if kind == "io.path" and low == "combine" and count == 2:
            return P("the path {1} inside {0}", self.part(args[0]), self.part(args[1]))

    def text_method(self, n, low, args):
        words = {("tostring", 0): "{0} as text", ("tolower", 0): "{0} in lower case", ("toupper", 0): "{0} in capitals",
                 ("trim", 0): "{0} without spaces at the ends", ("trimstart", 0): "{0} without spaces at the start", ("trimend", 0): "{0} without spaces at the end",
                 ("contains", 1): "{0} contains {1}", ("startswith", 1): "{0} starts with {1}", ("endswith", 1): "{0} ends with {1}",
                 ("split", 1): "{0} split at each {1}", ("replace", 2): "{0} with {1} replaced by {2}"}.get((low, len(args)))
        if words and not n.safe and not n.static:
            return P(words, self.part(n.of), *map(self.part, args))

    def say_pipeline(self, n):
        return P("what comes out of this: {0}", inside(self.piped(n)))

    def say_assign(self, n):
        return P("{0} (now set to {1})", self.say(n.target), self.value_of(n.value))

    def say_andor(self, n):
        return P("what comes out of this: {0}", inside(self.andor(n)))

    def andor(self, n):
        words = "{0}, and only if that succeeds, {1}" if n.op == "&&" else "{0}, and only if that fails, {1}"
        return Act(words, self.action(n.a), inside(self.action(n.b)))

    def value_of(self, n):
        """What a statement or value gives, to be stored."""
        if n.kind in ("command", "pipeline", "redirected", "andor"):
            return self.say(n)
        if n.kind == "assign":
            return self.say_assign(n)
        return self.value(n)

    def piped(self, n):
        """a | b | c as one sentence, from left to right."""
        first, *rest = n.stages
        if len(rest) > 12:
            return Act("{0}", self.unknown(n))
        if first.kind == "command":
            text, done = self.command(first)
            if not done:
                text = as_step(text) if text.key in CALLS else Act("take {0}", text)
            if first.redirects:
                text = self.redirected(text, first.redirects, True)
        else:
            text = Act("take {0}", self.part(first.of if first.kind == "redirected" else first))
            if first.kind == "redirected":
                text = self.redirected(text, first.redirects, True)
        for cmd in rest:
            word = self.word_of(cmd)
            if word == "out-null" and not cmd.args:
                text = Act("{0}, throwing away what it prints", inside(text))
                continue
            if word == "out-file" and word not in self.functions and not cmd.invoke:
                found, _, extra = self.bind(cmd, word)
                target = found.get("filepath") or found.get("literalpath")
                if target is not None and target is not True and not extra and set(found) <= {"filepath", "literalpath", "append"}:
                    words = "{0}, adding what it prints to the end of the file {1}" if "append" in found else "{0}, writing what it prints to the file {1}"
                    text = Act(words, inside(text), self.part(target))
                    continue
            said, done = self.command(cmd, piped=True)
            if not done:
                said = as_step(said) if said.key in CALLS else Act("take {0}", said)
            if cmd.redirects:
                said = self.redirected(said, cmd.redirects, True)
            text = Act("{0}, then hand what comes out to: {1}", text, inside(said))
        return capital(text)

    # ---- What is done ----
    def action(self, n):
        """A statement that is one value, change or command, as a sentence that says what is done."""
        k = n.kind
        if k == "command":
            text, done = self.command(n)
            if n.redirects:
                return self.redirected(text, n.redirects, done)
            if done:
                return capital(text)
            return as_step(text) if text.key in CALLS else P("Send {0} on as output", text)
        if k == "pipeline":
            return self.piped(n)
        if k == "redirected":
            x = self.plain(n.of)
            if x.kind in ("command", "pipeline", "method"):
                return self.redirected(self.action(x), n.redirects, True)
            return self.redirected(Act("send {0} on as output", self.part(n.of)), n.redirects, True)
        if k == "assign":
            return self.assignment(n)
        if k == "andor":
            return capital(self.andor(n))
        if k == "background":
            return P("Start this at the same time, without waiting for it: {0}", inside(self.action(n.of)))
        if k == "step" or k == "unary" and n.op in ("++", "--"):
            up = n.up if k == "step" else n.op == "++"
            return P("Increase {0} by one" if up else "Decrease {0} by one", self.written(n.of))
        if k == "cast" and n.type.kind == "type" and n.type.name.lower() == "void":
            return P("{0}, ignoring the outcome", inside(self.done_only(n.of)))
        if k == "method":
            text = self.say_method(n)
            if isinstance(text, Act):
                return capital(text)
            return as_step(text) if text.key in CALLS else P("Send {0} on as output", text)
        if k == "paren" and n.of.kind in ("command", "pipeline"):
            return self.action(n.of)
        if k == "paren" and n.of.kind == "assign":
            return P("Send {0} on as output", self.say(n))
        return P("Send {0} on as output", self.value(n))

    def done_only(self, n):
        """A value worked out for its effect only."""
        n = self.plain(n) if n.kind == "paren" else n
        if n.kind == "paren":
            n = n.of
        if n.kind in ("command", "pipeline", "assign", "method", "redirected", "andor"):
            return self.action(n)
        return P("Work out {0}", self.value(n))

    def written(self, n):
        """What is written to: a property called Count or Length is then just that property."""
        if n.kind == "member" and isinstance(n.name, str) and n.name.lower() in ("count", "length"):
            return member(n.name, self.part(n.of))
        return self.say(n)

    def assignment(self, n):
        target, op, value = n.target, n.op, n.value
        kind = None
        while target.kind == "cast":
            kind, target = target.type, target.of
        if target.kind == "var" and target.name.lower() == "null" and op == "=" and value.kind not in STATEMENTS:
            return P("{0}, ignoring the outcome", inside(self.done_only(value)))
        if target.kind == "array":
            if op != "=":
                return P("Work out {0}", self.unknown(n))
            names = listed(self.say(t) for t in target.items)
            if value.kind == "array":
                return P("Set {0} to {1}, all at once", names, listed(self.part(v) for v in value.items))
            return P("Set {0} to the items of {1}, one each (the last takes what is left)", names, self.given_by(value))
        name = self.written(target)
        if kind is not None:
            name = P("{0} (always {1})", name, self.kind_word(kind.name) if kind.kind == "type" else self.unknown(kind))
        given = self.given_by(value)
        if op == "=":
            return P("Set {0} to {1}", name, given)
        if op == "%":
            return P("Set {0} to {1}", name, P("{0} remainder after dividing by {1}", name, given))
        return assign(op, name, given)

    def given_by(self, n):
        """The value of an assignment, a return or a throw: it may be a whole statement."""
        if n.kind in STATEMENTS:
            self.r.apart(self.span(n), lambda steps: self.nested([n], steps))
            return P("what the steps below give")
        return self.value_of(n)

    # ---- Statements ----
    def body_span(self, block):
        """The lines where what a block holds begins and ends."""
        if not block.body:
            return None
        return self.p.line(block.body[0].s), self.span(block)[1]

    def run(self, statements, steps):
        for n in statements:
            self.step(n, steps)

    def step(self, n, steps):
        kept = len(steps.rows)
        later, self.r.later = self.r.later, []
        deep, self.deep = self.deep, 0
        try:
            if n.kind not in ("param", "class", "enum"):
                for a in getattr(n, "attributes", ()):
                    self.attribute(a, None, steps)
            method = getattr(self, "st_" + n.kind, None)
            if method:
                method(n, steps)
            elif n.kind == "bad":
                steps.unknown(self.span(n))
            else:
                text = self.action(n)
                if isinstance(text, Phrase) and text.key == "Work out {0}" and getattr(text.parts[0], "key", "") == "the code {0}":
                    steps.unknown(self.span(n))
                else:
                    steps.add("Action", upper(text), self.span(n))
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            self.fault(n, e)
            del steps.rows[kept:]
            steps.unknown(self.span(n))
        self.r.later, self.deep = later, deep

    def inner(self, label, block, steps, kind=None):
        with steps.inside(label):
            if not block.body:
                return steps.add("Prepare", P("Do nothing here"), self.span(block))
            where = self.where
            if kind:
                self.where = [*where, kind]
            self.run(block.body, steps)
            self.where = where

    def opening(self, steps, tag, label, start, block, **more):
        """The row of a statement that holds a block."""
        span = (self.p.line(start), self.span(block)[1])
        steps.add(tag, label, span, self.body_span(block), **more)

    def condition(self, n):
        if n.kind == "assign":
            return P("{0} is set", P("{0} (now set to {1})", self.say(n.target), self.value_of(n.value)))
        if n.kind == "andor":
            return self.say(n)
        return self.test(n)

    def st_if(self, n, steps):
        for i, (start, test, block) in enumerate(n.arms):
            label = P("Otherwise, if {0}", self.condition(test)) if i else P("If {0}", self.condition(test))
            self.opening(steps, "Else" if i else "Check", label, start, block, **({"test": True} if i else {}))
            self.inner(label, block, steps)
        if n.other:
            label = P("Otherwise")
            self.opening(steps, "Else", label, n.other[0], n.other[1])
            self.inner(label, n.other[1], steps)

    def looped(self, n, label, steps):
        if n.label:
            label = P("{0} (this loop is called {1})", label, n.label)
        self.opening(steps, "Loop", label, n.s, n.body)
        self.inner(label, n.body, steps, "loop")

    def st_while(self, n, steps):
        forever = n.test.kind == "var" and n.test.name.lower() == "true" or n.test.kind == "number" and n.test.text == "1"
        self.looped(n, P("Repeat forever") if forever else P("Repeat while {0}", self.condition(n.test)), steps)

    def st_do(self, n, steps):
        words = "Do the following, then repeat until {0}" if n.until else "Do the following, then repeat while {0}"
        self.looped(n, P(words, self.condition(n.test)), steps)
        self.r.cover(self.span(n.body)[1], self.span(n)[1])

    def st_for(self, n, steps):
        parts = []
        x = n.init
        if x and x.kind == "assign" and x.op == "=" and x.target.kind == "var" and x.value.kind not in STATEMENTS:
            parts.append(P("Start with {0}", set_to(self.say(x.target), self.value_of(x.value))))
        elif x:
            parts.append(P("Start with {0}", inside(self.action(x))))
        parts.append(P("Repeat while {0}", self.condition(n.test)) if n.test else P("Repeat forever"))
        if n.step:
            parts.append(P("After each round, {0}", inside(self.action(n.step))))
        self.looped(n, sentences(*parts), steps)

    def st_foreach(self, n, steps):
        of = self.value_of(n.of)
        if getattr(n.var, "name", "").lower() in ("_", "psitem"):
            return self.looped(n, P("For each item in {0}", of), steps)
        label = P("For each {0} in {1}, several at once", self.say(n.var), of) if n.parallel else P("For each {0} in {1}", self.say(n.var), of)
        self.looped(n, label, steps)

    def st_switch(self, n, steps):
        flags = n.flags
        regex, wild, exact = "regex" in flags, "wildcard" in flags, "casesensitive" in flags
        if any(f not in ("regex", "wildcard", "exact", "casesensitive", "file", "parallel") for f in flags):
            return steps.unknown(self.span(n))
        if n.path is not None:
            label = P("Choose a case for each line of the file {0}", self.part(n.path))
        else:
            label = P("Choose a case using {0}", self.value_of(n.subject))
        if len(n.clauses) > 1:
            label = sentences(label, P("Every case that matches is run, not only the first"))
        if exact:
            label = sentences(label, P("Capital letters count"))
        if not n.clauses:
            return steps.add("Branch", label, self.span(n))
        first = self.p.line(n.clauses[0][0])
        steps.add("Branch", label, self.span(n), (first, self.span(n)[1]))
        with steps.inside(label):
            for start, test, block in n.clauses:
                kept, self.where = self.where, [*self.where, "pipe"]
                if test.kind == "bare" and test.text.lower() == "default":
                    case = P("If no case matches")
                elif test.kind == "scriptblock":
                    body = test.body.body
                    case = P("Case where {0}", self.test(body[0]) if len(body) == 1 and body[0].kind not in STATEMENTS else self.unknown(test))
                else:
                    value = self.part(test)
                    case = P("Case: it matches the pattern {0}", value) if regex else P("Case: it fits the pattern {0}", value) if wild else P("Case {0}", value)
                self.where = kept
                self.opening(steps, "Case", case, start, block)
                self.inner(case, block, steps, "switch")

    def st_try(self, n, steps):
        self.opening(steps, "Try", P("Try the following steps"), n.s, n.body)
        self.inner(None, n.body, steps, "try" if n.catches else None)
        for start, kinds, block in n.catches:
            label = P("If the preceding steps raise {0}, handle it here", self.either([k.name for k in kinds]) if kinds else P("an error"))
            self.opening(steps, "Catch", label, start, block)
            self.inner(label, block, steps, "catch")
        if n.final:
            self.opening(steps, "Prepare", P("Whatever happened above, finish with these steps"), n.final[0], n.final[1])
            self.inner(None, n.final[1], steps)

    def either(self, parts):
        text, *more = parts
        for p in more:
            text = P("{0} or {1}", text, p)
        return text

    def st_trap(self, n, steps):
        label = P("If {0} happens anywhere around here, run these steps", n.type.name) if n.type else P("If an error happens anywhere around here, run these steps")
        self.opening(steps, "Catch", label, n.s, n.body)
        where, self.where = self.where, [*self.where, "trap"]
        self.inner(label, n.body, steps, "catch")
        self.where = where

    def st_throw(self, n, steps):
        if n.value is None:
            return steps.add("Exit", P("Rethrow the current exception"), self.span(n))
        v = self.given_by(n.value)
        if "try" in self.where:
            text = sentences(P("Raise {0}", v), P("Look for a matching catch here before leaving the function"))
        else:
            text = P("Stop {0} and raise {1}", self.name, v)
        steps.add("Exit", text, self.span(n))

    def st_return(self, n, steps):
        if self.leaves_one_item():
            if n.value is None:
                return steps.add("Return", P("Go on with the next item"), self.span(n))
            return steps.add("Return", P("Give {0} for this item and go on with the next one", self.given_by(n.value)), self.span(n))
        if n.value is None:
            top = "function" not in self.where and "pipe" not in self.where
            return steps.add("Return", P("Stop running this file here") if top else P("Leave this function"), self.span(n))
        steps.add("Return", P("Return {0}", self.given_by(n.value)), self.span(n))

    def st_exit(self, n, steps):
        steps.add("Exit", P("Stop the program with the code {0}", self.given_by(n.value)) if n.value else P("Stop the program"), self.span(n))

    def leaves_one_item(self):
        """Whether "return" here only ends the { } run for one item of a pipe."""
        return next((w for w in reversed(self.where) if w in ("function", "pipe")), None) == "pipe"

    def around(self):
        return next((w for w in reversed(self.where) if w in ("loop", "switch", "function", "pipe", "trap")), None)

    def st_break(self, n, steps):
        if n.label:
            text = P("Leave the {0} loop", n.label)
        else:
            around = self.around()
            if around == "pipe":
                text = P("Leave the loop around this step; with no such loop, stop the whole script")
            else:
                text = P("Leave the choice, skipping the remaining cases") if around == "switch" else P("Pass the error on and stop here") if around == "trap" else P("Leave the loop")
        steps.add("Exit", text, self.span(n))

    def st_continue(self, n, steps):
        if n.label:
            text = P("Skip to the next round of the {0} loop", n.label)
        else:
            around = self.around()
            words = {"switch": "Go on with the next value, skipping the remaining cases", "trap": "Go on after the step that failed"}.get(around, "Skip to the next loop round")
            if around == "pipe":
                words = "Skip to the next round of the loop around this step; with no such loop, stop the whole script"
            text = P(words)
        steps.add("Exit", text, self.span(n))

    def st_using(self, n, steps):
        of = n.of.text if fixed(n.of) else self.part(n.of)
        words = {"namespace": "Use everything from {0}", "module": "Use the module {0}", "assembly": "Load the program library {0}"}[n.what]
        steps.add("Prepare", P(words, of), self.span(n))

    def st_named(self, n, steps):
        words = {"begin": "Once, before the first item from the pipe", "process": "For each item that comes through the pipe", "end": "Once, after the last item",
                 "clean": "At the end, whatever happened", "dynamicparam": "Work out further parameters at the time it is called"}.get(n.word)
        if words is None:
            return steps.unknown(self.span(n))
        label = P(words)
        self.opening(steps, "Prepare", label, n.s, n.body)
        self.inner(label, n.body, steps)

    def st_param(self, n, steps):
        for a in n.attributes:
            self.attribute(a, None, steps)
        if not n.params:
            return steps.add("Prepare", P("It takes no parameters"), self.span(n))
        first = self.span(n.params[0])[0]
        if "function" not in self.where:
            steps.add("Prepare", P("This script takes {0}", listed(x.name for x in n.params)), self.span(n), (first, self.span(n)[1]))
            self.parameters([x for x in n.params if x.attributes or x.type is not None or x.default is not None], steps)
        else:
            self.parameters(n.params, steps)
        self.r.cover(*self.span(n))

    def parameters(self, params, steps):
        """What is said about each parameter besides its name."""
        for p in params:
            at = self.span(p)
            name = p.name
            before = len(steps.rows)
            for a in p.attributes:
                self.attribute(a, name, steps)
            if p.type is not None:
                steps.add("Prepare", P("{0} is {1}", name, self.kind_word(p.type.name)), at)
            if p.default is not None:
                steps.add("Prepare", P("If {0} is not given, it is {1}", name, self.value(p.default)), at)
            if len(steps.rows) == before:
                steps.add("Prepare", P("It takes {0}", name), at)
            self.r.cover(*at)

    def attribute(self, a, name, steps):
        at = self.span(a)
        low = a.name.lower().split(".")[-1].removesuffix("attribute")
        named = {k.lower(): v for k, v in a.args if k}
        values = [v for k, v in a.args if k is None]

        def on(k):
            v = named.get(k)
            return k in named and (v is None or v.kind == "var" and v.name.lower() == "true" or v.kind == "number" and v.text == "1")

        said = []
        if low == "parameter" and name:
            if on("mandatory"):
                said.append(P("{0} must be filled in", name))
            if on("valuefrompipeline"):
                said.append(P("{0} can come through the pipe", name))
            if on("valuefrompipelinebypropertyname"):
                said.append(P("{0} can come from the property of the same name of what comes through the pipe", name))
            if on("valuefromremainingarguments"):
                said.append(P("{0} takes all values that are left over", name))
            for key, words in (("position", "{0} can be given without its name, at position {1}"), ("parametersetname", "{0} belongs to the set of parameters called {1}"),
                               ("helpmessage", "The help for {0} says {1}")):
                if named.get(key) is not None:
                    said.append(P(words, name, self.part(named[key])))
        elif low == "validateset" and name and values:
            said.append(P("{0} must be one of {1}", name, listed(self.part(v) for v in values)))
        elif low in ("validatenotnullorempty", "validatenotnull", "allownull", "allowemptystring", "allowemptycollection") and name:
            words = {"validatenotnullorempty": "{0} may not be empty", "validatenotnull": "{0} may not be missing", "allownull": "{0} may be missing"}.get(low, "{0} may be empty")
            said.append(P(words, name))
        elif low == "validaterange" and name and len(values) == 2:
            said.append(P("{0} must be from {1} to {2}", name, self.part(values[0]), self.part(values[1])))
        elif low == "validatepattern" and name and len(values) == 1:
            said.append(P("{0} must match the pattern {1}", name, self.part(values[0])))
        elif low == "validatescript" and name and len(values) == 1:
            said.append(P("{0} must pass this test: {1}", name, self.say(values[0])))
        elif low == "alias" and name and values:
            said.append(P("{0} can also be given as {1}", name, listed(self.part(v) for v in values)))
        elif low == "cmdletbinding" and not name:
            said.append(P("It takes the usual extra settings, such as -Verbose"))
            if on("supportsshouldprocess"):
                said.append(P("It can be asked to only show what it would do (-WhatIf)"))
        if not said and low == "parameter" and name:
            if "mandatory" not in named:
                return
            said.append(P("{0} may be left out", name))
        if not said:
            said.append(P("A note for tools that examine the program: {0}", "“" + " ".join(self.p.t[a.s + 1 : min(a.e - 1, a.s + 200)].split())[:80] + "”"))
        steps.add("Prepare", sentences(*said) if len(said) > 1 else said[0], at)

    # ---- Definitions ----
    def help(self, start, block):
        """The comment above a definition or at the top of its body; a help block gives its summary."""
        t = self.p.t
        found, at = [], start
        while True:
            back = at
            while back and t[back - 1] in " \t\n":
                back -= 1
            comment = self.ends.get(back)
            if comment is None or t.count("\n", back, at) > 1 or t[t.rfind("\n", 0, comment) + 1 : comment].strip():
                break
            found.insert(0, t[comment:back])
            at = comment
        if not found and block is not None:
            m = re.compile(r"\s*(<#.*?#>)", re.S).match(t, block.s + 1)
            found = [m[1]] if m else []
        text = "\n".join(found)
        m = re.search(r"^[ \t]*\.SYNOPSIS[ \t]*\n(.*?)(?=^[ \t]*\.[A-Z]+|#>|\Z)", text, re.M | re.S | re.I)
        if m:
            return " ".join(m[1].split()) or None
        if re.search(r"^[ \t]*\.[A-Z]+\b", text, re.M):
            return None
        return self.common.clean(text.replace("<#", "").replace("#>", "")) or None

    def define(self, full, n, params, block, owner=None, extra=()):
        inner = Steps(self.r, full, owner)
        where, name, self.where, self.name = self.where, self.name, ["function"], full
        later, self.r.later = self.r.later, []
        for text, at in extra:
            inner.add("Prepare", text, at)
        self.parameters([p for p in params if p.attributes or p.type is not None or p.default is not None], inner)
        self.run(block.body, inner)
        self.where, self.name, self.r.later = where, name, later
        given = [p.name for p in params] or [p.name for x in block.body if x.kind == "param" for p in x.params]
        body = self.body_span(block)
        record = self.r.function(full, self.span(n), inner, given, f"{full}({', '.join(given)})", self.help(n.s, block), owner, body)
        record["calls"] = self.calls(block)
        return record

    def st_function(self, n, steps):
        words = "Define the filter {0}, which runs once for each item from the pipe" if n.what == "filter" else "Define the function {0}"
        steps.add("Prepare", P(words, n.name), self.span(n), self.body_span(n.body))
        self.define(n.name, n, n.params, n.body)

    def st_class(self, n, steps):
        for a in getattr(n, "attributes", ()):
            self.attribute(a, None, steps)
        words = P("Define the class {0}, based on {1}", n.name, listed(n.bases)) if n.bases else P("Define the class {0}", n.name)
        properties = [m for m in n.members if m.kind == "property"]
        first = self.span(n.members[0])[0] if n.members else None
        _, usr, _ = self.classes[n.name.lower()]
        steps.add("Prepare", words, self.span(n), (first, self.span(n)[1]) if first else None)
        for m in n.members:
            if m.kind == "property":
                kind = self.kind_word(m.type.name) if m.type is not None else None
                if m.static:
                    text = P("All objects of the class share {0} ({1})", m.name, kind) if kind else P("All objects of the class share {0}", m.name)
                else:
                    text = P("Each object has {0} ({1})", m.name, kind) if kind else P("Each object has {0}", m.name)
                if m.default is not None:
                    text = P("{0}, starting as {1}", text, self.value_of(m.default))
                if getattr(m, "hidden", False):
                    text = P("{0} (left out of lists)", text)
                with steps.inside():
                    steps.add("Prepare", text, self.span(m))
            elif m.kind == "bad":
                steps.unknown(self.span(m))
        own = {f.name.lower(): f.name for f in properties}
        for m in n.members:
            if m.kind != "method":
                continue
            at = (self.span(m)[0],) * 2
            extra = []
            if m.constructor:
                extra.append((P("Define how a new {0} is set up", n.name), at))
            elif m.static:
                extra.append((P("It belongs to the class itself, not to one object"), at))
            if m.base is not None:
                values = listed(self.part(a) for a in m.base)
                extra.append((P("Start with the setup of the class this one is based on, using {0}", values) if values else P("Start with the setup of the class this one is based on"), at))
            self.owner_name = n.name
            record = self.define(f"{n.name}.{m.name}", m, m.params, m.body, usr, extra)
            used = {own[x.lower()] for x in re.findall(r"\$this\.(\w+)", self.p.t[m.s : m.e], re.I) if x.lower() in own}
            record["fieldRefs"] = sorted(f"{usr}.{x}" for x in used)
            self.owner_name = None

    def st_enum(self, n, steps):
        for a in getattr(n, "attributes", ()):
            self.attribute(a, None, steps)
        first = (self.span(n.members[0])[0], self.span(n)[1]) if n.members else None
        steps.add("Prepare", P("Define the set of choices {0}", n.name), self.span(n), first)
        with steps.inside():
            for m in n.members:
                steps.add("Prepare", P("The choice {0}, stored as {1}", m.name, self.value(m.value)) if m.value else P("The choice {0}", m.name), self.span(m))

    # ---- Links ----
    def calls(self, block):
        """The calls made between the braces (or in the whole file), without those of functions defined inside."""
        lo, hi = bisect.bisect_left(self.places, block.s), bisect.bisect_left(self.places, block.e)
        first = bisect.bisect_right(self.starts, block.s)
        inner, end = [], -1
        for i in range(first, bisect.bisect_left(self.starts, block.e)):
            f = self.defined[i]
            if f.s >= end:
                inner.append(f)
                end = f.e
        out, seen, skip = [], set(), 0
        for c in self.ordered[lo:hi]:
            while skip < len(inner) and inner[skip].e <= c.s:
                skip += 1
            if skip < len(inner) and inner[skip].s <= c.s:
                continue
            name, wanted = None, None
            if c.kind == "command":
                written = self.command_name(c)
                if written is None:
                    continue
                low = written.lower()
                if low in self.functions:
                    name, wanted = self.functions[low], [self.functions[low]]
                elif low == "new-object":
                    for a in c.args[:2]:
                        if a[0] == "value" and a[1].kind in ("bare", "string") and a[1].text.lower() in self.classes:
                            cname = self.classes[a[1].text.lower()][0]
                            name, wanted = cname, [f"{cname}.{cname}"]
                            break
                elif "-" in written and low not in POSITIONS and re.fullmatch(r"[\w-]+", written):
                    name, wanted = written, [written]
            elif isinstance(c.name, str):
                kind = None
                if c.of.kind == "type":
                    kind = c.of.name.lower()
                elif c.of.kind == "var":
                    low = c.of.name.lower()
                    kind = self.owner_name and self.owner_name.lower() if low == "this" else self.holds.get(low)
                if kind in self.classes:
                    cname, _, methods = self.classes[kind]
                    if c.name.lower() == "new":
                        name, wanted = cname, [f"{cname}.{cname}"]
                    elif c.name.lower() in methods:
                        name, wanted = methods[c.name.lower()], [f"{cname}.{methods[c.name.lower()]}"]
            if not name:
                continue
            line = self.p.line(c.s)
            if (name, line) not in seen:
                seen.add((name, line))
                out.append(dict(name=name, line=line, usr=None, wanted=wanted, args=len(c.args)))
        return out

    def survey(self, statements):
        """The functions and classes of the file, wherever they stand, before anything is put into words."""
        stack, found, holding = list(statements), [], []
        while stack:
            x = stack.pop()
            if x.kind in ("function", "class"):
                found.append(x)
            elif x.kind in ("assign", "parameter"):
                holding.append(x)
            stack.extend(nodes(x))
        for x in sorted(found, key=lambda x: x.s):
            if x.kind == "function":
                self.functions.setdefault(x.name.lower(), x.name)
                self.defined.append(x)
            else:
                methods = {m.name.lower(): m.name for m in x.members if m.kind == "method" and not m.constructor}
                fields = [(m.name, str(self.kind_word(m.type.name)) if m.type is not None else "", self.span(m)) for m in x.members if m.kind == "property"]
                usr = self.r.type(x.name, self.span(x), fields, self.help(x.s, None), list(x.bases))
                self.classes[x.name.lower()] = (x.name, usr, methods)
                self.defined.extend(m for m in x.members if m.kind == "method")
        for x in holding:  # variables that certainly hold an object of a class of this file
            if x.kind == "parameter":
                name, kind = x.name, x.type.name if x.type is not None else ""
            else:
                v, name, kind = x.value, getattr(x.target, "name", None), ""
                if v.kind == "method" and isinstance(v.name, str) and v.name.lower() == "new" and v.of.kind == "type":
                    kind = v.of.name
            if isinstance(name, str) and kind.lower() in self.classes:
                self.holds[name.lower()] = kind.lower()
        self.defined.sort(key=lambda f: f.s)
        self.starts = [f.s for f in self.defined]
        self.ordered = sorted(self.p.commands, key=lambda c: c.s)
        self.places = [c.s for c in self.ordered]


def requirement(text):
    """What a "#requires" line asks for, in words."""
    out = []
    for name, value in re.findall(r"-(\w+)(?:\s+(?!-)([^\s,]+(?:\s*,\s*[^\s,]+)*))?", text):
        low = name.lower()
        if low == "version" and value:
            out.append(P("It needs PowerShell version {0} or newer", value))
        elif low == "modules" and value:
            out.append(P("It needs the module {0}", value))
        elif low == "runasadministrator" and not value:
            out.append(P("It must be run as administrator"))
        elif low == "psedition" and value:
            out.append(P("It needs the {0} edition of PowerShell", value))
        else:
            return None
    return sentences(*out) if out else None


def settings(ps, table, reading):
    """A module description (.psd1) is one table of settings."""
    steps = Steps(reading, P("the program"))
    first, last = ps.span(table)
    steps.add("Prepare", P("This file is a list of settings"), (first, last), (ps.span(table.entries[0])[0], last))
    ps.r.later = []
    ps.entries(table.entries, steps)
    reading.cover(first, first)
    reading.cover(last, last)
    reading.top(steps, False)


def parse(reading):
    text = "\n".join(reading.code)
    p = Parser(text, reading.trouble)
    try:
        statements = p.statements()
    except Bad:
        statements = [N("bad", 0, len(text))]
        reading.trouble.append(1)
    ps = PowerShell(reading, p)

    # Every line that holds more than blanks and comments has to be spoken for.
    marks = sorted(p.comments.items())
    kept, at = [], 0
    for start, end in marks:
        if start >= at:
            kept.append(text[at:start])
            kept.append("\n" * text.count("\n", start, end))
            at = end
    kept.append(text[at:])
    reading.pieces = [(n, n, line.strip()) for n, line in enumerate("".join(kept).split("\n"), 1) if line.strip()]

    ps.survey(statements)
    steps = Steps(reading, P("the program"))
    shebang = text.startswith("#!")
    if shebang:
        steps.add("Prepare", P("Tells the system which program runs this file"), (1, 1))
    for start, end in marks:
        m = re.match(r"#requires\s+(.*)", text[start : min(end, start + 300)], re.I)
        if m:
            words = requirement(m[1])
            line = (p.line(start),) * 2
            if words:
                steps.add("Prepare", words, line)
            else:
                steps.unknown(line)
    needed = len(steps.rows)
    whole = statements[0] if len(statements) == 1 else None
    if whole is not None and whole.kind == "table" and whole.entries and not steps.rows:
        settings(ps, whole, reading)
    else:
        ps.run(statements, steps)
        if needed:  # the rows of "#requires" stand where they are written
            early = steps.rows[:needed]
            rest = steps.rows[needed:]
            for row in early:
                i = next((i for i, x in enumerate(rest) if not x["depth"] and x["line"] > row["line"]), len(rest))
                rest.insert(i, row)
            steps.rows[:] = rest
        if steps.rows:
            record = reading.top(steps, True)
            record["calls"] = ps.calls(N("file", -1, len(text) + 1))
            if shebang or any(s.kind == "param" for s in statements) or any(c["name"].lower() in ps.functions for c in record["calls"]):
                record["start"] = True
    return dict(words=sorted(STRUCTURE))
