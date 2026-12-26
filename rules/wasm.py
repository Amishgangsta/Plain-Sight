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
"""WebAssembly: the text form (.wat) is read here without a parser; a compiled file (.wasm) is first turned into that
form by rules/wasm_decode.py. WebAssembly works on a stack: values are put on it and later instructions take them off.
The stack is followed inside each straight piece of code, so that whole steps can be said ("Set c to a plus b"). A value
that could be changed before it is used is "kept" first, so that the order of what happens stays true."""
import re
import analyze_code
from analyze_code import Steps
from phrases import BINARY, OPPOSITE, P, Phrase, as_step, call, few, inside, item, member, q, unary
from rules import wasm_decode

BUDGET = 90_000  # instructions explained; more would take too long
LONG = 220  # a value longer than this is kept aside, so that no sentence grows without end
DEEPEST = 40  # rows are not indented further than this
PENDING = {}  # what decode() knows about a compiled file, for parse()

TOKENS = re.compile(r"""(?P<skip>;;[^\n]*)|(?P<block>\(;)|(?P<string>"(?:[^"\\\n]|\\.)*")|(?P<open>\()|(?P<close>\))|(?P<atom>[^\s()";]+)|(?P<bad>["])|(?P<semi>;)""")
INTEGER = re.compile(r"[-+]?(?:0x[0-9a-fA-F](?:_?[0-9a-fA-F])*|\d(?:_?\d)*)$")
IMMEDIATE = re.compile(r"[$\d+\-]|offset=|align=|nan|inf")
IMMEDIATE_LISTS = {"type", "param", "result", "ref", "catch", "catch_ref", "catch_all", "catch_all_ref"}
SHAPE_WORDS = {"i8x16", "i16x8", "i32x4", "i64x2", "f32x4", "f64x2"}
HEAP_WORDS = {"func", "extern", "any", "eq", "i31", "struct", "array", "none", "nofunc", "noextern", "exn", "noexn"}
OPENERS = {"block", "loop", "if", "try", "try_table"}
FIELDS = {"type", "rec", "import", "func", "table", "memory", "global", "export", "start", "elem", "data", "tag"}

KINDS = {"i32": P("whole number"), "i64": P("large whole number"), "f32": P("number with decimals"), "f64": P("double-precision number"),
         "v128": P("group of 128 bits"), "funcref": P("reference to a function"), "externref": P("reference to an outside object"), "exnref": P("reference to an error"),
         "i8": P("whole number of one byte"), "i16": P("whole number of two bytes")}
SHORT = {"i32": "whole number", "i64": "large whole number", "f32": "number with decimals", "f64": "double-precision number", "v128": "group of 128 bits",
         "funcref": "reference to a function", "externref": "reference to an outside object", "exnref": "reference to an error"}

ARITHMETIC = {"add": "+", "sub": "-", "mul": "*"}
BITS = {"and": "&", "xor": "^", "shl": "<<", "shr_u": ">>>"}
TWO = {"rotl": "{0} with its bits turned left by {1}", "rotr": "{0} with its bits turned right by {1}", "shr_s": "{0} with its bits moved right by {1}, keeping its sign",
       "min": "the smaller of {0} and {1}", "max": "the larger of {0} and {1}", "copysign": "{0} with the sign of {1}", "or": "the bits set in {0} or {1}"}
ONE = {"clz": "how many zero bits are above the highest set bit of {0}", "ctz": "how many zero bits are below the lowest set bit of {0}", "popcnt": "how many bits are set in {0}",
       "abs": "{0} without its minus sign", "neg": "negative {0}", "ceil": "{0} rounded up", "floor": "{0} rounded down", "trunc": "{0} cut off to a whole number",
       "nearest": "{0} rounded to the nearest whole number, halves to the even one", "sqrt": "the square root of {0}"}
UNSIGNED = {"lt_u": "{0} is less than {1}, counting both as never negative", "le_u": "{0} is at most {1}, counting both as never negative",
            "gt_u": "{0} is greater than {1}, counting both as never negative", "ge_u": "{0} is at least {1}, counting both as never negative"}
SIGNED = {"eq": "==", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">=", "lt_s": "<", "le_s": "<=", "gt_s": ">", "ge_s": ">="}
LOAD = re.compile(r"(i32|i64|f32|f64|v128)(\.atomic)?\.load(8|16|32|64)?(x\d)?(_s|_u)?(_splat|_zero|_lane)?$")
STORE = re.compile(r"(i32|i64|f32|f64|v128)(\.atomic)?\.store(8|16|32|64)?(_lane)?$")
RMW = re.compile(r"(i32|i64)\.atomic\.rmw(8|16|32)?\.(add|sub|and|or|xor|xchg|cmpxchg)(_u)?$")
CHANGE = {"add": "Add {1} to {0}", "sub": "Subtract {1} from {0}", "and": "Keep in {0} only the bits also set in {1}", "or": "Set in {0} the bits set in {1}",
          "xor": "Flip in {0} the bits set in {1}", "xchg": "Set {0} to {1}"}


class Atom(str):
    line = 0


class Form(list):
    """What stands between a pair of parentheses."""
    line = end = 0

    @property
    def head(self):
        return self[0] if self and isinstance(self[0], Atom) else ""


class Op:
    __slots__ = ("op", "args", "line", "end")

    def __init__(self, op, args, line, end):
        self.op, self.args, self.line, self.end = op, args, line, end


class Stuck(Exception):
    pass


def decode(data):
    PENDING.clear()
    if data[:4] != b"\0asm":
        return analyze_code.decode(data)
    text, issues, sizes = wasm_decode.decode(data)
    PENDING[text] = issues, sizes
    return text


def read_forms(text):
    """(the outermost forms and words, lines with something to explain, lines that could not be read)."""
    top, stack, lines, bad = [], [], set(), []
    at, line, size = 0, 1, len(text)
    here = top
    while at < size:
        m = TOKENS.search(text, at)
        if not m:
            break
        line += text.count("\n", at, m.start())
        at = m.end()
        kind = m.lastgroup
        if kind == "skip":
            continue
        if kind == "block":
            depth, start = 1, line
            for n in re.finditer(r"\(;|;\)|\n", text[at:]):
                if n[0] == "\n":
                    line += 1
                else:
                    depth += 1 if n[0] == "(;" else -1
                    if not depth:
                        at += n.end()
                        break
            else:
                bad.append(start)
                at = size
        elif kind == "open":
            form = Form()
            form.line = line
            here.append(form)
            stack.append(here)
            here = form
        elif kind == "close":
            if not stack:
                bad.append(line)
                continue
            here.end = line
            here = stack.pop()
        elif kind in ("bad", "semi"):
            bad.append(line)
            lines.add(line)
        else:
            atom = Atom(m[0])
            atom.line = line
            here.append(atom)
            if atom not in analyze_code.BLOCK_WORDS:
                lines.add(line)
    last = line + text.count("\n", at)
    if stack:
        bad.append(here.line)
        while stack:
            here.end = last
            here = stack.pop()
    return top, lines, bad


def unquote(s):
    """The bytes of a quoted text."""
    out = bytearray()
    for m in re.finditer(r"\\u\{([0-9a-fA-F]{1,6})\}|\\([0-9a-fA-F]{2})|\\(.)|([^\\]+)", s[1:-1]):
        if m[1]:
            out += chr(min(int(m[1], 16), 0x10FFFF)).encode("utf-8", "replace")
        elif m[2]:
            out.append(int(m[2], 16))
        elif m[3]:
            out += {"t": b"\t", "n": b"\n", "r": b"\r"}.get(m[3], m[3].encode("utf-8"))
        else:
            out += m[4].encode("utf-8")
    return bytes(out)


def string(x):
    if isinstance(x, Atom) and len(x) > 1 and x[0] == '"' == x[-1]:
        return unquote(x).decode("utf-8", "replace")
    raise Stuck("string")


def whole(x):
    if isinstance(x, str) and INTEGER.match(x) and len(x) < 80:
        return int(x.replace("_", ""), 16 if "0x" in x else 10)
    raise Stuck("number")


REF_WORDS = HEAP_WORDS | {w + "ref" for w in "any eq i31 struct array func extern exn null nullfunc nullextern nullexn".split()}


def word_argument(op, y):
    """A keyword that belongs to the instruction before it."""
    return op == "v128.const" and y in SHAPE_WORDS or op.startswith(("ref.null", "ref.test", "ref.cast", "br_on_cast")) and y in REF_WORDS


def linear(items):
    """The instructions in the order they are carried out. Folded ones are unfolded: what they work on comes first."""
    out, todo = [], [("seq", items, 0)]
    while todo:
        task = todo.pop()
        if task[0] == "op":
            out.append(task[1])
            continue
        _, seq, i = task
        if i >= len(seq):
            continue
        x = seq[i]
        i += 1
        if isinstance(x, Atom):
            args, end = [], x.line
            if x in ("end", "else"):
                if i < len(seq) and isinstance(seq[i], Atom) and seq[i].startswith("$"):
                    end = seq[i].line
                    i += 1
            else:
                while i < len(seq):
                    y = seq[i]
                    if isinstance(y, Atom):
                        if not (IMMEDIATE.match(y) or word_argument(x, y)):
                            break
                        end = y.line
                    elif y.head not in IMMEDIATE_LISTS:
                        break
                    else:
                        end = y.end
                    args.append(y)
                    i += 1
            todo.append(("seq", seq, i))
            out.append(Op(str(x), args, x.line, end))
            continue
        todo.append(("seq", seq, i))
        head, rest = x.head, 1
        args = []
        while rest < len(x):
            y = x[rest]
            if isinstance(y, Atom):
                if head not in OPENERS and not (IMMEDIATE.match(y) or word_argument(head, y)):
                    break
                if head in OPENERS and not y.startswith("$"):
                    break
            elif y.head not in IMMEDIATE_LISTS or head == "try" and y.head.startswith("catch"):
                break
            args.append(y)
            rest += 1
        others = x[rest:]
        if not head:
            out.append(Op("?", [], x.line, x.end))
        elif head in ("block", "loop", "try_table"):
            todo.append(("op", Op("end", [], x.end, x.end)))
            todo.append(("seq", others, 0))
            out.append(Op(str(head), args, x.line, x.line))
        elif head in ("if", "try"):
            word = "then" if head == "if" else "do"
            arms = [y for y in others if isinstance(y, Form) and (y.head == word or y.head in (("else",) if head == "if" else ("catch", "catch_all", "delegate")))]
            before = [y for y in others if not any(y is a for a in arms)]
            todo.append(("op", Op("end", [], x.end, x.end)))
            for a in reversed(arms):
                if a.head in ("then", "do"):
                    todo.append(("seq", a[1:], 0))
                elif a.head == "else":
                    todo.append(("seq", a[1:], 0))
                    todo.append(("op", Op("else", [], a.line, a.line)))
                else:
                    skip = 2 if a.head in ("catch", "delegate") else 1
                    todo.append(("seq", a[skip:], 0))
                    todo.append(("op", Op(str(a.head), a[1:skip], a.line, a.line)))
            todo.append(("op", Op(str(head), args, x.line, x.line)))
            todo.append(("seq", before, 0))
        else:
            todo.append(("op", Op(str(head), args, x.line, x.end)))
            todo.append(("seq", others, 0))
    return out


HEAPS = {"any": P("internal reference"), "eq": P("reference that can be compared"), "i31": P("small number held as a reference"), "struct": P("record"),
         "array": P("list"), "func": P("function"), "extern": P("outside object"), "exn": P("error")}
SHORTHAND = {"anyref": "any", "eqref": "eq", "i31ref": "i31", "structref": "struct", "arrayref": "array", "nullref": "none", "nullfuncref": "nofunc",
             "nullexternref": "noextern", "nullexnref": "noexn"}


def kind_of(t):
    """A kind of value in everyday words; one that is not known stays as written."""
    if t.startswith("ref "):
        heap = t.split()[-1]
        return KINDS["funcref"] if heap == "func" else KINDS["externref"] if heap == "extern" else P("reference of the kind {0}", HEAPS.get(heap, heap.lstrip("$")))
    if t in SHORTHAND:
        return P("reference of the kind {0}", HEAPS[SHORTHAND[t]]) if SHORTHAND[t] in HEAPS else P("reference that is always missing")
    return KINDS.get(t, t)


def said_inside(step):
    """Where a jump goes, said in the middle of a sentence: with a small first letter."""
    if step.key.startswith("{0}"):
        return P(step.key, inside(step.parts[0]), *step.parts[1:])
    return inside(step)


def the_function(name):
    """A function as a value: one without a name already says that it is a function."""
    return name if isinstance(name, Phrase) else P("the function {0}", name)


# ---- Values on the stack ----
class V:
    __slots__ = ("w", "test", "first", "line", "deps", "effect", "compound", "const", "sum", "anti")

    def __init__(self, w, line=0, deps=frozenset(), test=None, compound=False, first=None, effect=False, const=None):
        self.w, self.line, self.deps, self.test, self.compound, self.effect, self.const = w, line, deps, test, compound, effect, const
        self.first = first or line
        self.sum = None  # (the variable added to, sign, what is added)
        self.anti = None  # the test that holds exactly when this one does not


def wrap(v):
    """A value with more words around it: one that is itself worked out gets brackets."""
    return P("({0})", v.w) if v.compound else v.w


def condition(v):
    """A value used as yes or no: everything except 0 is yes."""
    return v.test if v.test is not None else P("{0} is not equal to {1}", wrap(v), "0")


def negate(test):
    if test.key in OPPOSITE:
        return P(OPPOSITE[test.key], *test.parts)
    return unary("not", test)


OPPOSED = {"eq": "ne", "ne": "eq", "lt": "ge", "ge": "lt", "gt": "le", "le": "gt"}


def bracket(test):
    return P("({0})", test) if test.key in ("{0} and {1}", "{0} or {1}") else test


class Frame:
    def __init__(self, kind, op, label, takes, gives):
        self.kind, self.op, self.label, self.takes, self.gives = kind, op, label, takes, gives
        self.stack, self.dead, self.open, self.entry = [], False, False, []


class Module:
    def __init__(self, reading, top, sizes):
        self.r = reading
        self.top = top
        self.sizes = sizes
        self.types, self.funcs, self.tables, self.memories, self.globals, self.tags, self.datas, self.elems = [], [], [], [], [], [], [], []
        self.ids = {k: {} for k in ("type", "func", "table", "memory", "global", "tag", "data", "elem")}
        self.exports = {}  # (kind, index) -> names
        self.started = None
        self.spent = 0
        self.shapes = []  # what each type is

    def spaces(self, kind):
        return dict(type=self.types, func=self.funcs, table=self.tables, memory=self.memories, tag=self.tags, data=self.datas, elem=self.elems, **{"global": self.globals})[kind]

    def index(self, kind, x):
        if isinstance(x, str) and x.startswith("$"):
            return self.ids[kind].get(x)
        try:
            n = whole(x)
        except Stuck:
            return None
        return n if n >= 0 else None

    def add(self, kind, ident, entry):
        space = self.spaces(kind)
        if ident:
            self.ids[kind].setdefault(ident, len(space))
        space.append(entry)

    @staticmethod
    def ident(form, at=1):
        return str(form[at]) if len(form) > at and isinstance(form[at], Atom) and form[at].startswith("$") else None

    def signature(self, parts):
        """([(name, type)], [result types]) of (type x) (param ..) (result ..); None when the type is not known."""
        takes, gives, used = [], [], None
        for p in parts:
            if not isinstance(p, Form):
                continue
            if p.head == "param":
                if len(p) == 3 and isinstance(p[1], Atom) and p[1].startswith("$"):
                    takes.append((p[1][1:], self.valtype(p[2])))
                else:
                    takes += [(None, self.valtype(t)) for t in p[1:]]
            elif p.head == "result":
                gives += [self.valtype(t) for t in p[1:]]
            elif p.head == "type" and len(p) == 2:
                used = p[1]
        if used is not None and not takes and not gives:
            n = self.index("type", used)
            return self.types[n] if n is not None and n < len(self.types) else None
        return takes, gives

    @staticmethod
    def valtype(x):
        if isinstance(x, Atom):
            return str(x)
        return " ".join(str(y) if isinstance(y, Atom) else "…" for y in x)

    # ---- First look: what has which number ----
    def collect(self, fields):
        for f in fields:  # in the order they stand: that gives each type its number
            if isinstance(f, Form) and f.head == "type":
                self.typedef(f)
            elif isinstance(f, Form) and f.head == "rec":
                for t in f[1:]:
                    if isinstance(t, Form) and t.head == "type":
                        self.typedef(t)
        for shape in self.shapes:  # a type may name one that comes later
            if shape["form"] == "func":
                shape_sig = self.signature(shape["body"][1:])
                self.types[shape["number"]] = shape_sig
        for f in fields:
            if not isinstance(f, Form):
                continue
            head = f.head
            if head == "import" and len(f) == 4 and isinstance(f[3], Form) and f[3].head in ("func", "table", "memory", "global", "tag"):
                self.define(str(f[3].head), f[3], f)
            elif head in ("func", "table", "memory", "global", "tag"):
                self.define(str(head), f, f)
            elif head in ("data", "elem"):
                self.add(head, self.ident(f), dict(form=f))
        for f in fields:
            if isinstance(f, Form) and f.head == "export" and len(f) == 3 and isinstance(f[2], Form) and len(f[2]) == 2 and f[2].head in self.ids:
                n = self.index(str(f[2].head), f[2][1])
                if n is not None and isinstance(f[1], Atom) and f[1].startswith('"'):
                    self.exports.setdefault((str(f[2].head), n), []).append(string(f[1]))
            elif isinstance(f, Form) and f.head == "start" and len(f) == 2:
                self.started = self.index("func", f[1])

    def typedef(self, f):
        ident = self.ident(f)
        body = f[-1] if len(f) > 1 and isinstance(f[-1], Form) else None
        above, final = [], True
        if body is not None and body.head == "sub":
            final = "final" in body[1:-1]
            above = [x for x in body[1:-1] if x != "final"]
            body = body[-1] if isinstance(body[-1], Form) else None
        form = str(body.head) if body is not None else ""
        shape = dict(number=len(self.types), ident=ident, form=form, body=body, above=above, final=final, fields=[], node=f)
        if form in ("struct", "array"):
            for x in body[1:]:
                named = isinstance(x, Form) and x.head == "field"
                if named and len(x) == 3 and isinstance(x[1], Atom) and x[1].startswith("$"):
                    found = [(x[1][1:], x[2])]
                else:
                    found = [(None, t) for t in (x[1:] if named else [x])]
                for name, t in found:
                    changes = isinstance(t, Form) and t.head == "mut" and len(t) == 2
                    shape["fields"].append((name, self.valtype(t[1] if changes else t), changes))
        self.shapes.append(shape)
        self.add("type", ident, None)

    def define(self, kind, form, field):
        ident = self.ident(form)
        entry = dict(form=form, field=field, ident=ident, imported=field.head == "import", exports=[])
        rest = form[2 if ident else 1 :]
        for x in rest:
            if isinstance(x, Form) and x.head == "export" and len(x) == 2 and isinstance(x[1], Atom) and x[1].startswith('"'):
                entry["exports"].append(string(x[1]))
            elif isinstance(x, Form) and x.head == "import" and len(x) == 3:
                entry["imported"] = True
        if kind in ("func", "tag"):
            header = []  # only what stands before the body: a block inside has results of its own
            for x in rest:
                if not (isinstance(x, Form) and x.head in ("export", "import", "type", "param", "result")):
                    break
                header.append(x)
            entry["sig"] = self.signature(header)
        self.add(kind, ident, entry)

    def name_functions(self):
        taken = set()
        for n, f in enumerate(self.funcs):
            exports = f["exports"] + self.exports.get(("func", n), [])
            name = f["ident"][1:] if f["ident"] else exports[0] if exports and exports[0] else None
            field = f["field"]
            if not name and field.head == "import" and len(field) == 4 and isinstance(field[2], Atom) and field[2].startswith('"'):
                name = unquote(field[2]).decode("utf-8", "replace") or None  # taken in: the name it has where it comes from
            title = name or f"func {n}"
            if title in taken:
                title = f"{title} ({n})"
                name = name and title
            taken.add(title)
            f["name"], f["title"], f["all"] = name, title, exports
        if self.started is None:
            for f in self.funcs:
                if {"_start", "main"} & set(f["all"]) and not f["imported"]:
                    f["main"] = True
                    break
        elif self.started < len(self.funcs):
            self.funcs[self.started]["main"] = True

    # ---- Names in sentences ----
    def func_name(self, x):
        n = self.index("func", x)
        if n is None or n >= len(self.funcs):
            if isinstance(x, str) and x.startswith("$"):
                raise Stuck("function")
            return P("function number {0}", str(whole(x))), None
        f = self.funcs[n]
        return f["name"] or P("function number {0}", str(n)), f

    def named(self, kind, x, plain):
        """A table, memory, error kind or stored data: its name, else its number."""
        n = self.index(kind, x)
        if isinstance(x, str) and x.startswith("$"):
            if n is None:
                raise Stuck(kind)
            return x[1:]
        entry = self.spaces(kind)[n] if n is not None and n < len(self.spaces(kind)) else None
        ident = entry and (entry.get("ident") or self.ident(entry["form"]))
        return ident[1:] if ident else P(plain, str(whole(x)))

    def shape(self, x, form):
        """(the type with this name or number, what it is called); it must be of this form."""
        n = self.index("type", x)
        if n is None or n >= len(self.shapes) or self.shapes[n]["form"] != form:
            raise Stuck("type")
        ident = self.shapes[n]["ident"]
        return self.shapes[n], ident[1:] if ident else P("type number {0}", str(n))

    @staticmethod
    def field_of(shape, x):
        """(name or words, type) of a field, given by its name or number."""
        fields = shape["fields"]
        if x.startswith("$"):
            n = next((i for i, f in enumerate(fields) if f[0] == x[1:]), -1)
        else:
            n = whole(x)
        if not 0 <= n < len(fields):
            raise Stuck("field")
        return fields[n][0] or P("field number {0}", str(n)), fields[n][1]

    def heap(self, x):
        if x in HEAPS:
            return HEAPS[x]
        n = self.index("type", x)
        if n is None or n >= len(self.shapes):
            raise Stuck("type")
        ident = self.shapes[n]["ident"]
        return ident[1:] if ident else P("type number {0}", str(n))

    def reftype(self, a):
        """(heap word as written, whether "missing" counts too) of a kind of reference."""
        if isinstance(a, Form) and a.head == "ref" and len(a) in (2, 3) and (len(a) == 2 or a[1] == "null"):
            return a[-1], len(a) == 3
        if isinstance(a, Atom) and (a in SHORTHAND or a in ("funcref", "externref", "exnref")):
            return SHORTHAND.get(a, a[:-3]), True
        raise Stuck("reference")

    def typed(self, f, steps):
        """The rows about one type."""
        shape = next(s for s in self.shapes if s["node"] is f)
        ident, at = shape["ident"], (f.line, f.end)
        name = ident[1:] if ident else P("type number {0}", str(shape["number"]))
        if shape["form"] == "func":
            takes, gives = self.signature(shape["body"][1:])
            takes_ = few([kind_of(t) for _, t in takes], 12) if takes else P("nothing")
            gives_ = few([kind_of(t) for t in gives], 12) if gives else P("nothing")
            if ident:
                steps.add("Prepare", P("Describe a kind of function, called {0}: it takes {1} and gives back {2}", name, takes_, gives_), at)
            else:
                steps.add("Prepare", P("Describe a kind of function: it takes {0} and gives back {1}", takes_, gives_), at)
        elif shape["form"] == "struct":
            fields = [P("{0} (a {1}, can be changed)" if m else "{0} (a {1})", n or P("field number {0}", str(i)), kind_of(t)) for i, (n, t, m) in enumerate(shape["fields"])]
            text = P("Describe a kind of record, called {0}, with the fields {1}", name, few(fields, 12)) if fields else P("Describe a kind of record, called {0}, with no fields", name)
            steps.add("Prepare", text, at)
        elif shape["form"] == "array" and len(shape["fields"]) == 1:
            _, t, changes = shape["fields"][0]
            words = "Describe a kind of list, called {0}: each entry is a {1} that can be changed" if changes else "Describe a kind of list, called {0}: each entry is a {1}"
            steps.add("Prepare", P(words, name, kind_of(t)), at)
        else:
            raise Stuck("type")
        for above in shape["above"]:
            steps.add("Prepare", P("The kind {0} builds on the kind {1}", name, self.heap(above)), at)

    def shared(self, x):
        return P("the shared value {0}", self.named("global", x, "number {0}"))

    def table(self, x="0"):
        return self.named("table", x, "number {0}")

    # ---- What stands outside the functions ----
    def limits(self, items):
        numbers = [whole(x) for x in items if isinstance(x, Atom) and INTEGER.match(x)]
        if not numbers:
            raise Stuck("size")
        return numbers, "shared" in items

    def constant(self, items):
        """A fixed calculation, such as a starting value or a place in memory."""
        ops = linear(items)
        stack = []
        for o in ops:
            if o.op in ("i32.const", "i64.const", "f32.const", "f64.const") and len(o.args) == 1:
                stack.append(V(self.number(o), o.line))
            elif o.op == "global.get" and len(o.args) == 1:
                stack.append(V(self.shared(o.args[0]), o.line))
            elif o.op == "ref.null":
                stack.append(V(P("nothing (null)"), o.line))
            elif o.op == "ref.func" and len(o.args) == 1:
                stack.append(V(the_function(self.func_name(o.args[0])[0]), o.line))
            elif o.op == "v128.const":
                stack.append(V(P("the 128-bit value {0}", " ".join(map(str, o.args))), o.line))
            elif o.op in ("i32.add", "i32.sub", "i32.mul", "i64.add", "i64.sub", "i64.mul") and len(stack) > 1 and not o.args:
                b, a = stack.pop(), stack.pop()
                stack.append(V(P(BINARY[ARITHMETIC[o.op[4:]]], wrap(a), wrap(b)), o.line, compound=True))
            else:
                raise Stuck(o.op)
        if len(stack) != 1:
            raise Stuck("value")
        return stack[0].w

    def number(self, o):
        x = o.args[0]
        if not isinstance(x, Atom):
            raise Stuck(o.op)
        if o.op.startswith("i"):
            value = whole(x)
            return str(value) if "0x" not in x or abs(value) < 10 else str(x)
        if not re.match(r"[-+]?(?:0x[0-9a-fA-F_]+(?:\.[0-9a-fA-F_]*)?(?:[pP][-+]?\d+)?|\d[\d_]*(?:\.[\d_]*)?(?:[eE][-+]?\d+)?|inf|nan(?::0x[0-9a-fA-F_]+)?)$", x):
            raise Stuck(o.op)
        if "nan" in x:
            return P("not a number")
        if x.lstrip("+-") == "inf":
            return P("negative infinity") if x[0] == "-" else P("infinity")
        return str(x)

    def field(self, f, steps):
        """One part of the module other than a function body."""
        head, at = f.head, (f.line, f.end)

        def step(text, tag="Prepare", where=at):
            steps.add(tag, text, where)

        try:
            if head == "type":
                self.typed(f, steps)
            elif head == "rec":
                steps.add("Prepare", P("The kinds described from here to line {0} may refer to each other", str(f.end)), (f.line, f.line))
                for t in f[1:]:
                    if isinstance(t, Form) and t.head == "type":
                        self.field(t, steps)
                    else:
                        steps.unknown((t.line, getattr(t, "end", t.line)))
            elif head == "import" and len(f) == 4 and isinstance(f[3], Form):
                what = f[3]
                step(P("Take in {0} from {1}: it is called {2} there", self.described(str(what.head), what), q(string(f[1])), q(string(f[2]))))
            elif head == "export" and len(f) == 3 and isinstance(f[2], Form) and len(f[2]) == 2:
                kind, x = str(f[2].head), f[2][1]
                if kind == "func":
                    what = the_function(self.func_name(x)[0])
                elif kind == "global":
                    what = self.shared(x)
                elif kind == "memory":
                    what = P("the memory")
                elif kind == "table":
                    what = P("the table {0}", self.table(x))
                elif kind == "tag":
                    what = P("the error kind {0}", self.named("tag", x, "number {0}"))
                else:
                    raise Stuck("export")
                step(P("Offer {0} to the outside under the name {1}", what, q(string(f[1]))))
            elif head == "start" and len(f) == 2:
                step(P("When the program is loaded, run {0} first", self.func_name(f[1])[0]))
            elif head in ("memory", "table", "global", "tag"):
                self.definition(f, steps)
            elif head == "data":
                self.data(f, steps)
            elif head == "elem":
                self.elem(f, steps)
            else:
                raise Stuck(head)
        except (Stuck, IndexError, KeyError, ValueError, TypeError, AttributeError):
            steps.unknown(at)

    def described(self, kind, form):
        """What is taken in from outside."""
        ident = self.ident(form)
        rest = form[2 if ident else 1 :]
        here = ident[1:] if ident else None
        if kind == "func":
            n = next((n for n, f in enumerate(self.funcs) if f["form"] is form), None)
            return the_function(self.funcs[n]["name"] or P("function number {0}", str(n)))
        if kind == "global" and len(rest) == 1:
            return P("the shared value {0}", here) if here else P("a shared value")
        if kind == "memory":
            numbers, _ = self.limits(rest)
            return P("a memory of at least {0} pages", str(numbers[0])) if numbers[0] != 1 else P("a memory of at least one page")
        if kind == "table":
            numbers, _ = self.limits(rest)
            return P("a table with at least {0} entries", str(numbers[0])) if numbers[0] != 1 else P("a table with at least one entry")
        if kind == "tag":
            return P("the error kind {0}", here) if here else P("an error kind")
        raise Stuck(kind)

    def definition(self, f, steps):
        head, at = str(f.head), (f.line, f.end)
        ident = self.ident(f)
        rest = list(f[2 if ident else 1 :])
        n = next(n for n, e in enumerate(self.spaces(head)) if e["form"] is f)
        entry = self.spaces(head)[n]
        name = ident[1:] if ident else P("number {0}", str(n))
        offered, taken = [], None
        while rest and isinstance(rest[0], Form) and rest[0].head in ("export", "import"):
            x = rest.pop(0)
            if x.head == "export":
                offered.append(string(x[1]))
            else:
                taken = string(x[1]), string(x[2])
        if head == "global":
            if not rest:
                raise Stuck(head)
            changes = isinstance(rest[0], Form) and rest[0].head == "mut"
            kind = self.valtype(rest[0][1] if changes else rest[0])
            if not taken:
                value = self.constant(rest[1:])
                words = "The value {0} is shared by the whole program, can be changed and starts as {1}" if changes else "The fixed value {0} is {1}"
                steps.add("Prepare", P(words, name, value), at)
            what = P("the shared value {0}", name)
        elif head == "memory":
            what = P("the memory")
            data = next((x for x in rest if isinstance(x, Form) and x.head == "data"), None)
            if data is not None:
                raw = b"".join(unquote(x) for x in data[1:])
                steps.add("Prepare", P("Set up memory that starts with {0}", self.contents(raw, data.line)), at)
            elif not taken:
                numbers, shared = self.limits(rest)
                if numbers[0] == 1:
                    text = P("Set up memory of one page of 65536 bytes, which can grow to at most {0} pages", str(numbers[1])) if len(numbers) > 1 else P("Set up memory of one page of 65536 bytes")
                else:
                    text = P("Set up memory of {0} pages of 65536 bytes, which can grow to at most {1} pages", str(numbers[0]), str(numbers[1])) if len(numbers) > 1 else \
                        P("Set up memory of {0} pages of 65536 bytes", str(numbers[0]))
                steps.add("Prepare", P("{0}. Several threads can use it at the same time", text) if shared else text, at)
        elif head == "table":
            what = P("the table {0}", name)
            listed_ = next((x for x in rest if isinstance(x, Form) and x.head == "elem"), None)
            if listed_ is not None:
                steps.add("Prepare", P("Make the table {0}, holding: {1}", name, self.functions_in(listed_[1:])), at)
            elif not taken:
                numbers, _ = self.limits(rest)
                text = P("Make the table {0} with room for {1} entries, which can grow to at most {2}", name, str(numbers[0]), str(numbers[1])) if len(numbers) > 1 else \
                    P("Make the table {0} with room for {1} entries", name, str(numbers[0]))
                steps.add("Prepare", text, at)
        else:
            what = P("the error kind {0}", name)
            if not taken:
                sig = entry["sig"]
                takes = [kind_of(t) for _, t in sig[0]] if sig else None
                if takes is None:
                    raise Stuck(head)
                steps.add("Prepare", P("Define the error kind {0}, which carries {1}", name, few(takes, 12)) if takes else P("Define the error kind {0}", name), at)
        if taken:
            steps.add("Prepare", P("Take in {0} from {1}: it is called {2} there", what, q(taken[0]), q(taken[1])), at)
        for x in offered:
            steps.add("Prepare", P("Offer {0} to the outside under the name {1}", what, q(x)), at)

    def contents(self, raw, line):
        """What a piece of stored data holds: its text when it is text, else how long it is."""
        total = self.sizes.get(line, len(raw))
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        if text is not None and text and all(c.isprintable() or c in "\n\t\r\0" for c in text) and total == len(raw):
            return P("the text {0}", q(text.replace("\0", "\\0")))
        return P("{0} bytes of data", str(total))

    @staticmethod
    def piece(x):
        """The bytes of a quoted text, or of numbers written out as (i16 1 2)."""
        if isinstance(x, Atom) and x.startswith('"'):
            return unquote(x)
        size = dict(i8=1, i16=2, i32=4, i64=8, f32=4, f64=8).get(x.head) if isinstance(x, Form) else None
        if not size:
            raise Stuck("data")
        return bytes(size * (len(x) - 1))  # only their number is said

    def data(self, f, steps):
        ident = self.ident(f)
        rest = list(f[2 if ident else 1 :])
        memory = None
        if rest and isinstance(rest[0], Form) and rest[0].head == "memory":
            memory = self.named("memory", rest.pop(0)[1], "number {0}")
        elif len(rest) > 1 and isinstance(rest[0], Atom) and INTEGER.match(rest[0]) and isinstance(rest[1], Form):
            memory = self.named("memory", rest.pop(0), "number {0}")
        offset = None
        if rest and isinstance(rest[0], Form):
            x = rest.pop(0)
            offset = self.constant(x[1:] if x.head == "offset" else [x])
        raw = b"".join(map(self.piece, rest))
        what = self.contents(raw, f.line)
        if any(isinstance(x, Form) for x in rest):
            what = P("{0} bytes of data", str(len(raw)))
        if offset is None:
            n = next(n for n, e in enumerate(self.datas) if e["form"] is f)
            text = P("Keep {0} as the stored data {1}, to be copied into memory later", what, ident[1:] if ident else P("number {0}", str(n)))
        else:
            text = P("When the program is loaded, put {0} into memory at {1}", what, offset if memory is None else P("{0} in memory {1}", offset, memory))
        steps.add("Prepare", text, (f.line, f.end))

    def functions_in(self, items):
        found = []
        for x in items:
            if isinstance(x, Form) and x.head in ("item", "ref.func", "ref.null"):
                found.append(self.constant(x[1:] if x.head == "item" else [x]))
            else:
                found.append(self.func_name(x)[0])
        if not found:
            return P("nothing")
        return few(found, 12)

    def elem(self, f, steps):
        ident = self.ident(f)
        rest = list(f[2 if ident else 1 :])
        declare = bool(rest) and rest[0] == "declare"
        if declare:
            rest.pop(0)
        table, offset = "0", None
        if rest and isinstance(rest[0], Form) and rest[0].head == "table":
            table = rest.pop(0)[1]
        elif len(rest) > 1 and isinstance(rest[0], Atom) and INTEGER.match(rest[0]) and isinstance(rest[1], Form):
            table = rest.pop(0)
        if rest and isinstance(rest[0], Form) and rest[0].head not in ("item", "ref.func", "ref.null", "ref"):
            x = rest.pop(0)
            offset = self.constant(x[1:] if x.head == "offset" else [x])
        if rest and (rest[0] in ("func", "funcref", "externref") or isinstance(rest[0], Form) and rest[0].head == "ref"):
            rest.pop(0)
        listed_ = self.functions_in(rest)
        if declare:
            text = P("Announce that references will be made to: {0}", listed_)
        elif offset is None:
            n = next(n for n, e in enumerate(self.elems) if e["form"] is f)
            text = P("Keep the list {0} as {1}, to be copied into a table later", ident[1:] if ident else P("number {0}", str(n)), listed_)
        else:
            text = P("When the program is loaded, put into the table {0}, from position {1} on: {2}", self.table(table), offset, listed_)
        steps.add("Prepare", text, (f.line, f.end))


class Body:
    """The instructions of one function, followed with the stack."""

    def __init__(self, module, steps, names, sig):
        self.m, self.r, self.steps = module, module.r, steps
        self.names = names  # variable number -> name or words
        self.byname = {name: i for i, name in names.items() if isinstance(name, str)}
        self.calls, self.kept = [], 0
        self.frames = [Frame("func", None, None, 0, len(sig[1]) if sig else None)]

    @property
    def f(self):
        return self.frames[-1]

    def emit(self, tag, text, first, last):
        self.steps.depth = min(len(self.frames) - 1, DEEPEST)
        self.steps.add(tag, text, (min(first, last), last))

    def unknown(self, first, last):
        self.steps.depth = min(len(self.frames) - 1, DEEPEST)
        self.steps.unknown((min(first, last), last))

    # ---- The stack ----
    def pop(self):
        if self.f.stack:
            return self.f.stack.pop()
        if self.f.dead or self.f.open:
            return V(P("the value from the stack"))
        raise Stuck("empty")

    def take(self, n):
        """The top n values, the lowest first."""
        if len(self.f.stack) < n and not (self.f.dead or self.f.open):
            raise Stuck("few")
        return [self.pop() for _ in range(n)][::-1]

    def push(self, v, o, used=()):
        v.line = o.end
        v.first = min([o.line, *(u.first for u in used if u.first)])
        if len(v.w) > LONG:
            v = self.keep(v)
        self.f.stack.append(v)
        return v

    def keep(self, v):
        """Say a value now and refer to it later."""
        if not v.line:  # it already is only a name for something said before
            return v
        self.kept += 1
        number = str(self.kept)
        self.emit("Action", P("Keep {0} as kept value {1}", v.w, number), v.first, v.line)
        return V(P("kept value {0}", number), v.line)

    def settle(self, writes=(), everything=False):
        """Before something changes: keep the values that are waiting and would come out differently afterwards, and
        do what is waiting to be done, in its order."""
        stack = self.f.stack
        for i, v in enumerate(stack):
            if v.effect or everything and v.deps or writes and v.deps and any(d in writes or d[0] == "G" and "calls" in writes for d in v.deps):
                stack[i] = self.keep(v)

    MEMORY_CHANGE = frozenset(("M", "T"))
    CALL = frozenset(("M", "T", "calls"))

    def act(self, text, o, used=(), tag="Action", writes=MEMORY_CHANGE):
        self.settle(writes)
        self.emit(tag, text, min([o.line, *(u.first for u in used if u.first)]), o.end)

    def discard(self, o=None):
        """Values that are left behind."""
        for v in self.f.stack:
            if v.effect:
                self.emit("Action", P("{0}, throwing away the result", as_step(v.w)), v.first, v.line)
            elif v.first:
                self.emit("Action", P("Throw away {0}", v.w), v.first, v.line)
        self.f.stack.clear()

    def stop(self):
        """Nothing after this point is reached."""
        self.discard()
        self.f.dead = True

    # ---- Branches ----
    def target(self, x):
        if isinstance(x, str) and x.startswith("$"):
            for frame in reversed(self.frames):
                if frame.label == x:
                    return frame
            raise Stuck("label")
        n = whole(x)
        if not 0 <= n < len(self.frames):
            raise Stuck("label")
        return self.frames[-1 - n]

    def arity(self, frame):
        n = frame.takes if frame.kind == "loop" else frame.gives
        if n is None:
            raise Stuck("type")
        return n

    def goto(self, frame, values=()):
        label = frame.label[1:] if frame.label else None
        if frame.kind == "func":
            return self.returning(values)
        if frame.kind == "loop":
            text = P("Start the next round of the loop {0}", label) if label else P("Start the next round of the loop that begins on line {0}", str(frame.op.line))
        else:
            text = P("Leave the part called {0}", label) if label else P("Leave the part that begins on line {0}", str(frame.op.line))
        return P("{0}, handing on {1}", text, few([v.w for v in values], 12)) if values else text

    @staticmethod
    def returning(values):
        if not values:
            return P("Leave this function")
        if len(values) == 1:
            return P("Return {0}", values[0].w)
        return P("Return the values {0}", few([v.w for v in values], 12))

    # ---- Blocks ----
    def blocktype(self, args):
        label = next((str(a) for a in args if isinstance(a, Atom) and a.startswith("$")), None)
        sig = self.m.signature(args)
        return label, (len(sig[0]), len(sig[1])) if sig else (None, None)

    def open(self, o):
        label, (takes, gives) = self.blocktype(o.args)
        kind = o.op
        test = None
        if kind == "if":
            test = self.pop()
        params = self.take(takes or 0)
        self.settle(everything=True)
        if takes is None:
            self.unknown(o.line, o.end)
        params = [v if v.const is not None else self.keep(v) for v in params]
        name = label[1:] if label else None
        frame = Frame(kind, o, label, takes, gives)
        if kind == "block":
            self.emit("Prepare", P("The steps below form the part called {0}", name) if name else P("The steps below form one part"), o.line, o.end)
        elif kind == "loop":
            text = P("A loop called {0}: it goes round again only where a step below says so", name) if name else P("A loop: it goes round again only where a step below says so")
            self.emit("Loop", text, o.line, o.end)
        elif kind == "if":
            self.emit("Check", P("If {0}", condition(test)), min(test.first or o.line, o.line), max(test.line, o.end))
        else:
            self.emit("Try", P("Try the steps below and catch errors"), o.line, o.end)
        catches = [a for a in o.args if isinstance(a, Form) and a.head.startswith("catch")]
        if catches:
            self.steps.depth = min(len(self.frames), DEEPEST)
            for c in catches:
                try:
                    goes = said_inside(self.goto(self.target(c[-1])))
                    if c.head.endswith("_ref"):
                        goes = P("{0}, handing on the error itself", goes)
                    if c.head.startswith("catch_all"):
                        text = P("If they raise any error, {0}", goes)
                    else:
                        text = P("If they raise an error of kind {0}, {1}", self.m.named("tag", c[1], "number {0}"), goes)
                    self.steps.add("Catch", text, (c.line, c.end))
                except (Stuck, IndexError):
                    self.steps.unknown((c.line, c.end))
        frame.entry = params
        frame.stack = list(params)
        frame.open = takes is None
        self.frames.append(frame)

    def hand_on(self, line):
        """At the end of a part: the values it gives to what follows."""
        f = self.f
        if not f.dead and f.gives:
            try:
                values = self.take(f.gives)
                text = P("This part hands on {0}", few([v.w for v in values], 12))
                first = min((v.first for v in values if v.first), default=line)
                self.settle(self.CALL)
                self.emit("Action", text, first, max((v.line for v in values), default=line) or line)
            except Stuck:
                self.unknown(line, line)
        self.discard()

    def arm(self, o):
        """else, catch, catch_all: another way through the same part."""
        f = self.f
        if f.kind not in ("if", "try") or (o.op == "else") != (f.kind == "if"):
            raise Stuck(o.op)
        self.hand_on(o.line)
        self.frames.pop()
        if o.op == "else":
            self.emit("Else", P("Otherwise"), o.line, o.end)
        elif o.op == "catch_all":
            self.emit("Catch", P("If any other error is raised, do this instead"), o.line, o.end)
        else:
            self.emit("Catch", P("If an error of kind {0} is raised, do this instead", self.m.named("tag", o.args[0], "number {0}")), o.line, o.end)
        frame = Frame(f.kind, f.op, f.label, f.takes, f.gives)
        frame.entry = f.entry
        frame.stack = list(f.entry) if o.op == "else" else []
        frame.open = o.op != "else"
        self.frames.append(frame)

    def close(self, o):
        if len(self.frames) == 1:
            raise Stuck("end")
        f = self.f
        self.hand_on(o.line)
        self.frames.pop()
        self.r.cover(o.line, o.end)
        if f.gives is None:
            self.f.open = True
            return
        for i in range(f.gives):
            start = str(f.op.line)
            words = P("what the part that begins on line {0} handed on", start) if f.gives == 1 else P("value {0} handed on by the part that begins on line {1}", str(i + 1), start)
            self.f.stack.append(V(words, 0))

    def cut_off(self, o):
        """The text of this function stops here. What was put on the stack is still said."""
        self.settle(self.CALL)
        for v in self.f.stack:
            if v.first:
                self.emit("Action", P("Put {0} on the stack", v.w), v.first, v.line)
        self.f.stack.clear()
        self.emit("Prepare", P("The rest of this function is not shown") if o.op == "unknown.not-shown" else P("The rest of this function could not be read"), o.line, o.end)

    def finish(self, last, cut):
        """The end of the function: what is left on the stack is its answer."""
        if cut:  # no part is missing its end, and there is no answer to say
            return
        complete = len(self.frames) == 1
        while len(self.frames) > 1:  # a part without its end
            if not self.f.open:
                self.unknown(self.f.op.line, self.f.op.line)
                self.r.trouble.append(self.f.op.line)
            self.discard()
            self.frames.pop()
        f = self.f
        if complete and not f.dead and f.gives:
            try:
                values = self.take(f.gives)
                first = min((v.first for v in values if v.first), default=last)
                self.settle(self.CALL)
                self.emit("Return", self.returning(values), first, max((v.line for v in values), default=last) or last)
            except Stuck:
                self.unknown(last, last)
        self.discard()

    # ---- One instruction ----
    def run(self, o):
        try:
            self.instruction(o)
        except (Stuck, IndexError, KeyError, ValueError, TypeError, AttributeError):
            # What this did to the stack is not known: go on without assuming anything. Values that were waiting may be
            # what it worked on, so nothing is said about them: their lines belong to what is not explained.
            self.settle(self.CALL)
            done = self.steps.rows[-1]["end"] if self.steps.rows else 0
            waiting = [v.first for v in self.f.stack if v.first and v.first > done]
            self.f.stack.clear()
            self.unknown(min([o.line, *waiting]), o.end)
            self.f.open = True

    def args(self, o, count):
        if len(o.args) != count:
            raise Stuck(o.op)
        return o.args

    def set(self, v, text, o, deps=frozenset(), compound=False, test=None, used=(), const=None):
        return self.push(V(text, deps=deps, compound=compound, test=test, const=const), o, used)

    def result(self, o, used, words, compound=True, extra=()):
        """A value worked out from others: it depends on all they depend on."""
        deps = frozenset().union(extra, *(u.deps for u in used))
        if any(u.effect for u in used):
            deps |= {"T"}
        v = V(words, deps=deps, compound=compound)
        v.effect = any(u.effect for u in used)
        return self.push(v, o, used)

    def truth(self, o, used, test):
        v = self.result(o, used, P("{0} if {1}, otherwise {2}", "1", test, "0"))
        v.test = test
        return v

    def variable(self, x):
        if isinstance(x, str) and x.startswith("$"):
            if x[1:] not in self.byname:
                raise Stuck("variable")
            return self.byname[x[1:]]
        n = whole(x)
        if n not in self.names:
            raise Stuck("variable")
        return n

    def instruction(self, o):
        op = o.op
        if op in ("unknown.not-shown", "unknown.damaged"):
            return self.cut_off(o)
        if op.startswith(("struct.", "array.", "i31.", "br_on_cast")) or op in ("ref.i31", "ref.test", "ref.cast", "any.convert_extern", "extern.convert_any"):
            return self.gc(o)
        if op in ("block", "loop", "if", "try", "try_table"):
            return self.open(o)
        if op == "end":
            return self.close(o)
        if op in ("else", "catch", "catch_all"):
            self.r.cover(o.line, o.line)
            return self.arm(o)
        if op.startswith(("local.", "global.")):
            return self.variables(o)
        if op.endswith(".const"):
            if op == "v128.const":
                return self.set(None, P("the 128-bit value {0}", " ".join(map(str, o.args))), o, const="")
            if op not in ("i32.const", "i64.const", "f32.const", "f64.const"):
                raise Stuck(op)
            self.args(o, 1)
            value = self.m.number(o)
            return self.set(None, value, o, const=str(value))
        if op in ("call", "return_call", "call_indirect", "return_call_indirect", "call_ref", "return_call_ref"):
            return self.calling(o)
        if op in ("br", "br_if", "br_table", "return", "unreachable", "br_on_null", "br_on_non_null", "throw", "throw_ref", "rethrow", "delegate"):
            return self.jumping(o)
        if op == "nop":
            self.args(o, 0)
            return self.emit("Prepare", P("Do nothing here"), o.line, o.end)
        if op == "drop":
            self.args(o, 0)
            v = self.pop()
            if v.effect:
                return self.act(P("{0}, throwing away the result", as_step(v.w)), o, [v], writes=self.CALL)
            return self.act(P("Throw away {0}", v.w), o, [v], writes=())
        if op == "select":
            a, b, c = self.take(3)
            if a.effect or b.effect:  # both are worked out whichever is chosen
                self.settle(self.CALL)
                a, b, c = (self.keep(v) if v.effect else v for v in (a, b, c))
            return self.result(o, [a, b, c], P("{0} if {1}, otherwise {2}", wrap(a), condition(c), wrap(b)))
        if LOAD.match(op) or STORE.match(op) or RMW.match(op):
            return self.memory_access(o)
        if op.startswith(("memory.", "data.", "table.", "elem.", "ref.", "atomic.")):
            return self.other(o)
        if "." in op and op.split(".")[0] in SHAPE_WORDS | {"v128"}:
            return self.simd(o)
        return self.numeric(o)

    def variables(self, o):
        op = o.op
        x, = self.args(o, 1)
        if op in ("global.get", "global.set"):
            name = self.m.shared(x)
            key = ("G", str(self.m.index("global", x)))
            if op == "global.get":
                return self.set(None, name, o, deps=frozenset([key]))
            v = self.pop()
            return self.act(P("Set {0} to {1}", name, v.w), o, [v], writes=frozenset([key, "T"]))
        n = self.variable(x)
        name, key = self.names[n], ("L", n)
        if op == "local.get":
            return self.set(None, name, o, deps=frozenset([key]))
        if op not in ("local.set", "local.tee"):
            raise Stuck(op)
        v = self.pop()
        if v.sum and v.sum[0] == n:
            _, sign, other = v.sum
            text = P("Add {1} to {0}" if sign == "+" else "Subtract {1} from {0}", name, other)
        else:
            text = P("Set {0} to {1}", name, v.w)
        self.act(text, o, [v], writes=frozenset([key]))
        if op == "local.tee":
            self.set(None, name, o, deps=frozenset([key]))

    def calling(self, o):
        op = o.op
        tail = op.startswith("return_")
        target, record, args = None, None, list(o.args)
        if op.endswith("call"):
            x, = self.args(o, 1)
            target, record = self.m.func_name(x)
            sig = record["sig"] if record else None
            used = []
        elif op.endswith("indirect"):
            table = "0"
            if args and isinstance(args[0], Atom):
                table = args.pop(0)
            sig = self.m.signature(args)
            at = self.pop()
            used = [at]
            target = P("the function at position {0} of the table {1}", wrap(at), self.m.table(table))
        else:
            x, = self.args(o, 1)
            n = self.m.index("type", x)
            sig = self.m.types[n] if n is not None and n < len(self.m.types) else None
            at = self.pop()
            used = [at]
            target = P("the function that {0} refers to", wrap(at))
        if sig is None:
            self.settle(self.CALL)
            self.discard()
            self.emit("Action", P("Call {0} with the values it takes from the stack", target), o.line, o.end)
            self.f.open = True
            if tail:
                self.stop()
            return
        values = self.take(len(sig[0]))
        used = values + used
        words = call(target, None, [wrap(v) for v in values])
        if record is not None:
            self.calls.append(dict(name=record["title"], line=o.line, usr=None, wanted=[record["title"]], args=len(values)))
        first = min([o.line, *(u.first for u in used if u.first)])
        gives = len(sig[1])
        if tail:
            self.settle(self.CALL)
            self.emit("Return", P("Return {0}", words) if gives else P("{0}, then leave this function", as_step(words)), first, o.end)
            return self.stop()
        self.settle(self.CALL)
        if gives == 0:
            return self.emit("Action", as_step(words), first, o.end)
        if gives == 1:
            v = V(words, deps=frozenset().union(*(u.deps for u in used)) | {"T"}, compound=bool(values), effect=True)
            return self.push(v, o, used)
        one, last = self.kept + 1, self.kept + gives
        if gives > 100:
            raise Stuck("results")
        self.kept = last
        self.emit("Action", P("{0}, keeping what it gives back as kept values {1} to {2}", as_step(words), str(one), str(last)), first, o.end)
        for n in range(one, last + 1):
            self.f.stack.append(V(P("kept value {0}", str(n)), 0))

    def jumping(self, o):
        op = o.op
        first = lambda *used: min([o.line, *(u.first for u in used if u.first)])
        if op == "unreachable":
            self.args(o, 0)
            self.settle(self.CALL)
            self.emit("Exit", P("Stop the program: this point should never be reached"), o.line, o.end)
            return self.stop()
        if op == "return":
            self.args(o, 0)
            if self.frames[0].gives is None:
                raise Stuck("type")
            values = self.take(self.frames[0].gives)
            self.settle(self.CALL)
            self.emit("Return", self.returning(values), first(*values), o.end)
            return self.stop()
        if op == "br":
            x, = self.args(o, 1)
            frame = self.target(x)
            values = self.take(self.arity(frame))
            self.settle(self.CALL)
            self.emit("Return" if frame.kind == "func" else "Exit", self.goto(frame, values), first(*values), o.end)
            return self.stop()
        if op in ("br_if", "br_on_null", "br_on_non_null"):
            x, = self.args(o, 1)
            frame = self.target(x)
            n = self.arity(frame)
            tested = self.pop()
            if op == "br_on_non_null":
                n -= 1
            values = self.take(max(n, 0))
            self.settle(self.CALL)
            if op == "br_if":
                test = condition(tested)
            else:
                if tested.effect:
                    tested = self.keep(tested)
                test = P("{0} is not set" if op == "br_on_null" else "{0} is set", wrap(tested))
            values = [self.keep(v) if v.effect else v for v in values]
            sent = values + [tested] if op == "br_on_non_null" else values
            self.emit("Check", P("If {0}, {1}", test, said_inside(self.goto(frame, sent))), first(tested, *values), o.end)
            self.f.stack += values
            if op == "br_on_null":
                self.f.stack.append(tested)
            return
        if op == "br_table":
            if not o.args:
                raise Stuck(op)
            frames = [self.target(x) for x in o.args]
            tested = self.pop()
            values = self.take(self.arity(frames[-1]))
            self.settle(self.CALL)
            self.emit("Branch", P("Choose where to go by the number {0}", tested.w), first(tested, *values), o.end)
            groups = {}
            for i, frame in enumerate(frames[:-1]):
                groups.setdefault(id(frame), (frame, []))[1].append(str(i))
            self.steps.depth += 1
            for frame, numbers in groups.values():
                self.steps.add("Case", P("For the value {0}: {1}", few(numbers, 12), said_inside(self.goto(frame, values))), (o.line, o.end))
            self.steps.add("Case", P("For any other value: {0}", said_inside(self.goto(frames[-1], values))), (o.line, o.end))
            return self.stop()
        if op == "throw":
            x, = self.args(o, 1)
            n = self.m.index("tag", x)
            sig = self.m.tags[n]["sig"] if n is not None and n < len(self.m.tags) else None
            name = self.m.named("tag", x, "number {0}")
            if sig is None:
                raise Stuck(op)
            values = self.take(len(sig[0]))
            self.settle(self.CALL)
            text = P("Raise an error of kind {0}, carrying {1}", name, few([v.w for v in values], 12)) if values else P("Raise an error of kind {0}", name)
            self.emit("Exit", text, first(*values), o.end)
            return self.stop()
        if op == "throw_ref":
            self.args(o, 0)
            v = self.pop()
            self.settle(self.CALL)
            self.emit("Exit", P("Raise the error {0} again", v.w), first(v), o.end)
            return self.stop()
        if op == "rethrow":
            self.args(o, 1)
            self.settle(self.CALL)
            self.emit("Exit", P("Raise the same error again"), o.line, o.end)
            return self.stop()
        # delegate: closes a try and hands its errors on
        x, = self.args(o, 1)
        if len(self.frames) == 1 or self.f.kind != "try":
            raise Stuck(op)
        self.hand_on(o.line)
        inner = self.frames.pop()
        n = whole(x) if not x.startswith("$") else None
        frame = self.target(x) if n is None or n < len(self.frames) else self.frames[0]
        where = P("the caller of this function") if frame.kind == "func" else P("the part that begins on line {0}", str(frame.op.line))
        self.emit("Catch", P("An error raised in the steps above is handed to {0}", where), o.line, o.end)
        for i in range(inner.gives or 0):
            self.f.stack.append(V(P("what the part that begins on line {0} handed on", str(inner.op.line)), 0))

    # ---- Memory ----
    def address(self, o, base):
        """(where in memory, the other values written after the instruction)."""
        offset, rest = 0, []
        for a in o.args:
            if not isinstance(a, Atom):
                raise Stuck(o.op)
            if a.startswith("offset="):
                offset = whole(a[7:])
            elif not a.startswith("align="):
                rest.append(a)
        at = base.w
        if offset:
            at = str(int(base.const) + offset) if base.const and base.const.isdigit() else P(BINARY["+"], wrap(base), str(offset))
        elif base.compound:
            at = P("({0})", base.w)
        return at, rest

    def memory_at(self, at, size, memory):
        words = P("the byte of memory at {0}", at) if size == 1 else P("the {0} bytes of memory at {1}", str(size), at)
        return P("{0} in memory {1}", words, self.m.named("memory", memory, "number {0}")) if memory is not None else words

    @staticmethod
    def lowest(words, size):
        if isinstance(words, str) and words.isdigit() and int(words) < 256 ** size:
            return words
        return P("the lowest byte of {0}", words) if size == 1 else P("the lowest {1} bytes of {0}", words, str(size))

    def memory_access(self, o):
        op = o.op
        usual = dict(i32=4, i64=8, f32=4, f64=8, v128=16)[op.split(".")[0]]
        m = RMW.match(op)
        if m:
            size = int(m[2]) // 8 if m[2] else usual
            values = self.take(3 if m[3] == "cmpxchg" else 2)
            at, rest = self.address(o, values[0])
            where = self.memory_at(at, size, rest[0] if rest else None)
            if m[3] == "cmpxchg":
                what = P("If {0} equals {1}, set it to {2}", where, wrap(values[1]), values[2].w)
            else:
                what = P(CHANGE[m[3]], where, values[1].w)
            self.settle(self.CALL)
            self.kept += 1
            number = str(self.kept)
            self.emit("Action", P("In one step that no other thread can interrupt: {0}. Keep what was there before as kept value {1}", what, number),
                      min([o.line, *(v.first for v in values if v.first)]), o.end)
            self.f.stack.append(V(P("kept value {0}", number), 0))
            return
        m = STORE.match(op)
        if m:
            size = int(m[3]) // 8 if m[3] else usual
            base, value = self.take(2)
            at, rest = self.address(o, base)
            lane = None
            if m[4]:
                lane = rest.pop()
                value_words = P("piece {0} of {1}", str(whole(lane)), wrap(value))
            else:
                value_words = self.lowest(wrap(value), size) if size < usual else value.w
            where = self.memory_at(at, size, rest[0] if rest else None)
            text = P("Set {0} to {1}", where, value_words)
            if m[2]:
                text = P("In one step that no other thread can interrupt: {0}", inside(text))
            return self.act(text, o, [base, value])
        m = LOAD.match(op)
        kind, atomic, bits, lanes, sign, more = m.groups()
        size = int(bits) // 8 * (int(lanes[1:]) if lanes else 1) if bits else usual
        if more == "_lane":
            base, into = self.take(2)
            used = [base, into]
        else:
            base, = self.take(1)
            used = [base]
        at, rest = self.address(o, base)
        lane = rest.pop() if more == "_lane" else None
        words = self.memory_at(at, size, rest[0] if rest else None)
        if lanes:
            words = P("{0}, each piece of {1} bits widened to {2} bits, keeping its sign" if sign == "_s" else "{0}, each piece of {1} bits widened to {2} bits, filling with zeros", words, bits, str(int(bits) * 2))
        elif more == "_splat":
            words = P("{0}, copied into every piece of {1} bits", words, bits)
        elif more == "_zero":
            words = P("{0}, with the rest of the 128 bits zero", words)
        elif more == "_lane":
            words = P("{0} with piece {1} replaced by {2}", wrap(into), str(whole(lane)), words)
        elif sign:
            words = P("{0}, as a signed number" if sign == "_s" else "{0}, as a number that is never negative", words)
        elif kind in ("f32", "f64"):
            words = P("{0}, read as a decimal number", words)
        elif kind == "v128":
            words = P("{0}, as a group of 128 bits", words)
        if atomic:
            words = P("{0}, read in one step that no other thread can interrupt", words)
        return self.result(o, used, words, extra=("M", "T"))

    # ---- Memory as a whole, tables, references ----
    def other(self, o):
        op, args = o.op, list(o.args)
        m = self.m
        if op == "memory.size":
            words = P("the number of pages of memory, each 65536 bytes")
            return self.result(o, [], P("{0} in memory {1}", words, m.named("memory", args[0], "number {0}")) if args else words, extra=("M",))
        if op == "memory.grow":
            v = self.pop()
            text = P("Make the memory bigger by {0} pages of 65536 bytes", wrap(v))
            if args:
                text = P("{0} in memory {1}", text, m.named("memory", args[0], "number {0}"))
            self.settle(self.CALL)
            self.kept += 1
            number = str(self.kept)
            self.emit("Action", P("{0}. Keep as kept value {1} the number of pages before, or -1 if that failed", text, number), v.first or o.line, o.end)
            self.f.stack.append(V(P("kept value {0}", number), 0))
            return
        if op == "memory.copy":
            a, b, c = self.take(3)
            text = P("Copy {2} bytes from {1} to {0}", wrap(a), wrap(b), wrap(c))
            if len(args) == 2:
                text = P("{0}, from memory {1} into memory {2}", text, m.named("memory", args[1], "number {0}"), m.named("memory", args[0], "number {0}"))
            return self.act(text, o, [a, b, c])
        if op == "memory.fill":
            a, b, c = self.take(3)
            text = P("Fill {2} bytes of {0} with {1}", wrap(a), wrap(b), wrap(c))
            if args:
                text = P("{0} in memory {1}", text, m.named("memory", args[0], "number {0}"))
            return self.act(text, o, [a, b, c])
        if op == "memory.init":
            a, b, c = self.take(3)
            text = P("Copy {0} bytes of the stored data {1}, from position {2}, to memory at {3}", wrap(c), m.named("data", args[-1], "number {0}"), wrap(b), wrap(a))
            if len(args) == 2:
                text = P("{0} in memory {1}", text, m.named("memory", args[0], "number {0}"))
            return self.act(text, o, [a, b, c])
        if op == "data.drop":
            return self.act(P("Let go of the stored data {0}", m.named("data", args[0], "number {0}")), o)
        if op == "elem.drop":
            return self.act(P("Let go of the stored list {0}", m.named("elem", args[0], "number {0}")), o)
        if op == "atomic.fence":
            return self.act(P("Keep earlier and later uses of memory in that order"), o, writes=self.CALL)
        if op.startswith("memory.atomic."):
            if op.endswith("notify"):
                base, count = self.take(2)
                at, rest = self.address(o, base)
                self.settle(self.CALL)
                self.kept += 1
                number = str(self.kept)
                self.emit("Action", P("Wake up to {0} threads that wait at {1}. Keep how many woke as kept value {2}", wrap(count), at, number), base.first or o.line, o.end)
            else:
                base, expected, time = self.take(3)
                at, rest = self.address(o, base)
                self.settle(self.CALL)
                self.kept += 1
                number = str(self.kept)
                self.emit("Action", P("If {0} holds {1}, wait to be woken, at most {2} nanoseconds (negative: no limit). Keep how it ended as kept value {3}",
                                      self.memory_at(at, 4 if op.endswith("32") else 8, rest[0] if rest else None), wrap(expected), wrap(time), number), base.first or o.line, o.end)
            self.f.stack.append(V(P("kept value {0}", number), 0))
            return
        table = lambda: m.table(args[0] if args else "0")
        if op == "table.get":
            at = self.pop()
            return self.result(o, [at], item(at.w, P("the table {0}", table()), True), extra=("M", "T"))
        if op == "table.set":
            at, value = self.take(2)
            return self.act(P("Set {0} to {1}", item(wrap(at), P("the table {0}", table()), True), value.w), o, [at, value])
        if op == "table.size":
            return self.result(o, [], P("the number of entries in the table {0}", table()), extra=("M",))
        if op == "table.grow":
            fill, count = self.take(2)
            self.settle(self.CALL)
            self.kept += 1
            number = str(self.kept)
            self.emit("Action", P("Make the table {0} bigger by {1} entries holding {2}. Keep as kept value {3} the size before, or -1 if that failed", table(), wrap(count), fill.w, number),
                      fill.first or o.line, o.end)
            self.f.stack.append(V(P("kept value {0}", number), 0))
            return
        if op == "table.fill":
            at, value, count = self.take(3)
            return self.act(P("Fill {0} entries of the table {1}, from {2} on, with {3}", wrap(count), table(), wrap(at), value.w), o, [at, value, count])
        if op == "table.copy":
            a, b, c = self.take(3)
            to, source = (args + ["0", "0"])[:2]
            return self.act(P("Copy {0} entries of the table {1}, from {2} on, into the table {3} at {4}", wrap(c), m.table(source), wrap(b), m.table(to), wrap(a)), o, [a, b, c])
        if op == "table.init":
            a, b, c = self.take(3)
            table_, elem = args if len(args) == 2 else ("0", args[0])
            return self.act(P("Copy {0} entries of the stored list {1}, from {2} on, into the table {3} at {4}", wrap(c), m.named("elem", elem, "number {0}"), wrap(b), m.table(table_), wrap(a)), o, [a, b, c])
        if op == "ref.null":
            return self.set(None, P("nothing (null)"), o, const="")
        if op == "ref.func":
            return self.set(None, the_function(m.func_name(args[0])[0]), o, const="")
        if op == "ref.is_null":
            v = self.pop()
            return self.truth(o, [v], P("{0} is not set", wrap(v)))
        if op == "ref.as_non_null":
            v = self.pop()
            return self.result(o, [v], P("{0}, stopping the program if it is missing", wrap(v)), extra=("T",))
        if op == "ref.eq":
            a, b = self.take(2)
            return self.truth(o, [a, b], P(BINARY["same"], wrap(a), wrap(b)))
        raise Stuck(op)

    # ---- Records, lists and references that are cleared away by themselves (garbage collected) ----
    def made(self, o, used, words, extra=()):
        return self.result(o, used, words, extra=extra)

    def gc(self, o):
        op, m, args = o.op, self.m, list(o.args)
        counts = {"struct.new": 1, "struct.new_default": 1, "struct.get": 2, "struct.get_s": 2, "struct.get_u": 2, "struct.set": 2, "array.new": 1, "array.new_default": 1,
                  "array.new_fixed": 2, "array.new_data": 2, "array.new_elem": 2, "array.get": 1, "array.get_s": 1, "array.get_u": 1, "array.set": 1, "array.len": 0, "array.fill": 1,
                  "array.copy": 2, "array.init_data": 2, "array.init_elem": 2, "ref.i31": 0, "i31.get_s": 0, "i31.get_u": 0, "ref.test": 1, "ref.cast": 1, "br_on_cast": 3,
                  "br_on_cast_fail": 3, "any.convert_extern": 0, "extern.convert_any": 0}
        if len(args) != counts.get(op):
            raise Stuck(op)

        def signed(words):
            if op.endswith(("_s", "_u")):
                return P("{0}, as a signed number" if op.endswith("_s") else "{0}, as a number that is never negative", words)
            return words

        if op.startswith("struct."):
            shape, name = m.shape(args[0], "struct")
            if op == "struct.new":
                values = self.take(len(shape["fields"]))
                parts = [P("{0} set to {1}", f[0] or P("field number {0}", str(i)), wrap(v)) for i, (f, v) in enumerate(zip(shape["fields"], values))]
                return self.made(o, values, P("a new {0} holding {1}", name, few(parts, 12)) if parts else P("a new {0}", name))
            if op == "struct.new_default":
                return self.made(o, [], P("a new {0} with every field empty (0 or nothing)", name))
            field, kind = m.field_of(shape, args[1])
            if (kind in ("i8", "i16")) != op.endswith(("_s", "_u")) and op != "struct.set":
                raise Stuck(op)
            if op == "struct.set":
                of, value = self.take(2)
                return self.act(P("Set {0} to {1}", member(field, wrap(of)), self.lowest(wrap(value), int(kind[1:]) // 8) if kind in ("i8", "i16") else value.w), o, [of, value])
            of = self.pop()
            return self.made(o, [of], signed(member(field, wrap(of))), extra=("M", "T"))
        if op.startswith("array.") and op != "array.len":
            shape, name = m.shape(args[0], "array")
            if op == "array.new":
                value, n = self.take(2)
                return self.made(o, [value, n], P("a new {0} with {1} entries, each holding {2}", name, wrap(n), wrap(value)))
            if op == "array.new_default":
                n = self.pop()
                return self.made(o, [n], P("a new {0} with {1} entries, all 0 or nothing", name, wrap(n)))
            if op == "array.new_fixed":
                count = whole(args[1])
                if not 0 <= count <= 10_000:
                    raise Stuck(op)
                values = self.take(count)
                return self.made(o, values, P("a new {0} holding {1}", name, few([wrap(v) for v in values], 12)) if values else P("a new {0} with no entries", name))
            if op in ("array.new_data", "array.new_elem"):
                start, n = self.take(2)
                if op == "array.new_data":
                    words = P("a new {0} with {1} entries read from the stored data {2}, starting at byte {3}", name, wrap(n), m.named("data", args[1], "number {0}"), wrap(start))
                else:
                    words = P("a new {0} with {1} entries taken from the stored list {2}, starting at position {3}", name, wrap(n), m.named("elem", args[1], "number {0}"), wrap(start))
                return self.made(o, [start, n], words, extra=("M", "T"))
            if op.startswith("array.get"):
                of, at = self.take(2)
                return self.made(o, [of, at], signed(item(wrap(at), wrap(of), True)), extra=("M", "T"))
            if op == "array.set":
                of, at, value = self.take(3)
                kind = shape["fields"][0][1] if shape["fields"] else ""
                value_ = self.lowest(wrap(value), int(kind[1:]) // 8) if kind in ("i8", "i16") else value.w
                return self.act(P("Set {0} to {1}", item(wrap(at), wrap(of), True), value_), o, [of, at, value])
            if op == "array.fill":
                of, at, value, n = used = self.take(4)
                return self.act(P("Fill {0} entries of {1}, from {2} on, with {3}", wrap(n), wrap(of), wrap(at), value.w), o, used)
            if op == "array.copy":
                m.shape(args[1], "array")
                to, to_at, source, source_at, n = used = self.take(5)
                return self.act(P("Copy {0} entries of {1}, from {2} on, into {3} at {4}", wrap(n), wrap(source), wrap(source_at), wrap(to), wrap(to_at)), o, used)
            of, at, start, n = used = self.take(4)
            if op == "array.init_data":
                text = P("Copy into {0}, from position {1} on, {2} entries read from the stored data {3}, starting at byte {4}", wrap(of), wrap(at), wrap(n), m.named("data", args[1], "number {0}"), wrap(start))
            else:
                text = P("Copy {0} entries of the stored list {1}, from {2} on, into {3} at {4}", wrap(n), m.named("elem", args[1], "number {0}"), wrap(start), wrap(of), wrap(at))
            return self.act(text, o, used)
        if op == "array.len":
            v = self.pop()
            return self.made(o, [v], P("the number of items in {0}", wrap(v)), extra=("T",))
        if op == "ref.i31":
            v = self.pop()
            return self.made(o, [v], P("a small reference holding the lowest 31 bits of {0}", wrap(v)))
        if op.startswith("i31."):
            v = self.pop()
            return self.made(o, [v], signed(P("the number held in {0}", wrap(v))), extra=("T",))
        if op in ("any.convert_extern", "extern.convert_any"):
            v = self.pop()
            return self.made(o, [v], P("{0}, seen as an internal reference" if op == "any.convert_extern" else "{0}, seen as an outside reference", wrap(v)))

        def tests(v, written):
            """(the test that the value is of this kind, the opposite test)."""
            heap, missing = m.reftype(written)
            if heap in ("none", "nofunc", "noextern", "noexn"):
                if not missing:
                    raise Stuck(op)
                return P("{0} is not set", wrap(v)), P("{0} is set", wrap(v))
            kind = m.heap(heap)
            if missing:
                return P("{0} is missing or is a kind of {1}", wrap(v), kind), P("{0} is set and is not a kind of {1}", wrap(v), kind)
            return P(BINARY["kind"], wrap(v), kind), P(OPPOSITE[BINARY["kind"]], wrap(v), kind)

        if op == "ref.test":
            v = self.pop()
            test, anti = tests(v, args[0])
            made = self.truth(o, [v], test)
            made.anti = anti
            made.deps |= {"T"}
            return
        if op == "ref.cast":
            v = self.pop()
            test, _ = tests(v, args[0])
            return self.made(o, [v], P("{0}, stopping the program unless {1}", wrap(v), test), extra=("T",))
        # br_on_cast and br_on_cast_fail: the value goes along either way
        frame = self.target(args[0])
        n = self.arity(frame)
        if not n:
            raise Stuck(op)
        v = self.pop()
        test, anti = tests(v, args[2])
        values = self.take(n - 1)
        self.settle(self.CALL)
        if v.effect:
            v = self.keep(v)
            test, anti = tests(v, args[2])
        values = [self.keep(x) if x.effect else x for x in values]
        first = min([o.line, *(x.first for x in [v, *values] if x.first)])
        self.emit("Check", P("If {0}, {1}", anti if op.endswith("_fail") else test, said_inside(self.goto(frame, values + [v]))), first, o.end)
        self.f.stack += [*values, v]

    # ---- Numbers ----
    def binary(self, name, a, b):
        """(words, test) for an operation on two numbers; None when it is not one."""
        x, y = wrap(a), wrap(b)
        if name in SIGNED:
            return None, P(BINARY[SIGNED[name]], x, y)
        if name in UNSIGNED:
            return None, P(UNSIGNED[name], x, y)
        if name in ARITHMETIC:
            return P(BINARY[ARITHMETIC[name]], x, y), None
        if name in BITS:
            return P(BINARY[BITS[name]], x, y), None
        if name in ("div_s", "div_u", "rem_s", "rem_u"):
            words = P("{0} divided by {1}, dropping the remainder", x, y) if name[0] == "d" else P(BINARY["%"], x, y)
            return (P("{0}, counting both as never negative", words) if name[-1] == "u" else words), None
        if name == "div":
            return P(BINARY["/"], x, y), None
        if name in TWO:
            return P(TWO[name], x, y), None
        return None

    @staticmethod
    def counted(v, bits):
        if not (v.const and re.match(r"-[1-9]\d*$", v.const)):
            return v
        value = str((1 << bits) + int(v.const))
        return V(value, v.line, first=v.first, const=value)

    def numeric(self, o):
        kind, _, name = o.op.partition(".")
        if kind not in ("i32", "i64", "f32", "f64") or o.args:
            raise Stuck(o.op)
        whole_ = kind[0] == "i"
        integer_only = {"and", "or", "xor", "shl", "shr_u", "shr_s", "rotl", "rotr", "div_s", "div_u", "rem_s", "rem_u", "lt_s", "lt_u", "gt_s", "gt_u", "le_s", "le_u", "ge_s",
                        "ge_u", "clz", "ctz", "popcnt", "eqz"}
        float_only = {"div", "min", "max", "copysign", "lt", "gt", "le", "ge", "abs", "neg", "ceil", "floor", "trunc", "nearest", "sqrt"}
        if name in (float_only if whole_ else integer_only):
            raise Stuck(o.op)
        if name == "eqz":
            v = self.pop()
            anti = v.anti or (negate(v.test) if v.test is not None else P(BINARY["=="], wrap(v), "0"))
            made = self.truth(o, [v], anti)
            made.anti = v.test
            return made
        if name in ONE:
            v = self.pop()
            return self.result(o, [v], P(ONE[name], wrap(v)))
        if name in ARITHMETIC or name in BITS or name in TWO or name in SIGNED or name in UNSIGNED or name in ("div_s", "div_u", "rem_s", "rem_u", "div"):
            a, b = self.take(2)
            if name.endswith("_u"):  # a negative number read as never negative is the large number with the same bits
                a, b = (self.counted(v, int(kind[1:])) for v in (a, b))
            less = None
            if name in ("add", "sub") and whole_ and b.const and re.match(r"-[1-9]\d*$", b.const):
                less = b.const[1:]
                name, b = "sub" if name == "add" else "add", V(less, b.line, first=b.first, const=less)
            words, test = self.binary(name, a, b)
            if test is None and name in ("and", "or") and a.test is not None and b.test is not None:
                test = P("{0} and {1}" if name == "and" else "{0} or {1}", bracket(a.test), bracket(b.test))
            if test is not None:
                made = self.truth(o, [a, b], test)
                base, _, sign = name.partition("_")
                if whole_ and base in OPPOSED and (name in SIGNED or name in UNSIGNED):
                    made.anti = self.binary(OPPOSED[base] + ("_" + sign if sign else ""), a, b)[1]
                return
            v = self.result(o, [a, b], words, extra=("T",) if name[:3] in ("div", "rem") and whole_ else ())
            if name in ("add", "sub") and whole_:
                for u in a.deps:
                    if u[0] == "L" and str(a.w) == str(self.names.get(u[1])) and not a.compound:
                        v.sum = (u[1], "+" if name == "add" else "-", b.w)
            return
        v = self.pop()
        x = wrap(v)
        traps = ()
        if name in ("extend8_s", "extend16_s", "extend32_s"):
            words = P("{0}, as a signed number", self.lowest(x, int(name[6:-2]) // 8))
        elif o.op == "i32.wrap_i64":
            words = self.lowest(x, 4)
        elif o.op == "i64.extend_i32_s":
            words = P("{0} widened to a large whole number", x)
        elif o.op == "i64.extend_i32_u":
            words = P("{0} widened to a large whole number, counting it as never negative", x)
        elif re.match(r"trunc(_sat)?_f(32|64)_[su]$", name) and whole_:
            words = P("{0} converted to {1}", x, KINDS[kind])
            if name.endswith("u"):
                words = P("{0}, counting the result as never negative", words)
            if "_sat" in name:
                words = P("{0}, stopping at the largest or smallest possible number", words)
            else:
                traps = ("T",)
        elif re.match(r"convert_i(32|64)_[su]$", name) and not whole_:
            words = P("{0} converted to {1}", x if name.endswith("s") else P("{0}, counted as never negative,", x), KINDS[kind])
        elif o.op in ("f32.demote_f64", "f64.promote_f32"):
            words = P("{0} converted to {1}", x, KINDS[kind])
        elif o.op in ("i32.reinterpret_f32", "i64.reinterpret_f64", "f32.reinterpret_i32", "f64.reinterpret_i64"):
            words = P("the same bits as {0}, read as a {1}", x, KINDS[kind])
        else:
            raise Stuck(o.op)
        return self.result(o, [v], words, extra=traps)

    # ---- 128 bits at once ----
    def simd(self, o):
        shape, _, name = o.op.partition(".")
        if name.startswith("relaxed") or name == "q15mulr_s":
            raise Stuck(o.op)
        if shape == "v128":
            if name == "not" or name == "any_true":
                v = self.pop()
                if name == "not":
                    return self.result(o, [v], P("{0} with every bit flipped", wrap(v)))
                return self.truth(o, [v], P("some bit of {0} is set", wrap(v)))
            if name == "bitselect":
                a, b, c = self.take(3)
                return self.result(o, [a, b, c], P("the bits of {0} where {2} has a one, and of {1} where it has a zero", wrap(a), wrap(b), wrap(c)))
            words = {"and": BINARY["&"], "or": "the bits set in {0} or {1}", "xor": BINARY["^"], "andnot": "{0} without the bits set in {1}"}[name]
            a, b = self.take(2)
            return self.result(o, [a, b], P(words, wrap(a), wrap(b)))
        bits, count = shape[1:].split("x")
        piece = lambda words: P("{0}, in {1} pieces of {2} bits", words, count, bits)
        half = lambda: P("low half" if "low" in name else "high half")
        signed = name.endswith("_s") or "_s_" in name
        if name == "splat":
            v = self.pop()
            return self.result(o, [v], P("{0} copied into each of {1} pieces of {2} bits", wrap(v), count, bits))
        if name.startswith("extract_lane"):
            n, = self.args(o, 1)
            v = self.pop()
            words = P("piece {0} of {1}, cut into {2} pieces of {3} bits", str(whole(n)), wrap(v), count, bits)
            if name.endswith(("_s", "_u")):
                words = P("{0}, as a signed number" if signed else "{0}, as a number that is never negative", words)
            return self.result(o, [v], words)
        if name == "replace_lane":
            n, = self.args(o, 1)
            a, b = self.take(2)
            return self.result(o, [a, b], piece(P("{0} with piece {1} replaced by {2}", wrap(a), str(whole(n)), wrap(b))))
        if name == "shuffle":
            numbers = self.args(o, 16)
            a, b = self.take(2)
            return self.result(o, [a, b], P("16 bytes picked from {0} and then {1}, by the positions {2}", wrap(a), wrap(b), ", ".join(str(whole(n)) for n in numbers)))
        if o.args:
            raise Stuck(o.op)
        if name == "swizzle":
            a, b = self.take(2)
            return self.result(o, [a, b], P("the bytes of {0} picked by the positions held in {1} (0 where a position is past the end)", wrap(a), wrap(b)))
        if name in ("all_true", "bitmask"):
            v = self.pop()
            if name == "all_true":
                return self.truth(o, [v], P("each of the {1} pieces of {0} is not 0", wrap(v), count))
            return self.result(o, [v], P("one number made of the top bit of each of the {1} pieces of {0}", wrap(v), count))
        if name in ("shl", "shr_s", "shr_u"):
            a, b = self.take(2)
            return self.result(o, [a, b], piece(self.binary(name, a, b)[0]))
        if name in ONE:
            v = self.pop()
            return self.result(o, [v], piece(P(ONE[name], wrap(v))))
        source = re.search(r"(i8x16|i16x8|i32x4|i64x2|f32x4|f64x2)", name)
        from_bits = source[1][1:].split("x")[0] if source else ""
        if name.startswith("extend_"):
            v = self.pop()
            words = "the {0} of {1}, each piece widened from {2} to {3} bits, keeping its sign" if signed else "the {0} of {1}, each piece widened from {2} to {3} bits, filling with zeros"
            return self.result(o, [v], P(words, half(), wrap(v), from_bits, bits))
        if name.startswith("narrow_"):
            a, b = self.take(2)
            words = P("the pieces of {0} and then of {1}, each cut from {2} to {3} bits and kept within range", wrap(a), wrap(b), from_bits, bits)
            return self.result(o, [a, b], words if signed else P("{0}, never below 0", words))
        if name.startswith("extmul_"):
            a, b = self.take(2)
            words = P("the pieces in the {0} of {1} times those of {2}, each result {3} bits wide", half(), wrap(a), wrap(b), bits)
            return self.result(o, [a, b], words if signed else P("{0}, counting both as never negative", words))
        if name.startswith("extadd_pairwise_"):
            v = self.pop()
            words = P("the sums of each two neighbouring pieces of {0}, {1} bits wide", wrap(v), bits)
            return self.result(o, [v], words if signed else P("{0}, counting them as never negative", words))
        if name.startswith("dot_"):
            a, b = self.take(2)
            return self.result(o, [a, b], P("the sums of each two neighbouring products of the pieces of {0} and {1}", wrap(a), wrap(b)))
        if name == "q15mulr_sat_s":
            a, b = self.take(2)
            return self.result(o, [a, b], piece(P("{0} times {1}, divided by 32768, rounded and kept within range", wrap(a), wrap(b))))
        if re.match(r"(trunc_sat|convert|demote|promote)", name):
            v = self.pop()
            words = P("{0} converted piece by piece to {1} pieces of {2} bits", wrap(v), count, bits)
            if name.startswith("convert") and not signed or name.startswith("trunc") and "_u" in name:
                words = P("{0}, counting them as never negative", words)
            return self.result(o, [v], words)
        a, b = self.take(2)
        x, y = wrap(a), wrap(b)
        whole_ = shape[0] == "i"
        compare = SIGNED.get(name) if name in SIGNED else None
        if compare or name in UNSIGNED:
            test = P(BINARY[compare], x, y) if compare else P(UNSIGNED[name], x, y)
            return self.result(o, [a, b], piece(P("all one bits where {0}, otherwise zero bits", test)))
        if name in ("pmin", "pmax") and not whole_:
            test = P(BINARY["<"], y, x) if name == "pmin" else P(BINARY["<"], x, y)
            return self.result(o, [a, b], piece(P("{0} if {1}, otherwise {2}", y, test, x)))
        if name == "avgr_u":
            return self.result(o, [a, b], piece(P("the average of {0} and {1}, rounded up, counting both as never negative", x, y)))
        if name.endswith(("_sat_s", "_sat_u")):
            words = P("{0}, kept within the range of a piece", P(BINARY["+" if name.startswith("add") else "-"], x, y))
            return self.result(o, [a, b], piece(words if signed else P("{0}, counting both as never negative", words)))
        if name[:4] in ("min_", "max_"):
            words = P(TWO[name[:3]], x, y)
            return self.result(o, [a, b], piece(words if signed else P("{0}, counting both as never negative", words)))
        if name in ("add", "sub", "mul") or not whole_ and name in ("div", "min", "max"):
            return self.result(o, [a, b], piece(self.binary(name, a, b)[0]))
        raise Stuck(o.op)


def comment_above(reading, line):
    found = []
    n = line - 2
    while n >= 0 and reading.code[n].strip().startswith(";;") and len(found) < 6:
        found.append(reading.code[n].strip().lstrip(";").strip())
        n -= 1
    return " ".join(x for x in found[::-1] if x and x != wasm_decode.MARK.lstrip("; ")) or None


def function(module, n, record):
    """The steps of one function defined in the file."""
    r = module.r
    form = record["form"]
    sig = record["sig"]
    ident = record["ident"]
    rest = list(form[2 if ident else 1 :])
    header = []
    while rest and isinstance(rest[0], Form) and rest[0].head in ("export", "type", "param", "result"):
        header.append(rest.pop(0))
    locals_ = []
    while rest and isinstance(rest[0], Form) and rest[0].head == "local":
        locals_.append(rest.pop(0))
    names, params = {}, []
    for i, (name, kind) in enumerate(sig[0] if sig else ()):
        names[i] = name or P("variable {0}", str(i))
        params.append(f"{SHORT.get(kind, kind)} {name or f'variable {i}'}")
    groups, at = [], len(names)
    for group in locals_:
        if len(group) == 3 and isinstance(group[1], Atom) and group[1].startswith("$"):
            found = [(group[1][1:], module.valtype(group[2]))]
        else:
            found = [(None, module.valtype(t)) for t in group[1:]]
        new = []
        for name, kind in found[:50_000]:
            names[at] = name or P("variable {0}", str(at))
            new.append((names[at], kind))
            at += 1
        groups.append((group, new))
    steps = Steps(r, record["title"])
    if record["all"]:
        for x in record["all"]:
            steps.add("Prepare", P("Offer this function to the outside under the name {0}", q(x)), (form.line, form.line))
    if record.get("main"):
        steps.add("Prepare", P("The program starts here"), (form.line, form.line))
    for group, new in groups:
        if not new:
            continue
        kinds = {kind for _, kind in new}
        if len(new) == 1:
            text = P("Set up {0}, a {1} that starts at 0", new[0][0], kind_of(new[0][1]))
        elif len(kinds) == 1:
            text = P("Set up {0}, each a {1} that starts at 0", few([name for name, _ in new], 12), kind_of(new[0][1]))
        else:
            text = P("Set up {0}, all starting at 0", few([P("{0} (a {1})", name, kind_of(kind)) for name, kind in new], 12))
        steps.add("Prepare", text, (group.line, group.end))
    body = Body(module, steps, names, sig)
    ops = linear(rest)
    r.cover(form.line, ops[0].line - 1 if ops else form.line)
    for x in header:
        if x.head in ("param", "result") and any(isinstance(y, Form) and y.head != "ref" for y in x):
            steps.unknown((x.line, x.end))  # a bracket is missing: steps ended up among the types
        else:
            r.cover(x.line, x.end)
    if sig is None:
        steps.unknown((form.line, form.line))
    if not names and not ops and not steps.rows:
        steps.add("Prepare", P("This function does nothing"), (form.line, form.end))
    for i, o in enumerate(ops):
        body.run(o)
    body.finish(max(ops[-1].end, form.line) if ops else form.line, bool(ops) and ops[-1].op.startswith("unknown."))
    steps.depth = 0
    takes = ", ".join(params)
    gives = ", ".join(SHORT.get(k, k) for k in sig[1]) if sig else ""
    signature = f"{record['title']}({takes})" + (f" → {gives}" if gives else "")
    made = r.function(record["title"], (form.line, form.end), steps, params, signature, comment_above(r, form.line), None, (ops[0].line, ops[0].line) if ops else None,
                      bool(record.get("main")))
    made["calls"] = body.calls
    if not record["name"]:
        made["words"] = dict(name=P("function number {0}", str(n)).tree())
    return len(ops)


def parse(reading):
    text = "\n".join(reading.code)
    issues, sizes = PENDING.pop(text, ([], {}))
    for issue in issues:
        reading.notice(issue)
    top, lines, bad = read_forms(text)
    reading.pieces = [(n, n, "x") for n in sorted(lines)]
    reading.trouble += bad
    reading.runs = False
    fields, others = [], []
    for x in top:
        if isinstance(x, Form) and x.head == "module" and not any(isinstance(y, Atom) and y in ("binary", "quote") for y in x[1:3]):
            ident = Module.ident(x)
            reading.cover(x.line, x.line)
            for y in x[2 if ident else 1 :]:
                (fields if isinstance(y, Form) and y.head in FIELDS else others).append(y)
        elif isinstance(x, Form) and x.head in FIELDS:
            fields.append(x)
        else:
            others.append(x)
    module = Module(reading, top, sizes)
    steps = Steps(reading, "module")
    try:
        module.collect(fields)
    except (Stuck, IndexError, KeyError, ValueError, TypeError, AttributeError) as e:
        reading.faults.append(f"collect: {type(e).__name__}: {e}")
    module.name_functions()
    defined = {id(f["form"]): (n, f) for n, f in enumerate(module.funcs) if not f["imported"]}
    imported = {id(f["form"]): f for f in module.funcs if f["imported"]}
    shown = left = 0
    total = len(defined)
    for f in fields:
        if f.head == "func" and id(f) in defined:
            n, record = defined[id(f)]
            if module.spent >= BUDGET:
                left += 1
                reading.cover(f.line, f.end)
                continue
            module.spent += function(module, n, record)
            shown += 1
        elif f.head == "func" and id(f) in imported:
            # written as (func $f (import "m" "n") …)
            record = imported[id(f)]
            found = next((x for x in f[1:] if isinstance(x, Form) and x.head == "import" and len(x) == 3), None)
            try:
                steps.add("Prepare", P("Take in {0} from {1}: it is called {2} there", the_function(record["name"] or P("function number {0}", str(module.funcs.index(record)))), q(string(found[1])), q(string(found[2]))), (f.line, f.end))
            except (Stuck, TypeError):
                steps.unknown((f.line, f.end))
        else:
            module.field(f, steps)
    if left:
        reading.notice(P("This file has {0} functions. It is too large to explain in full: {1} of them, the last ones, are not explained.", str(total), str(left)))
    for x in others:
        at = (x.line, x.end) if isinstance(x, Form) else (x.line, x.line)
        if isinstance(x, Atom) and x in analyze_code.BLOCK_WORDS:
            continue
        steps.unknown(at)
    if steps.rows:
        reading.top(steps, False)
    words = {w for w in re.findall(r"(?<![\w$.\"])[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*", text[:200_000])}
    keywords = OPENERS | FIELDS | {"module", "end", "else", "then", "local", "param", "result", "mut", "offset", "item", "declare", "br", "br_if", "br_table", "call", "call_indirect",
                                   "return", "drop", "select", "nop", "unreachable"}
    return dict(words=sorted(w for w in words if "." in w or w in keywords))
