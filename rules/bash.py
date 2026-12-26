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
"""Bash and plain sh. The bundled parser stumbles over much correct shell code (case after a counting loop,
"[ \\( … \\)", here-documents), so the text is read here: first into a small tree, then into everyday steps.
What the reader cannot follow is left as "Not explained", line by line."""
import re
from bisect import bisect_right
from analyze_code import Steps
from phrases import OPPOSITE, P, Phrase, BINARY, clip, code, inside, listed, one_line, q, unary

META = " \t\n;&|()<>"
NAME = re.compile(r"[A-Za-z_]\w*")
ASSIGNED = re.compile(r"([A-Za-z_]\w*)(\[)?")
CLOSERS = {"then", "elif", "else", "fi", "do", "done", "esac", "}"}
WORDS = ("case coproc do done elif else esac fi for function if in select then time until while break continue return exit "
         "local export readonly declare typeset unset set shift trap eval exec source echo printf read cd test").split()


class Bad(Exception):
    pass


class Node:
    def __init__(self, kind, first=0, **parts):
        self.kind, self.first, self.last = kind, first, first
        self.redirects = []
        self.__dict__.update(parts)

    @property
    def span(self):
        return self.first, self.last


class Word:
    """Parts: ("lit", text) unquoted, ("esc", text), ("sq", text), ("dq", parts), ("var", name), ("param", …),
    ("cmd", statements), ("proc", sign, statements), ("arith", text), ("array", words)."""

    def __init__(self, parts, raw, line, last):
        self.parts, self.raw, self.line, self.last = parts, raw, line, last

    @property
    def plain(self):
        """The characters, when nothing in the word is filled in while it runs."""
        out = []
        for part in self.parts:
            if part[0] in ("lit", "esc", "sq"):
                out.append(part[1])
            elif part[0] == "dq" and all(p[0] == "lit" for p in part[1]):
                out.extend(p[1] for p in part[1])
            else:
                return None
        return "".join(out)

    @property
    def arg(self):
        """What the command is handed, as far as it can be known: the quotes are gone."""
        return self.raw if self.plain is None else self.plain


class Parser:
    def __init__(self, text, line=1, shared=None, depth=0):
        self.s, self.i, self.n, self.base = text, 0, len(text), line
        self.breaks = [m.start() for m in re.finditer("\n", text)]
        self.pending = []  # here-documents whose text starts after this line
        self.depth = depth
        self.shared = shared if shared is not None else dict(trouble=[], words=set(), notes=set(), heredoc=set())

    # ---- Characters ----
    def line(self, at=None):
        return self.base + bisect_right(self.breaks, (self.i if at is None else at) - 1)

    def at(self, text):
        return self.s.startswith(text, self.i)

    def take(self, text):
        if self.at(text):
            self.i += len(text)
            return True
        return False

    def blank(self):
        """Spaces, joined lines and a comment, but not the end of the line."""
        s = self.s
        while self.i < self.n:
            c = s[self.i]
            if c in " \t\r":
                self.i += 1
            elif s.startswith("\\\n", self.i):
                self.i += 2
            elif c == "#" and (not self.i or s[self.i - 1] in " \t\n;&|()"):
                end = s.find("\n", self.i)
                if not s[s.rfind("\n", 0, self.i) + 1 : self.i].strip():
                    self.shared["notes"].add(self.line())
                self.i = self.n if end < 0 else end
            else:
                return

    def newline(self):
        """Over the end of a line, and over the here-documents that start there."""
        self.i += 1
        waiting, self.pending = self.pending, []
        for doc in waiting:
            body, first = [], self.line()
            while True:
                if self.i >= self.n:
                    self.shared["trouble"].append(doc.first)
                    break
                end = self.s.find("\n", self.i)
                end = self.n if end < 0 else end
                line = self.s[self.i : end]
                self.i = min(end + 1, self.n)
                self.shared["heredoc"].add(self.line(end))
                if (line.lstrip("\t") if doc.strip else line) == doc.end:
                    break
                body.append(line.lstrip("\t") if doc.strip else line)
            doc.body, doc.body_line = "\n".join(body), first
            doc.stop = self.line(max(0, self.i - 1))

    def space(self):
        """Everything between statements."""
        while True:
            self.blank()
            if self.i < self.n and self.s[self.i] == "\n":
                self.newline()
            else:
                return

    def peek_word(self):
        m = PLAIN_WORD.match(self.s, self.i)
        return m[0] if m else ""

    def keyword(self, word):
        self.shared["words"].add(self.line())
        self.i += len(word)

    # ---- Words ----
    def closing(self, start):
        """Nothing closes it: all the rest of the file is inside, as the shell sees it."""
        self.shared["trouble"].extend(range(self.line(start), self.line(max(start, self.n - 1)) + 1)[:200])
        self.i = self.n
        raise Bad("open")

    def word(self, stop=META, regex=False, pattern=False):
        start, first, parts, lit = self.i, self.line(), [], []
        s, depth = self.s, 0

        def flush():
            if lit:
                parts.append(("lit", "".join(lit)))
                lit.clear()

        while self.i < self.n:
            c = s[self.i]
            if regex and (c == "(" or c == "|" or depth and c in ")<>& "):
                depth += (c == "(") - (c == ")")
                lit.append(c)
                self.i += 1
                continue
            if c in "<>" and s.startswith("(", self.i + 1) and self.i == start:
                self.i += 2
                parts.append(("proc", c, self.substitution()))
                continue
            if c in "@?*+!" and s.startswith("(", self.i + 1) and (pattern or c != "!"):
                end, open_ = self.i + 2, 1
                while end < self.n and open_ and s[end] != "\n":
                    open_ += {"(": 1, ")": -1}.get(s[end], 0)
                    end += 1
                if not open_:
                    lit.append(s[self.i : end])
                    self.i = end
                    continue
            if c in stop:
                break
            if c == "\\":
                if s.startswith("\n", self.i + 1):
                    self.i += 2
                    continue
                flush()
                parts.append(("esc", s[self.i + 1 : self.i + 2]))
                self.i += 2
            elif c == "'":
                end = s.find("'", self.i + 1)
                if end < 0:
                    self.closing(self.i)
                flush()
                parts.append(("sq", s[self.i + 1 : end]))
                self.i = end + 1
            elif c == '"':
                flush()
                parts.append(("dq", self.quoted()))
            elif c == "`":
                flush()
                parts.append(("cmd", self.backticks()))
            elif c == "$":
                part = self.dollar()
                if part:
                    flush()
                    parts.append(part)
                else:
                    lit.append("$")
            else:
                lit.append(c)
                self.i += 1
        flush()
        self.i = min(self.i, self.n)
        return Word(parts, s[start : self.i].replace("\\\n", ""), first, self.line(max(start, self.i - 1)))

    def quoted(self, end='"'):
        """Inside double quotes."""
        start, s, parts, lit = self.i, self.s, [], []
        self.i += 1
        while True:
            if self.i >= self.n:
                self.closing(start)
            c = s[self.i]
            if c == end:
                self.i += 1
                break
            part = None
            if c == "\\":
                if not s.startswith("\n", self.i + 1):
                    lit.append(s[self.i : self.i + 2] if s[self.i + 1 : self.i + 2] not in ('"', "$", "`", "\\") else s[self.i + 1])
                self.i += 2
                continue
            if c == "$":
                part = self.dollar(within=True)
                if not part:
                    lit.append(c)
                    continue
            elif c == "`":
                part = ("cmd", self.backticks())
            else:
                lit.append(c)
                self.i += 1
                continue
            if lit:
                parts.append(("lit", "".join(lit)))
                lit = []
            parts.append(part)
        if lit:
            parts.append(("lit", "".join(lit)))
        return parts

    def backticks(self):
        start, at = self.i, self.i + 1
        while at < self.n and self.s[at] != "`":
            at += 2 if self.s[at] == "\\" else 1
        if at >= self.n:
            self.closing(start)
        inner = re.sub(r"\\([`\\$])", r"\1", self.s[self.i + 1 : at])
        sub = Parser(inner, self.line(), self.shared, self.depth + 1)
        self.i = at + 1
        return sub.statements(())

    def substitution(self):
        """The statements up to the ")" that closes "$(" or "<("."""
        start = self.i
        found = self.statements((")",))
        if not self.take(")"):
            self.closing(start)
        return found

    def dollar(self, within=False):
        """What a "$" starts, or None when it is just that sign (which is then taken)."""
        s, start = self.s, self.i
        self.i += 1
        if self.at("(("):
            end = self.match_double(self.i + 2)
            if end is not None:
                text = s[self.i + 2 : end]
                self.i = end + 2
                return "arith", text
        if self.take("("):
            return "cmd", self.substitution()
        if self.take("{"):
            return self.braces(within, start)
        if self.take("["):
            end = s.find("]", self.i)
            if end < 0:
                self.closing(start)
            text = s[self.i : end]
            self.i = end + 1
            return "arith", text
        if not within and self.at("'"):
            m = ANSI.match(s, self.i)
            if not m:
                self.closing(start)
            self.i = m.end()
            # $'…': the common signs are read; rarer ones stay as written
            return "sq", re.sub(r"\\(.)", lambda c: {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", "'": "'", '"': '"'}.get(c[1], c[0]), m[1], flags=re.S)
        if not within and self.at('"'):
            return "dq", self.quoted()
        m = VARIABLE.match(s, self.i)
        if m:
            self.i = m.end()
            return "var", m[0]
        return None

    def match_double(self, at):
        """Where "((" closes with "))", or None when these are two single brackets."""
        depth, s = 0, self.s
        limit = min(self.n, at + 4000)
        while at < limit:
            c = s[at]
            if c in "\"'":
                end = s.find(c, at + 1)
                if end < 0:
                    return None
                at = end
            elif c == "(":
                depth += 1
            elif c == ")":
                if not depth:
                    return at if s.startswith(")", at + 1) else None
                depth -= 1
            at += 1
        return None

    def braces(self, within, start):
        """What stands in "${…}": ("param", name, index, operator, words, length sign, as written)."""
        s = self.s
        self.depth += 1
        if self.depth > 200:
            raise RecursionError
        prefix = ""
        if s[self.i : self.i + 1] in ("#", "!") and s[self.i + 1 : self.i + 2] not in ("}", ":", "-", "=", "+", "%", "/"):
            prefix = s[self.i]
            self.i += 1
        m = PARAMETER.match(s, self.i)
        name = m[0] if m else None
        self.i = m.end() if m else self.i
        index = None
        if name and self.take("["):
            index = self.word("]")
            if not self.take("]"):
                self.closing(start)
        words = []
        m = OPERATOR.match(s, self.i)
        op = m[0] if m else ""
        if not op and prefix == "!" and s[self.i : self.i + 2] in ("@}", "*}"):
            op = s[self.i]
            self.i += 1
        if m:
            self.i = m.end()
            stop = "/}" if op in ("/", "//", "/#", "/%") else ":}" if op == ":" else "}"
            words.append(self.inner_word(stop, within, op))
            if self.i < self.n and s[self.i] in stop and s[self.i] != "}":
                self.i += 1
                words.append(self.inner_word("}", within, op))
        if not self.take("}"):
            depth = 1  # something unusual: skip to the brace that closes it and say that it was not read
            while self.i < self.n and depth:
                depth += {"{": 1, "}": -1}.get(s[self.i], 0)
                self.i += 1
            if depth:
                self.closing(start)
            name = None
        self.depth -= 1
        if name is None:
            return "odd", s[start : self.i]
        return "param", name, index, op, words, prefix, s[start : self.i]

    def inner_word(self, stop, within, op):
        """A word inside "${…}": blanks belong to it, and inside double quotes a single quote is only a sign."""
        start, first, parts, lit = self.i, self.line(), [], []
        s = self.s
        while self.i < self.n and s[self.i] not in stop:
            c = s[self.i]
            part = None
            if c == "\\":
                part = ("esc", s[self.i + 1 : self.i + 2])
                self.i += 2
            elif c == "'" and (not within or op[0] in "#%/"):
                end = s.find("'", self.i + 1)
                if end < 0:
                    self.closing(self.i)
                part = ("sq", s[self.i + 1 : end])
                self.i = end + 1
            elif c == '"':
                part = ("dq", self.quoted())
            elif c == "`":
                part = ("cmd", self.backticks())
            elif c == "$":
                part = self.dollar(within)
                if not part:
                    lit.append(c)
                    continue
            else:
                lit.append(c)
                self.i += 1
                continue
            if lit:
                parts.append(("lit", "".join(lit)))
                lit = []
            parts.append(part)
        if lit:
            parts.append(("lit", "".join(lit)))
        return Word(parts, s[start : self.i], first, self.line(max(start, self.i - 1)))

    # ---- Statements ----
    def done(self, ends):
        if self.i >= self.n:
            return True
        word = self.peek_word()
        if word in CLOSERS:
            return word in ends
        for sign in (";;&", ";;", ";&", ")"):
            if self.at(sign):
                return sign in ends
        return False

    def statements(self, ends):
        self.depth += 1
        if self.depth > 200:  # deeper than any script: stop before Python's own limit does
            raise RecursionError
        found = []
        while True:
            self.space()
            if self.done(ends):
                self.depth -= 1
                return found
            start = self.i
            try:
                found.append(self.statement(ends))
            except Bad:
                # this line cannot be followed: say so, and go on with the next one
                self.pending = []
                node = Node("bad", self.line(start))
                if self.i < self.n:
                    self.shared["trouble"].append(node.first)
                    end = self.s.find("\n", max(start, self.i))
                    self.i = self.n if end < 0 else end
                    if self.i < self.n:
                        self.newline()
                node.last = max(node.first, self.line(max(start, self.i - 1)))
                found.append(node)

    def statement(self, ends):
        node = self.and_or()
        self.blank()
        if self.at("&") and not self.at("&&"):
            self.i += 1
            last = node.last
            node = Node("background", node.first, body=node)
            node.last = last
        elif self.at(";") and not self.at(";;") and not self.at(";&"):
            self.i += 1
        elif self.i < self.n and self.s[self.i] != "\n" and not (self.done(ends) or self.at(";;") or self.at(";&")):
            raise Bad("junk")
        return node

    def and_or(self):
        node = self.pipeline()
        parts, signs = [node], []
        while True:
            self.blank()
            sign = "&&" if self.at("&&") else "||" if self.at("||") else None
            if not sign:
                break
            self.i += 2
            self.space()
            signs.append(sign)
            parts.append(self.pipeline())
        if not signs:
            return node
        whole = Node("andor", node.first, parts=parts, signs=signs)
        whole.last = parts[-1].last
        return whole

    def pipeline(self):
        self.blank()
        first, negated, timed = self.line(), False, False
        while True:
            word = self.peek_word()
            if word == "!":
                negated = not negated
            elif word == "time":
                timed = True
            elif not (timed and word == "-p"):
                break
            self.i += len(word)
            self.blank()
        parts, signs = [self.command()], []
        while True:
            self.blank()
            if not self.at("|") or self.at("||"):
                break
            signs.append("|&" if self.take("|&") else "|")
            self.i += signs[-1] == "|"
            self.space()
            parts.append(self.command())
        if len(parts) == 1 and not negated and not timed:
            return parts[0]
        node = Node("pipe", first, parts=parts, signs=signs, negated=negated, timed=timed)
        node.last = parts[-1].last
        return node

    def command(self):
        self.blank()
        first, word = self.line(), self.peek_word()
        if word in CLOSERS or self.i >= self.n:
            raise Bad("closer")
        if word == "@test":
            return self.parse_bats(first)
        node = None
        if self.at("(("):
            end = self.match_double(self.i + 2)
            if end is not None:
                node = Node("arith", first, text=self.s[self.i + 2 : end])
                self.i = end + 2
        if node is None and self.at("("):
            self.i += 1
            node = Node("subshell", first, body=self.statements((")",)))
            self.need(")", node)
        if node is None and word in ("if", "for", "while", "until", "case", "select", "function", "coproc", "{", "[["):
            node = getattr(self, "parse_" + {"{": "group", "[[": "test", "select": "for"}.get(word, word))(first)
        if node is None:
            return self.simple(first)
        node.last = max(node.first, node.last, self.line(max(0, self.i - 1)))
        while True:
            self.blank()
            redirect = self.redirect()
            if not redirect:
                break
            node.redirects.append(redirect)
            node.last = max(node.last, redirect.last)
        return node

    def need(self, word, node):
        """The word that must close a block. Without it the block still says what it holds."""
        self.space()
        if self.at(word) and (word == ")" or self.peek_word() == word):
            self.keyword(word)
            return True
        self.shared["trouble"].append(node.first)
        return False

    def parse_if(self, first):
        self.keyword("if")
        node = Node("if", first, branches=[], otherwise=None)
        line = first
        while True:
            test = self.statements(("then",))
            if not test or not self.need("then", node):
                raise Bad("then")
            head = self.line(self.i - 1)
            body = self.statements(("elif", "else", "fi"))
            node.branches.append((test, body, line, head))
            if self.peek_word() == "elif":
                line = self.line()
                self.keyword("elif")
                continue
            if self.peek_word() == "else":
                line = self.line()
                self.keyword("else")
                node.otherwise = (self.statements(("fi",)), line)
            self.need("fi", node)
            return node

    def loop_body(self, node):
        self.space()
        if self.peek_word() == "{":
            self.keyword("{")
            node.body = self.statements(("}",))
            self.need("}", node)
        else:
            if not self.need("do", node):
                raise Bad("do")
            node.body = self.statements(("done",))
            self.need("done", node)

    def parse_while(self, first, until=False):
        self.keyword("until" if until else "while")
        node = Node("while", first, until=until)
        node.test = self.statements(("do",))
        if not node.test:
            raise Bad("test")
        node.head = max(first, node.test[-1].last)
        self.loop_body(node)
        return node

    def parse_until(self, first):
        return self.parse_while(first, True)

    def parse_for(self, first):
        word = self.peek_word()
        self.keyword(word)
        self.blank()
        if self.at("(("):
            end = self.match_double(self.i + 2)
            if end is None:
                raise Bad("for")
            parts = self.s[self.i + 2 : end].split(";")
            if len(parts) != 3:
                raise Bad("for")
            node = Node("cfor", first, clauses=[p.strip() for p in parts])
            self.i = end + 2
            node.head = self.line(end)
        else:
            m = NAME.match(self.s, self.i)
            if not m:
                raise Bad("for")
            self.i = m.end()
            node = Node("for", first, name=m[0], values=None, select=word == "select")
            node.head = self.line()
            self.space()
            if self.peek_word() == "in":
                self.keyword("in")
                node.values = []
                while True:
                    self.blank()
                    if self.i >= self.n or self.s[self.i] in ";\n":
                        break
                    if self.s[self.i] in META:
                        raise Bad("for")
                    node.values.append(self.word())
                node.head = self.line()
        self.blank()
        self.take(";")
        self.loop_body(node)
        return node

    def parse_case(self, first):
        self.keyword("case")
        self.blank()
        node = Node("case", first, value=self.word(), items=[])
        self.space()
        if self.peek_word() != "in" or not node.value.parts:
            raise Bad("case")
        self.keyword("in")
        node.head = self.line(self.i - 1)
        while True:
            self.space()
            if self.peek_word() == "esac" or self.i >= self.n:
                break
            line, patterns = self.line(), []
            self.take("(")
            while True:
                self.blank()
                word = self.word(pattern=True)
                if not word.parts:
                    raise Bad("pattern")
                patterns.append(word)
                self.blank()
                if not self.take("|"):
                    break
            if not self.take(")"):
                raise Bad("pattern")
            self.shared["words"].add(line)
            body = self.statements((";;", ";&", ";;&", "esac"))
            sign = next((s for s in (";;&", ";;", ";&") if self.at(s)), "")
            if sign:
                self.keyword(sign)
            item = Node("item", line, patterns=patterns, body=body, sign=sign)
            item.last = max(line, body[-1].last if body else line, self.line(max(0, self.i - 1)))
            node.items.append(item)
        self.need("esac", node)
        return node

    def parse_group(self, first):
        self.keyword("{")
        node = Node("group", first, body=self.statements(("}",)))
        self.need("}", node)
        return node

    def parse_function(self, first):
        self.keyword("function")
        self.blank()
        name = self.peek_word()
        if not name:
            raise Bad("function")
        self.i += len(name)
        self.blank()
        if self.take("("):
            self.blank()
            if not self.take(")"):
                raise Bad("function")
        return self.defined(name, first)

    def defined(self, name, first):
        self.space()
        head = self.line()
        body = self.command()
        if body.kind == "simple":
            raise Bad("function")
        node = Node("function", first, name=name, body=body, head=head)
        node.last = body.last
        return node

    def parse_bats(self, first):
        """A test in a Bats file: @test 'what it checks' { … }."""
        self.keyword("@test")
        self.blank()
        name = self.word()
        self.blank()
        if name.plain is None or self.peek_word() != "{":
            raise Bad("test")
        return self.defined(name.plain, first)

    def parse_coproc(self, first):
        self.keyword("coproc")
        self.blank()
        m = COPROC.match(self.s, self.i)
        self.i = m.end() if m else self.i
        body = self.command()
        node = Node("coproc", first, body=body)
        node.last = body.last
        return node

    def parse_test(self, first):
        self.keyword("[[")
        tokens, last = [], ""
        while True:
            self.space()
            if self.peek_word() == "]]":
                self.i += 2
                break
            if self.i >= self.n:
                raise Bad("]]")
            sign = next((s for s in ("&&", "||", "(", ")", "<", ">") if self.at(s)), None) if last != "=~" else None
            if sign and not (sign in "<>" and self.s.startswith("(", self.i + 1)):
                self.i += len(sign)
                tokens.append((sign, None))
                last = sign
                continue
            word = self.word(" \t\n" if last == "=~" else META, regex=last == "=~", pattern=True)
            if not word.parts:
                raise Bad("[[")
            last = word.raw
            tokens.append((word.raw, word))
        return Node("test", first, tokens=tokens)

    def redirect(self):
        m = REDIRECT.match(self.s, self.i)
        if not m or m[2] in ("<", ">") and self.s.startswith("(", m.end()):
            return None
        first = self.line()
        self.i = m.end()
        self.blank()
        word = self.word()
        if not word.parts:
            raise Bad("redirect")
        node = Node("redirect", first, fd=m[1], op=m[2], word=word)
        node.last = word.last
        if m[2] in ("<<", "<<-"):
            node.end = word.plain if word.plain is not None else word.raw
            node.quoted = any(p[0] in ("sq", "dq", "esc") for p in word.parts)
            node.strip, node.body, node.body_line, node.stop = m[2] == "<<-", "", first, first
            self.pending.append(node)
        return node

    def assignment(self):
        """NAME=…, NAME+=…, NAME[i]=… or None."""
        m = ASSIGNED.match(self.s, self.i)
        if not m:
            return None
        start, first = self.i, self.line()
        self.i = m.end(1)
        index = None
        if m[2]:
            self.i += 1
            index = self.word("]\n")
            if not self.take("]"):
                self.i = start
                return None
        op = "+=" if self.take("+=") else "=" if self.take("=") else None
        if not op:
            self.i = start
            return None
        if self.at("("):
            self.i += 1
            words = []
            while True:
                self.space()
                if self.take(")"):
                    break
                word = self.word()
                if not word.parts:
                    self.closing(start)
                words.append(word)
            value = Word([("array", words)], "", first, self.line(self.i - 1))
        else:
            value = self.word()
        node = Node("assign", first, name=m[1], index=index, op=op, value=value)
        node.last = self.line(max(start, self.i - 1))
        return node

    def simple(self, first):
        node = Node("simple", first, assigns=[], words=[])
        declaring = False
        while True:
            self.blank()
            if self.i >= self.n or self.s[self.i] == "\n":
                break
            redirect = self.redirect()
            if redirect:
                node.redirects.append(redirect)
                node.last = max(node.last, redirect.last)
                continue
            if self.s[self.i] in ";|" or self.at("&"):
                break
            if not node.words or declaring:
                found = self.assignment()
                if found:
                    (node.words if node.words else node.assigns).append(found)
                    node.last = max(node.last, found.last)
                    continue
            if self.s[self.i] == "(":
                if len(node.words) == 1 and not node.assigns and not node.redirects and EMPTY_BRACKETS.match(self.s, self.i):
                    self.i = self.s.index(")", self.i) + 1
                    return self.defined(node.words[0].raw, first)
                raise Bad("(")
            if self.s[self.i] == ")":
                break
            word = self.word()
            if not word.parts:
                if self.i < self.n and self.s[self.i] in "<>":
                    raise Bad("redirect")
                continue
            if not node.words:
                declaring = word.raw in DECLARE
            node.words.append(word)
            node.last = max(node.last, word.last)
        if not node.words and not node.assigns and not node.redirects:
            raise Bad("empty")
        return node


def ends_line(text):
    """Whether printf or "echo -e" ends this text with a new line: a real one, or "\n" that no backslash takes away."""
    return text.endswith("\n") or text.endswith("\\n") and (len(text) - 1 - len(text[:-1].rstrip("\\"))) % 2 == 1


def cut_line(text):
    return text[:-1] if text.endswith("\n") else text[:-2]


DECLARE = ("local", "export", "readonly", "declare", "typeset")
PLAIN_WORD = re.compile(r"[^ \t\n;&|()<>]+")
VARIABLE = re.compile(r"[A-Za-z_]\w*|[0-9@*#?$!-]")
PARAMETER = re.compile(r"[A-Za-z_]\w*|\d+|[@*#?$!-]")
OPERATOR = re.compile(r":-|:=|:\?|:\+|##|#|%%|%|//|/#|/%|/|\^\^|\^|,,|,|:|-|=|\?|\+")
ANSI = re.compile(r"'((?:\\.|[^'\\])*)'", re.S)
COPROC = re.compile(r"([A-Za-z_]\w*)[ \t]+(?=[{(])")
REDIRECT = re.compile(r"(\d+|\{[A-Za-z_]\w*\})?(&>>|&>|<<<|<<-|<<|>>|>\||<>|<&|>&|<|>)")
EMPTY_BRACKETS = re.compile(r"\([ \t]*\)")


# ---- From the tree to sentences ----
def low(p):
    """A step said in the middle of a sentence."""
    if not isinstance(p, Phrase):
        return p
    if p.key[:1] == "{" and p.key[2:3] == "}" and int(p.key[1]) < len(p.parts):
        parts = list(p.parts)
        parts[int(p.key[1])] = low(parts[int(p.key[1])])
        return type(p)(p.key, *parts)
    return inside(p)


def wrap(text):
    return P("({0})", text)


def joined(parts):
    text = parts[0]
    for p in parts[1:]:
        text = P("{0} then {1}", text, p)
    return P("the text {0}", text)


def chain(said):
    text = said[0]
    for s in said[1:]:
        text = P("{0}, then {1}", text, low(s))
    return text


GLOB = re.compile(r"[*?]|\[[^\]]+\]|[@+!]\(")
BRACES = re.compile(r"\{(?:[^{}]*,[^{}]*|-?\w+\.\.-?\w+(?:\.\.-?\d+)?)\}")
NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?$")
SYSTEM = {"HOME", "PATH", "USER", "SHELL", "PWD", "OLDPWD", "LANG", "TERM", "EDITOR", "TMPDIR", "HOSTNAME", "LOGNAME", "DISPLAY", "IFS", "UID", "EUID"}
HANDED = {"1": "the first value handed in", "2": "the second value handed in", "3": "the third value handed in"}
SIGNALS = {"INT", "TERM", "HUP", "QUIT", "SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT", "1", "2", "3", "15"}
BUILTINS = set("alias bg bind builtin caller compgen complete compopt dirs disown enable fc fg hash help history jobs logout suspend times "
               "type typeset ulimit umask unalias".split())
FILE_TESTS = {"-f": "the file {0} exists", "-e": "{0} exists", "-a": "{0} exists", "-d": "{0} is a folder", "-r": "{0} can be read", "-w": "{0} can be written to",
              "-x": "{0} can be run", "-s": "{0} is there and not empty", "-L": "{0} is a link to another file", "-h": "{0} is a link to another file",
              "-z": "{0} is empty", "-n": "{0} is not empty", "-v": "{0} has a value", "-o": "the shell setting {0} is on"}
OTHER_TESTS = ("-b", "-c", "-g", "-k", "-p", "-t", "-u", "-O", "-G", "-S", "-N", "-R")
OPPOSITES = {"the file {0} exists": "the file {0} does not exist", "{0} exists": "{0} does not exist", "{0} is a folder": "{0} is not a folder",
             "{0} can be read": "{0} cannot be read", "{0} can be written to": "{0} cannot be written to", "{0} can be run": "{0} cannot be run",
             "{0} fits the pattern {1}": "{0} does not fit the pattern {1}", "{0} matches the pattern {1}": "{0} does not match the pattern {1}",
             "{0} succeeds": "{0} fails", "the steps listed below succeed": "the steps listed below fail", "{0} has a line matching {1}": "{0} has no line matching {1}",
             "there is a program called {0}": "there is no program called {0}", "{0} has a value": "{0} has no value"}
OPPOSITES |= {b: a for a, b in OPPOSITES.items()}
COMPARE = {"-eq": "==", "-ne": "!=", "-gt": ">", "-ge": ">=", "-lt": "<", "-le": "<="}


def negate(p):
    p = p.parts[0] if p.key == "({0})" else p
    words = OPPOSITES.get(p.key) or OPPOSITE.get(p.key)
    return P(words, *p.parts) if words else unary("not", p)


def both(op, a, b):
    compound = ("{0} and {1}", "{0} or {1}")
    return P(BINARY[op], wrap(a) if a.key in compound else a, wrap(b) if b.key in compound else b)


class Bash:
    def __init__(self, reading):
        self.r = reading
        self.functions = set()  # names this file defines
        self.sources = False  # whether it takes in other files: then a name may be a function from there
        self.inside = []  # names of the functions being read
        self.calls = [[]]

    def unknown(self, raw):
        self.r.doubt()
        return P("the code {0}", code(raw))

    # ---- Values ----
    def variable(self, name):
        handed = P("the values handed in") if self.inside else P("the values the program was started with")
        if name in ("@", "*"):
            return handed
        if name == "#":
            return P("the number of values in {0}", handed)
        if name.isdigit():
            if name == "0":
                return P("the path of this file")
            if self.inside and name in HANDED:
                return P(HANDED[name])
            return P("value number {0} among {1}", name, handed)
        if name == "?":
            return P("the result code of the last command")
        if name == "$":
            return P("the process number of this script")
        if name == "!":
            return P("the process number of the last job started beside the rest")
        if name == "-":
            return P("the settings the shell runs with")
        if name == "_":
            return P("the last value of the command before")
        return P("the system setting {0}", name) if name in SYSTEM else name

    def text(self, word):
        """A word as a text, with no file names looked for."""
        return self.value(word, False)

    def value(self, word, glob=True):
        parts = word.parts
        if len(parts) == 1:
            kind = parts[0][0]
            if kind == "array":
                words = [self.entry(w) for w in parts[0][1]]
                if not words:
                    return P("an empty list")
                if len(words) > 6:
                    return P("a list of {0} values, starting with {1}", len(words), listed(words[:3]))
                return P("the list {0}", listed(words))
            if kind == "lit":
                return self.literal(parts[0][1], glob)
        flat = []
        for part in parts:
            if part[0] == "dq":
                flat.extend(("in", p) for p in part[1])
            else:
                flat.append(("out", part))
        out, lit, wild = [], [], False
        for place, part in flat:
            if part[0] in ("lit", "esc", "sq"):
                wild = wild or glob and place == "out" and part[0] == "lit" and bool(GLOB.search(part[1]))
                if not out and not lit and place == "out" and part[0] == "lit" and re.match(r"~(?:/|$)", part[1]):
                    out.append(P("your home folder"))
                    lit.append(part[1][1:])
                else:
                    lit.append(part[1])
                continue
            if "".join(lit):
                out.append(q("".join(lit)))
            lit = []
            out.append(self.part(part, word))
        if "".join(lit):
            out.append(q("".join(lit)))
        if not out:
            return P("an empty text")
        text = out[0] if len(out) == 1 else joined(out)
        return P("the files matching {0}", text) if wild else text

    def entry(self, word):
        """One word of a list; "[key]=value" says which place it goes to."""
        first = word.parts[0] if word.parts else None
        m = re.match(r"\[([^\]]*)\]=", first[1]) if first and first[0] == "lit" else None
        if not m:
            return self.value(word)
        rest_ = [("lit", first[1][m.end() :])] if first[1][m.end() :] else []
        value = Word(rest_ + word.parts[1:], word.raw, word.line, word.last)
        key = m[1] if NUMBER.match(m[1]) or not m[1] else q(m[1])
        return P("{0} set to {1}", key, self.text(value) if value.parts else P("an empty text"))

    def literal(self, text, glob):
        if text == "~":
            return P("your home folder")
        if text.startswith("~/"):
            return P("{0} in your home folder", q(text[2:])) if text[2:] else P("your home folder")
        if NUMBER.match(text):
            return text
        if glob:
            m = re.fullmatch(r"\{(-?\d+)\.\.(-?\d+)\}", text)
            if m:
                return P("the numbers from {0} to {1}", m[1], m[2])
            if BRACES.search(text):
                return P("every word that {0} stands for", q(text))
            if GLOB.search(text):
                return P("the files matching {0}", q(text))
        return q(text)

    def part(self, part, word):
        kind = part[0]
        if kind == "var":
            return self.variable(part[1])
        if kind == "cmd":
            return self.printed(part[1], word.raw)
        if kind == "proc":
            if part[1] == "<":
                return P("a file that holds {0}", self.printed(part[2], word.raw))
            return P("a file that feeds what is written to it to: {0}", self.stages(part[2], word.raw))
        if kind == "arith":
            return self.arithmetic(part[1])
        if kind == "param":
            return self.parameter(part)
        return self.unknown(part[1] if kind == "odd" else word.raw)

    def parameter(self, part):
        _, name, index, op, words, prefix, raw = part
        whole = index is not None and index.raw in ("@", "*")
        if index is None:
            base = self.variable(name)
        elif whole:
            base = name
        else:
            base = P("the entry at {0} in {1}", self.key(index), name)
        if prefix == "#":
            if op:
                return self.unknown(raw)
            if whole or index is None and name in ("@", "*"):
                return P("the number of items in {0}", base)
            return P("the number of characters in {0}", base)
        if prefix == "!":
            if whole and not op:
                return P("the keys of {0}", name)
            if index is None and op in ("*", "@"):
                return P("the names of the variables that start with {0}", q(name))
            if not op:
                return P("the variable named by {0}", base)
            return self.unknown(raw)
        if not op:
            return P("the items of {0} as separate values", name) if whole else base
        values = [self.text(w) if w.parts else P("an empty text") for w in words]
        first = values[0] if values else P("an empty text")
        if op in (":-", "-"):
            return P("{0} or, if that is empty, {1}" if op == ":-" else "{0} or, if that is missing, {1}", base, first)
        if op in (":=", "="):
            return P("{0}, first set to {1} if it is empty" if op == ":=" else "{0}, first set to {1} if it is missing", base, first)
        if op in (":?", "?"):
            if not words or not words[0].parts:
                return P("{0}, stopping the program if it is empty" if op == ":?" else "{0}, stopping the program if it is missing", base)
            return P("{0}, stopping the program with the message {1} if it is empty" if op == ":?" else "{0}, stopping the program with the message {1} if it is missing", base, first)
        if op in (":+", "+"):
            test = P("{0} is not empty", base) if op == ":+" else P("{0} has a value", base)
            return P("{0} if {1}, otherwise {2}", first, test, P("an empty text"))
        if op == ":":
            values = [self.arithmetic(w.raw.strip()) if w.raw.strip() else "0" for w in words]
            if len(values) == 1:
                return P("the part of {0} from position {1} on, counting from 0", base, values[0])
            return P("{2} characters of {0}, from position {1} on, counting from 0", base, *values) if len(values) == 2 else self.unknown(raw)
        patterns = [self.pattern(w) for w in words]
        if op in ("#", "##", "%", "%%"):
            wording = {"#": "{0} without the shortest start that fits {1}", "##": "{0} without the longest start that fits {1}",
                       "%": "{0} without the shortest end that fits {1}", "%%": "{0} without the longest end that fits {1}"}[op]
            return P(wording, base, patterns[0])
        if op in ("/", "//", "/#", "/%"):
            new = values[1] if len(values) > 1 else P("an empty text")
            wording = {"/": "{0} with the first match of the pattern {1} replaced by {2}", "//": "{0} with every match of the pattern {1} replaced by {2}",
                       "/#": "{0} with a start that fits {1} replaced by {2}", "/%": "{0} with an end that fits {1} replaced by {2}"}[op]
            return P(wording, base, patterns[0], new)
        if op in ("^^", "^", ",,", ",") and not words[0].parts:
            wording = {"^^": "{0} in capitals", "^": "{0} with a capital first letter", ",,": "{0} in lower case", ",": "{0} with a small first letter"}[op]
            return P(wording, base)
        return self.unknown(raw)

    def key(self, word):
        if word.plain is not None:
            return word.plain if NUMBER.match(word.plain) else q(word.plain)
        return self.text(word)

    def pattern(self, word):
        """A pattern to match against: its signs are kept as they stand."""
        if word.plain is not None:
            return q(word.plain)
        return self.text(word) if word.parts else P("an empty text")

    # ---- Sums ----
    def tree(self, text):
        try:
            return Sum(self, text).whole()
        except (Bad, IndexError, RecursionError):
            return "atom", self.unknown(text)

    def arithmetic(self, text):
        return self.sum_value(self.tree(text))

    def sum_value(self, t):
        kind = t[0]
        if kind == "atom":
            return t[1]
        if kind == "group":
            return self.sum_value(t[1])

        def side(x):
            while x[0] == "group":
                x = x[1]
            said = self.sum_value(x)
            return said if x[0] == "atom" else wrap(said)

        if kind == "unary":
            if t[1] == "!":
                return negate(self.sum_test(t[2]))
            return side(t[2]) if t[1] == "+" else P("negative {0}" if t[1] == "-" else "{0} with every bit flipped", side(t[2]))
        if kind == "pre":
            return P("{0} after adding one" if t[1] == "++" else "{0} after taking away one", side(t[2]))
        if kind == "post":
            return P("{0}, which then goes up by one" if t[1] == "++" else "{0}, which then goes down by one", side(t[2]))
        if kind == "assign":
            value = side(t[3]) if t[1] == "=" else self.combine(t[1][:-1], side(t[2]), side(t[3]))
            return P("{0} (now set to {1})", side(t[2]), value)
        if kind == "choice":
            return P("{0} if {1}, otherwise {2}", side(t[2]), self.sum_test(t[1]), side(t[3]))
        if kind == "comma":
            return P("{0}, then {1}", side(t[1]), side(t[2]))
        op = t[1]
        if op in ("&&", "||"):
            return both("and" if op == "&&" else "or", self.sum_test(t[2]), self.sum_test(t[3]))
        return self.combine(op, side(t[2]), side(t[3]))

    def combine(self, op, a, b):
        if op == "/":
            return P("{0} divided by {1}, dropping the remainder", a, b)
        return P(BINARY[op], a, b)

    def sum_test(self, t):
        while t[0] == "group":
            t = t[1]
        if t[0] == "bin" and t[1] in ("==", "!=", "<", ">", "<=", ">=", "&&", "||") or t[0] == "unary" and t[1] == "!":
            return self.sum_value(t)
        said = self.sum_value(t)
        return P("{0} is not equal to {1}", said if t[0] == "atom" else wrap(said), "0")

    def sum_steps(self, text):
        """A sum carried out for what it changes."""
        tree = self.tree(text)
        parts = []
        while tree[0] == "comma":
            parts.append(tree[2])
            tree = tree[1]
        said = []
        for t in [tree, *reversed(parts)]:
            if t[0] in ("pre", "post"):
                said.append(P("Increase {0} by one" if t[1] == "++" else "Decrease {0} by one", self.sum_value(t[2])))
            elif t[0] == "assign":
                target, amount = self.sum_value(t[2]), self.sum_value(t[3])
                if t[3][0] not in ("atom", "group"):
                    amount = amount if t[1] == "=" else wrap(amount)
                sign = t[1][:-1]
                words = {"": "Set {0} to {1}", "+": "Add {1} to {0}", "-": "Subtract {1} from {0}", "*": "Multiply {0} by {1}"}.get(sign)
                said.append(P(words, target, amount) if words else P("Set {0} to {1}", target, self.combine(sign, target, amount)))
            else:
                said.append(P("Work out {0}", self.sum_value(t)))
        return chain(said)

    # ---- Blocks inside a value ----
    def told(self, node):
        """Whether a command can be said in a few words, inside a sentence."""
        if node.kind in ("simple", "test", "arith"):
            return True
        if node.kind in ("pipe", "andor"):
            return all(map(self.told, node.parts))
        return node.kind in ("group", "subshell") and node.first == node.last and all(map(self.told, node.body))

    def listed_below(self, statements):
        """Longer code inside a value or a condition gets rows of its own, under the step."""
        def rows(steps):
            with steps.inside():
                self.steps(statements, steps)

        span = (statements[0].first, statements[-1].last)
        if all(s != span for s, _ in self.r.later):
            self.r.apart(span, rows)
        return P("the steps listed below")

    # ---- What a command prints ----
    def printed(self, statements, raw):
        """The words for what "$( … )" gives."""
        if not statements:
            return P("an empty text")
        if len(statements) == 1:
            node = statements[0]
            if node.kind == "simple" and not node.words and not node.assigns and len(node.redirects) == 1 and node.redirects[0].op == "<":
                return P("all text in the file {0}", self.text(node.redirects[0].word))
            if node.kind == "simple" and node.words and not node.assigns:
                known = self.gives(node)
                if known is not None:
                    return known
        long = len(statements) > 2 or len(statements) > 1 and statements[0].first != statements[-1].last
        if long or not all(map(self.told, statements)):
            self.listed_below(statements)
            return P("what the steps listed below print")
        if len(statements) == 1 and statements[0].kind == "pipe":
            node = statements[0]
            value = self.fed(node.parts[0])
            if value is not None and len(node.parts) > 1 and node.signs[0] == "|" and not node.negated and not node.timed:
                text = self.thing(node.parts[1], raw)
                for sign, part in zip(node.signs[1:], node.parts[2:]):
                    words = "{0}, then hand what it prints to: {1}" if sign == "|" else "{0}, then hand everything it prints, errors too, to: {1}"
                    text = P(words, text, self.thing(part, raw))
                return P("what comes out when {0} is handed to {1}", value, text)
        said = self.stages(statements, raw)
        chained = len(statements) == 1 and statements[0].kind == "andor"
        return P("what {0} prints", P("({0})", said) if chained else said)

    def fed(self, node):
        """The value that "echo x" or printf "%s" x only passes on, or None."""
        if node.kind != "simple" or node.assigns or node.redirects or not all(isinstance(a, Word) for a in node.words):
            return None
        raw = [w.raw for w in node.words]
        if len(raw) == 2 and raw[0] == "echo" and not node.words[1].arg.startswith("-") and "echo" not in self.functions:
            return self.value(node.words[1])
        if len(raw) == 3 and raw[0] == "printf" and node.words[1].plain in ("%s", "%s\\n") and "printf" not in self.functions and "$@" not in raw[2]:
            return self.value(node.words[2])
        return None

    def stages(self, statements, raw):
        """Commands described as things, not as orders: "the program x with y"."""
        if not statements:
            return self.unknown(raw)
        said = [self.thing(s, raw) for s in statements]
        text = said[0]
        for s in said[1:]:
            text = P("{0}, then {1}", text, s)
        return text

    def thing(self, node, raw):
        if node.kind == "pipe" and not node.timed:
            text = self.thing(node.parts[0], raw)
            for sign, part in zip(node.signs, node.parts[1:]):
                words = "{0}, then hand what it prints to: {1}" if sign == "|" else "{0}, then hand everything it prints, errors too, to: {1}"
                text = P(words, text, self.thing(part, raw))
            return P("{0}, and reverse whether it worked", text) if node.negated else text
        if node.kind == "andor":
            text = self.thing(node.parts[0], raw)
            for sign, part in zip(node.signs, node.parts[1:]):
                words = "{0}, and if that works, {1}" if sign == "&&" else "{0}, and if it fails, {1}"
                text = P(words, wrap(text) if ", and if " in text.key else text, self.thing(part, raw))
            return text
        if node.kind in ("test", "arith"):
            return P("a check whether {0}", self.holds(node))
        if node.kind in ("group", "subshell") and self.told(node):
            return self.redirected(wrap(self.stages(node.body, raw)), node.redirects)
        if node.kind == "bad":
            return self.unknown(raw)
        if node.kind != "simple":
            return self.listed_below([node])
        if not node.words:
            return low(self.command(node))
        name, args = self.name_of(node.words[0]), node.words[1:]
        values = self.handed([self.value(a) if isinstance(a, Word) else self.assignment(a) for a in args])
        if name is None:
            head = self.text(node.words[0])
            if self.is_path(node.words[0]):
                text = P("the program {0} with {1}", head, values) if args else P("the program {0}", head)
            else:
                text = P("the command held in {0}, with {1}", head, values) if args else P("the command held in {0}", head)
        elif name in self.functions:
            self.call(name, node, len(args))
            text = P("the function {0} given {1}", name, values) if args else P("the function {0}", name)
        elif name in BUILTINS or name in ("echo", "printf", "cd", "pwd", "test", "[", "read", "set", "command", "kill", "trap", "eval"):
            text = P("the built-in command {0} with {1}", name, values) if args else P("the built-in command {0}", name)
        elif known_program(name):
            text = P("the program {0} with {1}", name, values) if args else P("the program {0}", name)
        else:
            if self.sources or name.startswith("_"):
                self.call(name, node, len(args))
            text = P("the command {0} with {1}", name, values) if args else P("the command {0}", name)
        text = self.redirected(text, node.redirects)
        if node.assigns:
            text = P("{1}, with this set just for this command: {0}", low(chain([self.assignment(a) for a in node.assigns])), text)
        return text

    def gives(self, node):
        """The few commands whose output has a name of its own."""
        name, args = self.name_of(node.words[0]), node.words[1:]
        if name in self.functions or not all(isinstance(a, Word) for a in args):
            return None
        raw = [a.plain for a in args]
        stdin = [r for r in node.redirects if r.op == "<"]
        if any(r not in stdin and not (r.fd == "2" and r.op in (">", ">>") and r.word.plain == "/dev/null") for r in node.redirects):
            return None
        if name == "cat" and len(args) == 1 and not stdin and not (raw[0] or "").startswith("-"):
            return P("all text in the file {0}", self.value(args[0]))
        if name == "wc" and raw == ["-l"] and len(stdin) == 1:
            return P("the number of lines in {0}", self.value(stdin[0].word))
        if stdin:
            return None
        if name == "pwd" and not args:
            return P("the current folder")
        if name == "date":
            if not args:
                return P("the current date and time")
            if len(args) == 1 and args[0].arg.lstrip("\"").startswith("+"):
                return P("the current date and time, written as {0}", q(args[0].arg.strip("\"")[1:]))
        if name == "basename" and len(args) == 1:
            return P("the last part of the path {0}", self.value(args[0]))
        if name == "dirname" and len(args) == 1:
            return P("the folder that holds {0}", self.value(args[0]))
        if name == "mktemp" and raw == []:
            return P("the name of a new temporary file")
        if name == "mktemp" and raw == ["-d"]:
            return P("the name of a new temporary folder")
        if name == "whoami" and not args:
            return P("the name of the current user")
        if name == "command" and len(args) == 2 and raw[0] == "-v":
            return P("where the program {0} is found", self.value(args[1]))
        return None

    def is_path(self, word):
        """"$dir/tool": whatever is filled in, a "/" written in the word makes it a file to run."""
        parts = word.parts
        while len(parts) == 1 and parts[0][0] == "dq":
            parts = parts[0][1]
        return any(p[0] in ("lit", "sq") and "/" in p[1] for p in parts)

    def handed(self, values):
        """Several values, or one that is itself made of others: brackets show what belongs to which."""
        def one(v):
            inner = isinstance(v, Phrase) and (v.key.startswith(("what ", "all ", "where ")) or len(values) > 1 and v.key.startswith(("the text ", "{0}", "{2}")))
            return P("({0})", v) if inner else v

        return listed([one(v) for v in values])

    def name_of(self, word):
        if not isinstance(word, Word):
            return None
        if word.raw in ("[", "[["):
            return word.raw
        return word.plain if word.plain and "\n" not in word.plain else None

    def call(self, name, node, count):
        entry = dict(name=name, line=node.first, usr=None, wanted=[name], args=count)
        if name not in self.functions:
            entry["near"] = True
        if re.fullmatch(r"[\w$@~#.:-]+", name) and all((c["name"], c["line"]) != (name, node.first) for c in self.calls[-1][-8:]):
            self.calls[-1].append(entry)

    # ---- Redirections ----
    def redirected(self, text, redirects):
        """The words for where the input and output of a command go, in the order the shell sets them up."""
        items = []
        # where the normal output (1) and the error messages (2) end up; the shell works through them from left to right
        ends, dropped = {1: ("out",), 2: ("err",)}, []
        for r in redirects:
            fd, op, word = r.fd, r.op, r.word
            target = word.plain
            to = None
            if op in (">", ">>", ">|", "&>", "&>>") or op == ">&" and fd in (None, "1") and target and not target.isdigit() and target != "-":
                to = ("null",) if target == "/dev/null" else ("file", self.value(word), op in (">>", "&>>"), r)
            if target in ("/dev/stdout", "/dev/stderr") and to:  # the same place as output 1 or 2, under a file's name
                to = ends[1 if target == "/dev/stdout" else 2]
            if to and op in (">", ">>", ">|") and fd in (None, "1", "2"):
                ends[2 if fd == "2" else 1] = to
            elif to and (op in ("&>", "&>>") or op == ">&"):
                ends[1] = ends[2] = to
            elif op == ">&" and fd in (None, "1", "2") and target in ("1", "2"):
                ends[2 if fd == "2" else 1] = ends[int(target)]
            elif op == "<" and fd in (None, "0"):
                items.append(["in", self.value(word), None])
            elif op == "<<<" and fd in (None, "0"):
                items.append(["feed", self.text(word), None])
            elif op in ("<<", "<<-") and fd in (None, "0"):
                items.append(["doc", self.document(r), r.quoted or not re.search(r"[$`]", r.body)])
            else:
                items.append(["odd", code(f"{fd or ''}{op} {word.raw}"), None])
            if to and to[0] == "file":
                dropped.append((to, r))
        out, err = ends[1], ends[2]
        for to, r in dropped:  # a file that is opened and then left is still emptied or made
            if to is not out and to is not err:
                items.append(["odd", code(f"{r.fd or ''}{r.op} {r.word.raw}"), None])
        if out == ("null",) and err == ("null",):
            items.append(["all", None, False])
        elif out is err and out[0] == "file":
            items.append(["all", out[1], out[2]])
        else:
            if err == ("out",):
                items.append(["say", "{0}, sending its error messages where the rest goes" if out == ("out",) else "{0}, sending its error messages to where its normal output went before", None])
            if out == ("err",):
                items.append(["say", "{0}, sending what it prints to the error output", None])
            elif out != ("out",):
                items.append(["out", out[1] if out[0] == "file" else None, out[0] == "file" and out[2]])
            if err not in (("out",), ("err",)):
                items.append(["err", err[1] if err[0] == "file" else None, err[0] == "file" and err[2]])
        for kind, value, more in items:
            if kind == "say":
                text = P(value, text)
                continue
            if kind == "out":
                words = "{0}, throwing away what it prints" if value is None else "{0}, adding what it prints to the end of the file {1}" if more else "{0}, writing what it prints to the file {1}"
            elif kind == "err":
                words = "{0}, throwing away its error messages" if value is None else "{0}, adding its error messages to the end of the file {1}" if more else "{0}, writing its error messages to the file {1}"
            elif kind == "all":
                words = "{0}, throwing away everything it prints" if value is None else "{0}, adding all it prints, errors too, to the end of the file {1}" if more else "{0}, writing all it prints, errors too, to the file {1}"
            elif kind == "in":
                words = "{0}, reading from the file {1}"
                if isinstance(value, Phrase) and value.key == "a file that holds {0}":
                    words, value = "{0}, reading {1}", value.parts[0]
            elif kind == "feed":
                words = "{0}, with {1} as its input"
            elif kind == "doc":
                words = "{0}, with this text as its input: {1}" if more else "{0}, with this text, its variables filled in, as its input: {1}"
            else:
                words = "{0}, with the redirection {1}"
            text = P(words, text) if value is None else P(words, text, value)
        return text

    def document(self, r):
        body = r.body if r.quoted else re.sub(r"\\(?:\n|([\\$`]))", lambda c: c[1] or "", r.body)
        return q(one_line(body, 70)) if body.strip() else P("an empty text")

    # ---- Conditions ----
    def condition(self, statements, raw):
        """What a list of commands tests: the last one decides."""
        if not statements:
            return self.unknown(raw)
        found = self.holds(statements[-1])
        if len(statements) > 1:
            return P("after {0}: {1}", self.stages(statements[:-1], raw), found)
        return found

    def holds(self, node):
        raw = self.r.text(node.span)
        if node.kind == "test":
            return self.expression(node.tokens, True, node.redirects)
        if node.kind == "arith":
            return self.sum_test(self.tree(node.text))
        if node.kind == "andor":
            text = self.holds(node.parts[0])
            for sign, part in zip(node.signs, node.parts[1:]):
                text = both("and" if sign == "&&" else "or", text, self.holds(part))
            return text
        if node.kind == "pipe" and not node.timed:
            if len(node.parts) > 1:
                found = self.searching(node.parts[-1], lambda: P("what {0} prints", self.thing(rest(node), raw)))
                if found is None:
                    found = P("{0} succeeds", wrap(self.thing(without_not(node), raw)))
            else:
                found = self.holds(node.parts[0])
            return negate(found) if node.negated else found
        if node.kind in ("group", "subshell") and len(node.body) == 1 and not node.redirects:
            return self.holds(node.body[0])
        if node.kind == "simple" and not node.words:
            return P("{0} succeeds", wrap(low(self.command(node))))
        if node.kind == "simple":
            name = self.name_of(node.words[0])
            args = node.words[1:]
            words = all(isinstance(a, Word) for a in args)
            if name in ("[", "test") and words and not node.assigns:
                if name == "[":
                    if not args or args[-1].arg != "]":
                        return self.unknown(raw)
                    args = args[:-1]
                return self.expression([(a.arg, a) for a in args], False, node.redirects)
            if name in ("true", ":") and not args and not node.redirects:
                return P("true")
            if name == "false" and not args and not node.redirects:
                return P("false")
            if words and not node.assigns and name not in self.functions:
                found = self.searching(node, None)
                if found is not None:
                    return found
                quiet = all(r.word.plain == "/dev/null" or r.op == ">&" and r.word.plain == "1" for r in node.redirects)
                if quiet and (name == "command" and len(args) == 2 and args[0].plain == "-v" or name in ("type", "hash", "which") and len(args) == 1 and not (args[0].plain or "").startswith("-")):
                    return P("there is a program called {0}", self.value(args[-1]))
                if name == "getopts" and len(args) == 2 and args[1].plain:
                    return P("there is another option among {0}, now put into {1}", self.value(args[0]), args[1].plain)
            if name in self.functions or name and not known_program(name) and name not in KNOWN and name not in BUILTINS:
                return P("{0} succeeds", self.thing(node, raw))
            return P("{0} succeeds", wrap(low(self.command(node))))
        if node.kind == "bad":
            return self.unknown(raw)
        self.listed_below([node])
        return P("the steps listed below succeed")

    def searching(self, node, source):
        """"grep -q" as a question."""
        if node.kind != "simple" or not node.words or node.assigns or not all(isinstance(a, Word) for a in node.words) or self.name_of(node.words[0]) != "grep":
            return None
        flags, operands = set(), []
        args = list(node.words[1:])
        while args:
            word = args.pop(0)
            text = word.plain
            if text == "--":
                operands += args
                break
            if text and text.startswith("-") and len(text) > 1 and not operands:
                flags |= set(text[1:])
            else:
                operands.append(word)
        if "q" not in flags or flags - set("qiEFs") or not 1 <= len(operands) <= 2:
            return None
        if any(not (r.word.plain == "/dev/null" or r.fd == "2" and r.word.plain == "1") and r.op not in ("<", "<<<") for r in node.redirects):
            return None
        if len(operands) == 2:
            where = P("the file {0}", self.value(operands[1]))
        elif source:
            where = source()
        elif node.redirects and node.redirects[0].op == "<<<":
            where = self.text(node.redirects[0].word)
        else:
            return None
        found = P("{0} has a line containing {1}" if "F" in flags else "{0} has a line matching {1}", where, self.text(operands[0]))
        return P("{0}, ignoring capitals", found) if "i" in flags else found

    def expression(self, tokens, double, redirects=()):
        """What "[ … ]", "[[ … ]]" or "test" asks."""
        at = 0
        raw = " ".join(t for t, _ in tokens)

        def peek(k=0):
            return tokens[at + k][0] if at + k < len(tokens) else None

        def step():
            nonlocal at
            at += 1
            return tokens[at - 1]

        def either():
            left = conjunction()
            while peek() == ("||" if double else "-o"):
                step()
                left = both("or", left, conjunction())
            return left

        def conjunction():
            left = single()
            while peek() == ("&&" if double else "-a"):
                step()
                left = both("and", left, single())
            return left

        def binary_next(k):
            return peek(k) in ("=", "==", "!=", "=~", "<", ">", "\\<", "\\>", "-nt", "-ot", "-ef", *COMPARE)

        def single():
            token = peek()
            if token is None:
                raise Bad("test")
            if token == "!" and len(tokens) > at + 1 and not binary_next(1):
                step()
                return negate(single())
            if token in ("(", "\\(") and len(tokens) > at + 2 and not binary_next(1):
                step()
                text = either()
                if peek() not in (")", "\\)"):
                    raise Bad("test")
                step()
                return wrap(text) if text.key in ("{0} and {1}", "{0} or {1}") else text
            if binary_next(1) and at + 2 < len(tokens):
                left, sign, right = step(), step()[0], step()
                a = self.operand(left)
                if sign in ("=", "==", "!="):
                    pattern = double and right[1] is not None and any(p[0] == "lit" and GLOB.search(p[1]) for p in right[1].parts)
                    b = self.pattern(right[1]) if pattern else self.operand(right)
                    found = P("{0} fits the pattern {1}" if pattern else "{0} equals {1}", a, b)
                    return negate(found) if sign == "!=" else found
                b = self.operand(right)
                if sign == "=~":
                    return P("{0} matches the pattern {1}", a, b)
                if sign in ("<", "\\<"):
                    return P("{0} comes before {1} in text order", a, b)
                if sign in (">", "\\>"):
                    return P("{0} comes after {1} in text order", a, b)
                if sign == "-nt":
                    return P("{0} is newer than {1}", a, b)
                if sign == "-ot":
                    return P("{0} is older than {1}", a, b)
                if sign == "-ef":
                    return P("{0} and {1} are the same file", a, b)
                return P(BINARY[COMPARE[sign]], a, b)
            if (token in FILE_TESTS or token in OTHER_TESTS) and at + 1 < len(tokens):
                step()
                value = self.operand(step())
                if token in FILE_TESTS:
                    return P(FILE_TESTS[token], value)
                return P("{0} passes the file test {1}", value, q(token))
            word = step()
            if word[1] is None:
                raise Bad("test")
            return P("{0} is not empty", self.operand(word))

        try:
            if not tokens:
                return P("false")
            found = either()
            if at != len(tokens):
                raise Bad("test")
        except (Bad, IndexError):
            return self.unknown(raw)
        if any(r.word.plain != "/dev/null" and not (r.fd == "2" and r.word.plain == "1") for r in redirects):
            return self.redirected(found, redirects)
        return found

    def operand(self, token):
        if token[1] is None:
            return self.unknown(token[0])
        return self.text(token[1])

    # ---- Commands as orders ----
    def command(self, node):
        """The sentence for one simple command, with what is set for it and where its output goes."""
        redirects = list(node.redirects)
        assigns = [self.assignment(a) for a in node.assigns]
        if not node.words:
            if assigns:
                text = chain(assigns)
                return self.redirected(text, redirects) if redirects else text
            if len(redirects) == 1 and redirects[0].op in (">", ">|") and redirects[0].fd is None:
                return P("Empty {0}", P("the file {0}", self.value(redirects[0].word)))
            return self.redirected(P("Do nothing"), redirects)
        head, args = node.words[0], node.words[1:]
        name = self.name_of(head)
        if name == ":" and not args and not assigns and len(redirects) == 1 and redirects[0].op in (">", ">|") and redirects[0].fd is None:
            return P("Empty {0}", P("the file {0}", self.value(redirects[0].word)))
        said = None
        docs = [r for r in redirects if r.op in ("<<", "<<-", "<<<")]
        out = [r for r in redirects if r.op in (">", ">>", ">|") and r.fd in (None, "1")]
        if name == "cat" and not args and len(docs) == 1 and name not in self.functions:
            text = self.document(docs[0]) if docs[0].op != "<<<" else self.text(docs[0].word)
            redirects.remove(docs[0])
            if len(out) == 1:
                target = P("the file {0}", self.value(out[0].word))
                said = P("Add {0} to the end of {1}" if out[0].op == ">>" else "Write {0} to {1}", text, target)
                redirects.remove(out[0])
            else:
                said = P("Print {0}", text)
        elif name in ("echo", "printf") and name not in self.functions:
            errors = [r for r in redirects if r.op in (">", ">>", ">|", "&>", "&>>", ">&")]
            if len(errors) == 1 and errors[0].fd in (None, "1") and (errors[0].op == ">&" and errors[0].word.plain == "2" or errors[0].op in (">", ">>") and errors[0].word.plain == "/dev/stderr"):
                said = self.printing(name, args, True)
                if said is not None:
                    redirects.remove(errors[0])
        if name and (not re.search(r"\w", name) and name not in (":", ".", "[") or name.endswith(":") and len(name) > 1):
            return self.unknown(self.r.text(node.span))  # no program is called "//" or "Note:": this is other text
        if said is None:
            if name is None and self.is_path(head):
                values = [self.value(a) if isinstance(a, Word) else self.assignment(a) for a in args]
                said = P("Run the program {0} with {1}", self.text(head), self.handed(values)) if args else P("Run the program {0}", self.text(head))
            elif name is None:
                values = [self.value(a) for a in args]
                said = P("Run the command held in {0} with {1}", self.text(head), listed(values)) if args else P("Run the command held in {0}", self.text(head))
            elif name in self.functions:
                self.call(name, node, len(args))
                said = P("Call {0} with {1}", name, self.handed([self.value(a) if isinstance(a, Word) else self.assignment(a) for a in args])) if args else P("Call {0}", name)
            elif name in DECLARE:
                said = self.declare(node, name, args)
            elif name in KNOWN and all(isinstance(a, Word) for a in args):
                said = KNOWN[name](self, node, name, args)
            if said is None:
                said = self.run(node, name, args)
        if redirects:
            said = self.redirected(said, redirects)
        if assigns:
            said = P("{1}, with this set just for this command: {0}", low(chain(assigns)), said)
        return said

    def run(self, node, name, args):
        values = [self.value(a) if isinstance(a, Word) else self.assignment(a) for a in args]
        if name in BUILTINS or name in KNOWN and name not in EXTERNAL or name in DECLARE:
            return P("Run the built-in command {0} with {1}", name, listed(values)) if args else P("Run the built-in command {0}", name)
        if known_program(name):
            return P("Run the program {0} with {1}", name, self.handed(values)) if args else P("Run the program {0}", name)
        if self.sources or name.startswith("_"):
            self.call(name, node, len(args))
        return P("Run the command {0} with {1}", name, self.handed(values)) if args else P("Run the command {0}", name)

    def assignment(self, a):
        target = a.name if a.index is None else P("the entry at {0} in {1}", self.key(a.index), a.name)
        array = a.value.parts[0][1] if a.value.parts and a.value.parts[0][0] == "array" else None
        if array is None:
            value = self.value(a.value, False) if a.value.parts else P("an empty text")
        else:
            value = self.value(a.value)
        if a.op == "+=":
            if array is not None:
                values = [self.value(w) for w in array]
                value = listed(values) if values else P("an empty list")
            return P("Add {0} to the end of {1}", value, target)
        return P("Set {0} to {1}", target, value)

    def declare(self, node, name, args):
        flags, words = set(), []
        for a in args:
            text = a.plain if isinstance(a, Word) else None
            if text and len(text) > 1 and text[0] in "-+" and not words:
                if text[0] == "+":
                    return None
                flags |= set(text[1:])
            else:
                words.append(a)
        flags |= {"export": {"x"}, "readonly": {"r"}}.get(name, set())
        if not words or "n" in flags:
            return None
        if flags & set("fFp"):
            if "f" in flags and "x" in flags and all(isinstance(a, Word) for a in words):
                return P("Pass the function {0} on to programs started from here", listed([self.value(a) for a in words]))
            return None
        local = name in ("local", "declare", "typeset") and bool(self.inside) and "g" not in flags
        said = []
        for a in words:
            if isinstance(a, Word):
                if a.plain is None or not NAME.fullmatch(a.plain):
                    return None
                target = a.plain
                if "x" in flags:
                    text = P("Pass {0} on to programs started from here", target)
                elif "r" in flags:
                    text = P("From here on, {0} can never be changed", target)
                elif "A" in flags:
                    text = P("Make {0} a lookup table", target)
                elif "a" in flags:
                    text = P("Make {0} a list", target)
                elif "i" in flags:
                    text = P("Treat {0} as a whole number", target)
                else:
                    text = P("Keep {0} inside this function", target) if local else P("Make the variable {0}", target)
                if local and flags & set("xraAi"):
                    text = P("{0}, inside this function only", text)
            else:
                text = self.assignment(a)
                if local:
                    text = P("{0}, inside this function only", text)
                if "A" in flags:
                    text = P("{0}, as a lookup table", text)
                if "x" in flags:
                    text = P("{0}, and pass it on to programs started from here", text)
                if "r" in flags:
                    text = P("{0}, never to be changed", text)
                if "i" in flags:
                    text = P("{0}, as a whole number", text)
            said.append(text)
        left = flags - set("xraAigl")
        text = chain(said)
        return P("{0}, with the option {1}", text, q("-" + "".join(sorted(left)))) if left else text

    def printing(self, name, args, errors=False):
        if not all(isinstance(a, Word) for a in args):
            return None
        words = list(args)
        if name == "echo":
            flags = set()
            while words and re.fullmatch(r"-[neE]+", words[0].arg):
                flags |= set(words.pop(0).arg[1:])
            if not words:
                if errors:
                    return P("Write an empty line to the error stream") if "n" not in flags else None
                return P("Print an empty line") if "n" not in flags else P("Do nothing")
            text = self.handed([self.value(a) for a in words])
            last = words[-1].plain
            if "e" in flags and last is not None and last.endswith("\\c"):
                flags.add("n")
            if errors:
                said = P("Write to the error stream {0}", text)
            elif "n" in flags:
                said = P("Write {0} without starting a new line", text)
            else:
                said = P("Print {0}", text)
            return P("{0}, reading the backslash signs in it", said) if "e" in flags else said
        target = None
        if len(words) > 2 and words[0].arg == "-v":
            target = words[1].plain
            words = words[2:]
            if not target:
                return None
        if words and words[0].arg == "--":
            words = words[1:]
        if not words or words[0].arg.startswith("-"):
            return None
        form, values = words[0], [self.value(a) for a in words[1:]]
        fixed, ends = form.plain, False
        inner = form.parts[0][1] if len(form.parts) == 1 and form.parts[0][0] == "dq" else None
        if fixed is None and not target and inner and len(inner) > 1 and inner[-1][0] == "lit" and ends_line(inner[-1][1]):
            ends = True
            cut = inner[:-1] + ([("lit", cut_line(inner[-1][1]))] if cut_line(inner[-1][1]) else [])
            form = Word([("dq", cut)], form.raw, form.line, form.last)
        if fixed is not None:
            ends = ends_line(fixed) and not target
            fixed = cut_line(fixed) if ends else fixed
            if not fixed and not values and ends:
                return P("Write an empty line to the error stream") if errors else P("Print an empty line")
            shown = q(fixed) if fixed else P("an empty text")
            if fixed in ("%s", "%d") and len(values) == 1:
                shown, values = values[0], []
        else:
            shown = self.text(form)
        text = P("{0} filled in with {1}", shown, self.handed(values)) if values else shown
        if target:
            return P("Set {0} to {1}", target, text)
        if errors:
            return P("Write to the error stream {0}", text)
        return P("Print {0}", text) if ends else P("Write {0} without starting a new line", text)

    # ---- Statements ----
    def steps(self, statements, steps):
        for node in statements:
            self.step(node, steps)

    def step(self, node, steps):
        kept = len(steps.rows)
        try:
            getattr(self, "step_" + node.kind)(node, steps)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            self.r.faults.append(f"line {node.first}, {node.kind}: {type(e).__name__}: {e}")
            del steps.rows[kept:]
            steps.unknown(node.span)
        self.r.later = []  # nothing said here may end up below the next statement

    def step_bad(self, node, steps):
        steps.unknown(node.span)

    def nest(self, label, statements, steps, at):
        with steps.inside(label):
            if not statements:
                return steps.add("Prepare", P("Do nothing here"), (at, at))
            self.steps(statements, steps)

    def documents(self, redirects):
        """The lines of a here-document belong to the step that names it."""
        for r in redirects:
            if r.op in ("<<", "<<-"):
                self.r.cover(r.body_line, r.stop)

    def texts(self, node):
        if node.kind in ("pipe", "andor"):
            for part in node.parts:
                self.texts(part)
        self.documents(node.redirects)

    def add(self, steps, text, node, tag="Action", span=None):
        if text.key == "the code {0}":
            return steps.unknown(span or node.span)
        steps.add(tag, text, span or node.span)
        self.texts(node)

    def step_simple(self, node, steps):
        if not node.words and not node.redirects and len(node.assigns) > 1 and node.last > node.first:
            for a in node.assigns:
                steps.add("Action", self.assignment(a), a.span)
            return
        name = self.name_of(node.words[0]) if node.words else None
        tag = "Exit" if name in ("exit", "break", "continue") else "Return" if name == "return" else "Action"
        if name in self.functions:
            tag = "Action"
        self.add(steps, self.command(node), node, tag)

    def step_test(self, node, steps):
        self.add(steps, P("Check {0}", self.holds(node)), node)

    def step_arith(self, node, steps):
        said = self.sum_steps(node.text)
        self.add(steps, self.redirected(said, node.redirects) if node.redirects else said, node)

    def step_function(self, node, steps):
        if self.inside or steps.depth:
            steps.add("Prepare", P("Define the function {0}", node.name), node.span, (node.head, node.head))
        self.define(node)

    def define(self, node):
        inner = Steps(self.r, node.name)
        self.inside.append(node.name)
        self.calls.append([])
        try:
            body = node.body
            if body.kind == "group" and not body.redirects:
                if not body.body:
                    inner.add("Prepare", P("Do nothing here"), (node.head, node.head))
                self.steps(body.body, inner)
            else:
                self.step(body, inner)
        finally:
            self.inside.pop()
            calls = self.calls.pop()
        comment = []
        at = node.first - 2
        while at >= 0 and len(comment) < 8 and self.r.code[at].lstrip().startswith("#") and not self.r.code[at].startswith("#!"):
            comment.insert(0, self.r.code[at].strip().lstrip("#").strip())
            at -= 1
        said = " ".join(c for c in comment if re.search("[A-Za-z]", c))
        if re.search(r"Copyright|ORIGINAL SOFTWARE|SPDX-|shellcheck", said):
            said = ""
        record = self.r.function(node.name, node.span, inner, signature=f"{node.name}()", comment=clip(said) or None, header=(node.head + 1, node.head + 1))
        record["calls"] = calls
        self.r.cover(node.first, min(node.head, node.last))
        self.r.cover(node.last, node.last)

    def step_group(self, node, steps):
        if not node.redirects:
            return self.steps(node.body, steps)
        self.block(node, P("Do the steps below"), node.body, steps)

    def step_subshell(self, node, steps):
        self.block(node, P("Do the steps below in a separate copy of the script, whose changes are forgotten afterwards"), node.body, steps)

    def step_coproc(self, node, steps):
        self.block(node, P("Start the steps below at the same time, able to exchange text with them"), [node.body], steps)

    def block(self, node, label, body, steps):
        if node.redirects:
            label = self.redirected(label, node.redirects)
        head = body[0].first - 1 if body and body[0].first > node.first else node.first
        steps.add("Prepare", label, (node.first, max(node.first, head)))
        self.documents(node.redirects)
        self.nest(None, body, steps, node.first)
        self.r.cover(node.last, node.last)

    def step_background(self, node, steps):
        body = node.body
        if body.kind == "simple" or body.kind in ("pipe", "andor") and body.first == body.last:
            said = self.command(body) if body.kind == "simple" else self.thing(body, self.r.text(body.span))
            return self.add(steps, P("Start this at the same time, without waiting for it: {0}", low(said)), body, span=node.span)
        steps.add("Action", P("Start this at the same time, without waiting for it: {0}", P("the steps below")), (node.first, node.first))
        self.nest(None, [body], steps, node.first)

    def step_pipe(self, node, steps):
        if all(p.kind == "simple" for p in node.parts) and not node.timed:
            text = self.command(node.parts[0])
            for sign, part in zip(node.signs, node.parts[1:]):
                words = "{0}, then hand what it prints to: {1}" if sign == "|" else "{0}, then hand everything it prints, errors too, to: {1}"
                text = P(words, text, low(self.command(part)))
            if node.negated:
                text = P("{0}, and reverse whether it worked", text)
            return self.add(steps, text, node)
        if len(node.parts) == 1:
            only = node.parts[0]
            if not node.negated and not node.timed:
                return self.step(only, steps)
            if only.kind == "simple":
                said = self.command(only)
                said = P("{0}, and show how long it took", said) if node.timed else said
                said = P("{0}, and reverse whether it worked", said) if node.negated else said
                return self.add(steps, said, only, span=node.span)
            words = P("Do the steps below, and show how long they took") if node.timed else P("Do the steps below, and reverse whether they worked")
            steps.add("Prepare", words, (node.first, node.first))
            return self.nest(None, node.parts, steps, node.first)
        before, last = node.parts[:-1], node.parts[-1]
        if not all(map(self.told, before)) or not (self.told(last) or last.kind == "while" and self.reads(last)):
            steps.add("Prepare", P("Do the steps below side by side, each handing what it prints to the next"), (node.first, node.first))
            return self.nest(None, node.parts, steps, node.first)
        source = P("what {0} prints", self.thing(rest(node), self.r.text((node.first, before[-1].last))))
        for part in before:
            self.documents(part.redirects)
        if last.kind == "while" and self.reads(last):
            return self.step_while(last, steps, source, node.first)
        steps.add("Action", P("Hand {0} to the steps below", source), (node.first, max(before[-1].last, last.first)))
        self.nest(None, [last], steps, last.first)

    def step_andor(self, node, steps):
        parts, signs = node.parts, node.signs
        last = parts[-1]
        if len(parts) > 1 and last.kind in ("group", "subshell") and last.first < last.last:
            test = self.holds(parts[0])
            for sign, part in zip(signs, parts[1:-1]):
                test = both("and" if sign == "&&" else "or", test, self.holds(part))
            label = P("If {0}", test if signs[-1] == "&&" else negate(test))
            head = last.body[0].first - 1 if last.body and last.body[0].first > node.first else node.first
            steps.add("Check", label, (node.first, max(node.first, head)))
            for part in parts[:-1]:
                self.texts(part)
            if last.kind == "subshell" or last.redirects:
                self.nest(label, [last], steps, last.first)
            else:
                self.nest(label, last.body, steps, last.first)
                self.r.cover(last.last, last.last)
            return
        tests = [self.asks(p) for p in parts]
        if not all(p.kind in ("simple", "test", "arith", "pipe") for p in parts):
            # longer blocks in such a chain: each part gets its own rows
            steps.add("Prepare", P("The steps below depend on each other: after “&&” only if the one before worked, after two upright bars only if it failed"), (node.first, node.first))
            return self.nest(None, parts, steps, node.first)
        said = [None if t else self.command(p) if p.kind == "simple" else self.order(p) for t, p in zip(tests, parts)]
        if all(tests[:-1]) and not tests[-1]:
            test = self.holds(parts[0])
            for sign, part in zip(signs, parts[1:-1]):
                test = both("and" if sign == "&&" else "or", test, self.holds(part))
            text = P("If {0}: {1}", test if signs[-1] == "&&" else negate(test), low(said[-1]))
        elif tests[0] and not any(tests[1:]) and signs == ["&&", "||"]:
            text = P("If {0}: {1}. If the test or that step fails: {2}", self.holds(parts[0]), low(said[1]), low(said[2]))
        elif not any(tests) and signs == ["&&", "||"]:
            text = P("{0}, and if that works, {1}. If either of these fails, {2}", said[0], low(said[1]), low(said[2]))
        else:
            said = [s if s is not None else P("Check {0}", self.holds(p)) for s, p in zip(said, parts)]
            text = said[0]
            for sign, value in zip(signs, said[1:]):
                words = "{0}, and if that works, {1}" if sign == "&&" else "{0}, and if it fails, {1}"
                text = P(words, wrap(text) if ", and if " in text.key else text, low(value))
        self.add(steps, text, node, "Check")

    def asks(self, node):
        """Whether a command in a chain is there to answer a question."""
        if node.kind in ("test", "arith"):
            return True
        if node.kind == "pipe":
            if len(node.parts) == 1:
                return self.asks(node.parts[0])
            return node.parts[-1].kind == "simple" and self.searching(node.parts[-1], lambda: "") is not None
        if node.kind != "simple" or not node.words or node.assigns:
            return False
        name, args = self.name_of(node.words[0]), node.words[1:]
        if name in self.functions:
            return False
        if name in ("[", "test"):
            return True
        return name == "command" and len(args) == 2 and isinstance(args[0], Word) and args[0].plain == "-v" or self.searching(node, None) is not None

    def order(self, node):
        if node.kind == "arith":
            return self.sum_steps(node.text)
        return self.thing(node, self.r.text(node.span))

    def step_if(self, node, steps):
        for i, (test, body, line, head) in enumerate(node.branches):
            if i == 0:
                self.steps(test[:-1], steps)  # commands before the last one run as ordinary steps
                label = P("If {0}", self.holds(test[-1]))
                steps.add("Check", label, (node.first, head))
            else:
                label = P("Otherwise, if {0}", self.condition(test, self.r.text((line, head))))
                steps.add("Else", label, (line, head), test=True)
            for one in test:
                self.texts(one)
            self.nest(label, body, steps, head)
        if node.otherwise:
            body, line = node.otherwise
            label = P("Otherwise")
            steps.add("Else", label, (line, line))
            self.nest(label, body, steps, line)
        self.after(node, steps)

    def after(self, node, steps):
        """Where the input and output of a whole block go, said after it."""
        if node.redirects:
            steps.add("Prepare", self.redirected(P("This holds for the whole block above"), node.redirects), (node.last, node.last))
            self.documents(node.redirects)
        self.r.cover(node.last, node.last)

    def reads(self, node):
        """The "read" that drives a loop over lines, or None."""
        if node.until or len(node.test) != 1:
            return None
        test = node.test[0]
        more = False
        if test.kind == "andor" and test.signs == ["||"]:
            second = test.parts[1]
            raw = self.r.text(second.span) if second.kind != "simple" else " ".join(w.raw for w in second.words if isinstance(w, Word))
            if "-n" not in raw:
                return None
            test, more = test.parts[0], True
        if test.kind != "simple" or not test.words or self.name_of(test.words[0]) != "read" or "read" in self.functions:
            return None
        found = self.read_parts(test.words[1:])
        if not found or found[1]:
            return None
        zero = False
        if found[3]:
            if [(f, v.plain) for f, v in found[3]] not in ([("-d", "")], [("-d", "\\0")]):
                return None
            zero = True
        separator = None
        for a in test.assigns:
            if a.name != "IFS" or a.value.parts and a.value.plain is None and a.value.parts[0][0] != "sq":
                return None
            separator = a.value.plain or None
        return found[0], separator, found[2], zero, more

    def read_parts(self, args):
        """(names, question, list name, other options) of a "read"."""
        names, question, array, other = [], None, None, []
        args = list(args)
        while args:
            word = args.pop(0)
            if not isinstance(word, Word):
                return None
            text = word.plain
            if text and text.startswith("-") and len(text) > 1 and not names:
                for k, flag in enumerate(text[1:], 1):
                    if flag in "rse":
                        continue
                    if flag in "padntuNi":
                        value = Word([("lit", text[k + 1 :])], text[k + 1 :], word.line, word.last) if text[k + 1 :] else args.pop(0) if args else None
                        if value is None:
                            return None
                        if flag == "p":
                            question = value
                        elif flag == "a":
                            array = value.plain
                        else:
                            other.append((f"-{flag}", value))
                        break
                    return None
            elif text and NAME.fullmatch(text):
                names.append(text)
            else:
                return None
        return names, question, array, other

    def step_while(self, node, steps, source=None, first=None):
        first = first or node.first
        found = self.reads(node)
        redirects = list(node.redirects)
        if found:
            names, separator, array, zero, more = found
            feed = next((r for r in redirects if r.op in ("<", "<<<", "<<", "<<-") and r.fd in (None, "0")), None)
            if feed:
                redirects.remove(feed)
                if feed.op == "<":
                    value = self.value(feed.word)
                    if isinstance(value, Phrase) and value.key == "a file that holds {0}":
                        source = value.parts[0]
                        if self.r.later:  # long code feeding the loop: its rows stand before the loop
                            _, rows = self.r.later.pop()
                            steps.add("Prepare", P("Do these steps and keep what they print for the loop after them"), (first, first))
                            rows(steps)
                            source = P("what those steps print")
                    else:
                        source = P("the file {0}", value)
                elif feed.op == "<<<":
                    source = self.text(feed.word)
                else:
                    source = self.document(feed)
            target = array or (listed(names) if names else "REPLY")
            label = P("For each line {0} of {1}", target, source) if source else P("For each line of input, called {0}", target)
            if zero:
                label = P("{0}, where a line ends at a zero byte instead", label)
            if separator:
                label = P("{0}, split at each {1}", label, q(separator))
            if more:
                label = P("{0}, also a last line without a line break", label)
        else:
            test = node.test[-1]
            word = self.name_of(test.words[0]) if test.kind == "simple" and len(test.words) == 1 and not test.assigns and not test.redirects else None
            forever = word == "false" if node.until else word in ("true", ":")
            forever = forever or test.kind == "arith" and test.text.strip() == ("0" if node.until else "1")
            if forever and len(node.test) == 1:
                label = P("Repeat forever")
            else:
                condition = self.condition(node.test, self.r.text((node.first, node.head)))
                label = P("Repeat until {0}", condition) if node.until else P("Repeat while {0}", condition)
        if redirects:
            label = self.redirected(label, redirects)
        steps.add("Loop", label, (first, max(first, node.head)))
        for one in node.test:
            self.texts(one)
        self.documents(node.redirects)
        self.nest(label, node.body, steps, node.head)
        self.r.cover(node.last, node.last)

    def step_for(self, node, steps):
        if node.values is None:
            values = self.variable("@")
        else:
            said = []
            for w in node.values:
                part = w.parts[0] if len(w.parts) == 1 else None
                if part and part[0] == "dq" and len(part[1]) == 1:
                    part = part[1][0]
                if part and part[0] == "param" and part[2] is not None and part[2].raw in ("@", "*") and not part[3] and not part[5] and len(node.values) == 1:
                    said.append(part[1])
                else:
                    said.append(self.value(w))
            values = listed(said) if said else P("an empty list")
        label = P("Offer {1} as a numbered menu again and again, putting the choice into {0}", node.name, values) if node.select else P("For each {0} in {1}", node.name, values)
        if node.redirects:
            label = self.redirected(label, node.redirects)
        steps.add("Loop", label, (node.first, node.head))
        self.documents(node.redirects)
        self.nest(label, node.body, steps, node.head)
        self.r.cover(node.last, node.last)

    def step_cfor(self, node, steps):
        start, test, after = node.clauses
        parts = []
        if start:
            parts.append(P("Start with {0}", low(self.sum_steps(start))))
        parts.append(P("Repeat while {0}", self.sum_test(self.tree(test))) if test else P("Repeat forever"))
        if after:
            parts.append(P("After each round, {0}", low(self.sum_steps(after))))
        label = parts[0]
        for p in parts[1:]:
            label = P("{0}. {1}", label, p)
        steps.add("Loop", label, (node.first, node.head))
        self.nest(label, node.body, steps, node.head)
        self.after(node, steps)

    def step_case(self, node, steps):
        steps.add("Branch", P("Choose a case using {0}", self.text(node.value)), (node.first, node.head))
        with steps.inside():
            for i, item in enumerate(node.items):
                anything = any(p.raw == "*" for p in item.patterns)
                if anything and i == len(node.items) - 1:
                    label = P("If no case matches")
                else:
                    said = []
                    for p in item.patterns:
                        if p.raw == "*":
                            said.append(P("anything"))
                        elif p.plain is not None and any(k == "lit" and re.search(r"[*?\[]", v) for k, v in p.parts):
                            said.append(P("the pattern {0}", q(p.raw)))
                        else:
                            said.append(q(p.plain) if p.plain is not None else self.text(p))
                    text = said[0]
                    for s in said[1:]:
                        text = P("{0} or {1}", text, s)
                    label = P("Case {0}", text)
                first_body = item.body[0].first - 1 if item.body and item.body[0].first > item.first else item.first
                steps.add("Case", label, (item.first, max(item.first, first_body)))
                with steps.inside(label):
                    if not item.body:
                        steps.add("Prepare", P("Do nothing here"), (item.first, item.last))
                    self.steps(item.body, steps)
                    if item.sign == ";&":
                        steps.add("Exit", P("Go on into the next case"), (item.last, item.last))
                    elif item.sign == ";;&":
                        steps.add("Exit", P("Go on testing the cases below"), (item.last, item.last))
                self.r.cover(item.last, item.last)
        self.after(node, steps)


def without_not(node):
    copy = Node("pipe", node.first, parts=node.parts, signs=node.signs, negated=False, timed=False)
    copy.last = node.last
    return copy


def rest(node):
    """A pipe without its last part."""
    if len(node.parts) == 2:
        return node.parts[0]
    copy = Node("pipe", node.first, parts=node.parts[:-1], signs=node.signs[:-1], negated=False, timed=False)
    copy.last = node.parts[-2].last
    return copy


class Sum:
    """The expression inside "(( … ))": the operators of C, over variables with or without "$"."""
    LEVELS = (("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!="), ("<=", ">=", "<", ">"), ("<<", ">>"), ("+", "-"), ("*", "/", "%"))
    TOKEN = re.compile(r"(?:\s|\\\n)+|(\d+#\w+|0[xX][0-9a-fA-F]+|\d+)|([A-Za-z_]\w*)|(<<=|>>=|\*\*|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&^|]=|[-+*/%<>=!~&^|?:,()\[\]])")

    def __init__(self, bash, text):
        self.bash, self.tokens, self.i, self.depth = bash, [], 0, 0
        at = 0
        while at < len(text):
            if text[at : at + 3] in ("0x$", "0X$"):  # a value written in base 16, filled in while it runs
                p = Parser(text[at + 2 :])
                word = p.word(" \t\n+-*/%<>=!&|^?:,()[]~")
                if not word.parts:
                    raise Bad("sum")
                self.tokens.append(("atom", P("{0} read as a base 16 number", bash.text(word))))
                at += 2 + p.i
            elif text[at] in "$\"`":
                p = Parser(text[at:])
                word = p.word(" \t\n+-*/%<>=!&|^?:,()[]~")
                if not word.parts:
                    raise Bad("sum")
                self.tokens.append(("atom", bash.text(word)))
                at += p.i
            else:
                m = self.TOKEN.match(text, at)
                if not m:
                    raise Bad("sum")
                at = m.end()
                if m[1]:
                    self.tokens.append(("atom", m[1]))
                elif m[2]:
                    self.tokens.append(("name", m[2]))
                elif m[3]:
                    self.tokens.append(("sign", m[3]))
            if len(self.tokens) > 120:
                raise Bad("long")

    def sign(self, *signs):
        if self.i < len(self.tokens) and self.tokens[self.i][0] == "sign" and self.tokens[self.i][1] in signs:
            self.i += 1
            return self.tokens[self.i - 1][1]
        return None

    def whole(self):
        tree = self.comma()
        if self.i != len(self.tokens):
            raise Bad("sum")
        return tree

    def comma(self):
        tree = self.assign()
        while self.sign(","):
            tree = ("comma", tree, self.assign())
        return tree

    def assign(self):
        self.depth += 1
        if self.depth > 40:
            raise Bad("deep")
        tree = self.choice()
        sign = self.sign("=", "+=", "-=", "*=", "/=", "%=", "&=", "^=", "|=", "<<=", ">>=")
        if sign:
            tree = ("assign", sign, tree, self.assign())
        self.depth -= 1
        return tree

    def choice(self):
        tree = self.level(0)
        if self.sign("?"):
            a = self.assign()
            if not self.sign(":"):
                raise Bad("sum")
            return ("choice", tree, a, self.assign())
        return tree

    def level(self, k):
        if k == len(self.LEVELS):
            return self.power()
        tree = self.level(k + 1)
        while sign := self.sign(*self.LEVELS[k]):
            tree = ("bin", sign, tree, self.level(k + 1))
        return tree

    def power(self):
        tree = self.unary()
        if self.sign("**"):
            return ("bin", "**", tree, self.power())
        return tree

    def unary(self):
        self.depth += 1
        if self.depth > 40:
            raise Bad("deep")
        if sign := self.sign("++", "--"):
            found = ("pre", sign, self.unary())
        elif sign := self.sign("!", "~", "-", "+"):
            found = ("unary", sign, self.unary())
        else:
            found = self.atom()
            if sign := self.sign("++", "--"):
                found = ("post", sign, found)
        self.depth -= 1
        return found

    def atom(self):
        if self.sign("("):
            tree = self.comma()
            if not self.sign(")"):
                raise Bad("sum")
            return ("group", tree)
        if self.i >= len(self.tokens) or self.tokens[self.i][0] == "sign":
            raise Bad("sum")
        kind, value = self.tokens[self.i]
        self.i += 1
        if kind == "name":
            if self.sign("["):
                key = self.comma()
                if not self.sign("]"):
                    raise Bad("sum")
                return ("atom", P("the entry at {0} in {1}", self.bash.sum_value(key), value))
            return ("atom", self.bash.variable(value))
        return ("atom", value)


# ---- The commands everyone uses ----
def options(args, flags="", valued="", long=()):
    """(the flags found, {flag: its value}, the other words, options not understood)."""
    found, values, operands, odd = set(), {}, [], []
    args = list(args)
    while args:
        word = args.pop(0)
        text = word.arg
        if text == "--":
            operands += args
            break
        if word.plain is None and text.startswith("-"):
            odd.append(word)
        elif not text.startswith("-") or len(text) == 1:
            operands.append(word)
        elif text.startswith("--"):
            name = dict(long).get(text)
            found.add(name) if name else odd.append(word)
        elif text[1] in valued or all(c in flags + valued for c in text[1:]):
            for k, c in enumerate(text[1:], 1):
                if c in valued:
                    if text[k + 1 :]:
                        values.setdefault(c, []).append(Word([("lit", text[k + 1 :])], text[k + 1 :], word.line, word.last))
                    elif args:
                        values.setdefault(c, []).append(args.pop(0))
                    else:
                        odd.append(word)
                    break
                found.add(c)
        else:
            odd.append(word)
    return found, values, operands, odd


def with_odd(text, odd):
    """An option that is not known is shown as given, never guessed."""
    if not odd:
        return text
    return P("{0}, with the option {1}" if len(odd) == 1 else "{0}, with the options {1}", text, listed([q(w.raw) for w in odd]))


def files(b, words):
    return listed([b.value(w) for w in words])


def known_program(name):
    """A program that is well known, or one that is named by the folder it is in."""
    return "/" in name or name in PROGRAMS or name in EXTERNAL


def plain_command(node, args):
    """A command made of the words that another command hands on."""
    return Node("simple", node.first, assigns=[], words=args)


def do_exit(b, node, name, args):
    if not args:
        return P("Stop the program")
    if len(args) == 1 and args[0].raw in ("$?", '"$?"', "${?}", '"${?}"'):
        return P("Stop the program, passing on the result code of the last command")
    return P("Stop the program with the code {0}", b.value(args[0])) if len(args) == 1 else None


def do_return(b, node, name, args):
    if not args:
        return P("Leave this function") if b.inside else P("Stop reading this file here")
    if len(args) != 1:
        return None
    if args[0].raw in ("$?", '"$?"', "${?}", '"${?}"'):
        return P("Leave this function, passing on the result code of the last command")
    if args[0].plain == "0":
        return P("Leave this function, reporting success") if b.inside else P("Stop reading this file here, reporting success")
    words = "Leave this function, reporting failure with the code {0}" if NUMBER.match(args[0].plain or "") else "Leave this function with the result code {0}"
    return P(words, b.value(args[0]))


def do_loop(b, node, name, args):
    if args and not (len(args) == 1 and (args[0].plain or "").isdigit()):
        return None
    if not args or args[0].plain == "1":
        return P("Leave the loop") if name == "break" else P("Skip to the next loop round")
    return P("Leave {0} levels of loops and choices at once" if name == "break" else "Skip to the next round, {0} levels of loops and choices out", args[0].plain)


def do_echo(b, node, name, args):
    return b.printing(name, args)


def do_nothing(b, node, name, args):
    if name == ":" and args:
        said = []
        for a in args:
            part = a.parts[0] if len(a.parts) == 1 else None
            if part and part[0] == "dq" and len(part[1]) == 1:
                part = part[1][0]
            if not part or part[0] != "param" or part[3] not in (":=", "=", ":?", "?") or part[2] is not None:
                return P("Work out {0} and do nothing with it", listed([b.value(x) for x in args]))
            target = b.variable(part[1])
            value = b.text(part[4][0]) if part[4][0].parts else P("an empty text")
            if part[3] in (":=", "="):
                said.append(P("If {0} is empty, set it to {1}" if part[3] == ":=" else "If {0} is missing, set it to {1}", target, value))
            else:
                said.append(P("Stop the program with the message {1} if {0} is empty" if part[3] == ":?" else "Stop the program with the message {1} if {0} is missing", target, value))
        return chain(said)
    if args:
        return None
    return P("Report failure") if name == "false" else P("Do nothing")


def do_cd(b, node, name, args):
    _, _, operands, odd = options(args, "PL")
    if len(operands) > 1:
        return None
    if not operands:
        return with_odd(P("Change to the folder {0}", P("your home folder")), odd)
    if operands[0].arg == "-":
        return P("Go back to the folder used before")
    return with_odd(P("Change to the folder {0}", b.value(operands[0])), odd)


def do_pushd(b, node, name, args):
    if name == "popd":
        return P("Go back to the folder remembered last") if not args else None
    return P("Change to the folder {0}, remembering this one", b.value(args[0])) if len(args) == 1 and args[0].arg[:1] not in "+-" else None


def do_pwd(b, node, name, args):
    return P("Print the current folder") if not args else None


SWITCHES = {"e": ("From here on, stop at the first command that fails", "From here on, go on after a command that fails"),
            "u": ("From here on, using a variable that was never set is a failure", "From here on, a variable that was never set counts as empty"),
            "x": ("From here on, show each command before it runs", "From here on, stop showing each command before it runs"),
            "f": ("From here on, do not look for files that match patterns", "From here on, look for files that match patterns again"),
            "E": ("From here on, functions also react to a failed command", "From here on, functions no longer react to a failed command"),
            "a": ("From here on, pass every variable that is set on to programs", "From here on, stop passing every variable on to programs"),
            "C": ("From here on, refuse to overwrite a file with “>”", "From here on, allow overwriting a file with “>” again"),
            "pipefail": ("From here on, a chain of commands counts as failed if any part fails", "From here on, only the last part of a chain of commands decides whether it failed"),
            "posix": ("From here on, follow the strict shell standard", "From here on, stop following the strict shell standard")}
SWITCHES |= {long: SWITCHES[short] for long, short in (("errexit", "e"), ("nounset", "u"), ("xtrace", "x"))}


def do_set(b, node, name, args):
    said, words = [], list(args)
    while words:
        word = words.pop(0)
        text = word.plain
        if text == "--" or text is None or text[:1] not in "-+" or len(text) < 2:
            if text != "--":
                words.insert(0, word)
            handed = b.variable("@")
            said.append(P("Replace {0} with {1}", handed, listed([b.value(w) for w in words])) if words else P("Forget {0}", handed))
            break
        off = text[0] == "+"
        for c in text[1:]:
            if c == "o":
                option = words.pop(0).plain if words else None
                if not option:
                    return None
                said.append(P(SWITCHES[option][off]) if len(option) > 1 and option in SWITCHES else P("Switch off the setting {0}" if off else "Switch on the setting {0}", q(option)))
            elif c in SWITCHES:
                said.append(P(SWITCHES[c][off]))
            else:
                said.append(P("Switch off the setting {0}" if off else "Switch on the setting {0}", q(c)))
    return chain(said) if said else None


def do_shopt(b, node, name, args):
    found, _, operands, odd = options(args, "suqop")
    if odd or not operands or found not in ({"s"}, {"u"}):
        return None
    return P("Switch on the setting {0}" if "s" in found else "Switch off the setting {0}", files(b, operands))


def do_shift(b, node, name, args):
    if not args or len(args) == 1 and args[0].plain == "1":
        return P("Forget the first value handed in, moving the others up")
    return P("Forget the first {0} values handed in, moving the others up", b.value(args[0])) if len(args) == 1 else None


def do_source(b, node, name, args):
    if not args:
        return None
    said = P("Take in everything from {0}", b.value(args[0]))
    return P("{0}, handing it {1}", said, files(b, args[1:])) if len(args) > 1 else said


def do_read(b, node, name, args):
    found = b.read_parts(args)
    if not found:
        return None
    names, question, array, other = found
    target = array or (listed(names) if names else "REPLY")
    if question is not None:
        said = P("Ask {0} and read the answer into {1}", b.text(question), target)
    else:
        said = P("Read a line of input into the list {0}" if array else "Read a line of input into {0}", target)
    for flag, value in other:
        if flag == "-t":
            said = P("{0}, waiting at most {1} seconds", said, b.value(value))
        elif flag in ("-n", "-N"):
            said = P("{0}, taking at most this many characters: {1}", said, b.value(value))
        else:
            said = P("{0}, with the option {1}", said, listed([q(flag), b.value(value)]))
    return said


def do_mapfile(b, node, name, args):
    _, values, operands, odd = options(args, "t", "dnOsuCc")
    if values or len(operands) > 1:
        return None
    target = operands[0].plain if operands else "MAPFILE"
    return with_odd(P("Read the lines of input into the list {0}", target), odd) if target else None


def do_trap(b, node, name, args):
    if args and args[0].arg == "--":
        args = args[1:]
    if len(args) < 2 or args[0].arg.startswith("-") and args[0].arg != "-":
        return None
    action, signals = args[0], args[1:]
    if not all(s.plain for s in signals):
        return None
    names = [s.plain for s in signals]
    said = listed([q(n) for n in names])
    if action.arg == "-":
        return P("Stop reacting in a special way to {0}", said)
    text = action.plain
    if text == "":
        return P("Ignore the signal {0}", said)
    if text is not None and text in b.functions:
        b.call(text, node, 0)
        run = P("the function {0}", text)
    else:
        run = code(text if text is not None else action.raw)
    if names in (["EXIT"], ["0"]):
        return P("When the script ends, however it ends, run {0}", run)
    if names == ["ERR"]:
        return P("Whenever a command fails, run {0}", run)
    if all(n in SIGNALS or n == "EXIT" for n in names):
        return P("When the script is told to stop or ends ({0}), run {1}" if "EXIT" in names else "When the script is told to stop ({0}), run {1}", said, run)
    return P("When the signal {0} arrives, run {1}", said, run)


def do_eval(b, node, name, args):
    return P("Run {0} as a command", listed([b.text(a) for a in args])) if args else None


def do_exec(b, node, name, args):
    if not args:
        return P("From here on, change where input and output go") if node.redirects else None
    if args[0].arg.startswith("-"):
        return None
    return P("Replace this script with: {0}", low(b.command(plain_command(node, args))))


def do_wait(b, node, name, args):
    if not args:
        return P("Wait for everything started beside the rest to finish")
    if any(a.arg.startswith("-") for a in args):
        return None
    return P("Wait for the job {0} to finish", files(b, args))


def do_kill(b, node, name, args):
    signal, words = None, list(args)
    if words and words[0].arg == "-s" and len(words) > 1:
        signal, words = words[1].plain, words[2:]
    elif words and words[0].arg.startswith("-") and words[0].arg != "--":
        signal, words = words[0].arg[1:], words[1:]
    if not words or signal == "l":
        return None
    who = files(b, words)
    if signal in (None, "TERM", "15", "SIGTERM"):
        return P("Ask the process {0} to stop", who)
    if signal in ("9", "KILL", "SIGKILL"):
        return P("Force the process {0} to stop at once", who)
    if signal == "0":
        return P("Check that the process {0} is running", who)
    return P("Send the signal {0} to the process {1}", q(signal or ""), who)


def do_getopts(b, node, name, args):
    if len(args) == 2 and args[1].plain:
        return P("Read the next option among {0} into {1}", b.value(args[0]), args[1].plain)
    return None


def do_let(b, node, name, args):
    said = [b.sum_steps(a.plain) if a.plain is not None else b.unknown(a.raw) for a in args]
    return chain(said) if said else None


def do_test(b, node, name, args):
    if name == "[":
        if not args or args[-1].arg != "]":
            return b.unknown(b.r.text(node.span))
        args = args[:-1]
    return P("Check {0}", b.expression([(a.arg, a) for a in args], False))


def do_unset(b, node, name, args):
    found, _, operands, odd = options(args, "vfn")
    if not operands or odd:
        return None
    names = listed([w.plain if w.plain and NAME.fullmatch(w.plain) else b.text(w) for w in operands])
    return P("Forget the function {0}" if "f" in found else "Forget {0}", names)


def do_alias(b, node, name, args):
    said = []
    for a in args:
        text = a.plain
        if not text or "=" not in text:
            return None
        key, value = text.split("=", 1)
        said.append(P("Let {0} stand for {1}", q(key), code(value)))
    return chain(said) if said else None


def do_command(b, node, name, args):
    if not args:
        return None
    if args[0].plain == "-v" and len(args) == 2:
        return P("Show where the program {0} is found", b.value(args[1]))
    if args[0].arg.startswith("-"):
        return None
    kept, b.functions = b.functions, b.functions - {args[0].plain}  # "command x" skips the function of that name
    try:
        return b.command(plain_command(node, args))
    finally:
        b.functions = kept


def do_sudo(b, node, name, args):
    _, values, operands, odd = options(args, "EHnkS", "u")
    if odd or not operands or set(values) - {"u"}:
        return None
    # options after the program are its own, not those of sudo
    start = 0
    while start < len(args) and args[start].arg.startswith("-"):
        start += 2 if args[start].arg == "-u" else 1
    if start >= len(args):
        return None
    said = b.command(plain_command(node, args[start:]))
    before = options(args[:start], "EHnkS", "u")[1]
    return P("{0}, as the user {1}", said, b.value(before["u"][0])) if before else P("{0}, as the administrator", said)


def do_nohup(b, node, name, args):
    if not args or args[0].arg.startswith("-"):
        return None
    return P("{0}, going on even after you log out", b.command(plain_command(node, args)))


def do_cp(b, node, name, args):
    found, _, operands, odd = options(args, "rRfap", long=(("--recursive", "r"), ("--force", "f")))
    if len(operands) < 2:
        return None
    said = P("Copy {0}, with everything inside it, to {1}" if found & set("rRa") else "Copy {0} to {1}", files(b, operands[:-1]), b.value(operands[-1]))
    if found & set("pa"):
        said = P("{0}, keeping dates and permissions", said)
    if "f" in found:
        said = P("{0}, without asking before replacing", said)
    return with_odd(said, odd)


def do_mv(b, node, name, args):
    found, _, operands, odd = options(args, "f", long=(("--force", "f"),))
    if len(operands) < 2:
        return None
    said = P("Move or rename {0} to {1}", files(b, operands[:-1]), b.value(operands[-1]))
    return with_odd(P("{0}, without asking before replacing", said) if found else said, odd)


def do_rm(b, node, name, args):
    found, _, operands, odd = options(args, "rRfd", long=(("--recursive", "r"), ("--force", "f")))
    if not operands:
        return None
    said = P("Delete {0} from the disk, with everything inside it" if found & set("rR") else "Delete {0} from the disk", files(b, operands))
    if "f" in found:
        said = P("{0}, without asking or complaining", said)
    return with_odd(said, odd)


def do_mkdir(b, node, name, args):
    found, values, operands, odd = options(args, "p", "m")
    if not operands:
        return None
    said = P("Make the folder {0}", files(b, operands))
    if "p" in found:
        said = P("{0}, and any missing folders above it", said)
    if values:
        said = P("{0}, with the permissions {1}", said, b.value(values["m"][0]))
    return with_odd(said, odd)


def do_rmdir(b, node, name, args):
    _, _, operands, odd = options(args)
    return with_odd(P("Delete the empty folder {0}", files(b, operands)), odd) if operands else None


def do_touch(b, node, name, args):
    _, _, operands, odd = options(args)
    return with_odd(P("Create the file {0}, or mark it as just changed", files(b, operands)), odd) if operands else None


def do_ln(b, node, name, args):
    found, _, operands, odd = options(args, "sfn")
    if len(operands) != 2:
        return None
    a, c = b.value(operands[0]), b.value(operands[1])
    said = P("Make a link called {1} that points to {0}" if "s" in found else "Give the file {0} a second name, {1}", a, c)
    return with_odd(P("{0}, replacing what is there", said) if "f" in found else said, odd)


def do_chmod(b, node, name, args):
    found, operands = set(), list(args)
    while operands and operands[0].arg in ("-R", "-f", "-v"):
        found.add(operands.pop(0).raw)
    if len(operands) < 2 or found - {"-R"}:
        return None
    mode, targets = operands[0].plain, files(b, operands[1:])
    if mode in ("+x", "a+x", "u+x"):
        said = P("Allow {0} to be run as a program", targets)
    else:
        said = P("Change the permissions of {0} to {1}", targets, b.text(operands[0]))
    return P("{0}, and everything inside", said) if found else said


def do_chown(b, node, name, args):
    found, _, operands, odd = options(args, "R")
    if len(operands) < 2:
        return None
    said = P("Change the owner of {0} to {1}" if name == "chown" else "Change the group of {0} to {1}", files(b, operands[1:]), b.text(operands[0]))
    return with_odd(P("{0}, and everything inside", said) if found else said, odd)


def do_cat(b, node, name, args):
    _, _, operands, odd = options(args)
    if not operands:
        return with_odd(P("Pass on what comes in"), odd)
    return with_odd(P("Print the text of {0}", files(b, operands)), odd)


def do_grep(b, node, name, args):
    found, values, operands, odd = options(args, "ivEFrRnclLowxqsh", "e")
    if "e" in values:
        if len(values["e"]) != 1:
            return None
        sought = values["e"][0]
    elif operands:
        sought = operands.pop(0)
    else:
        return None
    what = b.text(sought)
    where = files(b, operands) if operands else P("the input")
    inverse = "v" in found
    if "q" in found:
        said = P("Look for a line of {1} that does not match {0}, printing nothing" if inverse else "Look for {0} in {1}, printing nothing", what, where)
    elif "c" in found:
        said = P("Count the lines of {1} that do not match {0}" if inverse else "Count the lines of {1} that match {0}", what, where)
    elif found & set("lLo"):
        if inverse:
            return None
        words = "Print only the parts of {1} that match {0}" if "o" in found else "Print the names of the files among {1} that have no match for {0}" if "L" in found else "Print the names of the files among {1} that have a match for {0}"
        said = P(words, what, where)
    else:
        said = P("Print the lines of {1} that do not match {0}" if inverse else "Print the lines of {1} that match {0}", what, where)
    for flag, words in (("i", "{0}, ignoring capitals"), ("F", "{0}, taking the sought text as it stands"), ("w", "{0}, matching whole words only"),
                        ("x", "{0}, matching whole lines only"), ("n", "{0}, with line numbers"), ("s", "{0}, without complaints about files")):
        if flag in found:
            said = P(words, said)
    if found & set("rR"):
        said = P("{0}, looking inside folders too", said)
    return with_odd(said, odd)


def do_sed(b, node, name, args):
    found, values, operands, odd = options(args, "nEri")
    if odd or not operands:
        return None
    program, targets = operands[0], operands[1:]
    text = program.plain
    where = files(b, targets) if targets else P("the input")
    m = re.fullmatch(r"s([/|#,:@])((?:(?!\1)[^\\.*\[\]^$+?(){}|])+)\1((?:(?!\1)[^\\&])*)\1(g?)", text or "")
    if m and not found - {"i"}:
        new = q(m[3]) if m[3] else P("an empty text")
        said = P("Replace every {0} with {1} in {2}" if m[4] else "Replace the first {0} on each line with {1} in {2}", q(m[2]), new, where)
    else:
        said = P("Change {1} with the sed program {0}", code(text) if text is not None else b.text(program), where)
        if "n" in found:
            said = P("{0}, printing only what the program asks for", said)
    return P("{0}, changing the file itself", said) if "i" in found else said


def do_awk(b, node, name, args):
    _, values, operands, odd = options(args, "", "Fv")
    if odd or not operands:
        return None
    program, targets = operands[0], operands[1:]
    where = files(b, targets) if targets else P("the input")
    m = re.fullmatch(r"\s*\{\s*print\s+\$(\d+)\s*;?\s*\}\s*", program.plain or "") if "'" in program.raw else None
    if m and m[1] != "0":
        said = P("Print field number {0} of each line of {1}", m[1], where)
    else:
        said = P("Process {1} with the awk program {0}", code(program.plain) if program.plain is not None else b.text(program), where)
    if "F" in values:
        said = P("{0}, splitting fields at {1}", said, b.text(values["F"][0]))
    if "v" in values:
        said = P("{0}, with these values set: {1}", said, listed([b.text(v) for v in values["v"]]))
    return said


def filtered(b, said, operands):
    return P("{0}, reading from the file {1}", said, files(b, operands)) if operands else said


def do_cut(b, node, name, args):
    found, values, operands, odd = options(args, "s", "dfc")
    if odd or found or len(values.get("f", values.get("c", []))) != 1:
        return None
    if "c" in values:
        return filtered(b, P("Keep the characters {0} of each line", b.text(values["c"][0])), operands)
    split = b.text(values["d"][0]) if "d" in values else P("each tab")
    return filtered(b, P("Keep field {0} of each line, with fields split at {1}", b.text(values["f"][0]), split), operands)


def do_sort(b, node, name, args):
    found, values, operands, odd = options(args, "rnuVfh", "kto")
    said = P("Sort the lines")
    for flag, words in (("n", "{0} by number"), ("V", "{0} by version number"), ("h", "{0} by size, such as 2K or 1G"), ("r", "{0} from high to low"),
                        ("f", "{0}, ignoring capitals"), ("u", "{0}, dropping repeats")):
        if flag in found:
            said = P(words, said)
    if "t" in values:
        said = P("{0}, splitting fields at {1}", said, b.text(values["t"][0]))
    if "k" in values:
        said = P("{0}, ordered by field {1}", said, listed([b.text(v) for v in values["k"]]))
    said = filtered(b, said, operands)
    if "o" in values:
        said = P("{0}, writing what it prints to the file {1}", said, b.value(values["o"][0]))
    return with_odd(said, odd)


def do_uniq(b, node, name, args):
    found, _, operands, odd = options(args, "cdu")
    if len(operands) > 1 or len(found) > 1:
        return None
    if "c" in found:
        said = P("Count how often each line repeats in a row")
    elif "d" in found:
        said = P("Keep only lines that repeat")
    elif "u" in found:
        said = P("Keep only lines that do not repeat")
    else:
        said = P("Drop lines that repeat the one before")
    return with_odd(filtered(b, said, operands), odd)


def do_head(b, node, name, args):
    count, words = "10", list(args)
    if words and re.fullmatch(r"-\d+", words[0].arg):
        count = words.pop(0).arg[1:]
    found, values, operands, odd = options(words, "qf" if name == "tail" else "q", "nc")
    characters = "c" in values
    given = values.get("c") or values.get("n")
    sign = ""
    if given:
        sign = (given[0].plain or "")[:1]
        count = b.text(given[0])
    if sign == "-" and name == "head":
        said = None if characters else P("Keep all but the last {0} lines", given[0].plain[1:])
    elif sign == "+":
        said = P("Keep everything from line {0} on", given[0].plain[1:]) if name == "tail" and not characters else None
    elif name == "head":
        said = P("Keep only the first {0} characters" if characters else "Keep only the first {0} lines", count)
    else:
        said = P("Keep only the last {0} characters" if characters else "Keep only the last {0} lines", given[0].plain[1:] if sign == "-" else count)
    if said is None:
        return None
    if "f" in found:
        said = P("{0}, then go on showing lines as they are added", said)
    return with_odd(filtered(b, said, operands), odd)


def do_tr(b, node, name, args):
    found, _, operands, odd = options(args, "dsc")
    if odd:
        return None
    raw = [w.plain for w in operands]
    if not found and len(operands) == 2:
        if raw in (["[:upper:]", "[:lower:]"], ["A-Z", "a-z"]):
            return P("Turn capitals into small letters")
        if raw in (["[:lower:]", "[:upper:]"], ["a-z", "A-Z"]):
            return P("Turn small letters into capitals")
        return P("Replace each of the characters {0} with the matching one of {1}", b.text(operands[0]), b.text(operands[1]))
    if found == {"d"} and len(operands) == 1:
        return P("Remove every one of the characters {0}", b.text(operands[0]))
    if found == {"s"} and len(operands) == 1:
        return P("Squeeze repeats of the characters {0} into one", b.text(operands[0]))
    return None


def do_wc(b, node, name, args):
    found, _, operands, odd = options(args, "lwcm")
    if len(found) != 1:
        return None
    words = {"l": P("Count the lines"), "w": P("Count the words"), "c": P("Count the bytes"), "m": P("Count the characters")}[found.pop()]
    return with_odd(filtered(b, words, operands), odd)


def do_tee(b, node, name, args):
    found, _, operands, odd = options(args, "a")
    if not operands:
        return None
    said = P("Add what comes in to the end of the file {0}, and pass it on" if found else "Write what comes in to the file {0}, and pass it on", files(b, operands))
    return with_odd(said, odd)


def do_find(b, node, name, args):
    places, words = [], list(args)
    while words and not words[0].arg.startswith(("-", "(", "!", "\\")):
        places.append(words.pop(0))
    said = P("Search {0} for files and folders", files(b, places) if places else P("the current folder"))
    while words:
        word = words.pop(0)
        raw = word.arg
        if raw in ("-name", "-iname") and words:
            said = P("{0} named like {1}" if raw == "-name" else "{0} named like {1}, ignoring capitals", said, b.text(words.pop(0)))
        elif raw == "-type" and words and words[0].arg in ("f", "d"):
            said = P("{0}, only files" if words.pop(0).arg == "f" else "{0}, only folders", said)
        elif raw == "-maxdepth" and words:
            said = P("{0}, at most {1} levels deep", said, b.value(words.pop(0)))
        elif raw == "-delete":
            said = P("{0}, and delete what is found", said)
        elif raw == "-print":
            said = P("{0}, and print what is found", said)
        else:
            return P("{0}, with these further instructions: {1}", said, code(" ".join(w.raw for w in [word, *words])))
    return said


def do_xargs(b, node, name, args):
    start = 0
    while start < len(args) and args[start].arg.startswith("-"):
        start += 2 if args[start].arg in ("-n", "-I", "-P") else 1
    if start >= len(args):
        return None
    _, values, _, odd = options(args[:start], "0rt", "nIP")
    said = P("For what comes in, do this with it as further values: {0}", low(b.command(plain_command(node, args[start:]))))
    if "I" in values:
        said = P("{0}, putting each line where {1} stands", said, b.text(values["I"][0]))
    if "n" in values:
        said = P("{0}, at most {1} at a time", said, b.value(values["n"][0]))
    if "P" in values:
        said = P("{0}, running up to {1} at the same time", said, b.value(values["P"][0]))
    return with_odd(said, odd)


def do_tar(b, node, name, args):
    if not args:
        return None
    letters = args[0].arg.lstrip("-")
    if not re.fullmatch(r"[cxtzjJvfp]+", letters) or len(set(letters) & set("cxt")) != 1:
        return None
    words, archive, folder, others, odd = list(args[1:]), None, None, [], []
    if "f" in letters:
        if not words:
            return None
        archive = b.value(words.pop(0))
    while words:
        word = words.pop(0)
        if word.arg == "-C" and words:
            folder = b.value(words.pop(0))
        elif word.arg.startswith("-"):
            odd.append(word)
        else:
            others.append(word)
    archive = archive if archive is not None else P("the input")
    if "c" in letters:
        if not others:
            return None
        said = P("Pack {0} into the archive {1}", files(b, others), archive)
    else:
        said = P("Unpack the archive {0}" if "x" in letters else "List what the archive {0} holds", archive)
        if others:
            said = P("{0}, only {1}", said, files(b, others))
    if folder is not None:
        said = P("{0}, working in the folder {1}", said, folder)
    return with_odd(said, odd)


def do_curl(b, node, name, args):
    wget = name == "wget"
    longs = () if wget else (("--silent", "s"), ("--show-error", "S"), ("--fail", "f"), ("--location", "L"), ("--insecure", "k"))
    found, values, operands, odd = options(args, "q" if wget else "sSfLkiI", "O" if wget else "oXHdu", longs)
    if len(operands) != 1:
        return None
    url = b.text(operands[0])
    if "I" in found:
        said = P("Ask {0} only for the headers of its answer", url)
    elif "X" in values:
        said = P("Send a {0} request to {1}", b.text(values["X"][0]), url)
    elif "d" in values:
        said = P("Send data to {0}", url)
    else:
        said = P("Download {0}", url)
    if "d" in values:
        said = P("{0}, sending {1}", said, listed([b.text(v) for v in values["d"]]))
    if "H" in values:
        said = P("{0}, with the header {1}", said, listed([b.text(v) for v in values["H"]]))
    if "u" in values:
        said = P("{0}, signing in as {1}", said, b.text(values["u"][0]))
    out = values.get("O" if wget else "o")
    if out and out[0].raw == "-":
        said = P("{0}, printing what arrives", said)
    elif out:
        said = P("{0}, saving it in the file {1}", said, b.value(out[0]))
    for flag, words in (("s", "{0}, without showing progress"), ("S", "{0}, but showing errors"), ("f", "{0}, failing if the server reports an error"),
                        ("L", "{0}, following redirections to other addresses"), ("k", "{0}, without checking the server’s certificate"),
                        ("i", "{0}, showing the headers of the answer"), ("q", "{0}, without showing progress")):
        if flag in found:
            said = P(words, said)
    return with_odd(said, odd)


def do_sleep(b, node, name, args):
    if len(args) != 1 or args[0].plain is not None and not NUMBER.match(args[0].plain):
        return None
    return P("Wait one second") if args[0].plain == "1" else P("Wait {0} seconds", b.value(args[0]))


def do_date(b, node, name, args):
    if not args:
        return P("Print the current date and time")
    if len(args) == 1 and args[0].arg.lstrip("\"'").startswith("+"):
        return P("Print the current date and time, written as {0}", q(args[0].arg.strip("\"'")[1:]))
    return None


def do_path(b, node, name, args):
    if len(args) != 1 or args[0].arg.startswith("-"):
        return None
    return P("Print the last part of the path {0}" if name == "basename" else "Print the folder that holds {0}", b.value(args[0]))


def do_mktemp(b, node, name, args):
    raw = [a.arg for a in args]
    if raw == []:
        return P("Create a new temporary file and print its name")
    return P("Create a new temporary folder and print its name") if raw == ["-d"] else None


def do_ssh(b, node, name, args):
    if not args or args[0].arg.startswith("-"):
        return None
    if len(args) == 1:
        return P("Sign in on the computer {0}", b.value(args[0]))
    return P("On the computer {0}, run {1}", b.value(args[0]), listed([b.text(a) for a in args[1:]]))


def do_git(b, node, name, args):
    if not args:
        return None
    sub, words = args[0].arg, args[1:]
    bare = not any(a.arg.startswith("-") for a in words)
    if sub == "clone" and 1 <= len(words) <= 2 and bare:
        said = P("Download a copy of the git project {0}", b.value(words[0]))
        return P("{0} into the folder {1}", said, b.value(words[1])) if len(words) == 2 else said
    if sub == "pull" and not words:
        return P("Get the newest changes with git")
    if sub == "push" and not words:
        return P("Send the recorded changes to the server with git")
    if sub == "commit" and len(words) == 2 and words[0].arg == "-m":
        return P("Record the changes with git, with the message {0}", b.text(words[1]))
    if sub == "add" and words and bare:
        return P("Mark {0} to be recorded with git", files(b, words))
    if sub == "checkout" and len(words) == 1 and bare:
        return P("Switch to {0} with git", b.value(words[0]))
    return None


KNOWN = {
    "exit": do_exit, "return": do_return, "break": do_loop, "continue": do_loop, "echo": do_echo, "printf": do_echo, "true": do_nothing,
    "false": do_nothing, "cd": do_cd, "pushd": do_pushd, "popd": do_pushd, "pwd": do_pwd, "set": do_set, "shopt": do_shopt, "shift": do_shift,
    "source": do_source, ".": do_source, "read": do_read, "mapfile": do_mapfile, "readarray": do_mapfile, "trap": do_trap, "eval": do_eval, "exec": do_exec,
    "wait": do_wait, "kill": do_kill, "getopts": do_getopts, "let": do_let, "test": do_test, "[": do_test, "unset": do_unset, "alias": do_alias,
    "command": do_command, "sudo": do_sudo, "nohup": do_nohup, "cp": do_cp, "mv": do_mv, "rm": do_rm, "mkdir": do_mkdir, "rmdir": do_rmdir, "touch": do_touch,
    "ln": do_ln, "chmod": do_chmod, "chown": do_chown, "chgrp": do_chown, "cat": do_cat, "grep": do_grep, "sed": do_sed, "awk": do_awk, "cut": do_cut,
    "sort": do_sort, "uniq": do_uniq, "head": do_head, "tail": do_head, "tr": do_tr, "wc": do_wc, "tee": do_tee, "find": do_find, "xargs": do_xargs,
    "tar": do_tar, "curl": do_curl, "wget": do_curl, "sleep": do_sleep, "date": do_date, "basename": do_path, "dirname": do_path, "mktemp": do_mktemp,
    "ssh": do_ssh, "git": do_git,
}
KNOWN[":"] = do_nothing
# Programs that are on many computers. Any other name may be a function from another file.
PROGRAMS = set("git docker podman kubectl helm terraform ansible aws gcloud az stat python python2 python3 pip pip3 npm npx node yarn systemctl journalctl service "
               "apt apt-get apt-cache dpkg yum dnf rpm apk pacman brew snap make gcc clang cmake cargo rustc go java javac mvn gradle ruby gem perl php composer "
               "scp rsync gzip gunzip bzip2 xz zip unzip openssl gpg base64 md5sum sha1sum sha256sum env printenv ls ps df du diff cmp patch xxd od hexdump paste "
               "seq yes shuf realpath readlink uname hostname id whoami groups passwd useradd usermod userdel groupadd chpasswd mount umount ping ip ifconfig "
               "netstat ss dig nslookup host nc crontab nginx apachectl mysql mysqldump psql sqlite3 redis-cli ffmpeg less more vim vi nano file which pkill pgrep "
               "killall top free nproc lsof install tput stty clear sh bash zsh dash fish tmux screen hg svn gh jq yq defaults open xdg-open sw_vers launchctl "
               "osascript shellcheck lsb_release update-rc.d visudo setcap getent adduser addgroup deluser su chroot sysctl modprobe iptables nft ufw".split())


# Those of them that are programs of their own, not part of the shell.
EXTERNAL = set("sudo nohup cp mv rm mkdir rmdir touch ln chmod chown chgrp cat grep sed awk cut sort uniq head tail tr wc tee find xargs tar curl wget "
               "sleep date basename dirname mktemp ssh git".split())


def walk(statements):
    """Every command, without recursion."""
    stack = list(statements)
    while stack:
        node = stack.pop()
        yield node
        for value in node.__dict__.values():
            pending = [value]
            while pending:
                x = pending.pop()
                if isinstance(x, (list, tuple)):
                    pending.extend(x)
                elif isinstance(x, Node) and x.kind not in ("redirect", "assign"):
                    stack.append(x)


def parse(reading):
    text = "\n".join(reading.code)
    parser = Parser(text)
    statements = []
    shebang = text.startswith("#!")
    if shebang:
        parser.i = text.find("\n") if "\n" in text else len(text)
    while True:
        statements += parser.statements(())
        if parser.i >= parser.n:
            break
        # a closing word with nothing open: say so and go on behind it
        line = parser.line()
        parser.shared["trouble"].append(line)
        end = text.find("\n", parser.i)
        parser.i = parser.n if end < 0 else end
        statements.append(Node("bad", line))
    shared = parser.shared
    bash = Bash(reading)
    for node in walk(statements):
        if node.kind == "function":
            bash.functions.add(node.name)
        elif node.kind == "simple" and node.words and isinstance(node.words[0], Word) and node.words[0].raw in ("source", "."):
            bash.sources = True
    reading.trouble += sorted(set(shared["trouble"]))
    reading.pieces = [(n, n, line.strip()) for n, line in enumerate(reading.code, 1) if n not in shared["notes"]
                      and not (line.lstrip().startswith("#") and n not in shared["heredoc"])]
    steps = Steps(reading, P("the program"))
    if shebang:
        steps.add("Prepare", P("Tells the system which program runs this file"), (1, 1))
    bash.steps(statements, steps)
    if steps.rows:
        record = reading.top(steps, True, shebang or "main" in bash.functions and any(c["name"] == "main" for c in bash.calls[0]))
        record["calls"] = bash.calls[0]
    for n in shared["words"]:
        if n <= len(reading.code) and not reading.state[n]:
            reading.cover(n, n)
    return dict(words=WORDS)
