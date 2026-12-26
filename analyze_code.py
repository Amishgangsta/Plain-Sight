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
"""The reader the languages share. The bundled parser of the language turns the file into a tree; rules/<language>.py
turns the tree into functions and steps with the sentences of phrases.py. The file is only read, never run.

No line is passed over in silence: whatever no rule explained gets a step that says "Not explained"."""
import re
import hashlib, importlib, json, sys, threading
from contextlib import contextmanager
from pathlib import Path
import filetypes, grammars
from phrases import P, Phrase, as_step, clip, code as shown, listed, one_line
from platforms import limit_memory

# Words that only open or close a block. A line with nothing else needs no explanation.
BLOCK_WORDS = set("end else begin do then fi done esac endif endwhile endfor endforeach endswitch try finally ensure in".split())


class Steps:
    """The steps of one function, in order, each tied to its lines."""

    def __init__(self, reading, name, owner=None):
        self.reading, self.name, self.owner = reading, name, owner
        self.rows, self.depth, self.when = [], 0, ""

    def add(self, tag, text, node, before=None, test=False):
        """One step. When it holds other steps, `before` is the node where those begin. An Else that has a condition
        of its own ("Otherwise, if …") is a `test`."""
        # A whole step that is only unread code is marked, not shown as an ordinary action.
        if isinstance(text, Phrase) and text.key == "Work out {0}" and isinstance(text.parts[0], Phrase) and text.parts[0].key == "the code {0}" and not self.reading.later:
            return self.unknown(node)
        first, last = self.reading.span(node)
        # Parts of this statement that get rows of their own, such as the body of a function handed over in a call.
        apart, self.reading.later = self.reading.later, []
        doubtful, self.reading.doubtful = self.reading.doubtful, False
        if before:
            self.fill(apart)
        self.rows.append(dict(line=first, end=last, tag=tag, body=self.reading.keep(text), depth=self.depth, when=self.when, **({"test": True} if test else {})))
        self.reading.doubtful = doubtful
        self.reading.cover(first, self.reading.head(first, before) if before else last, [self.reading.span(n) for n, _ in apart])
        if not before:
            self.fill(apart)

    def fill(self, apart):
        for _, rows in apart:
            rows(self)

    def unknown(self, node):
        first, last = self.reading.span(node)
        self.reading.later = []
        body = self.reading.keep(P("Not explained: {0}", shown(self.reading.text(node), 120)))
        self.rows.append(dict(line=first, end=last, tag="Review", body=body, depth=self.depth, when=self.when))
        self.reading.doubt()
        self.reading.cover(first, last)

    @contextmanager
    def inside(self, label=None):
        kept = self.when
        self.depth += 1
        if label:
            self.when += self.reading.keep(label) + " →  "
        try:
            yield
        finally:
            self.depth -= 1
            self.when = kept


class Reading:
    """One file being read. Rules use it to look at the tree and to hand in functions, classes and calls."""

    def __init__(self, language, text, name):
        self.language, self.label = language, language.label
        self.data = text.encode("utf-8")
        self.code = text.split("\n")
        self.module = f"{language.id}:{name}"
        self.functions, self.classes, self.issues = [], [], []
        self.state = bytearray(len(self.code) + 2)  # per line: 0 nothing said, 1 explained, 2 not explained
        self.doubtful = False
        self.names = {}
        self.later = []  # parts of the statement being put into words that get rows of their own: (node, function that adds them)
        self.roots = []  # every tree read from this file: a page also has those of its scripts and styles
        self.notes = []  # (first line, last line, words) of what stands between the steps, such as build switches
        self.asides = []  # rows of code read by itself because it stands on the other side of a build switch
        self.open_comment = None  # first and last line of a comment that is never closed
        self.spare = []  # lines of code that no parser was given
        self.place = None, 0, 0, 0  # where between() added rows last: (the rows, how many there are now, the line, the place)
        self.runs = True  # what stands outside every function is carried out when the file is loaded
        self.fine = set()  # places where the parser misses something that is not missing
        self.trouble = []  # lines that could not be read, besides those the parser marked
        self.pieces = None  # (first line, last line, text) of all code, from a reader without a tree
        self.said = {}
        self.faults = []  # rules that failed; the tests insist there are none

    @contextmanager
    def instead(self, data):
        """Read these bytes for a moment. They hold a part of the file, on its own lines."""
        kept, self.data = self.data, data
        try:
            yield data
        finally:
            self.data = kept

    # Looking at the tree
    def text(self, node):
        if isinstance(node, tuple):
            return "\n".join(self.code[node[0] - 1 : node[1]])
        return self.data[node.start_byte : node.end_byte].decode("utf-8", "replace") if node else ""

    def span(self, node):
        """First and last line. A node that ends at the very start of a line does not include that line."""
        if isinstance(node, tuple):
            return node
        last = node.end_point.row + (1 if node.end_point.column or node.end_point.row == node.start_point.row else 0)
        return node.start_point.row + 1, last

    def head(self, first, body):
        """The last line of what stands before a body. Its opening brace may be on a line with the end of that."""
        start = self.span(body)[0]
        return max(first, start if not isinstance(body, tuple) and self.data[body.start_byte : body.start_byte + 2].startswith((b"{", b"=>")) else start - 1)

    # What has been explained
    def cover(self, first, last, apart=()):
        """These lines are spoken for, except the inside of parts that get rows of their own."""
        mark = 2 if self.doubtful else 1
        self.doubtful = False
        for n in range(first, min(last, len(self.code)) + 1):
            if not any(a < n < b for a, b in apart):
                self.state[n] = max(self.state[n], mark)

    def apart(self, node, rows):
        """Give a part of the statement being put into words rows of its own: rows(steps) adds them."""
        self.later.append((node, rows))

    def doubt(self):
        self.doubtful = True

    def unknown(self, node):
        """Part of a step that no rule covers: shown as code, and counted as not explained."""
        self.doubt()
        return P("the code {0}", shown(self.text(node)))

    def keep(self, text):
        """The text as it is shown, remembering how it was built."""
        short = clip(text)
        if isinstance(text, Phrase):
            self.said[short] = text.tree()
        return short

    def notice(self, text):
        """Something to know about the whole file, shown above its steps."""
        self.issues.append(self.keep(text))

    def note(self, first, last, text):
        """Something that belongs to no step, such as a build switch. It is shown between the steps around it."""
        self.notes.append((first, last, self.keep(text) if text else None))
        self.cover(first, last)

    # Handing in results
    def usr(self, name):
        """Identity of a definition. A second one with the same name in this file gets a number."""
        n = self.names[name] = self.names.get(name, 0) + 1
        return f"{self.module}:{name}" + (f"#{n}" if n > 1 else "")

    def function(self, name, node, steps, params=(), signature=None, comment=None, owner=None, header=None, start=False, usr=None):
        """`header` is the node where the body begins; the lines before it are the definition itself. `start` marks
        where the program begins."""
        first, last = self.span(node)
        self.cover(first, self.head(first, header) if header else first)
        record = dict(
            name=name, title=name, signature=one_line(signature, 300) if signature else f"{name}({', '.join(params)})", usr=usr or self.usr(name), line=first, end=last,
            params=list(params), rows=steps.rows, calls=[], events=[], owner=owner, fieldRefs=[], role=[], summary=comment,
            purpose=dict(text=comment, basis="Comment", line=first) if comment else None, **({"start": True} if start else {}))
        self.functions.append(record)
        return record

    def top(self, steps, runs=True, start=False):
        """The steps outside every function: they run when the file is loaded, or (not `runs`) only define things."""
        name, about = ("Top-level code", "runs when the file is loaded") if runs else ("Definitions", "what this file defines")
        record = dict(name=name, title=name, signature=about, usr=f"{self.module}:top", line=1,
                      end=len(self.code), params=[], rows=steps.rows, calls=[], events=[], owner=None, fieldRefs=[], role=[], summary=None, purpose=None, **({"start": True} if start else {}))
        self.functions.insert(0, record)
        return record

    def section(self, name, first, last, steps, about):
        """A part of a page or a style sheet: it has no steps to run, only contents."""
        words = {k: v.tree() for k, v in (("name", name), ("signature", about)) if isinstance(v, Phrase)}
        name = self.keep(name)
        self.functions.append(dict(name=name, title=name, signature=self.keep(about), words=words, usr=None, line=first, end=last, params=[], rows=steps.rows, calls=[], events=[],
                                   owner=None, fieldRefs=[], role=[], summary=None, purpose=None, start=False))
        return self.functions[-1]

    def rest(self):
        """Where rows go that belong to no function or section."""
        found = next((f for f in self.functions if (f["usr"] or "").endswith(":top") or f["usr"] is None and f["line"] == 1 and f["end"] == len(self.code)), None)
        if found:
            return found
        steps = Steps(self, "the program")
        return self.section(P("Rest of the file"), 1, len(self.code), steps, P("what stands outside every section")) if self.language.view == "sections" else self.top(steps, self.runs)

    def type(self, name, node, fields=(), comment=None, bases=()):
        """A class or something like it. `fields` are (name, type, node); `bases` the names of what it builds on."""
        usr = self.usr(name)
        line = self.span(node)[0]
        stored = [dict(name=n, title=n, type=t, line=self.span(at)[0], usr=f"{usr}.{n}") for n, t, at in fields]
        kept = [f["name"] for f in stored]
        listed = ", ".join(kept[:3])
        text = comment or (self.keep(P("Each row keeps {0}." if self.language.id == "sql" else "Keeps {0} together in one object.", P("{0} and other data", listed) if len(kept) > 3 else listed)) if kept else "No fields or method bodies identified here.")
        self.classes.append(dict(name=name, usr=usr, line=line, fields=stored, bases=list(bases),
                                 purpose=dict(text=text, basis="Comment" if comment else "Name and structure", line=line)))
        return usr


class Rules:
    """What the rules of every language build on: say_<node type>(node) gives a value's words, step_<node type>(node,
    steps) adds the steps of a statement. Whatever has no rule, or a rule that fails, is shown as not explained."""

    DEFINITIONS = ()  # node types that define a function or class
    FAILURES = (AttributeError, IndexError, KeyError, TypeError, ValueError)

    def __init__(self, reading):
        self.r = reading
        self.text = reading.text

    def kids(self, n):
        """The parts of a node that mean something: no comments, no line joins. A part that could not be read counts:
        the parser files it with the comments, but it must not disappear."""
        return [c for c in n.named_children if c.is_error or not c.is_extra and "comment" not in c.type]

    def failed(self, n, error):
        self.r.faults.append(f"line {self.r.span(n)[0]}, {n.type}: {type(error).__name__}: {error}")

    def say(self, n):
        method = getattr(self, "say_" + n.type, None)
        if not method:
            return self.r.unknown(n)
        kept = len(self.r.later)
        try:
            return method(n)
        except self.FAILURES as e:
            self.failed(n, e)
            del self.r.later[kept:]
            return self.r.unknown(n)

    def step(self, n, steps):
        if n.is_error:
            return self.salvage(n, steps)
        method = getattr(self, "step_" + n.type, None)
        if not method and not hasattr(self, "say_" + n.type):
            return steps.unknown(n)
        before = len(steps.rows)
        try:
            method(n, steps) if method else self.simple(n, [n], steps)
        except self.FAILURES as e:
            self.failed(n, e)
            del steps.rows[before:]
            steps.unknown(n)
        self.r.later = []  # nothing said here may end up below the next statement

    def simple(self, n, values, steps):
        """A statement that is only a value, such as a call."""
        steps.add("Action", as_step(listed(self.say(v) for v in values)), n)

    def salvage(self, n, steps):
        """A part the parser could not make sense of. Whole functions and classes inside it are still explained; what is
        left over is not guessed at: check() marks those lines as not explained."""
        whole = [c for c in self.kids(n) if c.type in self.DEFINITIONS]
        for c in whole:
            self.step(c, steps)
        if not whole:
            steps.unknown(n)

    def block(self, n, steps, skip=None):
        if n.is_error:
            return self.salvage(n, steps)
        for c in self.kids(n):
            if c != skip:
                self.step(c, steps)


def decode(data):
    """The text of a file, whatever its line ends and whichever of the usual encodings it has."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16", "replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
    if "\0" in text:
        raise ValueError("This is not a text file, so it cannot be read as source code.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def leaves(root):
    """Every smallest part of the tree, without recursion."""
    cursor = root.walk()
    while True:
        if cursor.goto_first_child():
            continue
        yield cursor.node
        while not cursor.goto_next_sibling():
            if not cursor.goto_parent():
                return


def pieces(reading):
    """(first line, last line, text) of every smallest part of the code, without comments."""
    for root, _ in reading.roots:
        for leaf in leaves(root):
            if "comment" in leaf.type or leaf.is_extra and leaf.parent and "comment" in leaf.parent.type:
                continue
            if leaf.type == "raw_text" and any(own == leaf.start_byte for _, own in reading.roots):
                continue  # read as a script or style of its own
            yield *reading.span(leaf), reading.text(leaf)


def dropped(reading):
    """Lines with words that no part of the parser's trees covers: a parser may leave out text it cannot place."""
    seen = set()
    for root, _ in reading.roots:
        for leaf in leaves(root):
            if leaf.type == "raw_text" and any(own == leaf.start_byte for _, own in reading.roots) or leaf.is_missing:
                continue
            first, last = reading.span(leaf)
            seen.update(range(first, last + 1))
    return {n for n, line in enumerate(reading.code, 1) if n not in seen and any(c.isalnum() for c in line)}


def between(reading, first, last, added):
    """Add rows where these lines belong: in the innermost function around them, and in the step around them there."""
    inside = [f for f in reading.functions if f["line"] <= first and f["end"] >= last]
    rows = min(inside or [reading.rest()], key=lambda f: f["end"] - f["line"])["rows"]
    # Most rows are added from the top down: the search goes on where the one before ended, if nothing changed since.
    known, count, line, start = reading.place
    if known is not rows or count != len(rows) or first < line:
        start = 0
    at = next((i for i in range(start, len(rows)) if rows[i]["line"] > first), len(rows))
    reading.place = rows, len(rows) + len(added), first, at
    depth, when = 0, ""
    for i in range(at - 1, -1, -1):
        around = rows[i]
        if around["end"] >= last and around["end"] > around["line"]:
            within = next((r for r in rows[i + 1 : i + 2] if r["depth"] > around["depth"]), around)
            depth, when = within["depth"], within["when"]
            break
    rows[at:at] = [dict(r, depth=r["depth"] + depth, when=when + r["when"]) for r in added]


def row(first, last, tag, body):
    return dict(line=first, end=last, tag=tag, body=body, depth=0, when="")


# What a comment sign may stand in without beginning a comment: comments for one line and texts, by language.
LINE, TEXT, SIGN, LONG, RAW = rb"//[^\n]*", rb'"(?:\\.|[^"\\\n])*"', rb"'(?:\\.|[^'\\\n])*'", rb'"{3,}.*?"{3,}', rb"`(?:\\.|[^`\\])*`"
FILE = rb"(?m:^)[ \t]*\#[ \t]*(?:include|import)[ \t]*<[^>\n]*>"  # the name of a file in C
# In C a backslash carries a comment on to the next line, and a quote that is never closed ends with its line.
C_LINE, C_TEXT, C_SIGN = rb"//(?:\\[ \t]*\r?\n|[^\n])*", rb'"(?:\\[ \t]*\r?\n|\\.|[^"\\\n])*"?', rb"'(?:\\[ \t]*\r?\n|\\.|[^'\\\n])*'?"
NUMBER = rb"(?<!\w)\.?\d(?:'?\w|\.)*"  # the sign in 1'000 is no quote
LONG_MARKED = rb'"""(?:\\.|[^\\])*?"""'  # a long text in which a backslash takes away the meaning of a quote
NOTE = rb"(?m:^)[ \t]*\#[ \t]*(?:region|endregion|error|warning)\b[^\n]*"  # free words behind a # in C#
ASIDE = dict(typescript=(LINE, TEXT, SIGN, RAW), c=(FILE, NUMBER, C_LINE, C_TEXT, C_SIGN), objc=(FILE, NUMBER, C_LINE, C_TEXT, C_SIGN), java=(LINE, LONG_MARKED, TEXT, SIGN), kotlin=(LINE, LONG, TEXT, SIGN), swift=(LINE, rb'(#+)"(?:"")?.*?"\1', LONG_MARKED, TEXT), css=(TEXT, SIGN),
             csharp=(NOTE, LINE, LONG, rb'(?:\$@|@\$?)"(?:[^"]|"")*"', TEXT, SIGN), rust=(LINE, rb'r(#+)".*?"\1', TEXT, rb"'(?:\\.[^'\n]*|[^'\\\n])'"), go=(LINE, TEXT, SIGN, rb"`[^`]*`"),
             php=(LINE, rb"\#(?!\[)[^\n]*", TEXT, SIGN), dart=(LINE, LONG, rb"'{3}.*?'{3}", TEXT, SIGN))
NESTED = ("rust", "kotlin", "swift", "dart")  # there a comment may hold others


def never_closed(reading, language, root):
    """Where a comment begins that never ends, in the languages with comments between /* and */."""
    data = reading.data
    if language.id not in ASIDE or b"/*" not in data:
        return None
    nested = language.id in NESTED
    if not nested and data.rfind(b"/*") + 1 < data.rfind(b"*/"):
        return None
    aside, edge = re.compile(b"|".join([rb"(?P<open>/\*)", *ASIDE[language.id]]), re.S), re.compile(rb"/\*|\*/" if nested else rb"\*/")

    def in_text(at):
        """Whether the parser sees a text, a pattern or an address here: signs that the search above cannot tell apart."""
        node = root.descendant_for_byte_range(at, at + 1)
        if node.start_byte < at and not node.children and not node.is_error and not node.type.startswith("preproc"):
            return True
        while node is not None:
            if node.start_byte < at and any(w in node.type for w in ("comment", "string", "regex", "char", "heredoc", "text", "url", "import")):
                return True
            node = node.parent
        return False

    def after_pattern(at):
        """Where the pattern ends that this place is part of: a quote in /`/ begins no text."""
        node = root.descendant_for_byte_range(at, at + 1)
        while node is not None and node.type != "regex":
            node = node.parent
        return node.end_byte if node is not None and node.start_byte < at else None

    at = 0
    while m := aside.search(data, at):
        at = m.end()
        if language.id == "typescript" and (end := after_pattern(m.start())):
            at = end
            continue
        if m["open"] is None or language.id not in ("c", "objc", "java", "go") and in_text(m.start()):  # those four need no second opinion
            continue
        depth = 1
        while depth:
            e = edge.search(data, at)
            if e is None:
                return m.start()
            depth, at = depth + (1 if e[0] == b"/*" else -1), e.end()
    return None


def check(reading):
    """Mark what the rules left out, report what the parser could not read, and count what is explained."""
    code, trouble = set(), []
    for rows in reading.asides:
        if rows:
            between(reading, rows[0]["line"], rows[-1]["end"], rows)
    for first, last, body in reading.notes:
        if body:
            between(reading, first, last, [row(first, last, "Prepare", body)])
    for first, last, text in reading.pieces if reading.pieces is not None else pieces(reading):
        if not any(c.isalnum() for c in text) or text.lower() in BLOCK_WORDS:
            continue
        code.update(n for n in range(first, last + 1) if reading.code[n - 1].strip())
    code.update(reading.spare)
    if reading.open_comment:
        first, last = reading.open_comment
        lines = [n for n in range(first, last + 1) if reading.code[n - 1].strip()]
        code.update(lines)
        trouble.append(first)
        between(reading, first, last, [row(first, last, "Review", reading.keep(P("Not explained: this comment is never closed, so everything from here on belongs to it")))])
        for n in lines:
            reading.state[n] = 2
    if reading.pieces is None and (reading.trouble or any(root.has_error for root, _ in reading.roots)):
        lost = {n for n in dropped(reading) if not reading.state[n]}
        code |= lost
        trouble += sorted(lost)
    # Rows for lines nothing was said about, joined when they follow each other.
    left = sorted(n for n in code if not reading.state[n])
    runs = []
    for n in left:
        if runs and all(not reading.state[m] and m not in code for m in range(runs[-1][1] + 1, n)):
            runs[-1][1] = n
        else:
            runs.append([n, n])
    for first, last in runs:
        between(reading, first, last, [row(first, last, "Review", reading.keep(P("Not explained: {0}", shown(" ".join(reading.code[first - 1 : last]), 120))))])
    # A step that quotes unread code is not itself the "Not explained" mark. The lines it left doubtful still need one.
    covered = set()
    for function in reading.functions:
        for existing in function["rows"]:
            if existing["tag"] == "Review":
                covered.update(range(existing["line"], existing["end"] + 1))
    doubt = sorted(n for n in code if reading.state[n] == 2 and n not in covered)
    runs = []
    for n in doubt:
        gap = range(runs[-1][1] + 1, n) if runs else ()
        if runs and all(m not in code and m not in covered for m in gap):
            runs[-1][1] = n
        else:
            runs.append([n, n])
    for first, last in runs:
        between(reading, first, last, [row(first, last, "Review", reading.keep(P("Not explained: {0}", shown(" ".join(reading.code[first - 1 : last]), 120))))])
    if any(root.has_error for root, _ in reading.roots):
        stack = [root for root, _ in reading.roots]
        while stack:
            node = stack.pop()
            if node.start_byte in reading.fine and (node.is_missing or node.is_error):
                continue
            if node.is_error or node.is_missing:
                trouble.append(reading.span(node)[0])
            elif node.has_error:
                stack.extend(node.children)
    trouble = sorted(set(trouble) | set(reading.trouble))
    explained = sum(reading.state[n] == 1 for n in code)
    if trouble and 2 * explained < len(code):
        reading.notice(P("Most of this file could not be read as {0}. It may be something else.", reading.label))
    if trouble:
        reading.issues += [f"Line {n}: this part could not be read as {reading.label}." for n in trouble[:5]]
        if len(trouble) > 5:
            reading.issues.append(f"{len(trouble) - 5} more places could not be read.")
    return [explained, len(code)]


def words(language):
    """The language's own words, for colouring, taken from its parser."""
    found = {language.node_kind_for_id(i) for i in range(language.node_kind_count) if language.node_kind_is_visible(i) and not language.node_kind_is_named(i)}
    return sorted(w for w in found if w and w.isascii() and w.replace("_", "").isalpha() and len(w) > 1)


def analyze(data, language, name="file"):
    empty = dict(functions=[], classes=[], issues=[], inferredIncludes=[], deps=[], hash=hashlib.sha256(data).hexdigest())
    build = dict(standard=language.label, source=None, macros=[], warnings=[], view=language.view, explained=[0, 0],
                 syntax=dict(comments=list(language.comments), quotes=language.quotes, words=[]))
    rules = importlib.import_module("rules." + language.id)
    try:
        text = getattr(rules, "decode", decode)(data)  # a language may have files that are not plain text, such as compiled WebAssembly
    except ValueError as e:
        return dict(empty, code=[], build=build, issues=[str(e)])
    reading = Reading(language, text, name)
    try:
        if hasattr(rules, "parse"):  # a language without a suitable parser reads the text itself
            build["syntax"].update(rules.parse(reading))
        else:
            from tree_sitter import Parser

            grammar = grammars.load(rules.grammar(name, reading) if hasattr(rules, "grammar") else language.grammar)
            build["syntax"]["words"] = getattr(rules, "WORDS", None) or words(grammar)
            source = rules.prepare(reading, grammar) if hasattr(rules, "prepare") else reading.data
            root = Parser(grammar).parse(source).root_node
            open_ = never_closed(reading, language, root)
            if open_ is not None and len(source) == len(reading.data):  # the rest of the file is a comment, not code
                rest = bytes(source[open_:])
                root = Parser(grammar).parse(bytes(source[:open_]) + bytes(c if c in b"\r\n" else 32 for c in rest)).root_node
            reading.roots.append((root, None))
            rules.read(reading, root)
            if open_ is not None:
                first = reading.data.count(b"\n", 0, open_) + 1
                reading.open_comment = first, max(n for n, s in enumerate(reading.code, 1) if s.strip())
        build["explained"] = check(reading)
        build["faults"] = reading.faults
        # In the order of the file; the code outside every function comes first. links.js connects the calls.
        reading.functions.sort(key=lambda f: (not f["usr"].endswith(":top") if language.view != "sections" else not (f["usr"] is None and f["end"] == len(reading.code) and f["line"] == 1), f["line"]))
    except (grammars.Missing, ModuleNotFoundError):
        return dict(empty, code=reading.code, build=build, issues=[f"The parser for {language.label} is missing. Install PlainSight again."])
    except RecursionError:
        return dict(empty, code=reading.code, build=build, issues=["This file is nested too deeply to be explained."])
    return dict(empty, code=reading.code, build=build, functions=reading.functions, classes=reading.classes, issues=reading.issues, said=reading.said)


def main():
    file = Path(sys.argv[1])
    root = Path(sys.argv[2]) if len(sys.argv) > 2 else file.parent
    data = file.read_bytes()
    language = filetypes.language_of_file(file)
    if not language or language.reader != "code":
        sys.exit("PlainSight cannot tell which language this file is in.")
    try:
        name = file.resolve().relative_to(root.resolve()).with_suffix("").as_posix()
    except ValueError:
        name = file.stem
    print(json.dumps(analyze(data, language, name)))


if __name__ == "__main__":
    limit_memory()
    # Deeply nested code needs a deep stack (Windows allows less than 256 MB). Beyond it the file is reported, not crashed on.
    sys.setrecursionlimit(12000)
    threading.stack_size(128 * 1024 * 1024)
    failed = []

    def run():
        try:
            main()
        except SystemExit as e:
            failed.append(str(e))
        except BaseException:
            import traceback

            failed.append(traceback.format_exc())

    reader = threading.Thread(target=run)
    reader.start()
    reader.join()
    if failed:
        sys.exit(failed[0])
