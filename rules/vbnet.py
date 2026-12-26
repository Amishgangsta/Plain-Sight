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
"""Visual Basic .NET: everyday steps, read from the text itself.

The bundled parser misreads common VB without saying so (Not x Is Nothing, New With, Yield, Declare, End, operator order),
so this file reads the language itself: words, then statements and values in the order VB works them out. A statement it
cannot read completely is not guessed at."""
import re
from analyze_code import Steps
from phrases import BINARY, CALLS, P, Act, Phrase, THIS, as_step, assign, binary, call, closed, fitted, grouped, item, listed, member, new, one_line, q, set_to, unary, whether, marked, marked_kind
from rules.common import NAMING, YES_OR_NO

# ---------------------------------------------------------------- words
SPACE = r"[ \t\f\v\xa0\u3000\ufeff]"
TOKEN = re.compile(rf"""
    (?P<ws>{SPACE}+)
  | (?P<cont>(?<=[ \t])_{SPACE}*(?:['‘’][^\n]*)?(?:\n|\Z))
  | (?P<comment>['‘’][^\n]*)
  | (?P<nl>\n)
  | (?P<interp>\$")
  | (?P<str>["“”](?:[^"“”]|["“”]["“”])*["“”][cC]?(?!\w))
  | (?P<date>\#{SPACE}*\d[^\#\n]*\#)
  | (?P<num>(?:&[Hh][0-9A-Fa-f_]+|&[Oo][0-7_]+|&[Bb][01_]+|(?:\d[\d_]*(?:\.\d[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d+)?)(?:[Uu][SsIiLl]|[SsIiLlDdFfRr](?!\w)|[%@!\#]|&(?![\w&"]))?)
  | (?P<id>\[[^\W\d]\w*\]|[^\W\d]\w*(?:[$%@\#](?![\w"]))?)
  | (?P<op><<=|>>=|<>|<=|>=|:=|\+=|-=|\*=|/=|\\=|&=|\^=|<<|>>|\?\.|\?\(|\?!|[-+*/\\^&=<>(){{}}.,:!?\#])
  | (?P<bad>.)
""", re.X)
# Words that cannot be the name of a thing where a value is expected.
RESERVED = set("""and andalso as byref byval case catch class const continue declare default dim do each else elseif end enum erase
    error exit finally for friend goto handles if implements imports in inherits interface is isnot let lib like loop mod module
    namespace next not on option optional or orelse overloads overridable overrides paramarray partial private property protected
    public raiseevent readonly redim resume return select shadows shared static step stop structure sub synclock then throw to
    try until using when while with withevents writeonly xor addhandler removehandler""".split())
MODIFIERS = set("""public private protected friend shared static shadows overloads overrides overridable notoverridable mustoverride
    mustinherit notinheritable readonly writeonly default withevents widening narrowing partial async iterator custom dim const""".split())
DECLARES = ("sub", "function", "class", "structure", "module", "interface", "enum", "property", "event", "delegate", "operator", "declare")
BLOCK_KINDS = ("class", "structure", "module", "interface", "enum", "namespace")
WORDS = """AddHandler AddressOf Alias And AndAlso As Async Await Boolean ByRef Byte ByVal Call Case Catch CBool CByte CChar CDate CDbl CDec Char CInt Class CLng CObj Const Continue
    CSByte CShort CSng CStr CType CUInt CULng CUShort Date Decimal Declare Default Delegate Dim DirectCast Do Double Each Else ElseIf End Enum Erase Error Event Exit False Finally
    For Friend Function Get GetType Global GoTo Handles If Implements Imports In Inherits Integer Interface Is IsNot Iterator Let Lib Like Long Loop Me Mod Module MustInherit
    MustOverride MyBase MyClass Namespace NameOf Narrowing New Next Not Nothing NotInheritable NotOverridable Object Of On Operator Option Optional Or OrElse Overloads
    Overridable Overrides ParamArray Partial Private Property Protected Public RaiseEvent ReadOnly ReDim RemoveHandler Resume Return SByte Select Set Shadows Shared Short
    Single Static Step Stop String Structure Sub SyncLock Then Throw To True Try TryCast TypeOf UInteger ULong UShort Using Variant Wend When Widening With WithEvents
    WriteOnly Xor Yield""".split()
DEEPEST = 150  # blocks or brackets inside each other; beyond this the file is reported as nested too deeply


# The choices for MsgBox, Dir and StrConv that come with the language and can be put together with Or.
VB_FLAGS = {"vb" + w for w in """okonly okcancel abortretryignore yesnocancel yesno retrycancel critical question exclamation information defaultbutton1 defaultbutton2
    defaultbutton3 applicationmodal systemmodal msgboxhelp msgboxright msgboxrtlreading msgboxsetforeground normal readonly hidden system volume directory archive
    uppercase lowercase propercase wide narrow katakana hiragana simplifiedchinese traditionalchinese linguisticcasing""".split()}


class Tok:
    __slots__ = ("kind", "text", "low", "line", "last", "start", "end")

    def __init__(self, kind, text, line, start):
        self.kind, self.text, self.low = kind, text, text.lower()
        self.line = self.last = line
        self.start, self.end = start, start + len(text)


def interpolated(text, at):
    """The end of $"…" that starts at `at`, and its parts: plain text, or (code, width, format, code starts at)."""
    i, parts, plain = at + 2, [], []
    while i < len(text):
        c = text[i]
        if c in '"“”':
            if text[i + 1 : i + 2] in ('"', "“", "”"):
                plain.append(c)
                i += 2
                continue
            if plain:
                parts.append("".join(plain))
            return i + 1, parts
        if c in "{}" and text[i + 1 : i + 2] == c:
            plain.append(c)
            i += 2
            continue
        if c == "}":
            return None
        if c != "{":
            plain.append(c)
            i += 1
            continue
        if plain:
            parts.append("".join(plain))
            plain = []
        start, depth, marks = i + 1, 0, {}
        i += 1
        while i < len(text):
            c = text[i]
            if c == '"' and ":" not in marks:
                end = text.find('"', i + 1)
                i = len(text) if end < 0 else end
            elif c in "([{" and ":" not in marks:
                depth += 1
            elif c in ")]" and ":" not in marks:
                depth -= 1
            elif c == "}":
                if not depth or ":" in marks:
                    break
                depth -= 1
            elif c in ",:" and not depth and ":" not in marks:
                marks[c] = i
            i += 1
        if i >= len(text):
            return None
        colon, comma = marks.get(":"), marks.get(",")
        code_end = comma if comma is not None else colon if colon is not None else i
        width = text[comma + 1 : colon if colon is not None else i].strip() if comma is not None else None
        parts.append((text[start:code_end], width, text[colon + 1 : i] if colon is not None else None, start))
        i += 1
    return None


XML_PART = re.compile(r"""<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|(<%)|(%>)|<(/?)[^\s<>/!?%]*(?:[^<>"'/]|"[^"]*"|'[^']*'|<%.*?%>|/(?!>))*(/?)>""", re.S)


def xml_end(text, at):
    """Where the XML written at `at` ends, or None."""
    depth, inside, i = 0, 0, at
    while True:
        m = XML_PART.search(text, i)
        if not m:
            return None
        if m[1]:
            inside += 1  # code written into the XML, which may hold XML of its own
        elif m[2]:
            inside -= 1
        elif m[3] is not None and not inside:
            depth += -1 if m[3] else 0 if m[4] else 1
            if depth <= 0:
                return m.end()
        i = m.end()


def scan(text):
    """(tokens, comments by line). Line ends are tokens of their own; continued lines have none between them."""
    tokens, comments, i, line, previous = [], {}, 0, 1, None
    first_on_line = True
    while i < len(text):
        if first_on_line and text[i] in "# \t":
            m = re.compile(r"[ \t]*(\#[ \t]*(?:If|ElseIf|Else|End[ \t]+(?:If|Region|ExternalSource)|Region|Const|ExternalSource|ExternalChecksum|Disable|Enable)\b(?:[^\n]*?[ \t]_[ \t]*\n)*[^\n]*)", re.I).match(text, i)
            if m:
                t = Tok("directive", m[1], line, m.start(1))
                line += m[1].count("\n")
                t.last = line
                tokens.append(t)
                i, first_on_line, previous = m.end(), False, t
                continue
        m = TOKEN.match(text, i)
        kind, value = m.lastgroup, m[0]
        end = m.end()
        if kind == "ws":
            i = end
            continue
        if kind == "cont":
            i, line = end, line + value.count("\n")
            continue
        if kind == "comment":
            if first_on_line:
                comments[line] = value
            i = end
            continue
        if kind == "id" and m[0].lower() == "rem" and (previous is None or previous.kind == "nl" or previous.text == ":"):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        parts = None
        if kind == "interp":
            found = interpolated(text, i)
            if found:
                end, parts = found
            else:
                kind, end = "bad", (text.find("\n", i) + 1 or len(text) + 1) - 1
            value = text[i:end]
        elif kind == "op" and value == "<" and previous is not None and (previous.text == "=" or previous.low == "return") and re.match(r"<[A-Za-z_!?]", text[i : i + 2]):
            stop = xml_end(text, i)
            if stop:
                kind, end, value = "xml", stop, text[i:stop]
        t = Tok(kind, value, line, i)
        t.end = end
        line += value.count("\n")
        t.last = line - (1 if kind == "nl" else 0)
        if parts is not None:
            t.low = parts
        tokens.append(t)
        previous, i, first_on_line = t, end, kind == "nl"
    for _ in range(3):
        tokens.append(Tok("eof", "", line, len(text)))
    return tokens, comments


# ---------------------------------------------------------------- statements and values
class N:
    """A statement or a value. `line`..`last` are the lines it covers."""

    def __init__(self, kind, line, last=None, **parts):
        self.kind, self.line, self.last = kind, line, last or line
        self.__dict__.update(parts)


class Bad(Exception):
    """This statement is not read as a whole."""


# Weaker first: how tightly each sign holds its two sides together.
BINDS = {"xor": 1, "or": 2, "orelse": 2, "and": 3, "andalso": 3, "=": 5, "<>": 5, "<": 5, ">": 5, "<=": 5, ">=": 5, "like": 5, "is": 5, "isnot": 5,
         "<<": 6, ">>": 6, "&": 7, "+": 8, "-": 8, "mod": 9, "\\": 10, "*": 11, "/": 11, "^": 13}
ASSIGNS = ("=", "+=", "-=", "*=", "/=", "\\=", "&=", "^=", "<<=", ">>=")


class Parser:
    def __init__(self, text, tokens):
        self.source, self.t, self.i, self.depth = text, tokens, 0, 0
        self.open = []  # words that close the blocks around the current place
        self.used = set()  # tokens that only close a block
        self.bad = []  # (first line, last line) of statements not read

    # Looking
    @property
    def now(self):
        return self.t[self.i]

    def peek(self, n=1):
        return self.t[min(self.i + n, len(self.t) - 1)]

    def take(self):
        t = self.t[self.i]
        if t.kind != "eof":
            self.i += 1
        return t

    def has(self, *lows):
        return self.now.low in lows if self.now.kind in ("id", "op") else False

    def accept(self, *lows):
        if self.has(*lows):
            return self.take()
        return None

    def need(self, *lows):
        if not self.has(*lows):
            raise Bad
        return self.take()

    def lines(self):
        while self.now.kind == "nl":
            self.i += 1

    def done(self):
        """At the end of a statement."""
        return self.now.kind in ("nl", "eof") or self.now.text == ":"

    def last(self):
        return self.t[self.i - 1].last if self.i else 1

    def text(self, a, b=None):
        """The source from token a up to the token before the current one, on one line."""
        return " ".join(re.sub(r"[ \t]_[ \t]*\n", " ", self.source[self.t[a].start : self.t[(b or self.i) - 1].end]).split())

    def ident(self, any_word=False):
        t = self.now
        if t.kind != "id" or not any_word and t.low in RESERVED:
            raise Bad
        self.take()
        return t.text.strip("[]")

    def deeper(self):
        self.depth += 1
        if self.depth > DEEPEST:
            raise RecursionError

    # ---- types ----
    def type(self):
        a = self.i
        self.deeper()
        if self.accept("("):
            while True:
                self.lines()
                if self.peek().low == "as":
                    self.ident()
                    self.take()
                self.type()
                if not self.accept(","):
                    break
            self.need(")")
        else:
            self.ident()
            while True:
                if self.accept("."):
                    self.ident(True)
                elif self.has("(") and self.peek().low == "of":
                    self.generic()
                else:
                    break
        self.accept("?")
        while self.has("(") and self.peek().text in (")", ","):
            self.take()
            while self.accept(","):
                pass
            self.need(")")
        self.depth -= 1
        return self.text(a)

    def generic(self):
        self.need("(")
        self.need("of")
        types = []
        while True:
            self.lines()
            self.accept("in", "out")
            types.append(self.type())
            if self.accept("as"):
                if self.accept("{"):
                    while not self.accept("}"):
                        if self.done():
                            raise Bad
                        self.take()
                else:
                    self.type() if not self.accept("new", "class", "structure") else None
            if not self.accept(","):
                break
        self.lines()
        self.need(")")
        return types

    # ---- values ----
    def value(self, level=1):
        self.deeper()
        left = self.prefix(level)
        while True:
            t = self.now
            if t.kind not in ("id", "op"):
                break
            op = t.low
            if op == ">" and self.peek().text == "=" and self.peek().start == t.end:
                raise Bad
            binds = BINDS.get(op)
            if binds is None or binds < level:
                break
            self.take()
            self.lines()
            right = self.value(binds + 1)
            left = N("binary", left.line, self.last(), op=op, a=left, b=right)
        self.depth -= 1
        return left

    def prefix(self, level):
        t = self.now
        if t.low == "not" and t.kind == "id":
            self.take()
            self.lines()
            return N("unary", t.line, self.last(), op="not", a=self.value(5))
        if t.text in ("-", "+") and t.kind == "op":
            self.take()
            self.lines()
            a = self.value(13)
            return N("unary", t.line, self.last(), op=t.text, a=a)
        if t.low == "await" and t.kind == "id" and (self.peek().kind == "id" and self.peek().low not in BINDS or self.peek().text in ("(", ".")):
            self.take()
            return N("await", t.line, self.last(), a=self.postfix())
        if t.low == "typeof" and self.peek().kind != "nl":
            self.take()
            a = self.value(6)
            no = self.need("is", "isnot").low == "isnot"
            self.lines()
            kind = self.type()
            return N("typeof", t.line, self.last(), a=a, type=kind, no=no)
        return self.postfix()

    def element(self):
        """A value in brackets; in a tuple it may carry a name."""
        if self.now.kind == "id" and self.peek().text == ":=":
            line, name = self.now.line, self.ident(True)
            self.take()
            self.lines()
            value = self.value()
            return N("named", line, self.last(), name=name, a=value)
        return self.value()

    def args(self, close=")"):
        """[(name or None, value or None)] up to the closing bracket."""
        out = []
        self.lines()
        if self.accept(close):
            return out
        while True:
            self.lines()
            name = None
            if self.now.kind == "id" and self.peek().text == ":=":
                name = self.ident(True)
                self.take()
                self.lines()
            if self.has(",", close):
                out.append((name, None))
            else:
                value = self.value()
                if self.accept("to"):
                    self.lines()
                    value = N("to", value.line, a=value, b=self.value())
                out.append((name, value))
            self.lines()
            if not self.accept(","):
                break
        self.need(close)
        return out

    def postfix(self):
        start = self.i
        e = self.primary()
        while True:
            t = self.now
            if t.text in (".", "?."):
                self.take()
                self.lines()
                if self.accept("@"):
                    raise Bad
                if self.now.text in ("<", "@"):
                    raise Bad  # XML axis
                name = self.ident(True)
                e = N("member", e.line, self.last(), on=e, name=name, safe=t.text == "?.", start=start)
            elif t.text == "!" and self.peek().kind == "id" and self.peek().start == t.end:
                self.take()
                name = self.ident(True)
                e = N("apply", e.line, self.last(), on=e, args=[(None, N("str", t.line, value=name))], safe=False, types=None, start=start)
            elif t.text in ("(", "?("):
                if t.text == "(" and self.peek().low == "of":
                    types = self.generic()
                    e = N("generic", e.line, self.last(), on=e, types=types, start=start)
                    continue
                self.take()
                args = self.args()
                types = None
                if e.kind == "generic":
                    types, e = e.types, e.on
                e = N("apply", e.line, self.last(), on=e, args=args, safe=t.text == "?(", types=types, start=start)
            elif t.text == "?!":
                raise Bad
            else:
                if e.kind == "generic":
                    e = N("apply", e.line, e.last, on=e.on, args=None, safe=False, types=e.types, start=start)
                return e

    def primary(self):
        t = self.now
        a = self.i
        if t.kind == "num":
            self.take()
            text = t.text
            text = text.rstrip("%&@!#") if text[:1] == "&" else re.sub(r"(?i)(?:u[sil]|[silfdr]|[%&@!#])$", "", text)
            if t.text[:1] == "&":
                text = re.sub(r"(?i)(?:u[sil]|[sil])$", "", text)
            return N("num", t.line, value=text)
        if t.kind == "str":
            self.take()
            char = t.text[-1] in "cC"
            inner = t.text[1:-2] if char else t.text[1:-1]
            return N("str", t.line, t.last, value=re.sub(r'(["“”])["“”]', r"\1", inner), char=char)
        if t.kind == "date":
            self.take()
            return N("date", t.line, value=t.text[1:-1].strip())
        if t.kind == "xml":
            self.take()
            return N("code", t.line, t.last, text=one_line(t.text))
        if t.kind == "interp":
            self.take()
            parts = []
            for p in t.low:
                if isinstance(p, str):
                    parts.append(p)
                    continue
                code, width, style, _ = p
                tokens, _ = scan(code)
                for x in tokens:
                    x.line += t.line - 1
                    x.last += t.line - 1
                inner = Parser(code, tokens)
                inner.depth = self.depth
                inner.lines()
                value = inner.value()
                inner.lines()
                if inner.now.kind != "eof":
                    raise Bad
                parts.append((value, width, style))
            return N("interp", t.line, t.last, parts=parts)
        if t.text == "(":
            self.take()
            self.lines()
            inner = self.element()
            self.lines()
            if self.accept(","):
                entries = [inner]
                while True:
                    self.lines()
                    entries.append(self.element())
                    self.lines()
                    if not self.accept(","):
                        break
                self.need(")")
                return N("array", t.line, self.last(), items=entries)
            self.need(")")
            return N("paren", t.line, self.last(), a=inner)
        if t.text == "{":
            self.take()
            return N("array", t.line, items=[v for _, v in self.args("}") if v is not None], last=self.last())
        if t.text == ".":
            self.take()
            name = self.ident(True)
            return N("member", t.line, self.last(), on=None, name=name, safe=False, start=a)
        if t.kind != "id":
            raise Bad
        low = t.low
        if low in ("me", "myclass"):
            self.take()
            return N("me", t.line)
        if low == "mybase":
            self.take()
            return N("base", t.line)
        if low == "nothing":
            self.take()
            return N("nothing", t.line)
        if low in ("true", "false"):
            self.take()
            return N("bool", t.line, value=low == "true")
        if low == "new":
            return self.new()
        if low == "addressof":
            self.take()
            self.lines()
            return N("addressof", t.line, a=self.postfix(), last=self.last())
        if low in ("function", "sub", "async", "iterator"):
            if low in ("function", "sub") or self.peek().low in ("function", "sub"):
                return self.lambda_()
        if low == "if" and self.peek().text == "(":
            self.take()
            self.take()
            args = self.args()
            if len(args) not in (2, 3) or any(v is None or n for n, v in args):
                raise Bad
            return N("ifexpr", t.line, self.last(), args=[v for _, v in args])
        if low in ("ctype", "directcast", "trycast") and self.peek().text == "(":
            self.take()
            self.take()
            self.lines()
            value = self.value()
            self.lines()
            self.need(",")
            self.lines()
            kind = self.type()
            self.lines()
            self.need(")")
            return N("cast", t.line, self.last(), how=low, a=value, type=kind)
        if low == "gettype" and self.peek().text == "(":
            self.take()
            self.take()
            kind = self.type()
            self.need(")")
            return N("gettype", t.line, self.last(), type=kind)
        if low == "from" and self.peek().kind == "id" and self.peek(2).low in ("in", "as"):
            return self.query()
        if low == "global" and self.peek().text == ".":
            self.take()
            self.take()
            return N("name", t.line, name=self.ident(True), start=a)
        if low in RESERVED:
            raise Bad
        self.take()
        return N("name", t.line, name=t.text.strip("[]"), start=a)

    def new(self):
        t, a = self.take(), self.i
        self.lines()
        if self.has("with") and self.peek().text == "{":
            self.take()
            return N("anonymous", t.line, fields=self.members(), last=self.last())
        self.ident()
        while True:
            if self.accept("."):
                self.ident(True)
            elif self.has("(") and self.peek().low == "of":
                self.generic()
            else:
                break
        self.accept("?")
        name = self.text(a)
        args, sizes = None, None
        if self.has("("):
            self.take()
            args = self.args()
            while self.has("(") and self.peek().text in (")", ","):
                self.take()
                while self.accept(","):
                    pass
                self.need(")")
                args, sizes = [], args
        made = N("new", t.line, type=name, args=args or [], start=None, sizes=None, list=False, items=None)
        if self.has("{"):
            self.take()
            made.items = [v for _, v in self.args("}") if v is not None]
            made.sizes, made.args, made.list = sizes if sizes is not None else made.args, [], True
        elif sizes is not None:
            raise Bad
        elif self.has("with") and self.peek().text == "{":
            self.take()
            made.start = self.members()
        elif self.has("from") and self.peek().text == "{":
            self.take()
            self.take()
            made.items = [v for _, v in self.args("}") if v is not None]
        made.last = self.last()
        return made

    def members(self):
        """{.A = 1, Key .B = 2, c} of New With and With { }."""
        self.need("{")
        out = []
        while True:
            self.lines()
            if self.accept("}"):
                return out
            a = self.now.line
            if self.has("key") and self.peek().text == ".":
                self.take()
            name = None
            if self.accept("."):
                name = self.ident(True)
                self.need("=")
                self.lines()
            out.append((name, self.value(), a, self.last()))
            self.lines()
            if not self.accept(","):
                self.need("}")
                return out

    def params(self):
        """[(name, type, default, ByRef, ParamArray, is a list)] in brackets."""
        out = []
        self.need("(")
        self.lines()
        if self.accept(")"):
            return out
        while True:
            self.lines()
            self.attributes()
            marks = []
            while self.has("byval", "byref", "optional", "paramarray"):
                marks.append(self.take().low)
            name = self.ident()
            array = False
            self.accept("?")
            while self.accept("("):
                while self.accept(","):
                    pass
                self.need(")")
                array = True
            kind = None
            if self.accept("as"):
                self.lines()
                self.attributes()
                kind = self.type()
            default = None
            if self.accept("="):
                self.lines()
                default = self.value()
            out.append((name, kind, default, "byref" in marks, "paramarray" in marks, array))
            self.lines()
            if not self.accept(","):
                self.need(")")
                return out

    def lambda_(self):
        line = self.now.line
        marks = []
        while self.has("async", "iterator"):
            marks.append(self.take().low)
        word = self.take().low
        params = self.params()
        gives = None
        if self.accept("as"):
            gives = self.type()
        node = N("lambda", line, params=params, sub=word == "sub", body=None, block=None, header=self.last())
        if self.now.kind == "nl":
            outer, self.open = self.open, [*self.open, word]
            node.block = self.block(("end " + word,), inside=True)
            self.open = outer
            if not self.ends(word):
                raise Bad
        elif word == "sub":
            node.block = [self.statement(inline=True)]
            if node.block[0].kind == "bad":
                raise Bad
            node.body = node.block[0]
        else:
            node.body = self.value()
        node.last = self.last()
        return node

    def query(self):
        t = self.take()
        parts = []
        name = self.ident()
        if self.accept("as"):
            self.type()
        self.need("in")
        self.lines()
        source = self.value()
        parts.append(("from", name, source))
        while True:
            back = self.i
            self.lines()
            if self.accept("where"):
                self.lines()
                parts.append(("where", self.value()))
            elif self.has("order") and self.peek().low == "by":
                self.take()
                self.take()
                keys = []
                while True:
                    self.lines()
                    key = self.value()
                    down = bool(self.accept("descending"))
                    if not down:
                        self.accept("ascending")
                    keys.append((key, down))
                    if not self.accept(","):
                        break
                parts.append(("order", keys))
            elif self.accept("select"):
                out = []
                while True:
                    self.lines()
                    given = None
                    if self.now.kind == "id" and self.peek().text == "=":
                        given = self.ident()
                        self.take()
                    out.append((given, self.value()))
                    if not self.accept(","):
                        break
                parts.append(("select", out))
            elif self.accept("distinct"):
                parts.append(("distinct",))
            elif self.accept("let"):
                given = self.ident()
                self.need("=")
                parts.append(("let", given, self.value()))
            elif self.has("take", "skip") and self.peek().low != "while":
                word = self.take().low
                parts.append((word, self.value()))
            elif self.has("from") and self.peek(2).low == "in":
                self.take()
                given = self.ident()
                self.take()
                parts.append(("from", given, self.value()))
            elif self.has("join", "group", "aggregate", "take", "skip"):
                raise Bad
            else:
                self.i = back
                break
        return N("query", t.line, self.last(), parts=parts)

    # ---- declarations ----
    def attributes(self):
        """<A(1), B> in front of something: [(name, [values], line, last line)]."""
        out = []
        while self.has("<"):
            self.take()
            self.lines()
            while True:
                line = self.now.line
                if self.now.low in ("assembly", "module") and self.peek().text == ":":
                    scope = self.take().low
                    self.take()
                else:
                    scope = None
                a = self.i
                self.ident(True)
                while self.accept("."):
                    self.ident(True)
                name = self.text(a)
                args = self.args() if self.accept("(") else []
                out.append((name, args, line, self.last(), scope))
                self.lines()
                if not self.accept(","):
                    break
                self.lines()
            self.lines()
            self.need(">")
            if self.now.kind == "nl" and self.t[self.i - 1].last == self.now.line and not any(o[4] for o in out):
                self.lines()
        return out

    def declarators(self):
        """a, b As Integer, c(10) = …, d As New Foo(1)"""
        out = []
        while True:
            names, bounds = [], []
            while True:
                self.lines()
                line = self.now.line
                name = self.ident()
                self.accept("?")
                size = None
                while self.accept("("):
                    size = self.args() if size is None else size
                    if any(v is None for _, v in size):
                        size = [] if all(v is None for _, v in size) else size
                names.append((name, size, line))
                if not self.accept(","):
                    break
            kind, value, made = None, None, False
            if self.accept("as"):
                self.lines()
                self.attributes()
                if self.has("new"):
                    value, made = self.new(), True
                    kind = getattr(value, "type", None)
                else:
                    kind = self.type()
            if not made and self.accept("="):
                self.lines()
                value = self.value()
            for name, size, line in names:
                out.append(N("declarator", line, self.last(), name=name, size=size, type=kind, value=value, made=made))
            if not self.accept(","):
                return out

    # ---- blocks ----
    def closer(self):
        """The words that close a block, if one stands here."""
        t = self.now
        if t.kind == "directive":
            return None
        if t.kind != "id":
            return None
        if t.low == "end":
            n = self.peek()
            return "end " + n.low if n.kind == "id" and n.line == t.line else None
        if t.low in ("else", "elseif", "case", "next", "loop", "catch", "finally", "wend"):
            return t.low if self.peek().text not in ASSIGNS and self.peek().text != "." else None
        return None

    def ends(self, word):
        """Take "End word"."""
        if self.has("end") and self.peek().low == word and self.peek().line == self.now.line:
            self.used.update((self.i, self.i + 1))
            self.take()
            self.take()
            return True
        return False

    def member_ahead(self):
        """Whether a Sub, Function, class or the like begins here, which cannot be inside a function."""
        j = self.i
        while self.t[j].kind == "id" and self.t[j].low in MODIFIERS:
            j += 1
        t, after = self.t[j], self.t[j + 1]
        return t.kind == "id" and t.low in ("sub", "function", "class", "module", "structure", "interface", "enum", "namespace", "property") and after.kind == "id" and (j > self.i or after.line == t.line)

    def block(self, stops, inside=False):
        """Statements up to one of the closing words in `stops`, or up to the end of a block around this one."""
        self.deeper()
        out = []
        while True:
            while self.now.kind == "nl" or self.now.text == ":":
                self.take()
            if self.now.kind == "eof":
                break
            word = self.closer()
            if word:
                if word in stops:
                    break
                if word in self.open or word.startswith("end ") and word[4:] in self.open:
                    break
                if word == "case" and "select" in self.open or word in ("catch", "finally") and "try" in self.open or word in ("else", "elseif") and "if" in self.open \
                        or word == "next" and "for" in self.open or word == "loop" and "do" in self.open or word == "wend" and "while" in self.open:
                    break
                out.append(self.skip(self.i))
                continue
            if inside and self.member_ahead():
                break
            out.append(self.statement())
        self.depth -= 1
        return out

    def skip(self, start):
        """Give up on the statement that begins at token `start`: everything up to the end of its line."""
        self.i = max(self.i, start)
        depth = sum(t.text in ("(", "{", "?(") for t in self.t[start : self.i]) - sum(t.text in (")", "}") for t in self.t[start : self.i])
        while self.now.kind != "eof" and not (self.now.kind == "nl" and (depth <= 0 or self.peek().kind == "eof")):
            if self.now.kind == "nl" and self.i > start and self.t[self.i - 1].text not in ("(", ",", "{", "="):
                break
            t = self.take()
            depth += 1 if t.text in ("(", "{", "?(") else -1 if t.text in (")", "}") else 0
        if self.i == start:
            self.take()
        first, last = self.t[start].line, max(self.t[start].line, self.last())
        self.bad.append((first, last))
        return N("bad", first, last)

    def statement(self, inline=False):
        start, depth, opened = self.i, self.depth, list(self.open)
        try:
            node = self.one(inline)
            if not (self.done() or node.kind in ("label", "directive", "attribute") or inline and (self.has("else", ")", ",", "}") or self.now.kind == "eof")
                    or self.t[self.i - 1].kind == "nl"):
                raise Bad
            return node
        except Bad:
            self.depth, self.open = depth, opened
            self.i = start
            return self.skip(start)

    def body(self, word, stops=None):
        """The statements of a block that ends with "End word". Without the end, the block is reported."""
        outer, self.open = self.open, [*self.open, word]
        inner = self.block(stops or ("end " + word,), inside=True)
        self.open = outer
        return inner

    def close(self, word, line):
        if not self.ends(word):
            self.bad.append((line, line))

    def one(self, inline):
        t = self.now
        line = t.line
        if t.kind == "directive":
            self.take()
            return N("directive", line, t.last, text=" ".join(re.sub(r"[ \t]_[ \t]*\n", " ", t.text).split()))
        attributes = []
        if t.text == "<":
            attributes = self.attributes()
            if self.done() or self.now.kind == "eof":
                return N("attribute", line, self.last(), attributes=attributes)
        if self.now.kind == "num" and self.now.line == line and self.peek().kind != "op":
            self.take()  # a line number
        marks = []
        while self.now.kind == "id" and self.now.low in MODIFIERS and self.peek().kind == "id":
            marks.append(self.take().low)
        word = self.now.low if self.now.kind == "id" else None
        if word in DECLARES and (word not in ("operator", "declare") or self.peek().line == self.now.line):
            node = self.declaration(word, marks, line)
            node.attributes = attributes
            return node
        if marks:
            declared = self.declarators()
            return N("dim", line, self.last(), marks=marks, items=declared, attributes=attributes)
        if attributes:
            raise Bad
        if word and self.peek().text == ":" and word not in RESERVED and word not in ("else", "end", "stop", "return") and not inline and (not self.i or self.t[self.i - 1].kind == "nl"):
            self.take()
            self.take()
            return N("label", line, name=t.text)
        handler = getattr(self, "word_" + word, None) if word and (word in RESERVED or word == "call" or not (self.peek().text in ASSIGNS or self.peek().text == "." and self.peek().start == self.now.end)) else None
        if handler:
            return handler(line)
        return self.plain(line)

    def plain(self, line):
        """A value changed, or a call."""
        if self.now.kind != "id" and self.now.text != ".":
            raise Bad
        target = self.postfix()
        if self.now.kind == "op" and self.now.text in ASSIGNS:
            op = self.take().text
            self.lines()
            value = self.value()
            return N("assign", line, self.last(), target=target, op=op, value=value)
        if target.kind not in ("name", "member", "apply", "await"):
            raise Bad
        return N("call", line, self.last(), value=target)

    def word_call(self, line):
        self.take()
        value = self.postfix()
        return N("call", line, self.last(), value=value)

    def word_await(self, line):
        value = self.value()
        if value.kind != "await":
            raise Bad
        return N("call", line, self.last(), value=value)

    def word_imports(self, line):
        self.take()
        out = []
        while True:
            alias = None
            if self.peek().text == "=":
                alias = self.ident()
                self.take()
            a = self.i
            self.ident(True)
            while self.accept("."):
                self.ident(True)
            if self.has("("):
                self.generic()
            out.append((alias, self.text(a)))
            if not self.accept(","):
                return N("imports", line, self.last(), items=out)

    def word_option(self, line):
        self.take()
        what = self.ident(True).lower()
        how = None if self.done() else self.ident(True).lower()
        return N("option", line, what=what, how=how)

    def word_inherits(self, line):
        self.take()
        out = [self.type()]
        while self.accept(","):
            self.lines()
            out.append(self.type())
        return N("inherits", line, self.last(), types=out)

    word_implements = word_inherits

    def word_namespace(self, line):
        self.take()
        a = self.i
        self.ident(True)
        while self.accept("."):
            self.ident(True)
        name = self.text(a)
        header = self.last()
        outer, self.open = self.open, [*self.open, "namespace"]
        node = N("namespace", line, name=name, header=header, body=self.block((END + "namespace",)))
        self.open = outer
        self.close("namespace", line)
        node.last = self.last()
        return node

    def declaration(self, word, marks, line):
        self.take()
        if word == "declare":
            while self.has("ansi", "unicode", "auto"):
                self.take()
            sub = self.need("sub", "function").low == "sub"
            name = self.ident()
            self.need("lib")
            library = self.primary()
            alias = None
            if self.accept("alias"):
                alias = self.primary()
            params = self.params() if self.has("(") else []
            gives = self.type() if self.accept("as") else None
            return N("declare", line, self.last(), name=name, library=library, alias=alias, params=params, gives=gives, sub=sub, marks=marks)
        if word in ("sub", "function", "operator"):
            if word == "operator":
                name = self.take().text
            elif self.has("new"):
                name = self.take().text
            else:
                name = self.ident()
            if self.has("(") and self.peek().low == "of":
                self.generic()
            params = self.params() if self.has("(") else []
            gives = None
            if self.accept("as"):
                self.lines()
                self.attributes()
                gives = self.type()
            handles, implements = self.clauses()
            node = N("method", line, name=name, word=word, params=params, gives=gives, handles=handles, implements=implements, marks=marks, header=self.last(), body=None)
            if "mustoverride" not in marks and "interface" not in self.open:
                if not self.done():
                    raise Bad
                node.body = self.body(word)
                self.close(word, line)
            node.last = max(self.last(), node.header)
            return node
        if word == "delegate":
            self.need("sub", "function")
            name = self.ident()
            if self.has("(") and self.peek().low == "of":
                self.generic()
            params = self.params() if self.has("(") else []
            gives = self.type() if self.accept("as") else None
            return N("delegate", line, self.last(), name=name, params=params, gives=gives)
        if word == "event":
            name = self.ident()
            params = self.params() if self.has("(") else None
            kind = self.type() if self.accept("as") else None
            handles, implements = self.clauses()
            node = N("event", line, name=name, params=params, type=kind, marks=marks, header=self.last(), parts=None, implements=implements)
            if "custom" in marks:
                node.parts = []
                while True:
                    while self.now.kind == "nl":
                        self.take()
                    if self.ends("event"):
                        break
                    at = self.now.line
                    what = self.need("addhandler", "removehandler", "raiseevent").low
                    given = self.params()
                    body = self.body(what)
                    self.close(what, at)
                    node.parts.append(N("accessor", at, self.last(), what=what, params=given, body=body, header=at))
            node.last = self.last()
            return node
        if word == "property":
            name = self.ident()
            params = self.params() if self.has("(") else []
            kind, value = None, None
            if self.accept("as"):
                self.lines()
                self.attributes()
                if self.has("new"):
                    value = self.new()
                    kind = getattr(value, "type", None)
                else:
                    kind = self.type()
            if value is None and self.accept("="):
                self.lines()
                value = self.value()
            handles, implements = self.clauses()
            node = N("property", line, name=name, params=params, type=kind, value=value, marks=marks, header=self.last(), parts=[], implements=implements)
            if "mustoverride" not in marks and "interface" not in self.open:
                while self.accessor_ahead():
                    while self.now.kind == "nl" or self.now.text == ":":
                        self.take()
                    at = self.now.line
                    self.attributes()
                    access = []
                    while self.now.low in ("public", "private", "protected", "friend"):
                        access.append(self.take().low)
                    what = self.need("get", "set").low
                    given = self.params() if self.has("(") else []
                    body = self.body(what)
                    self.close(what, at)
                    node.parts.append(N("accessor", at, self.last(), what=what, params=given, body=body, header=at, access=access))
                if node.parts:
                    while self.now.kind == "nl":
                        self.take()
                    self.close("property", line)
            node.last = max(self.last(), node.header) if node.parts else node.header
            return node
        # class, structure, module, interface, enum
        name = self.ident()
        if self.has("(") and self.peek().low == "of":
            self.generic()
        base = self.type() if word == "enum" and self.accept("as") else None
        header = self.last()
        outer, self.open = self.open, [*self.open, word]
        if word == "enum":
            body = []
            while True:
                while self.now.kind == "nl" or self.now.text == ":":
                    self.take()
                if self.now.kind == "eof" or self.closer() or self.member_ahead():
                    break
                start = self.i
                try:
                    attributes = self.attributes()
                    at = self.now.line
                    given = self.ident()
                    value = self.value() if self.accept("=") else None
                    if not self.done():
                        raise Bad
                    body.append(N("choice", at, self.last(), name=given, value=value, attributes=attributes))
                except Bad:
                    self.i = start
                    body.append(self.skip(start))
        else:
            body = self.block(("end " + word,))
        self.open = outer
        node = N("type", line, what=word, name=name, header=header, body=body, marks=marks, base=base)
        self.close(word, line)
        node.last = self.last()
        return node

    def clauses(self):
        handles, implements = [], []
        while True:
            if self.accept("handles"):
                into = handles
            elif self.accept("implements"):
                into = implements
            else:
                return handles, implements
            while True:
                self.lines()
                a = self.i
                self.ident(True)
                while self.accept("."):
                    self.ident(True)
                if self.has("("):
                    self.generic()
                    while self.accept("."):
                        self.ident(True)
                into.append(self.text(a))
                if not self.accept(","):
                    break

    def accessor_ahead(self):
        j = self.i
        while self.t[j].kind == "nl" or self.t[j].text == ":":
            j += 1
        if self.t[j].text == "<":
            while self.t[j].text != ">" and self.t[j].kind != "eof":
                j += 1
            j += 1
            while self.t[j].kind == "nl":
                j += 1
        while self.t[j].low in ("public", "private", "protected", "friend"):
            j += 1
        return self.t[j].low in ("get", "set") and (self.t[j + 1].kind in ("nl", "eof") or self.t[j + 1].text == "(")

    # ---- statements that start with their own word ----
    def inline_list(self):
        """The statements of a one-line If, up to Else or the end of the line."""
        out = []
        while True:
            if self.now.kind in ("nl", "eof") or self.has("else", ")", ",", "}"):
                return out
            if self.accept(":"):
                continue
            out.append(self.statement(inline=True))

    def word_if(self, line):
        self.take()
        self.lines()
        test = self.value()
        self.lines() if self.peek(0).kind == "nl" and self.peek().low == "then" else None
        then = self.accept("then")
        written = self.last()
        if then and self.now.kind != "nl" and self.now.kind != "eof":
            self.deeper()
            body = self.inline_list()
            otherwise = None
            if self.accept("else"):
                otherwise = self.inline_list()
            self.depth -= 1
            branches = [(test, body, line, written)]
            if otherwise is not None:
                branches.append((None, otherwise, written, written))
            return N("if", line, self.last(), branches=branches, inline=True)
        if not self.done() or self.now.text == ":" and not then:
            raise Bad
        header = self.last()
        node = N("if", line, inline=False, branches=[])
        while True:
            body = self.body("if", ("else", "elseif", END + "if"))
            node.branches.append((test, body, line, header))
            word = self.closer()
            if word == "elseif" or word == "else" and self.peek().low == "if" and self.peek().line == self.now.line:
                line = self.take().line
                self.accept("if")
                try:
                    test = self.value()
                    self.accept("then")
                    if not self.done():
                        raise Bad
                except Bad:
                    self.skip(self.i)
                    test = N("code", line, text="?")
                header = self.last()
            elif word == "else":
                line = self.take().line
                test, header = None, line
            else:
                break
        self.close("if", node.line)
        node.last = self.last()
        return node

    def word_select(self, line):
        self.take()
        self.accept("case")
        self.lines()
        value = self.value()
        if not self.done():
            raise Bad
        node = N("select", line, value=value, header=self.last(), cases=[], extra=[])
        outer, self.open = self.open, [*self.open, "select"]
        node.extra = self.block(("case", END + "select"), inside=True)
        while self.closer() == "case":
            start, at = self.i, self.take().line
            labels = []
            try:
                if self.accept("else"):
                    labels = None
                else:
                    while True:
                        self.lines()
                        if self.has("is") or self.now.text in ("=", "<>", "<", ">", "<=", ">="):
                            self.accept("is")
                            op = self.need("=", "<>", "<", ">", "<=", ">=").text
                            labels.append(("is", op, self.value(6)))
                        else:
                            a = self.value()
                            if self.accept("to"):
                                labels.append(("to", a, self.value()))
                            else:
                                labels.append(("value", a))
                        if not self.accept(","):
                            break
                if not self.done():
                    raise Bad
                bad = None
            except Bad:
                self.i = start
                bad = self.skip(start)
            header = self.last()
            body = self.block(("case", END + "select"), inside=True)
            node.cases.append(N("case", at, max(header, self.last()), labels=labels, body=body, header=header, bad=bad))
        self.open = outer
        self.close("select", line)
        node.last = self.last()
        return node

    def next_(self):
        """"Next" or "Next i"; also "Next j, i", which closes two loops."""
        if self.now.low != "next":
            return False
        self.used.add(self.i)
        self.take()
        if not self.done():
            while True:
                a = self.i
                self.postfix()
                self.used.update(range(a, self.i))
                if not self.accept(","):
                    break
                self.pending += 1
        return True

    pending = 0

    def loop_body(self, line):
        body = self.body("for", ("next",))
        if self.pending:
            self.pending -= 1
        elif not self.next_():
            self.bad.append((line, line))
        return body

    def word_for(self, line):
        self.take()
        if self.accept("each"):
            a = self.i
            name = self.ident()
            kind = None
            self.accept("?")
            if self.accept("as"):
                kind = self.type()
            self.need("in")
            self.lines()
            over = self.value()
            if not self.done():
                raise Bad
            header = self.last()
            body = self.loop_body(line)
            return N("foreach", line, max(header, self.last()), name=name, type=kind, over=over, body=body, header=header)
        name = self.ident()
        kind = self.type() if self.accept("as") else None
        self.need("=")
        self.lines()
        start = self.value()
        self.need("to")
        self.lines()
        end = self.value()
        step = None
        if self.accept("step"):
            self.lines()
            step = self.value()
        if not self.done():
            raise Bad
        header = self.last()
        body = self.loop_body(line)
        return N("for", line, max(header, self.last()), name=name, type=kind, start=start, end=end, step=step, body=body, header=header)

    def word_while(self, line):
        self.take()
        test = self.value()
        if not self.done():
            raise Bad
        header = self.last()
        body = self.body("while")
        self.close("while", line)
        return N("while", line, max(header, self.last()), test=test, body=body, header=header, until=False, after=False)

    def word_do(self, line):
        self.take()
        test, until = None, False
        word = self.accept("while", "until")
        if word:
            test, until = self.value(), word.low == "until"
        if not self.done():
            raise Bad
        header = self.last()
        body = self.body("do", ("loop",))
        after, end = False, line
        if self.has("loop"):
            end = self.now.line
            at = self.i
            self.take()
            word = self.accept("while", "until")
            if word:
                try:
                    test, until, after = self.value(), word.low == "until", True
                except Bad:
                    self.skip(at)
                    test, after = N("code", end, text="?"), True
            else:
                self.used.add(at)
        else:
            self.bad.append((line, line))
        return N("while", line, max(header, self.last()), test=test, body=body, header=header, until=until, after=after, end=end)

    def word_with(self, line):
        self.take()
        value = self.value()
        if not self.done():
            raise Bad
        header = self.last()
        body = self.body("with")
        self.close("with", line)
        return N("with", line, max(header, self.last()), value=value, body=body, header=header)

    def word_synclock(self, line):
        self.take()
        value = self.value()
        if not self.done():
            raise Bad
        header = self.last()
        body = self.body("synclock")
        self.close("synclock", line)
        return N("synclock", line, max(header, self.last()), value=value, body=body, header=header)

    def word_using(self, line):
        self.take()
        a = self.i
        if self.peek().low == "as" or self.peek().text == "=":
            opened, value = self.declarators(), None
        else:
            opened, value = None, self.value()
        if not self.done():
            raise Bad
        header = self.last()
        body = self.body("using")
        self.close("using", line)
        return N("using", line, max(header, self.last()), items=opened, value=value, body=body, header=header)

    def word_try(self, line):
        self.take()
        if not self.done():
            raise Bad
        stops = ("catch", "finally", END + "try")
        node = N("try", line, body=self.body("try", stops), catches=[], final=None)
        while self.closer() == "catch":
            start, at = self.i, self.take().line
            name, kind, only = None, None, None
            try:
                if self.now.kind == "id" and self.now.low != "when":
                    name = self.ident()
                    if self.accept("as"):
                        kind = self.type()
                if self.accept("when"):
                    only = self.value()
                if not self.done():
                    raise Bad
            except Bad:
                self.i = start
                self.skip(start)
            header = self.last()
            body = self.body("try", stops)
            node.catches.append(N("catch", at, max(header, self.last()), name=name, type=kind, only=only, body=body, header=header))
        if self.closer() == "finally":
            at = self.take().line
            body = self.body("try", (END + "try",))
            node.final = N("finally", at, max(at, self.last()), body=body)
        self.close("try", line)
        node.last = self.last()
        return node

    def word_return(self, line):
        self.take()
        value = None if self.done() or self.has("else") else self.value()
        return N("return", line, self.last(), value=value)

    def word_exit(self, line):
        self.take()
        what = self.need("sub", "function", "property", "for", "do", "while", "select", "try", "operator").text
        return N("exit", line, what=what.capitalize())

    def word_continue(self, line):
        self.take()
        what = self.need("for", "do", "while").text
        return N("continue", line, what=what.capitalize())

    def word_throw(self, line):
        self.take()
        value = None if self.done() or self.has("else") else self.value()
        return N("throw", line, self.last(), value=value)

    def word_goto(self, line):
        self.take()
        if self.now.kind == "num":
            return N("goto", line, name=self.take().text)
        return N("goto", line, name=self.ident())

    def word_on(self, line):
        self.take()
        self.need("error")
        if self.accept("resume"):
            self.need("next")
            return N("onerror", line, to=None, next=True)
        self.need("goto")
        minus = self.accept("-")
        to = self.take()
        if to.kind not in ("num", "id") or minus and to.text != "1":
            raise Bad
        return N("onerror", line, to="-1" if minus else to.text, next=False)

    def word_resume(self, line):
        self.take()
        to = None
        if not self.done():
            to = self.take().text
        return N("resume", line, to=to)

    def word_end(self, line):
        self.take()
        if not (self.done() or self.has("else")):
            raise Bad
        return N("end", line)

    def word_stop(self, line):
        self.take()
        return N("stop", line)

    def word_redim(self, line):
        self.take()
        keep = bool(self.accept("preserve"))
        out = []
        while True:
            target = self.postfix()
            if target.kind != "apply" or not target.args or any(v is None for _, v in target.args):
                raise Bad
            out.append(target)
            if not self.accept(","):
                return N("redim", line, self.last(), keep=keep, items=out)

    def word_erase(self, line):
        self.take()
        out = [self.postfix()]
        while self.accept(","):
            out.append(self.postfix())
        return N("erase", line, self.last(), items=out)

    def word_addhandler(self, line):
        word = self.take().low
        event = self.value()
        self.need(",")
        self.lines()
        handler = self.value()
        return N("handler", line, self.last(), event=event, handler=handler, add=word == "addhandler")

    word_removehandler = word_addhandler

    def word_raiseevent(self, line):
        self.take()
        value = self.postfix()
        return N("raise", line, self.last(), value=value)

    def word_yield(self, line):
        self.take()
        value = self.value()
        return N("yield", line, self.last(), value=value)


# ---------------------------------------------------------------- sentences
KNOWN = {  # ("thing.name" or "name" in small letters, how many values; None: any) -> words; a capital marks something done
    ("console.writeline", 0): "Print an empty line", ("console.writeline", 1): "Print {0}", ("console.write", 1): "Print {0}",
    ("console.error.writeline", 1): "Print the error {0}", ("console.readline", 0): "the line typed in", ("environment.exit", 1): "Stop the program with the code {0}",
    ("debug.writeline", 1): "Write to the log stream {0}", ("debug.print", 1): "Write to the log stream {0}", ("trace.writeline", 1): "Write to the log stream {0}",
    ("msgbox", 1): "Show the message {0}", ("messagebox.show", 1): "Show the message {0}", ("interaction.msgbox", 1): "Show the message {0}",
    ("inputbox", 1): "the text typed in after the question {0}", ("math.max", 2): "the largest of {0} and {1}", ("math.min", 2): "the smallest of {0} and {1}",
    ("math.abs", 1): "{0} without its sign", ("math.sqrt", 1): "the square root of {0}", ("math.pow", 2): "{0} to the power of {1}",
    ("math.round", 1): "{0} rounded to a whole number", ("math.floor", 1): "{0} rounded down", ("math.ceiling", 1): "{0} rounded up",
    ("integer.parse", 1): "the whole number in {0}", ("int32.parse", 1): "the whole number in {0}", ("string.isnullorempty", 1): "{0} is missing or empty",
    ("string.isnullorwhitespace", 1): "{0} is missing or empty", ("string.join", 2): "the items of {1} joined with {0}",
    ("task.delay", 1): "a wait of {0} milliseconds", ("task.whenall", None): "the results once all of {0} finish", ("threading.thread.sleep", 1): "Wait {0} milliseconds",
    ("thread.sleep", 1): "Wait {0} milliseconds", ("referenceequals", 2): "{0} is the same object as {1}", ("object.referenceequals", 2): "{0} is the same object as {1}", ("file.readalltext", 1): "all text in the file {0}",
    ("file.exists", 1): "the file {0} exists", ("io.file.exists", 1): "the file {0} exists", ("system.io.file.exists", 1): "the file {0} exists",
    ("file.delete", 1): "Remove the file {0}", ("io.file.delete", 1): "Remove the file {0}", ("system.io.file.delete", 1): "Remove the file {0}",
    ("len", 1): "the number of characters in {0}", ("ucase", 1): "{0} in capitals", ("lcase", 1): "{0} in lower case", ("trim", 1): "{0} without spaces at the ends",
    ("isnothing", 1): "{0} is not set", ("chr", 1): "the character with the number code {0}", ("chrw", 1): "the character with the number code {0}",
    ("isnumeric", 1): "{0} is a number", ("left", 2): "the first {1} characters of {0}", ("right", 2): "the last {1} characters of {0}",
}
KNOWN_ON = {  # calls on something: {0} is what they are called on
    ("equals", 1): "{0} equals {1}", ("contains", 1): "{0} contains {1}", ("containskey", 1): "{0} has {1}", ("startswith", 1): "{0} starts with {1}",
    ("endswith", 1): "{0} ends with {1}", ("tolower", 0): "{0} in lower case", ("tolowerinvariant", 0): "{0} in lower case", ("toupper", 0): "{0} in capitals",
    ("toupperinvariant", 0): "{0} in capitals", ("trim", 0): "{0} without spaces at the ends", ("substring", 1): "the part of {0} from position {1} on",
    ("split", 1): "{0} split at each {1}", ("replace", 2): "{0} with {1} replaced by {2}", ("indexof", 1): "the position of {1} in {0}", ("tostring", 0): "{0} as text",
    ("tostring", 1): "{0} in the format {1}", ("add", 1): "Put {1} into {0}", ("addrange", 1): "Put everything in {1} into {0}", ("add", 2): "Store {2} under {1} in {0}",
    ("remove", 1): "Remove {1} from {0}", ("clear", 0): "Empty {0}", ("dispose", 0): "Close {0}", ("close", 0): "Close {0}", ("count", 0): "the number of items in {0}",
    ("any", 0): "{0} has any items", ("where", 1): "the items of {0} that pass {1}", ("select", 1): "{0} with each item changed by {1}", ("tolist", 0): "{0} as a list",
    ("toarray", 0): "{0} as a list", ("first", 0): "the first item of {0}", ("firstordefault", 0): "the first item of {0}, if there is one", ("last", 0): "the last item of {0}",
    ("orderby", 1): "{0} sorted by {1}", ("gettype", 0): "the type of {0}",
}
# Calls that VB code often writes without brackets and that are no property of anything.
NO_BRACKETS = {"tostring", "tolower", "toupper", "toupperinvariant", "tolowerinvariant", "trim", "tolist", "toarray", "gettype"}
# Members that are certainly functions, so that "x.Name(…)" is a call.
METHODS = {name for name, _ in KNOWN_ON} - {"count"} | set("""show showdialog hide refresh update invoke begininvoke begininit endinit suspendlayout resumelayout performlayout setboundscore
    open read readline readtoend write writeline flush save load parse tryparse format concat join combine exists delete copy move create sort reverse insert removeat
    find findall foreach trygetvalue containsvalue getvalue setvalue getenumerator movenext compare compareto padleft padright start stop kill run wait focus select
    addhandler append appendline appendformat push pop enqueue dequeue peek getbytes getstring toint32 toint64 toboolean todouble todecimal tobyte""".split())
# Functions every Visual Basic program has, and more methods that are never lists.
RUNTIME = set("""asc ascw chr chrw len ucase lcase trim ltrim rtrim mid left right instr instrrev replace split join space val str hex oct format formatnumber formatdatetime
    strcomp strreverse isnothing isnumeric isdate isarray ubound lbound msgbox inputbox createobject getobject environ dir shell rgb dateadd datediff datepart""".split())
METHODS |= set("""readalltext readalllines writealltext opensubkey createsubkey getfiles getdirectories getlength substring split replace addrange indexof lastindexof
    startswith endswith contains containskey tostring trim toarray tolist showmessage""".split())
# Things of the .NET world whose members written with brackets are functions.
TOOLBOX = set("""object string char type activator gc registry clipboard dns socket console math string convert file directory path integer int32 int64 double decimal boolean datetime timespan array enum environment messagebox debug trace
    interaction strings marshal encoding bitconverter application process thread task guid regex color point size font image bitmap icon cursor xml""".split())
CONVERT = {"cbool": "Boolean", "cbyte": "Byte", "cchar": "Char", "cdate": "Date", "cdbl": "Double", "cdec": "Decimal", "cint": "Integer", "clng": "Long", "cobj": "Object",
           "csbyte": "SByte", "cshort": "Short", "csng": "Single", "cstr": "String", "cuint": "UInteger", "culng": "ULong", "cushort": "UShort"}
CONSTANTS = {"vbcrlf": "a new line", "vbnewline": "a new line", "vblf": "a new line", "environment.newline": "a new line", "controlchars.crlf": "a new line",
             "controlchars.newline": "a new line"}
END = "end "
# How the wordings of a choice between values begin: words after one could seem to belong to its last part.
CHOICES = ("{0} if ", "{0} or, if ", "{0} as a ", "{0} " + "(")
SIGNS = {"andalso": "and", "orelse": "or", "=": "==", "<>": "!=", "is": "same", "isnot": "not " + "same", "mod": "%", "^": "**"}
NUMBER_TYPES = {"integer", "long", "short", "byte", "uinteger", "ulong", "ushort", "sbyte", "int32", "int64", "int16", "uint32"}
LIST_TYPES = re.compile(r"(?i)^(?:System\.)?(?:Collections\.(?:Generic\.)?)?(?:List|IList|ArrayList|Array|ReadOnlyCollection|Collection|ObservableCollection)\b|\($|\(\)$|\(,+\)$")
DICTIONARY = re.compile(r"(?i)^(?:System\.)?(?:Collections\.(?:Generic\.)?)?(?:I?Dictionary|Hashtable|SortedDictionary|SortedList|NameValueCollection)\b")
STRICT, EXPLICIT = "Require every change from one type of value to another to be written out", "Require every variable to be declared"
INFER = "Work out the types of variables from their first values"
OPTIONS = {("strict", "on"): STRICT, ("strict", None): STRICT, ("strict", "off"): "Let values change from one type to another on their own",
           ("explicit", "on"): EXPLICIT, ("explicit", None): EXPLICIT, ("explicit", "off"): "Let variables appear without being declared",
           ("infer", "on"): INFER, ("infer", None): INFER, ("infer", "off"): "Do not work out the types of variables from their first values",
           ("compare", "binary"): "Compare texts with capitals and small letters told apart", ("compare", "text"): "Compare texts without telling capitals from small letters"}
KINDS = {"class": "Define the class {0}", "interface": "Define the interface {0}", "enum": "Define the set of choices {0}", "structure": "Define the structure {0}", "module": "Define the module {0}"}


def typed(text):
    """The name of a type in words: List(Of String) is a list of String, String() a list of String."""
    if not text or not isinstance(text, str):
        return text
    if m := re.fullmatch(r"(.*?)(?:\((?:\s*,)*\s*\))\??", text):
        return P("a list of {0}", typed(m[1]))
    m = re.fullmatch(r"([\w.]+)\s*\(\s*[Oo][Ff]\s+(.*)\)\??", text)
    if not m:
        return text
    inner, depth, start = [], 0, 0
    for i, c in enumerate(m[2] + ","):
        depth += 1 if c == "(" else -1 if c == ")" else 0
        if c == "," and not depth:
            inner.append(typed(m[2][start:i].strip()))
            start = i + 1
    if m[1].split(".")[-1].lower() in ("list", "ilist", "ienumerable") and len(inner) == 1:
        return P("a list of {0}", inner[0])
    return P("{1} of {0}", listed(inner), m[1])


def walk(node):
    """Every statement and value under this one, itself included, in order."""
    stack = [node]
    while stack:
        x = stack.pop()
        if isinstance(x, N):
            yield x
            stack.extend(reversed([v for v in vars(x).values() if isinstance(v, (N, list, tuple))]))
        elif isinstance(x, (list, tuple)):
            stack.extend(reversed([v for v in x if isinstance(v, (N, list, tuple))]))


def bare(e):
    while e.kind == "paren":
        e = e.a
    return e


class Scope:
    def __init__(self, function=None, gives=False, types=None):
        self.function, self.gives, self.types = function, gives, dict(types or {})
        self.places = []  # loops, choices and guarded parts around the current step
        self.withs = []  # what a leading dot stands for


class VB:
    def __init__(self, reading, comments):
        self.r, self.comments = reading, comments
        self.owner = self.owner_name = None
        self.holder = ""  # class, module, structure or interface being read
        self.scope = Scope()
        self.methods = {}  # name in small letters -> {class in small letters: full name of its record}
        self.classes = {}  # class in small letters -> its name
        self.fields = {}  # class in small letters -> {field: type}
        self.returns = {}
        self.calls = []  # (name shown, line, names it may stand for, how many values) of the function being read

    # ---- what the file declares ----
    def collect(self, statements, owner=""):
        for s in statements:
            if s.kind == "namespace":
                self.collect(s.body, owner)
            elif s.kind == "type":
                self.classes[s.name.lower()] = s.name
                if s.what != "enum":
                    self.collect(s.body, s.name)
            elif s.kind == "method" and s.name.lower() != "new":
                self.methods.setdefault(s.name.lower(), {})[owner.lower()] = f"{owner}.{s.name}" if owner else s.name
                if s.gives:
                    self.returns[s.name.lower()] = s.gives
            elif s.kind == "declare":
                self.methods.setdefault(s.name.lower(), {})[owner.lower()] = s.name
            elif s.kind == "dim":
                table = self.fields.setdefault(owner.lower(), {})
                for d in s.items:
                    table[d.name.lower()] = self.declared(d)
            elif s.kind == "property" and not s.params:
                self.fields.setdefault(owner.lower(), {})[s.name.lower()] = s.type or ""

    def declared(self, d):
        """What a declaration says a thing is, as a type."""
        kind = d.type or ""
        if d.size is not None:
            return kind + "()"
        if not kind and d.value is not None:
            v = d.value
            if v.kind == "new":
                return v.type + ("()" if v.list else "")
            if v.kind == "lambda":
                return "Func"
            if v.kind == "array":
                return "()"
            if v.kind == "bool":
                return "Boolean"
            if v.kind == "num":
                return "Integer" if v.value.isdigit() else "Double"
            if v.kind in ("str", "interp"):
                return "String"
        return kind

    def type_of(self, name):
        """The type of a variable in reach, "" when it has one that is not written, None when there is no such variable."""
        low = name.lower()
        if low in self.scope.types:
            return self.scope.types[low]
        return self.fields.get(self.holder.lower(), {}).get(low)

    def type_of_value(self, e):
        e = bare(e)
        if e.kind == "name":
            return self.type_of(e.name)
        if e.kind == "member" and e.on is not None and e.on.kind == "me":
            return self.fields.get(self.holder.lower(), {}).get(e.name.lower())
        return None

    # ---- values ----
    said = None  # what was put into words for the value being read, so that the parts of a long chain of calls are read once

    def say(self, e):
        if e.kind not in ("apply", "member"):
            return getattr(self, "say_" + e.kind)(e)
        outermost = self.said is None
        if outermost:
            self.said = {}
        try:
            key = id(e), self.both, id(self.scope), len(self.scope.withs)
            if key in self.said:
                return self.said[key]
            text = getattr(self, "say_" + e.kind)(e)
            if not self.r.doubtful:
                self.said[key] = text
            return text
        finally:
            if outermost:
                self.said = None

    def value(self, e):
        """A value that is stored, handed over or returned."""
        if bare(e).kind == "binary" and bare(e).op in ("and", "or") and self.logic(bare(e)) == "unknown":
            return P("whether {0}", self.test(e))
        if self.is_test(e):
            return P("whether {0}", self.test(e)) if bare(e).kind == "binary" and bare(e).op in ("and", "or", "andalso", "orelse", "xor") else whether(self.say(e))
        return whether(self.say(e))

    def is_test(self, e):
        e = bare(e)
        if e.kind == "binary":
            if e.op in ("and", "or", "xor", "andalso", "orelse"):
                return self.logic(e) == "logical"
            return e.op in ("=", "<>", "<", ">", "<=", ">=", "like", "is", "isnot")
        if e.kind == "unary":
            return e.op == "not" and self.truth(e.a) is True
        return e.kind == "typeof"

    def truth(self, e):
        """True for a yes-or-no value, False for a number or a set of bits, None when the code does not tell."""
        e = bare(e)
        if e.kind in ("bool", "typeof"):
            return True
        if e.kind == "num":
            return False
        if e.kind == "unary":
            return self.truth(e.a) if e.op == "not" else False
        if e.kind == "binary":
            if e.op in ("=", "<>", "<", ">", "<=", ">=", "like", "is", "isnot", "andalso", "orelse"):
                return True
            if e.op in ("and", "or", "xor"):
                a, b = self.truth(e.a), self.truth(e.b)
                return a if a is not None else b
            return False
        kind = (self.type_of_value(e) or "").lower()
        if kind == "boolean":
            return True
        if kind in NUMBER_TYPES:
            return False
        name = e
        while name.kind == "apply":
            name = name.on
        if name.kind in ("name", "member") and YES_OR_NO.match(name.name):
            return True
        return None

    def flag(self, e):
        """Color.Red, FontStyle.Bold: a named choice of the .NET world."""
        e = bare(e)
        if e.kind == "name":  # vbYesNo, vbQuestion
            return e.name.lower() in VB_FLAGS and self.truth(e) is None
        return e.kind == "member" and e.on is not None and re.match(r"[A-Z]", e.name) and self.dotted(e.on) is not None and re.search(r"(?:Style|Styles|Flags|Attributes|Options|Buttons|Icon|Access|Share|Mode|Keys|Anchor\w*|Rights)$", self.dotted(e.on)) is not None

    def compared(self, side, op, other):
        """(flags And Mask) <> 0, (flags And Mask) = Mask: what is compared with a number, or with one of its own parts, is a set of bits."""
        if side.kind != "binary" or side.op not in ("and", "or", "xor") or self.logic(side) != "unknown":
            return
        parts = self.chain(side, (side.op,))
        if op in ("<", ">", "<=", ">=") or op in ("=", "<>") and (self.truth(other) is False or self.flag(other) or any(self.same(p, other) for p in parts)):
            side.bits = True

    def same(self, a, b):
        """Whether two names are written the same."""
        a, b = self.dotted(bare(a)), self.dotted(bare(b))
        return bool(a and b) and a.lower() == b.lower()

    def logic(self, e):
        """Whether And, Or or Xor here work on yes-or-no values, on bits, or on something the code does not tell."""
        if e.op in ("andalso", "orelse"):
            return "logical"
        if getattr(e, "bits", False):
            return "bits"
        sides = [self.truth(e.a), self.truth(e.b)]
        if False in sides or self.flag(e.a) or self.flag(e.b):
            return "bits"
        return "logical" if sides == [True, True] else "unknown"

    def side(self, e):
        """A part of a larger value. Brackets that matter for the meaning stay."""
        inner = bare(e)
        text = self.say(inner)
        if inner is not e and inner.kind in ("binary", "unary", "ifexpr", "typeof", "lambda", "query"):
            return P("({0})", text)
        return text

    def operand(self, e, parent):
        """A side of an operator. A side that holds together less tightly than the sentence shows gets brackets."""
        text = self.side(e)
        inner = bare(e)
        choosing = inner.kind in ("ifexpr", "query", "lambda") or inner.kind == "apply" and inner.on.kind == "name" and inner.on.name.lower() == "iif"
        divided = inner.kind == "binary" and "\\" in (inner.op, parent)
        if (choosing or divided or self.open_ended(text) and (BINDS.get(parent, 0) >= 6 or not getattr(text, "key", "").startswith("what {0} "))) and getattr(text, "key", "") != "({0})":
            return P("({0})", text)
        if e.kind == "binary" and BINDS[e.op] < BINDS[parent] and getattr(text, "key", "") != "({0})" and BINDS[parent] <= 5:
            return text
        if e.kind == "unary" and e.op == "not" and parent in ("=", "<>"):
            return P("({0})", text)
        return text

    def say_generic(self, e):
        return P("{0} for the type {1}", self.text_of(e.on), listed(map(typed, e.types)))

    def text_of(self, e):
        """A name before (Of …), as written."""
        name = self.dotted(e)
        return name if name else self.say(e)

    def say_named(self, e):
        return set_to(e.name, self.value(e.a))

    def say_paren(self, e):
        return self.say(e.a)

    def say_num(self, e):
        return e.value

    def say_str(self, e):
        return q(e.value)

    def say_date(self, e):
        return P("the date {0}", e.value)

    def say_code(self, e):
        self.r.doubt()
        return P("the code {0}", "“" + one_line(e.text) + "”")

    def say_bool(self, e):
        return P("true") if e.value else P("false")

    def say_nothing(self, e):
        return P("nothing (null)")

    def say_me(self, e):
        return THIS

    def say_base(self, e):
        return P("the class this one is based on")

    def say_name(self, e):
        low = e.name.lower()
        if low in CONSTANTS:
            return P(CONSTANTS[low])
        kind = self.type_of(e.name)
        if self.scope.gives and low == (self.scope.function or "").lower() and low not in self.scope.types:
            return P("what this function gives back")
        if kind is None and self.own(None, e.name):
            self.link(e, None, e.name, 0)
            return call(self.own(None, e.name))
        if kind is None and low == "now":
            return P("the current date and time")
        return e.name

    def dotted(self, e):
        """a.b.c as written, when the value is nothing but names."""
        parts = []
        while e is not None and e.kind == "member" and not e.safe:
            parts.append(e.name)
            e = e.on
        if e is None or e.kind != "name":
            return None
        return ".".join([e.name, *reversed(parts)])

    def say_member(self, e):
        name, low = e.name, e.name.lower()
        dotted = self.dotted(e)
        if dotted and dotted.lower() in CONSTANTS:
            return P(CONSTANTS[dotted.lower()])
        if dotted and dotted.lower() in ("datetime.now", "date.now"):
            return P("the current date and time")
        on = e.on
        if on is None:
            if not self.scope.withs:
                self.r.doubt()
                return P("the code {0}", "“." + name + "”")
            of = self.scope.withs[-1]
        elif on.kind == "me" and self.own(on, name) and self.type_of_value(e) is None:
            self.link(e, on, name, 0)
            return call(self.own(on, name), THIS)
        else:
            if on.kind == "name" and on.name.lower() in self.classes and self.type_of(on.name) is None and low in self.methods and on.name.lower() in self.methods[low]:
                self.link(e, on, name, 0)
                return call(name, on.name)
            of = self.side(on) if on.kind != "base" else self.say(on)
            if on.kind in ("cast", "ifexpr", "binary", "unary", "await") or getattr(of, "key", "").startswith(CHOICES):
                of = P("({0})", of)
            if low in NO_BRACKETS:  # other names may well be properties: range.First
                return self.known_on(low, of, [])
        if low in ("length", "count"):
            return P("the number of items in {0}", of)
        # System.Drawing.Point and Color.Red are names of their own; reader.Value is not.
        if dotted and re.match(r"[A-Z]", dotted) and self.type_of(dotted.split(".")[0]) is None and dotted.split(".")[0].lower() in (
                "system", "microsoft", "my", *TOOLBOX, *(c for c, n in self.classes.items())):
            return dotted
        text = member(name, of)
        return P("{0}, if available", text) if e.safe else text

    def known_on(self, low, of, values):
        words = KNOWN_ON[low, len(values)]
        return P(words, *fitted(words, [of, *values]))

    def joined(self, parts):
        if len(parts) < 2:
            return parts[0] if parts else '""'
        text = parts[0]
        for p in parts[1:]:
            text = P("{0} then {1}", text, p)
        return P("the text {0}", text)

    def chain(self, e, ops):
        parts = []
        while e.kind == "binary" and e.op in ops:
            parts.append(e.b)
            e = e.a
        return [e, *reversed(parts)]

    def say_binary(self, e):
        op = e.op
        if op == "&":
            return self.joined([self.operand(p, op) for p in self.chain(e, ("&",))])
        if op == "+":
            parts = self.chain(e, ("+",))
            if any(bare(p).kind in ("str", "interp") for p in parts) and not any(bare(p).kind == "num" for p in parts):
                return self.joined([self.operand(p, "&") for p in parts])
        a, b = bare(e.a), bare(e.b)
        if op in ("is", "isnot", "=", "<>") and "nothing" in (a.kind, b.kind):
            other = e.a if b.kind == "nothing" else e.b
            if op in ("is", "isnot"):
                return P("{0} is set" if op == "isnot" else "{0} is not set", self.side(other))
            return binary(SIGNS[op], self.side(other), P("the empty value"))
        if op in ("and", "or", "xor", "andalso", "orelse"):
            return self.logical(e)
        for side, other in ((a, b), (b, a)):
            self.compared(side, op, other)
        left, right = self.operand(e.a, op), self.operand(e.b, op)
        if op == "like":
            return P("{0} fits the pattern {1}", closed(left), right)
        if op == "\\":
            return P("the whole-number part of {0} divided by {1}", closed(left), right)
        return binary(SIGNS.get(op, op), left, right)

    both = False  # inside an And or Or that has said so for all its parts

    def logical(self, e):
        kind, op = self.logic(e), e.op
        if kind == "bits":
            for part in (bare(e.a), bare(e.b)):  # and so are its parts: flags And Not Mask
                if part.kind == "binary" and part.op in ("and", "or", "xor") or part.kind == "unary" and part.op == "not":
                    part.bits = True
            return binary({"and": "&", "or": "|", "xor": "^"}[op], self.operand(e.a, op), self.operand(e.b, op))
        kept, self.both = self.both, op in ("and", "or") or op == "xor" and self.both
        a, b = self.test(e.a, op), self.test(e.b, op)
        self.both = kept
        if op == "xor":
            return P("either {0} or {1}, but not both", closed(a), b)
        text = binary("and" if op in ("and", "andalso") else "or", a, b)
        if op in ("and", "or"):
            if not self.both:  # said once, for every And and Or inside as well
                return P("{0} (both sides are always worked out; if they are numbers, their bits are combined)" if kind == "unknown" else "{0} (both sides are always worked out)", text)
        elif self.both:  # (a OrElse b) Or c is not a Or b Or c
            return P("{0} (the second side is worked out only if needed)", text)
        return text

    def say_unary(self, e):
        inner = bare(e.a)
        if e.op == "not":
            if getattr(e, "bits", False) and inner.kind == "binary" and inner.op in ("and", "or", "xor"):
                inner.bits = True  # flags And Not (One Or Two)
            if self.truth(e.a) is False or self.flag(e.a) or getattr(e, "bits", False):
                return unary("~", self.side(e.a))
            return unary("not", self.test(bare(e.a)))
        text = self.side(e.a)
        if e.op == "-":
            if inner is e.a and (inner.kind in ("binary", "ifexpr") or inner.kind == "apply" and self.open_ended(text)):
                text = P("({0})", text)
            return unary("-", text)
        return text

    def test(self, e, within=""):
        """A value used as a test: "done" becomes "done is true"."""
        if e.kind == "paren":
            text = self.test(e.a)
            return P("({0})", text) if within and bare(e).kind in ("binary", "ifexpr") else text
        if e.kind == "binary" and e.op in ("and", "or", "xor", "andalso", "orelse"):
            if self.logic(e) == "bits":
                return P(BINARY["!="], self.say(e), "0")
            text = self.say(e)
            return P("({0})", text) if within and BINDS[e.op] != BINDS.get(within) else text
        text = self.say(e)
        if e.kind != "bool" and (not isinstance(text, Phrase) or text.key in NAMING or text.key.startswith("what {0} gives for ")):
            name = e
            while name.kind == "apply":
                name = name.on
            text = text.parts[0] if isinstance(text, Phrase) and text.key == "{0}, if available" else text
            return P("{0} is true", text)
        return text

    def say_typeof(self, e):
        return P("{0} is not a kind of {1}" if e.no else "{0} is a kind of {1}", self.side(e.a), typed(e.type))

    def say_await(self, e):
        return unary("await", self.say(e.a))

    def say_addressof(self, e):
        a = e.a
        name = a.name if a.kind in ("name", "member") else None
        if name:
            on = a.on if a.kind == "member" else None
            own = self.own(on, name)
            if own:
                self.link(a, on, name, None)
                return own
        return self.say(a) if a.kind != "member" or a.on is None or a.on.kind != "me" else a.name

    def held(self, v):
        """A value with more words after it: brackets when those could seem to belong to its last part only."""
        text = self.side(v)
        if (v.kind in ("binary", "unary", "ifexpr", "cast") or self.open_ended(text)) and getattr(text, "key", "") != "({0})":
            return P("({0})", text)
        return text

    def say_cast(self, e):
        value = self.held(e.a)
        if e.how == "trycast":
            return P("{0} as a {1}, or nothing if it is something else", closed(value), typed(e.type))
        words = "{0} treated as {1}" if e.how == "directcast" else "{0} converted to {1}"
        return P(words, *fitted(words, (value, typed(e.type))))

    def say_gettype(self, e):
        return P("the type {0}", typed(e.type))

    def chosen(self, v):
        """One of the values to choose from: a choice inside it keeps to itself."""
        text = self.value(v)
        if self.open_ended(text) and text.key.startswith(CHOICES):
            return P("({0})", text)
        return text

    def say_ifexpr(self, e):
        if len(e.args) == 2:
            return binary("??", self.chosen(e.args[0]), self.chosen(e.args[1]))
        test, a, b = e.args
        return P("{0} if {1}, otherwise {2}", closed(self.chosen(a)), self.test(test), self.chosen(b))

    def say_interp(self, e):
        parts = []
        for p in e.parts:
            if isinstance(p, str):
                parts.append(q(p))
                continue
            value, width, style = p
            text = self.side(value)
            if style is not None:
                text = P("{0} in the format {1}", closed(text), q(style))
            if width is not None:
                text = P("{0} in a space {1} characters wide", P("({0})", text) if style is not None else closed(text), width)
            parts.append(text)
        return self.joined(parts)

    def group(self, e, kind, entries, say):
        """A list or group written out. A long one gets a row for each entry; a long list of plain values is counted."""
        simple = all(isinstance(x, N) and x.kind in ("num", "str", "name", "bool", "nothing", "member") for x in entries)
        if len(entries) > 6 and simple:
            return P("a list of {0} values, starting with {1}", len(entries), listed(say(x) for x in entries[:3]))
        span = lambda x: (x[2], x[3]) if isinstance(x, tuple) else (x.line, x.last)
        if len(entries) > 1 and e.last - e.line >= 2 and (len(entries) > 6 or any(a < b for a, b in map(span, entries))):
            def rows(steps):
                with steps.inside():
                    for x in entries:
                        text = say(x)
                        steps.add("Prepare", text if kind == "group" else P("Entry: {0}", text), span(x))

            self.r.apart((span(entries[0])[0] - 1, span(entries[-1])[1] + 1), rows)
            return P("a group with {0} entries, listed below" if kind == "group" else "a list of {0} entries, listed below", len(entries))
        texts = [say(x) for x in entries]
        return grouped(kind, [P("({0})", t) if isinstance(x, N) and x.kind == "binary" else t for t, x in zip(texts, entries)])

    def say_array(self, e):
        return self.group(e, "list", e.items, self.value)

    def member_set(self, x):
        name, value = x[0], x[1]
        return set_to(name, self.value(value)) if name else self.value(value)

    def inside(self, made):
        """Says one member of With { }: a leading dot in its value means the new object."""
        def say(x):
            self.scope.withs.append(made)
            scope = self.scope
            try:
                return self.member_set(x)
            finally:
                scope.withs.pop()

        return say

    def say_anonymous(self, e):
        return self.group(e, "group", e.fields, self.inside(P("the object being made")))

    def say_new(self, e):
        if e.list:
            if e.items:
                return self.group(e, "list", e.items, self.value)
            if e.sizes and all(v is not None for _, v in e.sizes):
                return self.room(e.sizes, e.type)
            return P("an empty list")
        self.link_new(e)
        made = new(e.type, self.arguments(e.args))
        if e.start:
            return P("{0}, holding {1}", made, self.group(e, "group", e.start, self.inside(P("the new {0}", e.type))))
        if e.items:
            return P("{0}, holding {1}", made, self.group(e, "list", e.items, self.value))
        return made

    def room(self, sizes, kind):
        """New arrays: VB names the last position, so there is room for one more."""
        counts = []
        for _, v in sizes:
            if v.kind == "to":
                v = v.b
            if v.kind == "num" and v.value.isdigit():
                counts.append(str(int(v.value) + 1))
            elif v.kind == "unary" and v.op == "-" and v.a.kind == "num" and v.a.value == "1":
                counts.append("0")
            elif v.kind == "binary" and v.op == "-" and bare(v.b).kind == "num" and bare(v.b).value == "1":
                counts.append(self.say(v.a))
            else:
                counts.append(P("({0})", P("{0} plus {1}", self.side(v), "1")))
        count = counts[0]
        for c in counts[1:]:
            count = P("{0} times {1}", count, c)
        return P("a new list with room for {0} {1}", count, kind)

    def say_to(self, e):
        return P("{0} to {1}", self.say(e.a), self.say(e.b))

    def say_lambda(self, e):
        given = listed(self.params(e.params))
        kept = self.scope
        inner = Scope(kept.function, False, kept.types)
        inner.withs = list(kept.withs)  # its rows are made later, when the block may be over
        for p in e.params:
            inner.types[p[0].lower()] = p[1] or ""
        self.scope = inner
        try:
            if e.body is not None and not e.sub:
                result = self.value(e.body)
                return P("a small function: given {0}, it gives {1}", given, result) if given else P("a small function that gives {0}", result)
            if e.body is not None:
                short = self.short(e.body)
                if short is not None:
                    return P("a small function: given {0}, it does this: {1}", given, short) if given else P("a small function that does this: {0}", short)
        finally:
            self.scope = kept
        if not e.block:
            return P("a function that does nothing")

        def rows(steps):
            label = P("The function given {0}", given) if given else P("The function used here")
            steps.add("Function", label, (e.line, e.last), (e.header + 1, e.last))
            outer, name = self.scope, steps.name
            self.scope, steps.name = inner, P("this function")
            with steps.inside(label):
                self.block(e.block, steps)
            self.scope, steps.name = outer, name

        self.r.apart((e.line, max(e.last, e.line + 1)), rows)
        return P("a function given {0}, shown below", given) if given else P("a function, shown below")

    def short(self, s):
        """The one statement of a small Sub, said inside a sentence; None when it is not that simple."""
        if s.kind == "call":
            text = self.done(s.value)
        elif s.kind == "assign":
            text = self.change(s)
        else:
            return None
        return type(text)(text.key[:1].lower() + text.key[1:], *text.parts) if isinstance(text, Phrase) else text

    def say_query(self, e):
        parts, result, name = [], None, None
        for kind, *x in e.parts:
            if kind == "from":
                name = x[0] if name is None else name
                self.scope.types[x[0].lower()] = ""
                parts.append(("{0}, for each {1} in {2}", x[0], self.say(x[1])))
            elif kind == "where":
                parts.append(("{0}, only where {1}", self.test(x[0])))
            elif kind == "order":
                keys = [P("{0} from high to low", closed(self.say(k))) if down else self.say(k) for k, down in x[0]]
                parts.append(("{0}, sorted by {1}", listed(keys)))
            elif kind == "let":
                parts.append(("{0}, with {1}", set_to(x[0], self.value(x[1]))))
            elif kind == "distinct":
                parts.append(("{0}, without repeats",))
            elif kind in ("take", "skip"):
                parts.append(("{0}, only the first {1}" if kind == "take" else "{0}, leaving out the first {1}", self.say(x[0])))
            elif kind == "select":
                out = [set_to(n, self.value(v)) if n else self.value(v) for n, v in x[0]]
                result = listed(out)
        text = P("a series of {0}", result if result is not None else name)
        for words, *values in parts:
            text = P(words, text, *values)
        return text

    # ---- calls ----
    def own(self, on, name):
        """The full name of a function of this file that a call on `on` means, or None."""
        found = self.methods.get(name.lower())
        if not found:
            return None
        holder = self.holder.lower()
        if on is None or on.kind == "me":
            if holder in found:
                return name
            if on is None and len(found) == 1:
                return name
            return None
        if on.kind == "name":
            low = on.name.lower()
            kind = (self.type_of(on.name) or low).lower()
            return name if kind.split("(")[0] in found else None
        return None

    def link(self, at, on, name, count):
        """Remember a call for the flowchart and the links between files."""
        found = self.methods.get(name.lower(), {})
        holder = self.holder.lower()
        names = []
        if on is None:
            if holder in found:
                names = [found[holder]]
            elif len(found) == 1:
                names = list(found.values())
            else:
                names = [name]
        elif on.kind == "me":
            names = [found.get(holder, f"{self.holder}.{name}")]
        elif on.kind == "name":
            kind = self.type_of(on.name)
            kind = self.plain_name(kind) if kind else on.name if on.name.lower() in self.classes or kind is None and on.name[:1].isupper() else None
            if kind:
                low = kind.lower()
                names = [found[low] if low in found else f"{self.classes.get(low, kind)}.{name}"]
        self.calls.append((name, at.line, names, count))

    def plain_name(self, text):
        text = re.sub(r"(?i)\(of .*", "", text or "").rstrip("?")
        return None if "(" in text or not text else text.split(".")[-1]

    def link_new(self, e):
        kind = self.plain_name(e.type)
        if kind:
            self.calls.append((kind, e.line, [f"{self.classes.get(kind.lower(), kind)}.New"], len(e.args)))

    def open_ended(self, text):
        """Whether words that follow could be taken for part of this value."""
        key = getattr(text, "key", "")
        return key.startswith(("what {0} gives for ", "{0}, then ", *CHOICES)) or key.startswith("the result of calling ") and " with " in key

    def arguments(self, args):
        """The values handed over, each in words."""
        out = []
        for name, v in args:
            if v is None:
                text = P("nothing given")
            else:
                text = self.value(v)
                if v.kind in ("binary", "unary") or self.open_ended(text):
                    text = P("({0})", text)
            out.append(set_to(name, text) if name else text)
        inner = out[0].parts[0] if len(out) == 1 and getattr(out[0], "key", "") == "({0})" else None
        return [inner] if getattr(inner, "key", "").startswith(("the text {0}", "a small function ")) else out

    def known(self, dotted, name, on, of, args, effect):
        """The everyday sentence for a call everyone knows, if there is one."""
        if any(n or v is None for n, v in args):
            return None
        if dotted and dotted.lower() == "string.format" and len(args) > 1:
            values = self.arguments(args)
            return P("{0} filled in with {1}", closed(values[0]), listed(values[1:]))
        tables = []
        if dotted and not self.own(on, name):
            tables.append((KNOWN, dotted.lower(), []))
        if of is not None and not self.own(on, name) and (on is None or on.kind != "base"):
            tables.append((KNOWN_ON, name.lower(), [of]))
        for table, key, first in tables:
            for count in (len(args), None):
                words = table.get((key, count))
                if words and (effect or not words[0].isupper()) and (count is not None or args):
                    values = [*first, *([self.value(v) for _, v in args] if count is not None else [listed(self.arguments(args))])]
                    values = [P("({0})", t) if i >= len(first) and count is not None and (bare(args[i - len(first)][1]).kind == "binary" or self.open_ended(t)) else t for i, t in enumerate(values)]
                    values = fitted(words, values)
                    return Act(words[0].lower() + words[1:], *values) if words[0].isupper() else P(words, *values)
        return None

    def say_apply(self, e, effect=False):
        on, args = e.on, e.args
        if args is None:  # Name(Of T) without brackets
            text = self.say(on)
            return P("{0} for the type {1}", text, listed(map(typed, e.types)))
        name, target, of = None, None, None
        if on.kind == "name":
            name = on.name
        elif on.kind == "member":
            name, target = on.name, on.on
        if name is not None:
            low = name.lower()
            variable = self.type_of(name) if target is None else self.type_of_value(on)
            if target is None and low in CONVERT and len(args) == 1 and args[0][1] is not None:
                words = "{0} converted to {1}"
                return P(words, *fitted(words, (self.held(args[0][1]), CONVERT[low])))
            if target is None and low == "iif" and len(args) == 3 and all(v is not None for _, v in args):
                test, a, b = (v for _, v in args)
                text = P("{0} if {1}, otherwise {2}", closed(self.chosen(a)), self.test(test), self.chosen(b))
                return P("{0} (both outcomes are always worked out)", text) if any(x.kind == "apply" for v in (a, b) for x in walk(v)) else text
            if target is None and low == "nameof" and len(args) == 1:
                named = args[0][1]
                if named.kind == "apply" and named.args is None:
                    named = named.on
                if not self.dotted(named):
                    self.r.doubt()
                return P("the name {0}", self.dotted(named) or P("the code {0}", "“?”"))
            if on.kind == "member":
                of = self.scope.withs[-1] if target is None and self.scope.withs else None if target is None else self.say(target) if target.kind == "base" else self.side(target)
            dotted = self.dotted(on)
            if variable is None:
                found = self.known(dotted, name, target, of, args, effect)
                if found is not None:
                    return found
            if variable is not None and (LIST_TYPES.search(variable) or DICTIONARY.match(variable)) and args and all(v is not None and not n for n, v in args):
                return self.entry(self.side(on), args, LIST_TYPES.search(variable))
        certain = effect or not args or any(n or v is not None and v.kind in ("lambda", "addressof") for n, v in args) or e.types
        if name is None:
            if on.kind == "base":
                certain = True
        else:
            if self.own(target, name) and (target is not None or self.type_of(name) is None):
                certain = True
                self.link(e, target, name, len(args))
            elif target is not None and (target.kind == "base" or name.lower() in METHODS):
                certain = True
            elif target is not None and (self.dotted(target) or "").split(".")[-1].lower() in TOOLBOX:
                certain = True
            elif variable is not None and re.match(r"(?i)(?:system\.)?(?:func|action)\b", variable):
                certain = True
            elif target is None and on.kind == "name" and variable is None and name.lower() in RUNTIME:
                certain = True
        if certain:
            of = None
            if on.kind == "member":
                of = self.scope.withs[-1] if target is None and self.scope.withs else None if target is None else self.say(target) if target.kind == "base" else self.side(target)
            if name is None:
                return call(P("the function given by {0}", self.say(on)), None, self.arguments(args))
            if target is not None and target.kind == "apply" and isinstance(of, Phrase) and (of.key in CALLS or of.key == "{0}, then {1}"):
                values = self.arguments(args)
                link = P("{0} with {1}", name, listed(values)) if values else name
                return P("{0}, then {1}", closed(of), link)
            text = call(name, of, self.arguments(args))
            safe = e.safe or on.kind == "member" and on.safe
            return P("{0}, if available", text) if safe else text
        # An entry of a list or a call: one wording that is true for both.
        subject = self.say(on)
        values = listed(self.arguments(args))
        text = P("what {0} gives for {1}", subject, values)
        return P("{0}, if available", text) if e.safe else text

    def entry(self, of, args, numbered):
        keys = listed(self.arguments(args))
        return item(keys, of, bool(numbered) and len(args) == 1 and bare(args[0][1]).kind == "num")

    def done(self, e):
        """What a value worked out for its effect does."""
        if e.kind == "await":
            return P("Wait for: {0}", self.say(e.a))
        if e.kind == "apply":
            text = self.say_apply(e, True)
        elif e.kind == "name":
            own = self.own(None, e.name)
            if own:
                self.link(e, None, e.name, 0)
            text = call(own or e.name)
        elif e.kind == "member":
            on = e.on
            of = self.scope.withs[-1] if on is None and self.scope.withs else None if on is None else self.say(on) if on.kind == "base" else self.side(on)
            own = self.own(on, e.name) if on is not None else None
            if own:
                self.link(e, on, e.name, 0)
            found = None if own or of is None else self.known(self.dotted(e), e.name, on, of, [], True)
            if found is None and of is None:
                self.r.doubt()
                return P("Work out {0}", P("the code {0}", "“." + e.name + "”"))
            text = found if found is not None else P("{0}, then {1}", closed(of), e.name) if on is not None and on.kind == "apply" and isinstance(of, Phrase) and of.key in CALLS else call(e.name, of)
            if e.safe:
                text = P("{0}, if available", text)
        else:
            text = self.say(e)
        return as_step(self.chained(text))

    def chained(self, text):
        """ "the result of calling a, then b" as something done: "Call a, then b"."""
        if isinstance(text, Phrase) and text.key == "{0}, then {1}":
            return Act(text.key, as_step(self.chained(text.parts[0])), text.parts[1])
        return text

    # ---- changes ----
    def target(self, t):
        """What stands left of "=": it is never a call."""
        if t.kind == "apply" and t.args is not None and t.args and all(v is not None and not n for n, v in t.args):
            of = self.target(t.on)
            variable = self.type_of_value(t.on)
            return self.entry(of, t.args, variable and LIST_TYPES.search(variable))
        if t.kind == "name":
            if self.scope.gives and t.name.lower() == (self.scope.function or "").lower() and t.name.lower() not in self.scope.types:
                return P("what this function gives back")
            return t.name
        return self.say(t)

    def change(self, s):
        t, v, op = s.target, s.value, s.op
        target = self.target(t)
        inner = bare(v)
        if op == "=":
            if t.kind == "name" and isinstance(target, Phrase) and target.key == "what this function gives back":
                return P("Set what this function gives back to {0}", self.value(v))
            return P("Set {0} to {1}", target, self.value(v))
        if op in ("+=", "-=") and inner.kind in ("lambda", "addressof"):
            return P("Whenever {0} happens, run {1}" if op == "+=" else "When {0} happens, no longer run {1}", target, self.say(inner))
        if op == "&=" or op == "+=" and inner.kind in ("str", "interp"):
            return P("Add {0} to the end of {1}", self.value(v), target)
        sign = {"+=": "+", "-=": "-", "*=": "*", "/=": "/", "\\=": "\\", "^=": "**", "<<=": "<<", ">>=": ">>"}[op]
        value = self.side(v)
        if sign == "\\":
            return P("Set {0} to {1}", target, P("the whole-number part of {0} divided by {1}", target, value))
        return assign(sign, target, value)

    # ---------------------------------------------------------------- steps
    def block(self, statements, steps):
        for s in statements:
            self.step(s, steps)

    def step(self, s, steps):
        before = len(steps.rows)
        try:
            getattr(self, "step_" + s.kind)(s, steps)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            self.r.faults.append(f"line {s.line}, {s.kind}: {type(e).__name__}: {e}")
            del steps.rows[before:]
            steps.unknown((s.line, s.last))
        self.r.later = []

    def add(self, steps, tag, text, s, header=None, **more):
        """One step for a statement; `header` is the last line of what stands before its inner steps."""
        steps.add(tag, text, (s.line, s.last), None if header is None else (header + 1, s.last), **more)

    def body(self, label, statements, steps, kind=None, at=None):
        with steps.inside(label):
            if not statements and at:
                return steps.add("Prepare", P("Do nothing here"), (at, at))
            if kind:
                self.scope.places.append(kind)
            self.block(statements, steps)
            if kind:
                self.scope.places.pop()

    def step_bad(self, s, steps):
        steps.unknown((s.line, s.last))

    def step_call(self, s, steps):
        v = s.value
        if v.kind == "apply" and v.on.kind == "member" and v.on.name.lower() == "new" and v.on.on is not None and v.on.on.kind in ("base", "me"):
            which = P("Start with the setup of the class this one is based on") if v.on.on.kind == "base" else P("Start with another setup of this class")
            values = self.arguments(v.args)
            return self.add(steps, "Action", P("{0}, using {1}", which, listed(values)) if values else which, s)
        if v.kind == "member" and v.name.lower() == "new" and v.on is not None and v.on.kind in ("base", "me"):
            return self.add(steps, "Action", P("Start with the setup of the class this one is based on") if v.on.kind == "base" else P("Start with another setup of this class"), s)
        self.add(steps, "Action", self.done(v), s)

    def step_assign(self, s, steps):
        self.add(steps, "Action", self.change(s), s)

    def step_dim(self, s, steps):
        self.marked(s, steps)
        constant = "const" in s.marks
        for d in s.items:
            self.scope.types[d.name.lower()] = self.declared(d)
            if d.size is not None and d.value is None and d.size:
                text = P("Set {0} to {1}", d.name, self.room(d.size, d.type or P("values")))
            elif d.value is not None:
                text = P("The fixed value {0} is {1}" if constant else "Set {0} to {1}", d.name, self.value(d.value))
            else:
                kind = d.type and (P("a list of {0}", typed(d.type)) if d.size is not None else typed(d.type))
                text = P("Declare {0} as {1}", d.name, kind) if kind else P("Declare {0}", d.name)
            if "static" in s.marks:
                text = P("Once only, and kept between calls: {0}", text)
            steps.add("Prepare", text, (d.line, d.last))
        self.r.cover(s.line, s.last) if not self.r.later else None

    def step_return(self, s, steps):
        self.add(steps, "Return", P("Return {0}", self.value(s.value)) if s.value else P("Leave this function"), s)

    def step_yield(self, s, steps):
        self.add(steps, "Action", P("Hand out {0}", self.value(s.value)), s)

    def step_exit(self, s, steps):
        what = s.what
        if what in ("Sub", "Function", "Property", "Operator"):
            text = P("Leave this function")
        elif what == "Select":
            text = P("Leave this case")
        elif what == "Try":
            text = P("Leave the steps being tried")
        else:
            loops = [p for p in self.scope.places if p in ("For", "Do", "While")]
            text = P("Leave the loop") if not loops or loops[-1] == what else P("Leave the {0} loop", what)
        self.add(steps, "Exit", text, s)

    def step_continue(self, s, steps):
        loops = [p for p in self.scope.places if p in ("For", "Do", "While")]
        self.add(steps, "Exit", P("Skip to the next loop round") if not loops or loops[-1] == s.what else P("Skip to the next round of the {0} loop", s.what), s)

    def step_throw(self, s, steps):
        if not s.value:
            text = P("Rethrow the current exception")
        elif "try" in self.scope.places:
            text = P("{0}. {1}", P("Raise {0}", self.say(s.value)), P("Look for a matching catch here before leaving the function"))
        else:
            text = P("Stop {0} and raise {1}", steps.name, self.say(s.value))
        self.add(steps, "Exit", text, s)

    def step_goto(self, s, steps):
        self.add(steps, "Exit", P("Continue at the part called {0}", s.name), s)

    def step_label(self, s, steps):
        self.add(steps, "Prepare", P("The part below is called {0}", s.name), s)

    def step_onerror(self, s, steps):
        if s.next:
            text = P("From here on, skip whatever fails and go on")
        elif s.to == "0":
            text = P("From here on, a failure stops the program again")
        elif s.to == "-1":
            text = P("Forget the error that happened")
        else:
            text = P("From here on, continue at {0} if something fails", s.to)
        self.add(steps, "Prepare", text, s)

    def step_resume(self, s, steps):
        if s.to is None:
            text = P("Try the step that failed again")
        elif s.to.lower() == "next":
            text = P("Go on with the step after the one that failed")
        else:
            text = P("Continue at the part called {0}", s.to)
        self.add(steps, "Exit", text, s)

    def step_end(self, s, steps):
        self.add(steps, "Exit", P("Stop the program at once"), s)

    def step_stop(self, s, steps):
        self.add(steps, "Action", P("Pause here while someone is watching with a debugger"), s)

    def step_redim(self, s, steps):
        for t in s.items:
            of = self.target(t.on)
            kind = self.type_of_value(t.on)
            room = self.room(t.args, self.plain_name((kind or "").replace("()", "")) or P("values"))
            self.add(steps, "Action", P("Change the size of {0}, keeping what is in it: {1}" if s.keep else "Set {0} to {1}", of, room), s)

    def step_erase(self, s, steps):
        for t in s.items:
            self.add(steps, "Action", P("Set {0} to {1}", self.target(t), P("nothing (null)")), s)

    def step_handler(self, s, steps):
        handler = self.say(s.handler)
        self.add(steps, "Action", P("Whenever {0} happens, run {1}" if s.add else "When {0} happens, no longer run {1}", self.say(s.event), handler), s)

    def step_raise(self, s, steps):
        v = s.value
        args = v.args if v.kind == "apply" else []
        on = v.on if v.kind == "apply" else v
        name = self.dotted(on) or on.name
        values = self.arguments(args or [])
        self.add(steps, "Action", P("Announce {0} with {1}", name, listed(values)) if values else P("Announce {0}", name), s)

    def step_if(self, s, steps):
        for i, (test, body, line, header) in enumerate(s.branches):
            label = P("Otherwise") if test is None else P("Otherwise, if {0}" if i else "If {0}", self.test(test))
            last = s.last if s.inline else (body[-1].last if body else header)
            steps.add("Else" if i else "Check", label, (line if i else s.line, max(line, header, last) if i else s.last), (header + 1, s.last), **({"test": True} if i and test is not None else {}))
            self.body(label, body, steps, at=None if s.inline else line)

    def step_select(self, s, steps):
        self.add(steps, "Branch", P("Choose a case using {0}", self.say(s.value)), s, s.header)
        with steps.inside():
            self.block(s.extra, steps)
            for c in s.cases:
                if c.bad:
                    self.step(c.bad, steps)
                    label = None
                else:
                    label = P("If no case matches") if c.labels is None else P("Case {0}", self.either([self.label(x) for x in c.labels]))
                    steps.add("Case", label, (c.line, c.last), (c.header + 1, c.last))
                self.body(label, c.body, steps, "Select")

    def either(self, parts):
        text, *more = parts
        for p in more:
            text = P("{0} or {1}", text, p)
        return text

    def label(self, x):
        kind = x[0]
        if kind == "value":
            return self.side(x[1])
        if kind == "to":
            a, b = bare(x[1]), bare(x[2])
            return P("the numbers from {0} to {1}" if "str" not in (a.kind, b.kind) else "anything from {0} to {1}", self.side(x[1]), self.side(x[2]))
        op, value = x[1], self.side(x[2])
        if op == "=":
            return value
        return P({"<>": "anything but {0}", ">": "more than {0}", "<": "less than {0}", ">=": "at least {0}", "<=": "at most {0}"}[op], value)

    def step_for(self, s, steps):
        self.scope.types[s.name.lower()] = s.type or "Integer"
        step, down = s.step, False
        if step is not None and step.kind == "unary" and step.op == "-" and step.a.kind == "num":
            step, down = step.a, True
        a, b = self.side(s.start), self.side(s.end)
        size = None if step is None or step.kind == "num" and step.value == "1" else self.side(step)
        if size is None:
            label = P("For each {0} from {1} down to {2}" if down else "For each {0} from {1} to {2}", s.name, a, b)
        else:
            label = P("For each {0} from {1} down to {2}, in steps of {3}" if down else "For each {0} from {1} to {2}, in steps of {3}", s.name, a, b, size)
        self.add(steps, "Loop", label, s, s.header)
        self.body(label, s.body, steps, "For", s.line)

    def step_foreach(self, s, steps):
        self.scope.types[s.name.lower()] = s.type or ""
        label = P("For each {0} in {1}", s.name, self.say(s.over))
        self.add(steps, "Loop", label, s, s.header)
        self.body(label, s.body, steps, "For", s.line)

    def step_while(self, s, steps):
        kind = "Do" if hasattr(s, "end") else "While"
        test = s.test
        if test is None or test.kind == "bool" and test.value != s.until:
            label = P("Repeat forever")
        elif s.after:
            label = P("Do the following, then repeat until {0}" if s.until else "Do the following, then repeat while {0}", self.test(test))
            self.r.cover(s.end, test.last)
        else:
            label = P("Repeat until {0}" if s.until else "Repeat while {0}", self.test(test))
        self.add(steps, "Loop", label, s, s.header)
        self.body(label, s.body, steps, kind, s.line)

    def step_with(self, s, steps):
        value = self.say(s.value)
        simple = bare(s.value).kind == "me" or self.dotted(bare(s.value)) or bare(s.value).kind == "member" and not any(x.kind in ("apply", "new") for x in walk(s.value))
        self.add(steps, "Prepare", P("Work with {0} in the steps below", value) if simple else P("Work with {0} in the steps below, called the one worked on", value), s, s.header)
        self.scope.withs.append(value if simple else P("the one worked on"))
        with steps.inside():
            self.block(s.body, steps)
        self.scope.withs.pop()

    def step_synclock(self, s, steps):
        self.add(steps, "Prepare", P("Let only one thread at a time do the following, using the lock {0}", self.say(s.value)), s, s.header)
        self.body(None, s.body, steps)

    def step_using(self, s, steps):
        if s.items:
            opened = []
            for d in s.items:
                self.scope.types[d.name.lower()] = self.declared(d)
                opened.append(set_to(d.name, self.value(d.value)) if d.value is not None else d.name)
            opened = listed(opened)
        else:
            opened = self.say(s.value)
        self.add(steps, "Prepare", P("Use the following for the next steps, then close it: {0}", opened), s, s.header)
        self.body(None, s.body, steps)

    def step_try(self, s, steps):
        steps.add("Try", P("Try the following steps"), (s.line, s.last), (s.line + 1, s.last))
        self.body(None, s.body, steps, "try" if s.catches else None)
        for c in s.catches:
            if c.name:
                self.scope.types[c.name.lower()] = c.type or ""
            error = typed(c.type) or P("an error")
            label = P("If the preceding steps raise {0} (called {1}), handle it here", error, c.name) if c.name else P("If the preceding steps raise {0}, handle it here", error)
            if c.only:
                label = P("{0}, but only if {1}", label, self.test(c.only))
            steps.add("Catch", label, (c.line, c.last), (c.header + 1, c.last))
            self.body(label, c.body, steps)
        if s.final:
            f = s.final
            steps.add("Prepare", P("Whatever happened above, finish with these steps"), (f.line, f.last), (f.line + 1, f.last))
            self.body(None, f.body, steps)

    # ---- the top of the file and classes ----
    def step_directive(self, s, steps):
        word = re.match(r"#\s*(end\s+\w+|\w+)\s*(.*)", s.text, re.I)
        if not word:
            return steps.unknown((s.line, s.last))
        what, rest = " ".join(word[1].lower().split()), word[2].strip()
        test = re.sub(r"(?i)\s*\bthen$", "", rest)
        if what in ("if", "elseif"):
            test = self.condition(test)
        if what == "region":
            text = P("Section: {0}", rest.strip('"'))
        elif what == END + "region":
            return self.r.cover(s.line, s.last)
        elif what == "if":
            text = P("The lines from here to the matching end are built only when {0}", test)
        elif what == "elseif":
            text = P("Otherwise, the lines from here are built only when {0}", test)
        elif what == "else":
            text = P("Otherwise, the lines from here are built instead")
        elif what == END + "if":
            text = P("From here on, all lines are built again")
        else:
            text = P("An instruction for the compiler: {0}", "“" + one_line(s.text) + "”")
        self.add(steps, "Prepare", text, s)

    def condition(self, code):
        """The test of #If, in words."""
        tokens, _ = scan(code)
        parser = Parser(code, tokens)
        try:
            value = parser.value()
            if parser.now.kind != "eof":
                raise Bad
        except Bad:
            self.r.doubt()
            return P("the code {0}", "“" + one_line(code) + "”")
        return self.test(value)

    def step_imports(self, s, steps):
        for alias, name in s.items:
            self.add(steps, "Prepare", P("Use {0} (called {1} here)", name, alias) if alias else P("Use everything from {0}", name), s)

    def step_option(self, s, steps):
        words = OPTIONS.get((s.what, s.how))
        if not words:
            return steps.unknown((s.line, s.last))
        self.add(steps, "Prepare", P(words), s)

    def step_inherits(self, s, steps):
        self.add(steps, "Prepare", P("This is based on {0}", listed(map(typed, s.types))), s)

    def marked(self, s, steps):
        for name, args, line, last, scope in getattr(s, "attributes", ()):
            values = self.arguments(args)
            if scope:
                text = P("Mark the whole program with {0}: {1}", name, listed(values)) if values else P("Mark the whole program with {0}", name)
            else:
                text = P("Mark the definition below with {0}: {1}", name, listed(values)) if values else P("Mark the definition below with {0}", name)
            steps.add("Prepare", text, (line, last))

    def step_attribute(self, s, steps):
        self.marked(s, steps)

    def step_namespace(self, s, steps):
        steps.add("Prepare", P("The code below belongs to {0}", s.name), (s.line, s.last), (s.header + 1, s.last))
        self.block(s.body, steps)

    def params(self, params):
        out = []
        for name, kind, default, byref, rest, array in params:
            if default is not None:
                text = P("{0} (default {1})", name, self.say(default))
            elif rest:
                text = P("any further {0}", name)
            else:
                text = name
            out.append(P("{0} (changes to it reach the caller)", text) if byref else text)
        return out

    def param_types(self, params):
        return {p[0].lower(): (p[1] or "") + ("()" if p[5] else "") for p in params}

    def remark(self, line):
        """The comment directly above a definition."""
        parts = []
        line -= 1
        while line in self.comments:
            parts.insert(0, self.comments[line])
            line -= 1
        text = "\n".join(parts)
        if summary := re.search(r"<summary>(.*?)</summary>", text, re.S):
            text = summary[1]
        lines = [re.sub(r"^\s*['‘’]+", "", x).strip() for x in text.split("\n")]
        text = " ".join(re.sub(r"<[^>]*>", " ", " ".join(x for x in lines if x)).split())
        return text if any(c.isalpha() for c in text) and not re.search(r"Copyright|ORIGINAL SOFTWARE|SPDX-", text) and "<auto-generated" not in "\n".join(parts) else None

    def make(self, full, span, header, statements, params, signature, comment, scope, start=False):
        """The record of one function, with the steps of its body."""
        steps = Steps(self.r, full, self.owner)
        kept, calls = self.scope, self.calls
        self.scope, self.calls = scope, []
        self.block(statements, steps)
        record = self.r.function(full, (span[0], span[1]), steps, params, signature, comment, self.owner, (header + 1, span[1]), start)
        self.link_record(record, statements)
        self.scope, self.calls = kept, calls
        return record

    def link_record(self, record, statements):
        seen = set()
        for name, line, names, count in self.calls:
            if not re.fullmatch(r"[\w.]+", name) or (name, line) in seen:
                continue
            seen.add((name, line))
            record["calls"].append(dict(name=name, line=line, usr=None, wanted=names, args=count or 0))
        if record["owner"]:
            mine = self.fields.get(self.holder.lower(), {})
            used = set()
            for x in walk(statements):
                if x.kind == "name" and x.name.lower() in mine and x.name.lower() not in self.scope.types:
                    used.add(x.name.lower())
                elif x.kind == "member" and x.on is not None and x.on.kind == "me" and x.name.lower() in mine:
                    used.add(x.name.lower())
            record["fieldRefs"] = sorted(f"{record['owner']}.{self.spelled.get((self.holder.lower(), f), f)}" for f in used)

    spelled = {}

    def step_method(self, s, steps):
        self.marked(s, steps)
        low = s.name.lower()
        full = f"{self.holder}.{s.name}" if self.holder else s.name
        given = self.params(s.params)
        marks = s.marks
        if "overrides" in marks:
            steps.add("Prepare", P("The function below replaces the one of the class or interface this is based on"), (s.line, s.line))
        for event in s.handles:
            steps.add("Prepare", P("Whenever {0} happens, run {1}", event, s.name), (s.line, s.header))
        for other in s.implements:
            steps.add("Prepare", P("The function below does the job of {0}", other), (s.line, s.header))
        if s.body is None:
            text = f"{s.name}({', '.join(given)})"
            words = P("Every {0} must offer the function {1}, giving {2}", self.holder, text, typed(s.gives)) if s.gives else P("Every {0} must offer the function {1}", self.holder, text)
            return self.add(steps, "Prepare", words, s)
        if s.word == "operator":
            text = P("Define what {0} does with these objects", "operator " + s.name)
        elif low == "new":
            text = P("Define how a new {0} is set up", self.holder or s.name)
        else:
            text = P("Define the function {0}", s.name)
        steps.add("Prepare", text, (s.line, s.last), (s.header + 1, s.last))
        scope = Scope(s.name, s.word == "function", self.param_types(s.params))
        signature = " ".join([*(m.capitalize() for m in marks), s.name + "(" + ", ".join(p[0] for p in s.params) + ")", *([s.gives] if s.gives else [])])
        start = low == "main" and s.word in ("sub", "function") and (self.kind == "module" or "shared" in marks)
        self.make(full, (s.line, s.last), s.header, s.body, given, signature, self.remark(s.line), scope, start)

    def step_declare(self, s, steps):
        self.marked(s, steps)
        library = s.library.value if s.library.kind == "str" else self.say(s.library)
        name = P("{0} (called {1} there)", s.name, s.alias.value) if s.alias is not None and s.alias.kind == "str" else s.name
        self.add(steps, "Prepare", P("Use {0} from {1}", name, q(library)), s)

    def step_delegate(self, s, steps):
        self.marked(s, steps)
        text = P("Name a kind of function {0}", s.name)
        given = listed(self.params(s.params))
        if given:
            text = P("{0}, given {1}", text, given)
        self.add(steps, "Prepare", P("{0}, giving {1}", text, typed(s.gives)) if s.gives else text, s)

    def step_event(self, s, steps):
        self.marked(s, steps)
        if s.params is not None:
            given = listed(self.params(s.params))
            text = P("Each object can announce {0}", s.name)
            if given:
                text = P("{0}, given {1}", text, given)
        else:
            text = P("Each object can announce {0} ({1})", s.name, typed(s.type)) if s.type else P("Each object can announce {0}", s.name)
        if s.parts is None:
            return self.add(steps, "Prepare", text, s)
        steps.add("Prepare", text, (s.line, s.last), (s.header + 1, s.last))
        words = {"addhandler": "Define what happens when someone starts listening to {0}", "removehandler": "Define what happens when someone stops listening to {0}",
                 "raiseevent": "Define what happens when {0} is announced"}
        for part in s.parts:
            with steps.inside():
                steps.add("Prepare", P(words[part.what], s.name), (part.line, part.last), (part.header + 1, part.last))
            self.make(f"{self.holder}.{s.name}.{part.what}", (part.line, part.last), part.header, part.body, [p[0] for p in part.params], None, None,
                      Scope(part.what, False, self.param_types(part.params)))

    def step_property(self, s, steps):
        self.marked(s, steps)
        marks = s.marks
        kind = typed(s.type)
        shared = "shared" in marks or self.kind == "module"
        if self.kind == "module":
            has = P("Declare {0} as {1}", s.name, kind) if kind else P("Declare {0}", s.name)
        elif shared:
            has = P("All objects of the class share {0} ({1})", s.name, kind) if kind else P("All objects of the class share {0}", s.name)
        else:
            has = P("Each object has {0} ({1})", s.name, kind) if kind else P("Each object has {0}", s.name)
        if "readonly" in marks:
            has = P("{0}, which can only be read", has)
        if s.value is not None:
            has = P("{0}, starting as {1}", has, self.value(s.value))
        for other in s.implements:
            steps.add("Prepare", P("The function below does the job of {0}", other), (s.line, s.header))
        steps.add("Prepare", marked(has, [m for m in marks if m != "readonly"]), (s.line, s.last), (s.header + 1, s.last) if s.parts else None)
        for part in s.parts:
            words = "Define what reading {0} gives" if part.what == "get" else "Define what happens when {0} is changed"
            with steps.inside():
                steps.add("Prepare", P(words, s.name), (part.line, part.last), (part.header + 1, part.last))
            types = self.param_types(s.params)
            types.update(self.param_types(part.params))
            if part.what == "set" and not part.params:
                types["value"] = s.type or ""
            scope = Scope(s.name, part.what == "get", types)
            full = f"{self.holder}.{s.name}.{part.what.capitalize()}" if self.holder else f"{s.name}.{part.what.capitalize()}"
            self.make(full, (part.line, part.last), part.header, part.body, [p[0] for p in (part.params or s.params)], None, self.remark(s.line), scope)

    kind = ""

    def step_type(self, s, steps):
        self.marked(s, steps)
        bases = [t for x in s.body if x.kind == "inherits" for t in x.types]
        promised = [t for x in s.body if x.kind == "implements" for t in x.types] if s.what != "enum" else []
        based = [x for x in s.body if x.kind in ("inherits", "implements")]
        text = P(KINDS[s.what], s.name)
        if bases or promised:
            text = P("{0}, based on {1}", text, listed(map(typed, [*bases, *promised])))
        text = marked_kind(text, s.marks)
        header = max([s.header, *(x.last for x in based)])
        steps.add("Prepare", text, (s.line, s.last), (header + 1, s.last))
        fields = []
        for x in s.body:
            if x.kind == "dim":
                fields += [(d.name, self.declared(d), (d.line, d.last)) for d in x.items]
            elif x.kind == "property" and not x.params and "mustoverride" not in x.marks and s.what != "interface":
                fields.append((x.name, x.type or "", (x.line, x.header)))
            elif x.kind == "choice":
                fields.append((x.name, s.name, (x.line, x.last)))
        names = [self.plain_name(b) for b in [*bases, *promised]]
        usr = self.r.type(s.name, (s.line, s.last), fields, self.remark(s.line), [b for b in names if b])
        for name, _, _ in fields:
            self.spelled[s.name.lower(), name.lower()] = name
        kept = self.owner, self.holder, self.kind
        self.owner, self.holder, self.kind = usr, s.name, s.what
        with steps.inside():
            members = [x for x in s.body if x not in based]
            choices = [x for x in members if x.kind == "choice"]
            if len(choices) > 1 and len(choices) == len(members) and s.last - s.header <= 2 and not any(x.value or x.attributes for x in choices):
                steps.add("Prepare", P("The choices are {0}", listed(x.name for x in choices)), (choices[0].line, choices[-1].last))
            else:
                for x in members:
                    self.step(x, steps)
        self.owner, self.holder, self.kind = kept

    def step_implements(self, s, steps):
        self.add(steps, "Prepare", P("This is based on {0}", listed(map(typed, s.types))), s)

    def step_choice(self, s, steps):
        self.marked(s, steps)
        self.add(steps, "Prepare", P("The choice {0}, stored as {1}", s.name, self.say(s.value)) if s.value else P("The choice {0}", s.name), s)

    def fields_step(self, s, steps):
        """Variables declared in a class or module."""
        self.marked(s, steps)
        marks = s.marks
        for d in s.items:
            kind = d.type and (P("a list of {0}", typed(d.type)) if d.size is not None else typed(d.type))
            value = self.value(d.value) if d.value is not None else self.room(d.size, d.type or P("values")) if d.size else None
            if "const" in marks and value is not None:
                text = P("The fixed value {0} is {1}", d.name, value)
            elif self.kind == "module" or not self.holder:
                text = P("Set {0} to {1}", d.name, value) if value is not None else P("Declare {0} as {1}", d.name, kind) if kind else P("Declare {0}", d.name)
            else:
                shared = "shared" in marks or "const" in marks
                if kind:
                    text = P("All objects of the class share {0} ({1})" if shared else "Each object has {0} ({1})", d.name, kind)
                else:
                    text = P("All objects of the class share {0}" if shared else "Each object has {0}", d.name)
                if value is not None:
                    text = P("{0}, starting as {1}", text, value)
            steps.add("Prepare", marked(text, marks), (d.line, d.last))


DEFINITIONS = ("imports", "option", "namespace", "type", "method", "attribute", "directive", "declare", "delegate", "bad")


def parse(reading):
    text = "\n".join(reading.code)
    tokens, comments = scan(text)
    parser = Parser(text, tokens)
    found = parser.block(())
    vb = VB(reading, comments)
    vb.spelled = {}
    reading.pieces = [(t.line, t.last, t.text) for i, t in enumerate(tokens) if t.kind not in ("nl", "eof") and t.text != ":" and i not in parser.used]
    reading.trouble = sorted({a for a, _ in parser.bad} | {t.line for t in tokens if t.kind == "bad"})
    vb.collect(found)
    for statements in walk(found):
        if statements.kind == "type":
            for x in statements.body:
                if x.kind == "dim":
                    for d in x.items:
                        vb.spelled[statements.name.lower(), d.name.lower()] = d.name
    # In a class or module, Dim declares a field.
    step_dim = vb.step_dim
    vb.step_dim = lambda s, steps: (vb.fields_step if vb.scope.function is None and vb.holder else step_dim)(s, steps)
    steps = Steps(reading, P("the program"))
    vb.block(found, steps)
    runs = any(s.kind not in DEFINITIONS for s in found)
    reading.runs = runs
    if steps.rows:
        record = reading.top(steps, runs, runs)
        vb.link_record(record, [s for s in found if s.kind not in ("type", "method", "namespace")])
    return dict(words=WORDS)
