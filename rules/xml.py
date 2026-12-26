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
"""XML and what is written in it: data, documents, and the kinds whose words a standard fixes (schemas, XSLT, SVG,
property lists, Maven, Android, news feeds). The file is read here, not by a parser: a damaged file still has every
good part explained, at the right line, and nothing from outside the file is ever fetched."""
import codecs, re
from bisect import bisect_right
from analyze_code import Steps
from phrases import BINARY, P, code, few, listed, one_line, q

XSD = "http://www.w3.org/2001/XMLSchema"
XSL = "http://www.w3.org/1999/XSL/Transform"
SVG = "http://www.w3.org/2000/svg"
XINCLUDE = "http://www.w3.org/2001/XInclude"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
ATOM = "http://www.w3.org/2005/Atom"
POM = "http://maven.apache.org/POM/4.0.0"
ANDROID = "http://schemas.android.com/apk/res/android"

NAME = r"(?![\d.\-])[^\s<>/=\"'&;!?#%()\[\]{},]+"
START = re.compile("<(" + NAME + ")")
ATTRIBUTE = re.compile(r"\s+(" + NAME + r")\s*=\s*(\"[^<\"]*\"|'[^<']*')")
CLOSE = re.compile(r"\s*(/?)>")
END = re.compile("</(" + NAME + r")\s*>")
REFERENCE = re.compile(r"&(#x[0-9a-fA-F]+|#\d+|" + NAME + ");")
BARE_AMP = re.compile(r"&(?!(?:#x[0-9a-fA-F]+|#\d+|" + NAME + ");)")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
QUOTED = r"(?:\"[^\"]*\"|'[^']*')"
DECLARATION = re.compile(r"(?:[^>\"'<]|" + QUOTED + r")*>")
EXTERNAL = re.compile(r"\s*(?:SYSTEM\s+(" + QUOTED + r")|PUBLIC\s+(" + QUOTED + r")(?:\s+(" + QUOTED + r"))?)")
PREDEFINED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
MOST = 500  # sections at most; in larger files neighbors share one
NOT_TEXT = "This is not a text file, so it cannot be read as source code."
WRONG_ENCODING = "This file says it is written in another text encoding than it is, so it cannot be read."


def decode(data):
    """The text of the file in the encoding it names itself."""
    if data[:6] == b"bplist":
        raise ValueError(NOT_TEXT)
    mark = {b"\xff\xfe": "utf-16", b"\xfe\xff": "utf-16"}.get(data[:2])
    wide = {b"<\0": "utf-16-le", b"\0<": "utf-16-be"}.get(data[:2])
    named = re.match(rb"(?:\xef\xbb\xbf)?<\?xml[^>]*?\sencoding\s*=\s*[\"']([\w.:-]+)", data[:300])
    try:
        if mark or wide:
            text = data.decode(mark or wide)
        elif data[:3] == b"\xef\xbb\xbf":
            text = data.decode("utf-8-sig")
        elif named:
            name = codecs.lookup(named[1].decode()).name
            if name.startswith(("utf-16", "utf-32")):
                raise ValueError(WRONG_ENCODING)
            text = data.decode(name)
        else:
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = data.decode("cp1252", "replace")
    except (LookupError, UnicodeError):
        raise ValueError(NOT_TEXT if b"\0" in data else WRONG_ENCODING)
    if "\0" in text:
        raise ValueError(NOT_TEXT)
    return text.replace("\r\n", "\n").replace("\r", "\n")


class Node:
    """An element, or (with a `kind`) a text, an instruction, a declaration or a part that could not be read."""
    __slots__ = ("kind", "name", "local", "ns", "scope", "attrs", "kids", "first", "tag", "last", "value", "key", "raw")

    def __init__(self, kind, first, last, value=None, name="", raw=""):
        self.kind, self.first, self.last, self.value, self.name, self.raw = kind, first, last, value, name, raw
        self.tag, self.attrs, self.kids, self.key, self.ns, self.scope, self.local = last, [], [], None, "", {}, name.rpartition(":")[2]

    def get(self, name):
        return next((v for k, v, _ in self.attrs if k == name), None)

    def elements(self):
        return [c for c in self.kids if not c.kind]


# ---------------------------------------------------------------- Reading the file
class Document:
    def __init__(self, reading):
        self.r = reading
        self.s = "\n".join(reading.code)
        self.breaks = [m.start() for m in re.finditer("\n", self.s)]
        self.top = Node("", 1, len(reading.code))
        self.pieces = []  # (first line, last line, text) of everything that is not a comment
        self.entities, self.ids, self.external = {}, {}, False

    def line(self, at):
        return bisect_right(self.breaks, at - 1) + 1

    def node(self, kind, a, b, value=None, name=""):
        """A part from position a to b; blank space at its ends does not count."""
        raw = self.s[a:b]
        a += len(raw) - len(raw.lstrip())
        b -= len(raw) - len(raw.rstrip())
        n = Node(kind, self.line(a), self.line(max(a, b - 1)), value, name, self.s[a:b])
        self.pieces.append((n.first, n.last, n.raw))
        return n

    def bad(self, into, a, b):
        n = self.node("bad", a, b)
        into.kids.append(n)
        self.r.trouble.append(n.first)
        return n

    def parse(self):
        s, at, end = self.s, 0, len(self.s)
        stack, opened = [self.top], {}
        self.ends = {m[1] for m in END.finditer(s)}  # a damaged tag that is never closed opens nothing
        while at < end:
            here = stack[-1]
            if s[at] != "<":
                stop = s.find("<", at)
                stop = end if stop < 0 else stop
                if s[at:stop].strip():
                    self.text(here, at, stop, len(stack) == 1)
                at = stop
                continue
            if s.startswith("<!--", at):
                stop = s.find("-->", at + 4)
                if stop < 0:
                    self.bad(here, at, end)
                    break
                at = stop + 3
            elif s.startswith("<![CDATA[", at):
                stop = s.find("]]>", at + 9)
                if stop < 0 or len(stack) == 1:
                    stop = end if stop < 0 else stop + 3
                    self.bad(here, at, stop)
                    at = stop
                    continue
                if s[at + 9 : stop].strip():
                    here.kids.append(self.node("text", at, stop + 3, s[at + 9 : stop]))
                at = stop + 3
            elif s.startswith("<!DOCTYPE", at):
                at = self.doctype(at)
            elif s.startswith("<?", at):
                stop = s.find("?>", at + 2)
                found = re.compile(NAME).match(s, at + 2)
                if stop < 0 or not found:
                    stop = s.find("<", at + 2)
                    stop = end if stop < 0 else stop
                    self.bad(here, at, stop)
                    at = stop
                    continue
                here.kids.append(self.node("instruction", at, stop + 2, s[found.end() : stop].strip(), found[0]))
                at = stop + 2
            elif found := END.match(s, at):
                name = found[1]
                if opened.get(name):
                    while stack[-1].name != name:  # what was opened inside it was never closed
                        inner = stack.pop()
                        opened[inner.name] -= 1
                        inner.value = "open"
                        inner.last = max(inner.tag, self.line(at) - 1)
                        self.r.trouble.append(inner.first)
                    node = stack.pop()
                    opened[name] -= 1
                    node.last = self.line(at)
                    self.pieces.append((node.last, node.last, found[0]))
                else:
                    self.bad(here, at, found.end())
                at = found.end()
            elif found := START.match(s, at):
                at = self.element(found, stack, opened)
            else:
                stop = at + 1
                while stop < end and s[stop] not in "<>":
                    stop += 1
                stop += s[stop : stop + 1] == ">"
                self.bad(here, at, stop)
                at = stop
        for node in stack[1:]:
            node.value = "open"
            node.last = len(self.r.code)
            self.r.trouble.append(node.first)

    def element(self, found, stack, opened):
        s, parent, at = self.s, stack[-1], found.end()
        attrs, seen, twice = [], set(), False
        while match := ATTRIBUTE.match(s, at):
            value = match[2][1:-1]
            if BARE_AMP.search(value):
                break
            twice = twice or match[1] in seen
            seen.add(match[1])
            attrs.append((match[1], self.expand(re.sub(r"[\t\n]", " ", value)), self.line(match.start(1))))
            at = match.end()
        close = CLOSE.match(s, at)
        if close and not twice:
            stop, empty = close.end(), bool(close[1])
        else:  # something in the tag cannot be read
            stop = at
            while stop < len(s) and s[stop] not in "<>":
                stop += 1
            stop += s[stop : stop + 1] == ">"
            empty = s[stop - 2 : stop] == "/>" or s[stop - 1 : stop] != ">"
            self.bad(parent, found.start(), stop)
            if empty or found[1] not in self.ends:
                return stop
        node = self.node("", found.start(), stop, None, found[1])
        node.attrs, node.value = attrs, None if close and not twice else "broken"
        node.scope = parent.scope
        spaces = {k[6:]: v for k, v, _ in attrs if k == "xmlns" or k.startswith("xmlns:")}
        if spaces:
            node.scope = {**parent.scope, **spaces}
        prefix, colon, _ = node.name.rpartition(":")
        node.ns = node.scope.get(prefix if colon else "", "")
        parent.kids.append(node)
        if not empty:
            stack.append(node)
            opened[node.name] = opened.get(node.name, 0) + 1
        return stop

    def text(self, here, a, b, outside):
        raw = self.s[a:b]
        unknown = not self.external and any(m[1][0] != "#" and m[1] not in PREDEFINED and m[1] not in self.entities for m in REFERENCE.finditer(raw))
        if outside or here.name not in self.ends or BARE_AMP.search(raw) or unknown:
            return self.bad(here, a, b)
        here.kids.append(self.node("text", a, b, self.expand(raw)))

    def expand(self, text):
        """Character and entity marks written out. Entities that hold marks themselves stay as they are."""
        def one(m):
            name = m[1]
            if name[0] == "#":
                try:
                    found = chr(int(name[2:], 16) if name[1] == "x" else int(name[1:]))
                    return found if found.isprintable() or found in "\t\n " else m[0]
                except (ValueError, OverflowError):
                    return m[0]
            if name in PREDEFINED:
                return PREDEFINED[name]
            held = self.entities.get(name)
            return held if held is not None and len(held) <= 100 and "&" not in held and "<" not in held else m[0]

        return REFERENCE.sub(one, text) if "&" in text else text

    def doctype(self, at):
        s = self.s
        head = re.compile(r"<!DOCTYPE\s+(" + NAME + r")((?:[^\[>\"']|" + QUOTED + r")*)([\[>])").match(s, at)
        if not head:
            stop = s.find(">", at)
            stop = len(s) if stop < 0 else stop + 1
            self.bad(self.top, at, stop)
            return stop
        outer = EXTERNAL.match(head[2])
        self.external = bool(outer)
        node = self.node("doctype", at, head.end(), None, head[1])
        node.value = [(v or "")[1:-1] for v in outer.groups()] if outer else None
        if head[2].strip() and not outer:
            self.bad(self.top, at, head.end())
        else:
            self.top.kids.append(node)
        at = head.end()
        if head[3] == ">":
            return at
        step = re.compile(r"\s*(?:(<!--.*?-->)|<!(ENTITY|ELEMENT|ATTLIST|NOTATION)(?=\s)|(<\?.*?\?>)|%(" + NAME + r");|(\]\s*>))", re.S)
        while True:
            found = step.match(s, at)
            if not found:
                if not s[at:].strip():
                    self.bad(self.top, head.start(), head.end())
                    return len(s)
                stop = re.compile(r"\]\s*>|<!|\n").search(s, at + len(s[at:]) - len(s[at:].lstrip()) + 1)
                stop = stop.start() if stop else len(s)
                self.bad(self.top, at, stop)
                at = stop
                continue
            if found[5]:
                return found.end()
            at = found.end()
            if found[2]:
                body = DECLARATION.match(s, at)
                if not body:
                    stop = s.find("\n", at)
                    stop = len(s) if stop < 0 else stop
                    self.bad(self.top, found.start(2) - 2, stop)
                    at = stop
                    continue
                self.declaration(found[2], body[0][:-1].strip(), found.start(2) - 2, body.end())
                at = body.end()
            elif found[4]:
                self.external = True
                self.top.kids.append(self.node("parameter", found.start(4) - 1, at, None, found[4]))
            elif found[3]:
                self.pieces.append((self.line(found.start(3)), self.line(at), found[3]))
                self.top.kids.append(self.node("other", found.start(3), at, found[3]))

    def declaration(self, what, body, a, b):
        node = self.node(what, a, b, body)
        if what == "ENTITY":
            found = re.fullmatch(r"(%\s+)?(" + NAME + r")\s+([\s\S]+)", body)
            if found:
                outer, held = EXTERNAL.match(found[3]), re.fullmatch(QUOTED, found[3])
                if held and not found[1]:
                    self.entities.setdefault(found[2], self.expand(held[0][1:-1]))
                elif not found[1]:
                    self.entities.setdefault(found[2], None)
                node.name, node.value = found[2], (bool(found[1]), held and held[0][1:-1], outer and (outer[1] or outer[3] or "")[1:-1])
                if not held and not outer:
                    node.kind = "other"
            else:
                node.kind = "other"
        elif what == "ELEMENT":
            found = re.fullmatch(r"(" + NAME + r")\s+([\s\S]+)", body)
            node.kind, node.name, node.value = (what, found[1], " ".join(found[2].split())) if found else ("other", "", body)
        elif what == "ATTLIST":
            found = re.match(r"(" + NAME + r")", body)
            entry = re.compile(r"\s+(" + NAME + r")\s+(CDATA|IDREFS|IDREF|ID|ENTITY|ENTITIES|NMTOKENS|NMTOKEN|NOTATION\s*\([^)]*\)|\([^)]*\))\s+(#REQUIRED|#IMPLIED|(?:#FIXED\s+)?" + QUOTED + ")")
            entries, at = [], found.end() if found else 0
            while found and (one := entry.match(body, at)):
                entries.append((one[1], one[2], one[3], node.first + body.count("\n", 0, one.start(1))))
                if one[2] in ("ID", "IDREF", "IDREFS"):
                    self.ids[found[1], one[1]] = one[2]
                at = one.end()
            if not found or body[at:].strip() or not entries:
                node.kind = "other"
            else:
                node.name, node.value = found[1], entries
        else:
            node.kind = "other"
        if node.kind == "other":
            node.value = f"<!{what} {body}>"
        self.top.kids.append(node)


# ---------------------------------------------------------------- Words
XNAME = r"(?:[A-Za-z_][\w.-]*:)?[A-Za-z_][\w.-]*"


def split(text, sign):
    """Cut at a sign that stands outside brackets and quotation marks."""
    parts, depth, quote, start = [], 0, "", 0
    for i, c in enumerate(text):
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == sign and not depth:
            parts.append(text[start:i])
            start = i + 1
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
    parts.append(text[start:])
    return parts


def value(text):
    if text and not text.strip() and text.strip(" "):  # only line breaks or tabs: written out, or it reads as empty
        return q(text.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
    text = text.strip() if text.strip() else text
    if re.search(r"\\[nrt]", text):
        return P("{0} (the backslashes are ordinary characters)", q(text))
    if text in ("true", "false"):
        return P("on (true)" if text == "true" else "off (false)")
    return text if NUMBER.fullmatch(text) and len(text) <= 40 else q(text)


def shown(text):
    """A name or number as it stands; with a placeholder or a sign in it, in quotation marks."""
    return q(text) if re.search(r"[{}()=<>|]", text) else text


def exact(text):
    """Text that is written out: a short one keeps its line ends and outer spaces."""
    return q(text) if not text.strip() or len(text) <= 40 and text != " ".join(text.split()) else said(text)


def said(text):
    """Running text, in quotation marks."""
    text = one_line(text, 160)
    return "“" + text + "”" if '"' in text else '"' + text + '"'


class Said:
    """What a kind has to say about an element: its words, which settings and parts they already hold, and the rest."""
    def __init__(self, words, tag="Setting", used=(), parts=(), extras=()):
        self.words, self.tag, self.used, self.parts, self.extras = words, tag, set(used), set(map(id, parts)), list(extras)


def plain(n):
    """The text of an element that holds nothing but text."""
    if n.kind or n.value or any(c.kind != "text" for c in n.kids):
        return None
    text = "".join(c.value for c in n.kids)
    return text if n.get("xml:space") == "preserve" else " ".join(text.split()) or text  # &#10; alone is not empty


def leaf(n):
    """The plain parts of an element, by name, each only if it stands there once."""
    found = {}
    for c in n.elements():
        text = plain(c)
        found[c.local] = None if c.local in found or c.attrs or not text else (c, text)
    return {k: v for k, v in found.items() if v}


TYPES = {**dict.fromkeys("string normalizedString token".split(), "text"), **dict.fromkeys("int integer long short nonNegativeInteger positiveInteger unsignedInt unsignedLong".split(), "a whole number"),
         **dict.fromkeys("decimal float double".split(), "a number"), "boolean": "yes or no (true or false)", "date": "a date", "time": "a time of day", "dateTime": "a date and time",
         "anyURI": "an address", "ID": "an id of its own", "IDREF": "the id of another part"}
FACETS = {"pattern": "It must have the pattern {0}", "minInclusive": "It must be at least {0}", "maxInclusive": "It must be at most {0}", "minExclusive": "It must be more than {0}",
          "maxExclusive": "It must be less than {0}", "length": "Its length is exactly {0}", "minLength": "Its length is at least {0}", "maxLength": "Its length is at most {0}",
          "totalDigits": "It has at most {0} digits", "fractionDigits": "It has at most {0} digits after the point"}
VIEWS = {"TextView": "A piece of text", "Button": "A button", "EditText": "A text field", "ImageView": "A picture", "ImageButton": "A button with a picture", "CheckBox": "A box to tick", "Switch": "An on-off switch",
         "RadioButton": "A choice of which only one can be picked", "RadioGroup": "A group of choices", "ProgressBar": "A progress bar", "SeekBar": "A slider", "Spinner": "A choice list", "ScrollView": "A part that can be scrolled",
         "LinearLayout": "A box that puts its parts in a row or column", "RelativeLayout": "A box that places its parts next to each other", "FrameLayout": "A box that puts its parts on top of each other",
         "androidx.constraintlayout.widget.ConstraintLayout": "A box that ties its parts to each other", "androidx.recyclerview.widget.RecyclerView": "A long list that can be scrolled", "View": "An empty area", "include": "Another screen part"}
COMPONENTS = {"activity": "A screen of the app: {0}", "service": "A part that works in the background: {0}", "receiver": "A part that reacts to messages of the system: {0}",
              "provider": "A part that shares data: {0}", "uses-permission": "The app asks for the permission {0}", "action": "It answers the request {0}", "category": "The request is of the kind {0}"}
WORDS = sorted("version encoding xmlns DOCTYPE ENTITY ELEMENT ATTLIST CDATA".split())


class Xml:
    def __init__(self, reading, document):
        self.r, self.d = reading, document
        self.links, self.targets = [], {}  # (section, line, key) of what points somewhere; key -> section
        self.output, self.held = set(), set()  # elements inside an XSLT template that are written into the result
        self.pom, self.android = False, False
        self.at = 0  # the section being written

    # ---- Kinds ----
    def kind(self, n):
        try:
            if n.ns == XSD:
                return self.schema(n)
            if n.ns == XSL:
                return self.transform(n)
            if id(n) in self.output:
                braces = any(re.search(r"\{[^{}]+\}", v) for k, v, _ in n.attrs if not k.startswith("xmlns"))
                return Said(P("Add the element {0} to it" if id(n) in self.held else "Write the element {0} into the result", n.name), "Show", extras=[(P("the parts in braces are worked out"), n.first)] if braces else [])
            if n.ns == SVG:
                return self.drawing(n)
            if n.ns == XINCLUDE:
                return self.include(n)
            if n.ns == ATOM and n.local in ("feed", "entry") or not n.ns and n.local in ("rss", "item") and self.feed:
                return self.news(n)
            if self.pom:
                return self.maven(n)
            if self.resources:
                return self.stored_value(n)
            if self.android:
                return self.app(n)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            self.r.faults.append(f"line {n.first}, {n.name}: {type(e).__name__}: {e}")
        return None

    def include(self, n):
        if n.local == "fallback":
            return Said(P("If that file cannot be read, use what follows"), "Check")
        if n.local != "include" or n.get("href") is None:
            return None
        words = P("Put in the contents of the file {0} here", n.get("href"))
        used = ["href"]
        if n.get("parse") == "text":
            words, used = P("{0}, as plain text", words), ["href", "parse"]
        return Said(words, "Prepare", used)

    def type_name(self, n, name):
        prefix, colon, own = name.rpartition(":")
        if n.scope.get(prefix if colon else "") == XSD:
            return P(TYPES[own]) if own in TYPES else P("a value of the built-in type {0}", own)
        return P("a value of the type {0}", name)

    def times(self, n):
        low, high = n.get("minOccurs"), n.get("maxOccurs")
        if low is None and high is None:
            return []
        low, high = low or "1", high or "1"
        if high == "unbounded":
            words = P("any number of times") if low == "0" else P("at least once") if low == "1" else P("at least {0} times", low)
        elif low == high:
            words = P("exactly once") if low == "1" else P("exactly {0} times", low)
        else:
            words = P("may be left out") if (low, high) == ("0", "1") else P("from {0} to {1} times", low, high)
        return [(words, n.first, ("minOccurs", "maxOccurs"))]

    def schema(self, n):
        what, get, extras, used = n.local, n.get, [], []

        def add(key, words, *values):
            if get(key) is not None:
                extras.append((P(words, *(values or [get(key)])), n.first))
                used.append(key)

        if what == "schema":
            words = P("This file describes the shape other files must have")
            add("targetNamespace", "it describes the names of {0}")
        elif what in ("element", "attribute") and (get("name") or get("ref")):
            if get("ref"):
                words = P("The element {0}, described elsewhere" if what == "element" else "The setting {0}, described elsewhere", get("ref"))
                used.append("ref")
                self.refer(n, ("part", get("ref").rpartition(":")[2]))
            else:
                words = P("An element {0}" if what == "element" else "The setting {0}", get("name"))
                used.append("name")
            if get("type"):
                extras.append((P("holding {0}", self.type_name(n, get("type"))), n.first))
                used.append("type")
                self.refer(n, ("type", get("type").rpartition(":")[2]))
            add("default", "normally {0}", value(get("default") or ""))
            add("fixed", "always {0}", value(get("fixed") or ""))
            if get("use") in ("required", "optional", "prohibited"):
                add("use", {"required": "must be filled in", "optional": "may be left out", "prohibited": "is not allowed"}[get("use")], "")
            if get("nillable") == "true":
                add("nillable", "may be empty (null)", "")
        elif what in ("complexType", "simpleType"):
            if get("name"):
                words = P("The kind of element called {0}" if what == "complexType" else "The kind of value called {0}", get("name"))
                used.append("name")
            else:
                words = P("What it may hold" if what == "complexType" else "What its value may be")
            if get("mixed") == "true":
                add("mixed", "text may stand between the parts", "")
        elif what in ("sequence", "choice", "all"):
            words = P({"sequence": "These, in this order", "choice": "One of these", "all": "All of these, in any order"}[what])
        elif what in ("restriction", "extension") and get("base"):
            base = self.type_name(n, get("base"))
            if base.key == "a value of the type {0}":
                base = P("the type {0}", get("base"))
            words = P("Everything of {0}, and in addition", base) if what == "extension" else P("Based on {0}, with these limits", base) if n.elements() else P("The same as {0}", base)
            used.append("base")
            self.refer(n, ("type", get("base").rpartition(":")[2]))
        elif what in ("complexContent", "simpleContent"):
            words = P("Built on another kind" if what == "complexContent" else "A value with settings of its own")
        elif what == "enumeration" and get("value") is not None:
            words = P("It may be {0}", value(get("value")))
            used.append("value")
        elif what in FACETS and get("value") is not None:
            words = P(FACETS[what], q(get("value")) if what == "pattern" else value(get("value")))
            used.append("value")
        elif what == "annotation":
            words = P("A note for people")
        elif what == "documentation" and plain(n) is not None:
            words = P("A note for people: {0}", said(plain(n)))
            return Said(words, "Show", used, n.kids)
        elif what == "import":
            words = P("Use the descriptions of {0}", get("namespace") or P("another file"))
            used.append("namespace")
            add("schemaLocation", "from the file {0}")
        elif what == "include" and get("schemaLocation"):
            words = P("Also use the descriptions in {0}", get("schemaLocation"))
            used.append("schemaLocation")
        elif what in ("group", "attributeGroup") and (get("name") or get("ref")):
            kinds = ("A set of elements called {0}", "The set of elements called {0}") if what == "group" else ("A set of settings called {0}", "The set of settings called {0}")
            words = P(kinds[0 if get("name") else 1], get("name") or get("ref"))
            used.append("name" if get("name") else "ref")
            if get("ref"):
                self.refer(n, ("group", get("ref").rpartition(":")[2]))
        elif what in ("any", "anyAttribute"):
            words = P("Any element" if what == "any" else "Any setting")
        else:
            return None
        for words_, line, keys in self.times(n):
            extras.append((words_, line))
            used += keys
        return Said(words, "Setting", used, extras=extras)

    def path(self, text):
        """What `select` and `test` point at, seen from the current part: the simple ones in words, the others quoted."""
        text = text.strip()
        words = {".": "the current part", "..": "the part around the current one", "/": "the whole document", "*": "every element directly inside the current part",
                 "@*": "every setting of the current part", "node()": "everything directly inside the current part", "text()": "the text directly inside the current part"}
        if text in words:
            return P(words[text])
        if re.fullmatch(r"'[^']*'|\"[^\"]*\"", text):
            return q(text[1:-1])
        if NUMBER.fullmatch(text):
            return text
        if re.fullmatch(r"@" + XNAME, text):
            return P("the setting {0}", text[1:])
        if re.fullmatch(r"\$[A-Za-z_][\w.-]*", text):
            return P("the value {0}", text[1:])
        if re.fullmatch(XNAME, text):
            return P("the part {0}", text)
        both = [t.strip() for t in split(text, "|")]
        step = r"(?:@?" + XNAME + r"|\*|@\*|node\(\)|text\(\))"
        if len(both) > 1 and all(re.fullmatch(step, t) for t in both):
            return listed([self.path(t) for t in both])
        steps = text.split("/")
        if len(steps) > 1 and all(re.fullmatch(step, t) for t in steps):
            found = self.path(steps[0])
            for t in steps[1:]:
                found = P("{1} of {0}", found, self.path(t)) if t.startswith("@") else P("{0} directly inside {1}", self.path(t), found)
            return found
        return code(text)

    def pattern(self, text):
        """What `match` describes: which parts the rule is for, wherever they stand."""
        choices = [self.chain(t.strip()) for t in split(text.strip(), "|")]
        if None in choices:
            return code(text.strip())
        if len(choices) == 1:
            return choices[0][0]
        found = None
        for words, limited in choices:
            words = P("({0})", words) if limited or words.key in ("{0} directly inside {1}", "{0} inside {1}", "{1} of {0}") else words
            found = words if found is None else P("{0} or {1}", found, words)
        return found

    def chain(self, text):
        """One pattern: its words and whether they end in a condition. None if it has a form not put into words."""
        parts = split(text, "/")
        top = len(parts) > 1 and parts[0] == ""
        if top:
            parts = parts[1:]
            if parts == [""]:
                return P("the whole document"), False
            if parts[0] == "":  # //a is any a
                top, parts = False, parts[1:]
        found, limited, inside = None, False, "{0} directly inside {1}"
        for part in parts:
            if part == "":
                if inside == "{0} inside {1}" or found is None:
                    return None
                inside = "{0} inside {1}"
                continue
            step = self.step_of(part.strip())
            if step is None:
                return None
            words, condition = step
            if found is None:
                found = P("{0} at the top of the document", words) if top else words
            else:
                how = "{1} of {0}" if part.strip().startswith("@") and inside == "{0} directly inside {1}" else inside
                left, right = P("({0})", words) if condition else words, P("({0})", found) if limited else found
                found = P(how, right, left) if how == "{1} of {0}" else P(how, left, right)
            limited, inside = condition, "{0} directly inside {1}"
        return None if found is None or inside == "{0} inside {1}" else (found, limited)

    def step_of(self, text):
        found = re.match(r"((?:node|text|comment|processing-instruction)\(\)|@?(?:" + XNAME + r":)?\*|@?" + XNAME + r")", text)
        if not found:
            return None
        name, rest = found[1], text[found.end():].strip()
        kinds = {"*": "any element", "@*": "any setting", "node()": "any element, text, comment or instruction", "text()": "any text", "comment()": "any comment",
                 "processing-instruction()": "any instruction for programs"}
        if name in kinds:
            words = P(kinds[name])
        elif name.endswith("*"):
            words = P("any setting whose name starts with {0}" if name[0] == "@" else "any element whose name starts with {0}", name.lstrip("@")[:-1])
        else:
            words = P("any setting called {0}", name[1:]) if name[0] == "@" else P("an element called {0}", name)
        conditions = []
        while rest:
            if rest[0] != "[":
                return None
            pieces = split(rest[1:], "]")
            if len(pieces) < 2:
                return None
            conditions.append(pieces[0].strip())
            rest = rest[len(pieces[0]) + 2:].strip()
        for c in conditions:
            if NUMBER.fullmatch(c):
                words = P("{0}, only if it is number {1} of those beside it", words, c)
                continue
            told = self.test(c)
            if told.__class__ is str:  # quoted as it stands
                told = P("this is true: {0}", told)
            words = P("{0}, only if {1}", words, told)
        return words, bool(conditions)

    def test(self, text):
        one = r"('[^']*'|\"[^\"]*\"|-?\d+(?:\.\d+)?|[@$]?[A-Za-z_][\w.:-]*|\.)"
        found = re.fullmatch(one + r"\s*(!?=)\s*" + one, text.strip())
        if found:
            return P(BINARY["==" if found[2] == "=" else "!="], self.path(found[1]), self.path(found[3]))
        if re.fullmatch(r"@[A-Za-z_][\w.:-]*|[A-Za-z_][\w.-]*", text.strip()):
            return P("{0} is there", self.path(text))
        return code(text)

    def transform(self, n):
        what, get, extras = n.local, n.get, []
        select = get("select")
        if what in ("stylesheet", "transform"):
            words, used, tag = P("This file tells how to turn XML into something else"), ["version"], "Setting"
            if get("version"):
                extras.append((P("written for XSLT version {0}", get("version")), n.first))
        elif what == "output":
            words, used, tag = P("The result is written as {0}", get("method")) if get("method") else P("How the result is written"), ["method"], "Setting"
        elif what == "template" and (get("match") or get("name")):
            tag, used = "Action", ["name"] if get("name") else ["match"]
            words = P("The template called {0}", get("name")) if get("name") else P("How to show {0}", self.pattern(get("match")))
            if get("name") and get("match"):
                extras.append((P("also used for {0}", self.pattern(get("match"))), n.first))
                used.append("match")
            if get("mode"):
                extras.append((P("in the mode {0}", get("mode")), n.first))
                used.append("mode")
        elif what == "apply-templates":
            tag, used = "Action", ["select", "mode"]
            words = P("Apply the matching templates to {0}", self.path(select)) if select else P("Apply the matching templates to the parts inside")
            if get("mode"):
                words = P("{0}, in the mode {1}", words, get("mode"))
        elif what == "call-template" and get("name"):
            words, used, tag = P("Run the template called {0}", get("name")), ["name"], "Action"
            self.links.append((self.at, n.first, ("template", get("name")), get("name")))
        elif what == "value-of" and select:
            words, used, tag = P("Add {0} to it" if id(n) in self.held else "Write {0} into the result", self.path(select)), ["select"], "Show"
        elif what == "copy-of" and select:
            words, used, tag = P("Add a copy of {0} to it" if id(n) in self.held else "Copy {0} into the result", self.path(select)), ["select"], "Show"
        elif what == "copy":
            words, used, tag = P("Add a copy of {0} to it", P("the current part")) if id(n) in self.held else P("Copy the current part into the result"), [], "Show"
        elif what == "for-each" and select:
            words, used, tag = P("Repeat for each of {0}", self.path(select)), ["select"], "Loop"
        elif what == "if" and get("test"):
            words, used, tag = P("Only when {0}", self.test(get("test"))), ["test"], "Check"
        elif what == "choose":
            words, used, tag = P("Choose the first case that holds"), [], "Check"
        elif what == "when" and get("test"):
            words, used, tag = P("In case {0}", self.test(get("test"))), ["test"], "Check"
        elif what == "otherwise":
            words, used, tag = P("Otherwise"), [], "Check"
        elif what in ("variable", "param", "with-param") and get("name"):
            name, used, tag = get("name"), ["name", "select"], "Prepare"
            if what == "param":
                words = P("It is given {0}", name)
                if select:
                    words = P("{0}, normally {1}", words, self.path(select))
                elif n.kids:
                    words = P("{0}, normally what follows", words)
            elif what == "with-param":
                words = P("Hand over {0} as {1}", self.path(select), name) if select else P("Hand over what follows as {0}", name) if n.kids else P("Hand over empty text as {0}", name)
            else:
                words = P("Set {0} to {1}", name, self.path(select) if select else P("what follows") if n.kids else q(""))
        elif what == "sort":
            by = self.path(select) if select else P("the current part")
            words, used, tag = P("Sorted by {0}", by), ["select"], "Prepare"
            if get("order") == "descending":
                words = P("{0}, from high to low", words)
                used.append("order")
        elif what == "text":
            text = "".join(c.value for c in n.kids if c.kind == "text")
            return Said(P("Add the text {0} to it" if id(n) in self.held else "Write the text {0} into the result", exact(text)), "Show", [], [c for c in n.kids if c.kind == "text"])
        elif what == "attribute" and get("name") and plain(n):
            return Said(P("Give the result the setting {0}: {1}", shown(get("name")), said(plain(n))), "Show", ["name"], n.kids)
        elif what == "attribute-set" and get("name"):
            words, used, tag = P("A set of settings called {0}", get("name")), ["name"], "Setting"
        elif what == "function" and get("name"):
            words, used, tag = P("The function called {0}", get("name")), ["name"], "Action"
        elif what == "sequence" and select:
            words, used, tag = P("Give back {0}", self.path(select)), ["select"], "Return"
        elif what == "message":
            words = P("Report the message {0}", self.path(select)) if select else P("Report the message {0}", said(plain(n))) if plain(n) else P("Report a message made from what follows")
            used, tag = ["select"], "Show"
            if get("terminate") == "yes":
                words = P("{0}, then stop", words)
                used.append("terminate")
            return Said(words, tag, used, n.kids if plain(n) and not select else ())
        elif what == "key" and get("name") and get("match") and get("use"):
            words = P("Build an index called {0} of {1}, looked up by {2}", get("name"), self.pattern(get("match")), self.path(get("use")))
            used, tag = ["name", "match", "use"], "Prepare"
        elif what in ("element", "attribute") and get("name"):
            words, used, tag = P("Make an element {0} in the result" if what == "element" else "Give the result the setting {0}", shown(get("name"))), ["name"], "Show"
        elif what in ("import", "include") and get("href"):
            words, used, tag = P("Use the templates in {0}" if what == "import" else "Also use the templates in {0}", get("href")), ["href"], "Prepare"
        else:
            return None
        if what in ("variable", "param", "with-param", "function") and get("as"):
            extras.append((P("of the type {0}", shown(get("as"))), n.first))
            used.append("as")
        return Said(words, tag, used, extras=extras)

    def drawing(self, n):
        what, get, extras, used = n.local, n.get, [], []

        def has(*keys):
            if all(get(k) is not None for k in keys):
                used.extend(keys)
                return [get(k) for k in keys]
            return None

        def also(words, *keys):
            found = has(*keys)
            if found:
                extras.append((P(words, *map(shown, found)), n.first))

        if what == "svg":
            words = P("A drawing")
            also("{0} wide", "width")
            also("{0} tall", "height")
            box = (get("viewBox") or "").replace(",", " ").split()
            if len(box) == 4:
                used.append("viewBox")
                extras.append((P("it shows the area from {0}, {1} that is {2} wide and {3} tall", *box), n.first))
        elif what == "rect":
            size = has("width", "height")
            words = P("A rectangle {0} wide and {1} tall", *size) if size else P("A rectangle")
            also("its corner at {0}, {1}", "x", "y")
            also("with corners rounded by {0}", "rx")
        elif what == "circle":
            radius = has("r")
            words = P("A circle with radius {0}", *radius) if radius else P("A circle")
            also("around {0}, {1}", "cx", "cy")
        elif what == "ellipse":
            words = P("An oval")
            also("around {0}, {1}", "cx", "cy")
            also("reaching {0} sideways and {1} up and down", "rx", "ry")
        elif what == "line":
            ends = has("x1", "y1", "x2", "y2")
            words = P("A line from {0}, {1} to {2}, {3}", *ends) if ends else P("A line")
        elif what in ("polyline", "polygon"):
            words = P("A line through the points {0}" if what == "polyline" else "A closed shape through the points {0}", q(get("points") or ""))
            used.append("points")
        elif what == "path":
            words = P("A shape drawn along the path {0}", q(get("d") or ""))
            used.append("d")
        elif what == "text" and n.elements():
            words = P("Text made of several pieces")
            also("drawn at {0}, {1}", "x", "y")
        elif what in ("text", "tspan") and plain(n) is not None:
            words = P("The text {0}", said(plain(n)))
            also("drawn at {0}, {1}", "x", "y")
        elif what == "pattern":
            words = P("A repeating pattern")
            also("{0} wide", "width")
            also("{0} tall", "height")
        elif what == "g":
            words = P("A group of shapes")
        elif what == "defs":
            words = P("Parts kept for use elsewhere")
        elif what == "use":
            to = get("href") or get("xlink:href")
            if not to:
                return None
            words = P("Draw a copy of the part {0}", to.lstrip("#") if to.startswith("#") else to)
            used += ["href" if get("href") else "xlink:href"]
            also("moved to {0}, {1}", "x", "y")
        elif what in ("linearGradient", "radialGradient"):
            words = P("A smooth change of color along a line" if what == "linearGradient" else "A smooth change of color around a point")
        elif what == "stop" and get("offset") is not None:
            words = P("At {0}, the color {1}", get("offset"), get("stop-color")) if get("stop-color") is not None else P("At {0}", get("offset"))
            used += ["offset", "stop-color"]
        elif what in ("title", "desc") and plain(n) is not None:
            words = P("The title of the drawing is {0}" if what == "title" else "The drawing is described as {0}", said(plain(n)))
        else:
            return None
        found = has("id")
        if found:
            extras.append((P("called {0}", *found), n.first))
        if get("fill") == "none":
            used.append("fill")
            extras.append((P("not filled"), n.first))
        else:
            also("filled with {0}", "fill")
        also("with a line in {0}", "stroke")
        also("the line {0} thick", "stroke-width")
        return Said(words, "Show", used, n.kids if what in ("text", "tspan", "title", "desc") and not n.elements() else (), extras)

    def news(self, n):
        if n.local == "rss":
            return Said(P("This is a news feed (RSS version {0})", n.get("version") or "?"), used=["version"])
        if n.local == "feed":
            return Said(P("This is a news feed (Atom)"))
        return Said(P("A news item"))

    def maven(self, n):
        parts = leaf(n)

        def package():
            used = [parts[k][0] for k in ("groupId", "artifactId") if k in parts]
            return ":".join(parts[k][1] for k in ("groupId", "artifactId") if k in parts), used

        if n.local == "project":
            return Said(P("The description of a project that Maven builds"))
        if n.local == "modelVersion" and plain(n):
            return Said(P("The description format is version {0}", plain(n)), parts=n.kids)
        if n.local == "module" and plain(n):
            return Said(P("It also builds the module {0}", plain(n)), parts=n.kids)
        if n.local not in ("dependency", "plugin", "parent", "exclusion", "extension") or "artifactId" not in parts:
            return None
        name, used = package()
        words = P({"dependency": "Needs the package {0}", "plugin": "Use the build plugin {0}", "parent": "It takes over settings from the project {0}",
                   "exclusion": "Leave out the package {0}", "extension": "Add to Maven the extension {0}"}[n.local], shown(name))
        extras = []
        for key, told in (("version", "version {0}"), ("classifier", "the variant {0}"), ("type", "of the file type {0}")):
            if key in parts:
                extras.append((P(told, shown(parts[key][1])), n.first))
                used.append(parts[key][0])
        if "scope" in parts:
            part, text = parts["scope"]
            told = {"test": "only for tests", "provided": "already there where it runs", "runtime": "only needed while it runs", "compile": "needed to build and run it"}
            extras.append((P(told[text]) if text in told else P("in the scope {0}", shown(text)), n.first))
            used.append(part)
        if "optional" in parts and parts["optional"][1] == "true":
            extras.append((P("not passed on to those who use this project"), n.first))
            used.append(parts["optional"][0])
        return Said(words, "Prepare", parts=used, extras=extras)

    def stored(self, text):
        """An Android value, with the names of what is stored elsewhere."""
        if text in ("match_parent", "fill_parent"):
            return P("as large as the part around it")
        if text == "wrap_content":
            return P("as large as what it holds")
        found = re.fullmatch(r"@\+?(?:android:)?(\w+)/([\w.]+)", text)
        if found:
            return P("the stored {0} called {1}", found[1], found[2])
        return value(text)

    def stored_value(self, n):
        """What an Android app keeps under a name: texts, colors, sizes and lists of them."""
        name, text = n.get("name"), plain(n)
        if n.name == "resources":
            return Said(P("Values the Android app keeps under names"))
        if name is None:
            return None
        if n.name in ("string", "color", "dimen", "integer", "bool") and text is not None:
            words = P("The stored {0} called {1} is {2}", n.name, name, self.stored(text) if text else q(""))
            used = ["name"]
            if n.get("translatable") == "false":
                words = P("{0}, not to be translated", words)
                used.append("translatable")
            return Said(words, used=used, parts=n.kids)
        if n.name in ("string-array", "integer-array"):
            return Said(P("The stored list called {0}", name), used=["name"])
        return None

    def app(self, n):
        extras, used, name = [], [], n.get("android:name")
        if n.name in COMPONENTS and name:
            words, used = P(COMPONENTS[n.name], name), ["android:name"]
        elif n.name == "manifest":
            words = P("The description of an Android app")
        elif n.name == "application":
            words = P("The app itself")
        elif n.name == "intent-filter":
            words = P("The requests it answers")
        elif n.name in VIEWS:
            words = P(VIEWS[n.name])
        elif "." in n.name and not n.ns:
            words = P("A screen element {0}", n.name)
        else:
            words = None
        for key, text, line in n.attrs:
            if key.startswith("android:") and key not in used:
                short, told = key[8:], None
                if key == "android:id" and text.startswith(("@+id/", "@id/")):
                    told = P("called {0}", text.split("/", 1)[1])
                    if text.startswith("@+"):
                        self.targets.setdefault(("android", text.split("/", 1)[1]), self.at)
                elif words is not None and short in ("layout_width", "layout_height"):
                    told = P("its width is {0}" if short == "layout_width" else "its height is {0}", self.stored(text))
                elif words is not None and short == "text":
                    told = P("showing {0}", self.stored(text))
                elif text.startswith("@"):
                    told = P("{0} is {1}", short, self.stored(text))
                if told is not None:
                    extras.append((told, line))
                    used.append(key)
                if text.startswith("@id/"):
                    self.links.append((self.at, line, ("android", text[4:]), text[4:]))
        if words is None:
            if not extras:
                return None
            words = n.name
        return Said(words, "Show" if n.name in VIEWS else "Setting", used, extras=extras)

    def refer(self, n, key):
        self.links.append((self.at, n.first, key, key[1]))

    # ---- One element ----
    def name(self, n):
        return n.key if n.key is not None else n.name

    def settings(self, n, used):
        """The settings no kind has spoken of: (words, line) of each, and rows about namespaces and the like."""
        own, about = [], []
        for key, text, line in n.attrs:
            if key in used:
                continue
            space = n.scope.get(key.rpartition(":")[0])
            if key == "xmlns":
                about.append((P("Names without a prefix belong to {0}", text), line))
            elif key.startswith("xmlns:"):
                about.append((P("Names that start with {0}: belong to {1}", key[6:], text), line))
            elif space == XSI and key.endswith(":schemaLocation") and len(text.split()) % 2 == 0 and text.split():
                about += [(P("Its shape is described in {0}", place), line) for place in text.split()[1::2]]
            elif space == XSI and key.endswith(":noNamespaceSchemaLocation"):
                about.append((P("Its shape is described in {0}", text), line))
            else:
                own.append((key, q(text) if text.strip() and text != text.strip(" ") else value(text), line))  # spaces at the ends count in a setting
        return own, about

    def element(self, n, steps):
        """Adds the rows of one element and returns the parts that still have to be said."""
        said_ = self.kind(n)
        used = set(said_.used) if said_ else set()
        parts = [c for c in n.kids if not (said_ and id(c) in said_.parts)]
        for key, text, line in n.attrs:
            declared = self.d.ids.get((n.name, key)) or ("ID" if key == "xml:id" else None)
            if declared == "ID":
                self.targets.setdefault(("id", text), self.at)
            elif declared:
                self.links += [(self.at, line, ("id", one), one) for one in text.split()]
            if n.ns == SVG:
                if key == "id":
                    self.targets.setdefault(("svg", text), self.at)
                elif key.endswith("href") and text.startswith("#"):
                    self.links.append((self.at, line, ("svg", text[1:]), text[1:]))
                self.links += [(self.at, line, ("svg", m), m) for m in re.findall(r"url\(#([^)]+)\)", text)]
        if n.value:  # never closed, or its tag could not be read in full: only what is inside it is explained
            steps.unknown((n.first, n.tag))
            return parts
        nil = any(k.endswith(":nil") and v == "true" and n.scope.get(k.split(":")[0]) == XSI for k, v, _ in n.attrs)
        text = plain(n)
        inside = []
        if said_:
            words, tag, extras = said_.words, said_.tag, list(said_.extras)
            if text is not None and text and parts:
                inside, parts = parts, []
        else:
            tag, extras = "Setting", []
            elements = [c for c in parts if not c.kind]
            if n.value:
                words = self.name(n)
            elif nil and not n.kids:
                words = P("{0} is set to {1}", self.name(n), P("empty (null)"))
                used |= {k for k, _, _ in n.attrs if k.endswith(":nil")}
            elif text is not None and n.kids:
                words = P("{0} is set to {1}", self.name(n), self.read_value(n, text))
                parts = []
            elif text is not None:
                words = None
            elif not elements:
                words = self.name(n)
            elif any(c.kind == "text" for c in parts):
                count = len(elements)
                words = P("{0} holds text with {1} parts in it", self.name(n), count) if count > 1 else P("{0} holds text with one part in it", self.name(n))
                tag = "Show"
            elif len(elements) == 1 and n.local == "array":
                words = P("{0} is a list of one entry", self.name(n))
            elif len(elements) == 1:
                words = P("{0} is a group of one setting", self.name(n))
            elif len({c.name for c in elements}) == 1 or n.local == "array":
                words = P("{0} is a list of {1} entries", self.name(n), len(elements))
            else:
                words = P("{0} is a group of {1} settings", self.name(n), len(elements))
        own, about = self.settings(n, used)
        language = next((o for o in own if o[0] == "xml:lang"), None)
        kept = next((o for o in own if o[0] == "xml:space" and o[1] == q("preserve")), None)
        own = [o for o in own if o is not language and o is not kept]
        if words is None:  # nothing between its marks
            words = self.name(n) if own or language else P("{0} is there, with nothing in it", self.name(n))
        if language:
            words = P("{0}, written in the language {1}", words, n.get("xml:lang"))
        if kept:
            words = P("{0}, with its spaces and line breaks kept", words)
        long = len(extras) + len(own) > 4 or any(line != n.first for _, line in extras) or any(o[2] != n.first for o in own) or len(words) + sum(len(e) for e, _ in extras) + sum(len(o[1]) + len(o[0]) for o in own) > 260
        rows = []
        if not long:
            for extra, _ in extras:
                words = P("{0}, {1}", words, extra)
            if own:
                words = P("{0}, its {1}", words, listed([P("{0} is {1}", k, v) for k, v, _ in own]))
        else:
            rows = [(P("{0}: {1}", self.name(n), extra), line) for extra, line in extras] + [(P("Its {0} is {1}", k, v), line) for k, v, line in own]
        below = [c for c in parts]
        head = (n.tag + 1, n.tag + 1) if below or inside else None
        steps.add(tag, words, (n.first, max(n.first, n.last)), head)
        if head:
            self.r.cover(n.first, n.tag)
            if said_:
                for c in n.kids:
                    if id(c) in said_.parts:
                        self.r.cover(c.first, c.last)
            if n.last > n.tag:
                self.r.cover(n.last, n.last)
        with steps.inside():
            for told, line in sorted(rows + about, key=lambda pair: pair[1]):
                steps.add("Setting", told, (line, line))
        return below + inside

    def read_value(self, n, text):
        if n.local in ("string", "key") and self.plist:
            return q(text)
        if len(text) > 80:
            return said(text)
        return value(text)

    def other(self, n, steps):
        """Text, instructions and declarations."""
        at = (n.first, n.last)
        if n.kind == "bad":
            return steps.unknown(at)
        if n.kind == "text" and id(n) in self.output:
            return steps.add("Show", P("Add the text {0} to it" if id(n) in self.held else "Write the text {0} into the result", exact(n.value)), at)
        if n.kind == "text":
            text = n.value if n.value.strip() else ""
            return steps.add("Show", P("The text {0}", said(text)), at)
        if n.kind == "instruction":
            settings = dict((m[1], m[2][1:-1]) for m in ATTRIBUTE.finditer(" " + n.value))
            if n.name == "xml" and "version" in settings:
                words = P("This is an XML file, version {0}", settings["version"])
                if "encoding" in settings:
                    words = P("{0}. {1}", words, P("The text encoding is {0}", settings["encoding"]))
                if "standalone" in settings:
                    words = P("{0}. {1}", words, P("It needs no other file to be read" if settings["standalone"] == "yes" else "It may need other files to be read"))
            elif n.name == "xml-stylesheet" and "href" in settings:
                words = P("Use the styles in {0}", settings["href"])
            else:
                words = P("An instruction for the program that reads this, called {0}: {1}", n.name, q(" ".join(n.value.split()))) if n.value else P("An instruction for the program that reads this, called {0}", n.name)
            return steps.add("Prepare", words, at)
        if n.kind == "doctype":
            steps.add("Setting", P("This is a document of the kind {0}", n.name), at)
            system, public, address = n.value or ("", "", "")
            with steps.inside():
                if public:
                    steps.add("Setting", P("It follows the standard {0}", q(public)), at)
                if system or address:
                    steps.add("Setting", P("Its shape is described in {0}", system or address), at)
            return
        if n.kind == "parameter":
            return steps.add("Prepare", P("Put in the declarations called {0}", n.name), at)
        if n.kind == "ENTITY":
            shared, held, outer = n.value
            if held is None:
                return steps.add("Prepare", P("The short name {0} stands for the contents of the file {1}", n.name, outer or "?"), at)
            return steps.add("Prepare", P("Inside these declarations, the short name {0} stands for {1}" if shared else "The short name {0} stands for {1}", n.name, q(held)), at)
        if n.kind == "ELEMENT":
            if n.value in ("EMPTY", "ANY"):
                words = P("{0} holds nothing" if n.value == "EMPTY" else "{0} may hold anything", n.name)
            elif re.sub(r"\s", "", n.value) in ("(#PCDATA)", "(#PCDATA)*"):
                words = P("{0} holds only text", n.name)
            else:
                words = P("{0} may hold: {1}", n.name, code(n.value, 160))
            return steps.add("Setting", words, at)
        if n.kind == "ATTLIST":
            for name, kind, rule, line in n.value:
                words = P("{0} may have the setting {1}", n.name, name)
                told = {"ID": "an id of its own", "IDREF": "the id of another part", "IDREFS": "the ids of other parts", "NMTOKEN": "written as one word", "NMTOKENS": "written as separate words"}.get(kind)
                if told:
                    words = P("{0}, {1}", words, P(told))
                elif kind.startswith("("):
                    words = P("{0}, one of {1}", words, few([q(k.strip()) for k in kind.strip("()").split("|")], 8))
                elif kind != "CDATA":
                    words = P("{0}, of the kind {1}", words, code(kind))
                if rule == "#REQUIRED":
                    words = P("{0}, {1}", words, P("must be filled in"))
                elif rule.startswith("#FIXED"):
                    words = P("{0}, always {1}", words, value(rule.split(None, 1)[1][1:-1]))
                elif rule != "#IMPLIED":
                    words = P("{0}, normally {1}", words, value(rule[1:-1]))
                steps.add("Setting", words, (line, max(line, n.first)))
            return self.r.cover(*at)
        return steps.add("Setting", P("A declaration about the shape of the file: {0}", code(n.value, 120)), at)

    def written(self, n):
        if id(n) in self.held or n.ns == XSL and n.local in ("message", "variable", "param", "with-param", "attribute", "comment", "processing-instruction"):
            self.held.update(map(id, n.kids))
        """What stands in an XSLT template is written into the result, except what XSLT itself understands."""
        if n.ns == XSL and n.local == "template" or id(n) in self.output:
            self.output.update(map(id, n.kids))

    def walk(self, nodes, steps):
        """Every part and what is in it, in the order of the file, without recursion: files may be very deep."""
        stack = [(n, 0) for n in reversed(nodes)]
        while stack:
            n, depth = stack.pop()
            steps.depth = depth
            if n.kind:
                self.other(n, steps)
                continue
            self.written(n)
            stack.extend((c, depth + 1) for c in reversed(self.element(n, steps)))
        steps.depth = 0

    # ---- The file as a whole ----
    def pair(self, root):
        """In a property list a key names the value behind it."""
        stack = [root]
        while stack:
            n = stack.pop()
            if n.name == "dict":
                kids, key = [], None
                for c in n.kids:
                    if c.name == "key" and not c.kind and key is None and plain(c):
                        key = c
                        continue
                    if key is not None and not c.kind:
                        c.key, c.first = plain(key), key.first
                        key = None
                    kids.append(c)
                if key is not None:
                    kids.append(key)
                n.kids = kids
            elif n.name == "array":
                for i, c in enumerate(n.elements(), 1):
                    c.key = P("entry {0}", i)
            stack.extend(n.elements())

    def property_value(self, n):
        """A value of a property list, in words."""
        text = plain(n)
        if n.name in ("true", "false"):
            return Said(P("{0} is set to {1}", self.name(n), P("on (true)" if n.name == "true" else "off (false)")))
        if text is None or n.name not in ("string", "integer", "real", "date", "data"):
            return None
        told = q(text) if n.name == "string" else P("the date {0}", text) if n.name == "date" else P("stored bytes, written as text") if n.name == "data" else text
        return Said(P("{0} is set to {1}", self.name(n), told), parts=n.kids)

    def recognise(self):
        root = next((c for c in self.d.top.kids if not c.kind), None)
        self.plist = self.feed = self.resources = False
        if root is None:
            return None
        self.plist = root.name == "plist" and not root.ns
        self.feed = root.name == "rss" and root.get("version") is not None
        self.pom = root.local == "project" and (root.ns == POM or not root.ns and any(c.name == "modelVersion" for c in root.elements()))
        self.resources = root.name == "resources" and not root.ns and any(c.name in ("string", "color", "dimen", "string-array", "style", "plurals") and c.get("name") for c in root.elements())
        self.android = ANDROID in root.scope.values()
        if not root.ns and root.name == "svg":
            stack = [root]
            while stack:
                n = stack.pop()
                n.ns = n.ns or SVG
                stack.extend(n.elements())
        if self.plist:
            self.pair(root)
            kind, self.kind = self.kind, lambda n: (Said(P("A list of settings for a program (property list)"), used=["version"]) if n is root else
                                                    self.property_value(n) if n.key is not None else kind(n))
        return root

    def label(self, n):
        """A short name for a part, and whether others may point to it."""
        if n.kind:
            return n.name or "text", False
        if n.ns == XSL and n.local == "template" and n.get("name"):
            return f"template {n.get('name')}", True
        given = n.get("id") or n.get("xml:id") or n.get("name") or n.get("android:id") or n.get("android:name")
        name = str(self.name(n))
        return (one_line(f"{name} {given}", 80) if given else name), bool(n.get("id") or n.get("xml:id"))

    def sections(self):
        root = self.recognise()
        top = self.d.top.kids
        if root is None:
            if top:
                steps = Steps(self.r, "file")
                self.walk(top, steps)
                self.r.section("file", 1, len(self.r.code), steps, P("what this file defines"))
            return
        at = top.index(root)
        head, after = top[:at], top[at + 1 :]
        chain, units = [root], root.kids
        while len(units) == 1 and not units[0].kind and units[0].elements():
            chain.append(units[0])
            units = units[0].kids
        groups, run = [], []
        for c in units + after:
            label, pointed = self.label(c)
            if not c.kind and (c.elements() or pointed or c.ns == XSL) or c.kind == "bad":
                groups += [run] if run else []
                groups.append([c])
                run = []
            else:
                run.append(c)
                if len(run) == 40:
                    groups.append(run)
                    run = []
        groups += [run] if run else []
        size = max(1, -(-len(groups) // MOST))
        groups = [[c for g in groups[i : i + size] for c in g] for i in range(0, len(groups), size)]

        records = []
        steps = Steps(self.r, root.name)
        self.walk(head, steps)
        for depth, n in enumerate(chain):
            steps.depth = depth
            self.written(n)
            self.element(n, steps)
        steps.depth = 0
        first_row = next((r for r in steps.rows if r["line"] >= root.first), None)
        last = max([r["line"] for r in steps.rows] + [chain[-1].tag, 1])
        about = P("the outermost part, {0}", first_row["body"] if first_row is None else root.name)
        records.append(self.r.section(root.name, 1, last, steps, about))

        for group in groups:
            self.at = len(records)
            steps = Steps(self.r, "")
            self.walk(group, steps)
            label = self.label(group[0])[0]
            first, end = group[0].first, max(c.last for c in group)
            about = P("{0} parts that follow each other", len(group)) if len(group) > 1 else P("one part of {0}", chain[-1].name)
            name = label if len(group) == 1 else P("{0} and {1} more", label, len(group) - 1)
            record = self.r.section(name, first, max(first, end), steps, about)
            records.append(record)
            for c in group:
                self.declare(c, record)
        self.at = 0
        for c in chain[1:]:
            self.declare(c, records[0])
        self.connect(records)

    def declare(self, n, record):
        """What may be pointed to by name. The kinds of a schema also show their parts in the class view."""
        if not n.kind and n.ns == XSL and n.local == "template":
            if n.get("name"):
                self.targets[("template", n.get("name"))] = self.at
            if n.get("match") == "/":
                record["start"] = True
        if n.kind or n.ns != XSD or not n.get("name"):
            return
        name = n.get("name")
        key = {"complexType": "type", "simpleType": "type", "group": "group", "attributeGroup": "group", "element": "part", "attribute": "part"}.get(n.local)
        if key:
            self.targets.setdefault((key, name), self.at)
        if n.local == "complexType":
            fields, bases, stack = [], [], list(reversed(n.elements()))
            while stack:
                c = stack.pop()
                if c.ns == XSD and c.local in ("element", "attribute") and c.get("name"):
                    fields.append((c.get("name"), c.get("type"), (c.first, c.first)))
                    continue
                if c.ns == XSD and c.local in ("extension", "restriction") and c.get("base"):
                    bases.append(c.get("base").rpartition(":")[2])
                stack.extend(reversed(c.elements()))
            self.r.type(name, (n.first, n.last), fields, bases=bases)

    def connect(self, records):
        """What points to another part of the file, as a link between the sections."""
        used = {}
        for at, line, key, shown in self.links:
            to = self.targets.get(key)
            outer = key[0] == "template" and to is None
            if to == at or to is None and not outer:
                continue
            if to is not None:
                target = records[to]
                if target["usr"] is None:
                    used[target["name"]] = used.get(target["name"], 0) + 1
                    target["usr"] = self.r.usr(target["name"])
                wanted = target["name"]
            else:
                wanted = f"template {shown}"
            call = dict(name=shown, line=line, usr=None, wanted=[wanted], args=0)
            if not outer:
                call["near"] = True
            if call not in records[at]["calls"]:
                records[at]["calls"].append(call)


def parse(reading):
    document = Document(reading)
    document.parse()
    reading.pieces = document.pieces
    Xml(reading, document).sections()
    return dict(words=WORDS)
