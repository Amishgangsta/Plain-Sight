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
"""LLVM IR: the readable form of what compilers such as Clang and Rust make on the way to machine code. The bundled parser
is older than the language (it fails on typed values of newer versions and on the old "load i32* %p"), so the text is read
here, one instruction at a time. Every instruction must be understood to its last sign; otherwise it is "Not explained"."""
import re
from decimal import Context, Decimal, localcontext
import struct
from analyze_code import Steps
from phrases import BINARY, P, Phrase, few, inside, listed, q, sentences

BEFORE_COMMENT = re.compile(r'(?:[^;"]+|"[^"]*")*')
TOKEN = re.compile(r'c?"[^"]*"|[%@$!#^](?:"[^"]*"|[-\w$.\\]+)?|\.\.\.|0x[KLMHR]?[0-9A-Fa-f]+|[usf]0x[0-9A-Fa-f]+|[+-](?:inf|[qs]?nan)\b|'
                   r'-?\d+\.\d*(?:[eE][-+]?\d+)?|-?\d+(?![\w$.])|[A-Za-z_$.][\w$.-]*|-?\d+|\S')
LABEL = re.compile(r'^([-\w$.]+|"[^"]*"):$')
OLD_LABEL = re.compile(r"^\s*;\s*<label>:(\d+)")
# A line that certainly begins something new: an unfinished bracket must not swallow it.
NEW = re.compile(r'(?:%[-\w$.]+\s*=|%"[^"]*"\s*=|(?:define|declare|attributes|target(?!\()|ret|br|store|call|switch|unreachable|resume)\b|[@$!^](?:[-\w$.]+|"[^"]*")\s*=|\}$|[-\w$.]+:$)')
# A label with its first instruction on the same line.
LABELLED = re.compile(r'((?:[-\w$.]+|"[^"]*"):)\s+((?:%(?:[-\w$.]+|"[^"]*")\s*=|(?:ret|br|store|call|tail call|switch|indirectbr|invoke|resume|fence|unreachable)\b).*)$')
WHOLE = r"\d+|u0x[0-9A-Fa-f]+"
CONTINUES = re.compile(r"(?:to label|unwind)\b")
HEAD_GOES_ON = re.compile(r'(?:personality|section|partition|comdat|align|gc|prefix|prologue|unnamed_addr|local_unnamed_addr)\b|[!#"](?![-\w$.]+\s*=)')

LINKAGE = set("private internal available_externally linkonce weak common appending extern_weak linkonce_odr weak_odr external".split())
SKIPPED = set("dso_local dso_preemptable default hidden protected dllimport dllexport unnamed_addr local_unnamed_addr externally_initialized".split())
CALLING = re.compile(r"(?:ccc|\w+cc|spir_func|spir_kernel|ptx_kernel|ptx_device|amdgpu_\w+|aarch64_\w+|arm_\w+|x86_(?!fp80|mmx|amx)\w+|avr_\w+|riscv_\w+)$")
PARAM_ATTRS = set("""zeroext signext noext inreg byval byref preallocated inalloca sret elementtype align noalias nocapture nofree nest returned
nonnull dereferenceable dereferenceable_or_null swiftself swiftasync swifterror immarg noundef nofpclass alignstack allocalign allocptr readnone
readonly writeonly writable initializes dead_on_unwind dead_on_return range captures""".split())
FUNCTION_ATTRS = set("""alwaysinline builtin cold convergent disable_sanitizer_instrumentation fn_ret_thunk_extern hot inlinehint jumptable memory
minsize naked nobuiltin nocallback nodivergencesource noduplicate nofree noimplicitfloat noinline nomerge nonlazybind noprofile skipprofile
noredzone noreturn norecurse willreturn nosync nounwind nosanitize_bounds nosanitize_coverage null_pointer_is_valid optdebug optforfuzzing
optnone optsize returns_twice safestack sanitize_address sanitize_thread sanitize_memory sanitize_hwaddress sanitize_memtag sanitize_realtime
sanitize_numerical_stability speculatable speculative_load_hardening ssp sspreq sspstrong strictfp uwtable nocf_check shadowcallstack
mustprogress vscale_range allockind allocsize denormal_fpenv presplitcoroutine coro_only_destroy_when_complete coro_elide_safe
hybrid_patchable flatten inaccessiblememonly inaccessiblemem_or_argmemonly argmemonly readnone readonly writeonly""".split())

FLOATS = {"half": P("a half-precision number"), "bfloat": P("a half-precision number of the bfloat kind"), "float": P("a number with decimals"),
          "double": P("a double-precision number"), "fp128": P("a quadruple-precision number"), "x86_fp80": P("an extended-precision number"),
          "ppc_fp128": P("a double-double number")}
OTHER_TYPES = {"void": P("nothing"), "label": P("a place in the code"), "token": P("a token"), "metadata": P("a note"), "x86_amx": P("a table of numbers in the processor"),
               "x86_mmx": P("a group of 64 bits"), "opaque": P("something not described here")}

# Notes that change what a result is when a promise is broken, and shortcuts allowed with numbers that have decimals.
FLAGS = {"nsw": "{0} (not valid if it does not fit as a signed number)", "nuw": "{0} (not valid if it does not fit as a number that is never negative)",
         "exact": "{0} (not valid if anything is left over)", "disjoint": "{0} (not valid if both have a one in the same place)",
         "nneg": "{0} (not valid if it is negative)", "samesign": "{0} (not valid if their signs differ)"}
FAST = {"fast": P("any shortcut that may change the last digits"), "nnan": P("assuming nothing is not-a-number"), "ninf": P("assuming nothing is infinite"),
        "nsz": P("ignoring the sign of zero"), "arcp": P("dividing by multiplying"), "contract": P("joining two steps into one"),
        "afn": P("rough versions of math functions"), "reassoc": P("changing the order of the work")}
ARITHMETIC = {"add": "+", "fadd": "+", "sub": "-", "fsub": "-", "mul": "*", "fmul": "*", "fdiv": "/", "sdiv": "/", "udiv": "/", "srem": "%", "urem": "%", "frem": "%",
              "shl": "<<", "lshr": ">>>", "ashr": ">>", "and": "&", "or": "|", "xor": "^"}
ICMP = {"eq": "==", "ne": "!=", "sgt": ">", "sge": ">=", "slt": "<", "sle": "<=", "ugt": ">", "uge": ">=", "ult": "<", "ule": "<="}
FCMP = {"oeq": "==", "ogt": ">", "oge": ">=", "olt": "<", "ole": "<=", "ueq": "==", "ugt": ">", "uge": ">=", "ult": "<", "ule": "<=", "une": "!="}
UNSIGNED = {">": "{0} is greater than {1}, counting both as never negative", ">=": "{0} is at least {1}, counting both as never negative",
            "<": "{0} is less than {1}, counting both as never negative", "<=": "{0} is at most {1}, counting both as never negative"}
CASTS = {"trunc": "{0} cut down to {1}", "zext": "{0} made wider to {1}, filling with zeros", "sext": "{0} made wider to {1}, keeping its sign",
         "fptrunc": "{0} rounded to fit {1}", "fpext": "{0} converted to {1} without losing anything", "fptoui": "{0} converted to {1}, dropping the part after the point, as never negative",
         "fptosi": "{0} converted to {1}, dropping the part after the point", "uitofp": "{0}, counted as never negative, converted to {1}",
         "sitofp": "{0} converted to {1}", "ptrtoint": "the address {0} as {1}", "ptrtoaddr": "the location part of the address {0} as {1}",
         "inttoptr": "{0} used as {1}", "bitcast": "the bits of {0}, read as {1}", "addrspacecast": "the address {0} turned into {1}"}
ORDERINGS = {"unordered": P("each value is read or written whole"), "monotonic": P("all threads see the changes to this place in one order"),
             "acquire": P("later uses of memory stay after it"), "release": P("earlier uses of memory stay before it"),
             "acq_rel": P("uses of memory stay on their own side of it"), "seq_cst": P("all threads agree on one order of such steps")}
RMW = {"xchg": "{1}", "add": "{0} plus {1}", "sub": "{0} minus {1}", "and": "the bits set in both {0} and {1}", "nand": "the bits set in both {0} and {1}, with every bit flipped",
       "or": "the bits set in {0} or {1}", "xor": "the bits set in only one of {0} and {1}", "max": "the larger of {0} and {1}", "min": "the smaller of {0} and {1}",
       "umax": "the larger of {0} and {1}, counting both as never negative", "umin": "the smaller of {0} and {1}, counting both as never negative",
       "fadd": "{0} plus {1}", "fsub": "{0} minus {1}", "fmax": "the larger of {0} and {1}", "fmin": "the smaller of {0} and {1}",
       "fmaximum": "the larger of {0} and {1} (not-a-number if either is)", "fminimum": "the smaller of {0} and {1} (not-a-number if either is)",
       "uinc_wrap": "{0} plus 1, or 0 once {0} has reached {1}", "udec_wrap": "{0} minus 1, or {1} if {0} is 0 or above {1}",
       "usub_cond": "{0} minus {1} if that is not below 0, otherwise {0}", "usub_sat": "{0} minus {1}, but never below 0"}
# Functions built into the compiler, as values: name (without "llvm." and the types) -> (number of values, wording).
INTRINSIC_VALUES = {
    "smax": (2, "the larger of {0} and {1}"), "smin": (2, "the smaller of {0} and {1}"),
    "umax": (2, "the larger of {0} and {1}, counting both as never negative"), "umin": (2, "the smaller of {0} and {1}, counting both as never negative"),
    "maxnum": (2, "the larger of {0} and {1}"), "minnum": (2, "the smaller of {0} and {1}"),
    "maximum": (2, "the larger of {0} and {1} (not-a-number if either is)"), "minimum": (2, "the smaller of {0} and {1} (not-a-number if either is)"),
    "sqrt": (1, "the square root of {0}"), "fabs": (1, "{0} without its sign"), "floor": (1, "{0} rounded down"), "ceil": (1, "{0} rounded up"),
    "round": (1, "{0} rounded"), "trunc": (1, "{0} without the part after the point"), "pow": (2, "{0} to the power of {1}"), "powi": (2, "{0} to the power of {1}"),
    "sin": (1, "the sine of {0}"), "cos": (1, "the cosine of {0}"), "tan": (1, "the tangent of {0}"), "exp": (1, "e to the power of {0}"), "exp2": (1, "2 to the power of {0}"),
    "log": (1, "the natural logarithm of {0}"), "log2": (1, "the base-2 logarithm of {0}"), "log10": (1, "the base-10 logarithm of {0}"),
    "copysign": (2, "{0} with the sign of {1}"), "fma": (3, "{0} times {1} plus {2}"), "fmuladd": (3, "{0} times {1} plus {2}"),
    "ctpop": (1, "how many bits are set in {0}"), "bswap": (1, "{0} with the order of its bytes reversed"), "bitreverse": (1, "{0} with the order of its bits reversed"),
}
OVERFLOW = {"sadd": ("{0} plus {1}", "signed"), "uadd": ("{0} plus {1}", "unsigned"), "ssub": ("{0} minus {1}", "signed"),
            "usub": ("{0} minus {1}", "unsigned"), "smul": ("{0} times {1}", "signed"), "umul": ("{0} times {1}", "unsigned")}


class Stuck(Exception):
    pass


class Words:
    """The signs of one statement, read from left to right."""

    def __init__(self, tokens, lines):
        self.t, self.lines, self.i = tokens, lines, 0

    def peek(self, ahead=0):
        return self.t[self.i + ahead] if self.i + ahead < len(self.t) else ""

    def next(self):
        if self.i >= len(self.t):
            raise Stuck("ends early")
        self.i += 1
        return self.t[self.i - 1]

    def eat(self, *words):
        if self.peek() in words:
            return self.next()
        return None

    def need(self, *words):
        for w in words:
            if self.next() != w:
                raise Stuck(f"expected {w}")

    def match(self, pattern):
        w = self.next()
        if not re.fullmatch(pattern, w):
            raise Stuck(w)
        return w

    def end(self):
        if self.i < len(self.t):
            raise Stuck("left over: " + self.peek())

    def skip_group(self):
        """Over a bracketed group, whatever is in it."""
        opening = self.next()
        closing = {"(": ")", "[": "]", "{": "}", "<": ">"}.get(opening)
        if not closing:
            raise Stuck(opening)
        depth = 1
        while depth:
            w = self.next()
            depth += 1 if w == opening else -1 if w == closing else 0


class Type:
    __slots__ = ("kind", "words", "of", "short", "packed")

    def __init__(self, kind, words, of=None, short=""):
        self.kind, self.words, self.of, self.short = kind, words, of, short


class Statement:
    __slots__ = ("first", "last", "text", "tokens", "lines", "label")

    def __init__(self, first, text, label=None):
        self.first = self.last = first
        self.text, self.label = text, label
        self.tokens, self.lines = TOKEN.findall(text), None


def bare(name):
    """A name without its "@" or "%" and its quotation marks."""
    name = name[1:] if name[:1] in "%@" else name
    return name[1:-1] if len(name) > 1 and name[0] == '"' == name[-1] else name


def decoded(text):
    """The bytes of c"…" as text, and whether a zero byte ends it."""
    raw = re.sub(rb"\\([0-9A-Fa-f]{2}|\\)", lambda m: b"\\" if m[1] == b"\\" else bytes([int(m[1], 16)]), text[2:-1].encode())
    ended = raw.endswith(b"\0")
    if ended:
        raw = raw[:-1]
    shown = raw.decode("utf-8", "replace")
    return "".join(c if c.isprintable() or c in "\n\t\r" else f"\\x{ord(c):02x}" for c in shown), ended


def wide(text):
    """A number of 80, 128 or 16 bits, with as many digits as it takes to tell it from every other one of its kind."""
    kind, digits = text[2], text[3:]
    if kind == "L":  # the lower half is written first
        digits = digits[16:] + digits[:16]
    bits, value = len(digits) * 4, int(digits, 16)
    whole, most = {"K": (63, 21), "L": (112, 36), "H": (10, 5)}[kind]
    size = bits - 1 - (64 if kind == "K" else whole)  # how many bits the exponent has
    top = (1 << size) - 1
    power, rest = value >> bits - 1 - size & top, value & (1 << (64 if kind == "K" else whole)) - 1
    if power == top or kind == "K" and bool(rest >> 63) != bool(power):  # infinity, no number, or a form no computer makes
        return text
    if kind != "K" and power:
        rest |= 1 << whole
    shift = max(power, 1) - (top >> 1) - whole
    with localcontext(Context(prec=most, Emin=-999999, Emax=999999)) as exact:
        said = Decimal(rest) * (Decimal(2) ** shift) if rest and shift >= 0 else Decimal(0)
        if rest and shift < 0:
            exact.prec = 20000
            said = Decimal(rest) / (Decimal(2) ** -shift) if shift > -400 else None
            if said is None:
                exact.prec = most + 40
                said = Decimal(rest) / (Decimal(2) ** -shift)
            exact.prec = most
            said = +said
        said = said.normalize()
    shown = format(said, "f") if -7 < said.adjusted() < 21 else str(said).replace("E", "e")
    shown = shown if "." in shown or "e" in shown else shown + ".0"
    return P("{0} ({1} bits)", ("-" if value >> bits - 1 else "") + shown, str(bits))


def number(text):
    """A number as a person would write it; unusual forms stay as they stand."""
    if re.fullmatch(r"[us]0x[0-9A-Fa-f]+", text):
        value = int(text[3:], 16)
        if text[0] == "s" and value:  # the highest bit that is set is the sign: "s0x0001" is -1
            value -= 1 << value.bit_length()
        return str(value)
    if re.fullmatch(r"-?\d+\.\d*(?:[eE][-+]?\d+)?", text):
        value = float(text)
    elif re.fullmatch(r"0x[0-9A-Fa-f]{16}", text):
        value = struct.unpack(">d", bytes.fromhex(text[2:]))[0]
    elif re.fullmatch(r"0xK[0-9A-Fa-f]{20}|0xL[0-9A-Fa-f]{32}|0xH[0-9A-Fa-f]{4}", text):
        return wide(text)
    else:
        return text
    return repr(value) if value == value and abs(value) != float("inf") else text


class Module:
    def __init__(self, reading):
        self.r = reading
        self.statements = self.read()
        self.defined, self.declared, self.texts, self.variables = set(), set(), {}, {}
        self.collect()
        self.calls, self.depth, self.text_used = [], 0, None

    # ---- Lines ----
    def read(self):
        """Lines into statements: brackets left open and "to label … unwind label …" join the lines that follow."""
        lines = []
        for n, raw in enumerate(self.r.code, 1):
            old = OLD_LABEL.match(raw)
            if old:
                lines.append((n, "", old[1]))
                continue
            found = BEFORE_COMMENT.match(raw).end()
            if found < len(raw) and raw[found] != ";":
                found = len(raw)
                self.r.trouble.append(n)
            text = raw[:found].strip()
            split = LABELLED.match(text)
            if split:
                lines.append((n, split[1], None))
                text = split[2]
            if text:
                lines.append((n, text, None))
        self.r.pieces = [(n, n, text) for n, text, label in lines if not label]
        out, i = [], 0
        while i < len(lines):
            n, text, label = lines[i]
            s = Statement(n, text, label)
            i += 1
            if label:
                out.append(s)
                continue
            s.lines = [n] * len(s.tokens)
            depth = self.open(s.tokens)
            define = s.tokens[0] == "define"
            while i < len(lines) and i < 100_000:
                m, more, mark = lines[i]
                unfinished = depth > 0 and not (define and depth == 1 and s.tokens[-1] == "{")
                # The head of a definition goes on with its notes until the "{" that opens the body.
                if define and not unfinished and s.tokens[-1] != "{" and (more.endswith("{") or HEAD_GOES_ON.match(more)):
                    unfinished = True
                # A list that goes on after a comma, and the "}" of a type or a list written over several lines.
                goes_on = s.tokens[-1] in (",", "shufflevector") or more == "}" and depth > 0 and (s.tokens[0][:1] == "@" or s.tokens[1:3] == ["=", "type"])
                if mark or not (goes_on and not NEW.match(more) or more == "}" and goes_on or unfinished and not NEW.match(more) or CONTINUES.match(more) and s.tokens[0] != "define"):
                    break
                tokens = TOKEN.findall(more)
                s.tokens += tokens
                s.lines += [m] * len(tokens)
                s.text += " " + more if len(s.text) < 600 else ""
                s.last = m
                depth += self.open(tokens)
                i += 1
            out.append(s)
        return out

    @staticmethod
    def open(tokens):
        return sum(t in ("(", "[", "{", "<") for t in tokens) - sum(t in (")", "]", "}", ">") for t in tokens)

    def collect(self):
        """What a sentence needs from elsewhere in the file: functions, fixed texts and the source's names of variables."""
        for s in self.statements:
            t = s.tokens
            if not t:
                continue
            if t[0] in ("define", "declare"):
                name = next((x for i, x in enumerate(t) if x.startswith("@") and t[i + 1 : i + 2] == ["("]), None)
                if name:
                    (self.defined if t[0] == "define" else self.declared).add(bare(name))
            elif t[0].startswith("@") and "constant" in t[:12] and not {"weak", "linkonce", "weak_odr", "linkonce_odr", "extern_weak", "common", "available_externally"} & set(t[:8]):
                at = next((x for x in t if x.startswith('c"')), None)
                if at and t[-1] != "]" and t.index(at) == t.index("constant") + 6:
                    self.texts[t[0]] = at
            elif t[0].startswith("!") and "!DILocalVariable" in t:
                found = re.search(r'!DILocalVariable\(.*?\bname:\s*"([^"]*)"', s.text)
                if found:
                    self.variables[t[0]] = found[1]

    # ---- Types ----
    def type(self, w):
        self.depth += 1
        if self.depth > 40:
            raise Stuck("nested too deeply")
        t = w.next()
        if re.fullmatch(r"i[1-9]\d{0,6}", t):
            kind = Type("int", P("a true-or-false value") if t == "i1" else P("a whole number of {0} bits", t[1:]), short=t)
        elif re.fullmatch(r"b[1-9]\d{0,6}", t):  # the byte type: memory as it is, before it is read as a number or an address
            kind = Type("byte", P("{0} bits of raw memory data", t[1:]), short=t)
        elif t in FLOATS:
            kind = Type("float", FLOATS[t], short=t)
        elif t == "ptr":
            kind = Type("ptr", P("an address"), short=t)
        elif t in OTHER_TYPES:
            kind = Type(t, OTHER_TYPES[t], short=t)
        elif t == "target":
            w.need("(")
            name = w.match(r'"[^"]*"')[1:-1]
            w.i -= 2
            w.skip_group()
            kind = Type("target", P("a value of the target’s own type {0}", q(name)), short=name)
        elif t.startswith("%") and len(t) > 1:
            kind = Type("named", P("a record of the type {0}", t), short=t)
        elif t == "[" or t == "<" and w.peek() != "{":
            scalable = t == "<" and bool(w.eat("vscale"))
            if scalable:
                w.need("x")
            count = number(w.match(WHOLE))
            w.need("x")
            of = self.type(w)
            w.need("]" if t == "[" else ">")
            words = "a list of {0} values, each {1}" if t == "[" else "a group of values, {0} times a size the machine chooses, each {1}" if scalable else "a group of {0} values, each {1}"
            said = P(words, count, of.words)
            if count == "1" and not scalable:
                said = P("a list of one value, {0}" if t == "[" else "a group of one value, {0}", of.words)
            kind = Type("array" if t == "[" else "vector", said, of, f"[{count} x {of.short}]" if t == "[" else f"<{count} x {of.short}>")
        elif t in ("{", "<"):
            if t == "<":
                w.need("{")
            members = []
            while not w.eat("}"):
                if members:
                    w.need(",")
                members.append(self.type(w))
            packed = t == "<"
            if packed:
                w.need(">")
            words = P("a record of {0}", few([m.words for m in members])) if members else P("an empty record")
            if packed and members:
                words = P("{0}, with no gaps between its fields", words)
            kind = Type("struct", words, members, "{ " + ", ".join(m.short for m in members) + " }")
            kind.packed = packed
        else:
            raise Stuck(t)
        while True:
            if w.peek() == "*":
                w.next()
                kind = Type("pointer", P("the address of {0}", kind.words), kind, kind.short + "*")
            elif w.peek() == "addrspace":
                w.next()
                w.need("(")
                space = w.next()
                w.need(")")
                if w.eat("*"):
                    kind = Type("pointer", P("the address of {0} in memory area {1}", kind.words, space), kind, kind.short + "*")
                elif kind.short == "ptr":
                    kind = Type("ptr", P("an address in memory area {0}", space), short="ptr")
                else:
                    raise Stuck("addrspace")
            elif w.peek() == "(" and kind.kind != "func":
                w.next()
                while not w.eat(")"):
                    if not w.eat("..."):
                        self.type(w)
                        self.attributes(w)
                    if not w.eat(",") and w.peek() != ")":
                        raise Stuck("function type")
                kind = Type("func", P("a function"), kind, kind.short + " (…)")
            else:
                self.depth -= 1
                return kind

    def attributes(self, w):
        """Notes on a value that is handed over. Returns those that change what the reader should understand."""
        found = []
        while True:
            t = w.peek()
            if t.startswith('"'):
                w.next()
                if w.eat("="):
                    w.match(r'"[^"]*"')
            elif t in PARAM_ATTRS:
                w.next()
                found.append(t)
                if t in ("align", "alignstack") and re.fullmatch(WHOLE, w.peek()):
                    w.next()
                elif w.peek() == "(":
                    w.skip_group()
            else:
                return found

    # ---- Values ----
    def value(self, w, kind=None):
        """One value in words. A value made of other values is put in brackets."""
        self.depth += 1
        if self.depth > 40:
            raise Stuck("nested too deeply")
        found = self.plain_value(w, kind)
        self.depth -= 1
        return found

    def plain_value(self, w, kind):
        t = w.next()
        if len(t) > 1 and t[0] == "%":
            return t
        if len(t) > 1 and t[0] == "@":
            if t in self.texts:
                text, _ = decoded(self.texts[t])
                return P("{0} (the text {1})", t, q(text))
            return t
        if re.fullmatch(r"-?\d+|-?\d+\.\d*(?:[eE][-+]?\d+)?|0x[KLMHR]?[0-9A-Fa-f]+|[usf]0x[0-9A-Fa-f]+", t):
            return number(t)
        if t in ("true", "false"):
            return P(t)
        if t in ("+inf", "-inf"):
            return P("infinity") if t == "+inf" else P("minus infinity")
        if t.endswith(("nan",)) and t[0] in "+-":
            if w.peek() == "(":
                w.skip_group()
            return P("not-a-number")
        simple = {"null": "nothing (null)", "none": "no value (none)", "undef": "an unspecified value (undef)", "poison": "an invalid value (poison)",
                  "zeroinitializer": "all zeros"}
        if t in simple:
            return P(simple[t])
        if t.startswith('c"'):
            text, ended = decoded(t)
            return P("{0}, ended by a zero byte", P("the text {0}", q(text))) if ended else P("the text {0}", q(text))
        if t in ("[", "{", "<"):
            packed = t == "<" and bool(w.eat("{"))
            closing = {"[": "]", "{": "}", "<": "}" if packed else ">"}[t]
            items = []
            while not w.eat(closing):
                if items:
                    w.need(",")
                items.append(self.typed(w)[1])
            if packed:
                w.need(">")
            words = "the list {0}" if t == "[" else "the group {0}" if t == "<" and not packed else "the record {0}"
            return P("({0})", P(words, few(items))) if items else P("an empty list") if t == "[" else P("an empty record")
        if t == "splat":
            w.need("(")
            value = self.typed(w)[1]
            w.need(")")
            return P("{0} in every place", value)
        if t == "blockaddress":
            w.need("(")
            function = w.match(r"@.+")
            w.need(",")
            block = w.match(r"%.+")
            w.need(")")
            return P("({0})", P("the address of the part {0} in {1}", bare(block), bare(function)))
        if t in ("dso_local_equivalent", "no_cfi"):
            return self.value(w)
        if t.startswith("!"):
            return self.note_value(w, t)
        if t == "getelementptr":
            words = self.operation(w, t, True)
            return words if self.text_used and words.key == "{0} (the text {1})" else P("({0})", words)
        if t in ARITHMETIC or t in CASTS or t in ( "icmp", "fcmp", "extractelement", "insertelement", "shufflevector", "select"):
            return P("({0})", self.operation(w, t, True))
        raise Stuck(t)

    def note_value(self, w, t):
        if t == "!" and w.peek() == "{":
            w.skip_group()
            return P("a note")
        if w.peek() == "(":
            w.skip_group()
        return P("note {0}", t)

    def typed(self, w):
        kind = self.type(w)
        self.attributes(w)
        return kind, self.value(w, kind)

    def pointer(self, w, first):
        """After "load" or "getelementptr": the newer "TYPE, ptr P" and the older "TYPE* P". (what is there, address)"""
        if w.eat(","):
            kind = self.type(w)
            if kind.kind not in ("ptr", "pointer", "vector"):
                raise Stuck("not an address")
            return first, self.value(w, kind)
        if first.kind != "pointer" and not (first.kind == "vector" and first.of.kind == "pointer"):
            raise Stuck("not an address")
        return (first.of if first.kind == "pointer" else first.of.of), self.value(w, first)

    # ---- Operations that give a value ----
    def flags(self, w, allowed):
        found = []
        while w.peek() in allowed:
            found.append(w.next())
        return found

    @staticmethod
    def noted(value, flags):
        if "nsw" in flags and "nuw" in flags:
            value = P("{0} (not valid if it does not fit, signed or not)", value)
            flags = [f for f in flags if f not in ("nsw", "nuw")]
        for f in flags:
            if f in FLAGS:
                value = P(FLAGS[f], value)
        fast = [FAST[f] for f in flags if f in FAST]
        return P("{0} (allowing: {1})", value, listed(fast)) if fast else value

    def operation(self, w, op, constant=False):
        """What an operation gives, in words. A constant has its values in brackets."""
        flags = self.flags(w, set(FLAGS) | set(FAST) | {"inbounds", "nusw"})
        if op == "getelementptr":
            return self.address(w, flags, constant)
        pred = w.next() if op in ("icmp", "fcmp") else None
        if constant:
            w.need("(")
        if op in CASTS:
            kind, value = self.typed(w)
            w.need("to")
            to = self.type(w)
            words = self.noted(P(CASTS[op], value, to.words), flags)
        elif op in ARITHMETIC or op == "fneg":
            kind = self.type(w)
            a = self.value(w, kind)
            if op == "fneg":
                words = self.noted(P("negative {0}", a), flags)
            else:
                w.need(",")
                if constant:
                    self.type(w)
                words = self.noted(self.sum(op, kind, a, self.value(w, kind)), flags)
        elif op in ("icmp", "fcmp"):
            kind = self.type(w)
            a = self.value(w, kind)
            w.need(",")
            if constant:
                self.type(w)
            b = self.value(w, kind)
            words = P("whether {0}", self.compared(op, pred, a, b, flags))
        elif op == "select":
            test = self.typed(w)[1]
            w.need(",")
            a = self.typed(w)[1]
            w.need(",")
            b = self.typed(w)[1]
            words = self.noted(P("{0} if {1}, otherwise {2}", a, P("{0} is true", test), b), flags)
        elif op == "extractelement":
            a = self.typed(w)[1]
            w.need(",")
            words = P("the entry at {0} in {1}", self.typed(w)[1], a)
        elif op == "insertelement":
            a = self.typed(w)[1]
            w.need(",")
            value = self.typed(w)[1]
            w.need(",")
            words = P("a copy of {0} with the entry at {1} set to {2}", a, self.typed(w)[1], value)
        else:
            words = self.shuffle(w)
        if constant:
            w.need(")")
        return words

    def sum(self, op, kind, a, b):
        single = kind.short == "i1"
        if op == "xor" and b in ("true", "-1"):
            return P("not ({0})", a) if single else P("{0} with every bit flipped", a)
        if op == "sub" and a == "0":
            return P("negative {0}", b)
        sign = ARITHMETIC[op]
        if single and op in ("and", "or"):
            return P(BINARY[op], a, b)
        if op == "or":
            return P("the bits set in {0} or {1}", a, b)
        words = P(BINARY[sign], a, b)
        if op in ("sdiv", "udiv"):
            words = P("{0}, dropping the remainder", words)
        if op in ("udiv", "urem"):
            words = P("{0}, counting both as never negative", words)
        return words

    def compared(self, op, pred, a, b, flags):
        if op == "icmp":
            if pred not in ICMP:
                raise Stuck(pred)
            sign = ICMP[pred]
            words = P(UNSIGNED[sign] if pred[0] == "u" else BINARY[sign], a, b)
        elif pred in ("true", "false"):
            words = P(pred)
        elif pred == "ord":
            words = P("both {0} and {1} are numbers", a, b)
        elif pred == "uno":
            words = P("{0} or {1} is not a number", a, b)
        elif pred == "one":
            words = P("{0} and {1} are numbers that differ", a, b)
        elif pred in FCMP:
            words = P(BINARY[FCMP[pred]], a, b)
            if pred[0] == "u":
                words = P("{0}, or either is not a number", words)
        else:
            raise Stuck(pred)
        return self.noted(words, flags)

    def address(self, w, flags, constant):
        """getelementptr works out an address from a start and positions; it reads nothing."""
        if constant:
            w.need("(")
        source = self.type(w)
        source, start = self.pointer(w, source)
        named = w.t[w.i - 1]
        steps = []
        while w.peek() == "," and not w.peek(1).startswith("!"):
            w.next()
            w.eat("inrange")
            kind = self.type(w)
            steps.append(self.value(w, kind))
        if constant:
            w.need(")")
            if named in self.texts and all(step == "0" for step in steps):  # older files: the address of a fixed text's first byte
                self.text_used = named
                return P("{0} (the text {1})", named, q(decoded(self.texts[named])[0]))
        if not steps or len(steps) == 1 and steps[0] == "0":
            words = P("the same address as {0}", start)
        elif len(steps) == 1 and steps[0] == "1":
            words = P("the address one byte after {0}", start) if source.short == "i8" else P("the address one place after {0}, each place the size of {1}", start, source.words)
        elif len(steps) == 1:
            words = P("the address {0} bytes after {1}", steps[0], start) if source.short == "i8" else P("the address {0} places after {1}, each place the size of {2}", steps[0], start, source.words)
        else:
            here = P("what is at {0} ({1})", start, source.short if source.kind == "named" else source.words)
            if steps[0] != "0":
                here = P("item {0} counted from {1}", steps[0], here)
            kind = source
            for step in steps[1:]:
                kind = self.types.get(kind.short, kind) if kind and kind.kind == "named" else kind
                if kind and kind.kind == "struct":
                    if not str(step).isdigit() or int(step) >= len(kind.of):
                        raise Stuck("no such field")
                    here, kind = P("field {0} of {1}", step, here), kind.of[int(step)]
                elif kind and kind.kind in ("array", "vector"):
                    here, kind = P("item {0} of {1}", step, here), kind.of
                else:  # a named record described elsewhere: field or item, the number says which
                    here, kind = P("part {0} of {1}", step, here), None
            words = P("the address of {0}", here)
        if "inbounds" in flags:
            words = P("{0} (not valid if it leaves the block of memory it starts in)", words)
        if "nuw" in flags:
            words = P("{0} (not valid if the address wraps around)", words)
        if "nusw" in flags and "inbounds" not in flags:
            words = P("{0} (not valid if a signed position makes the address wrap around)", words)
        return words

    def shuffle(self, w):
        """A new group picked from the entries of two groups."""
        kind, a = self.typed(w)
        w.need(",")
        b = self.typed(w)[1]
        w.need(",")
        mask = self.type(w)
        if mask.kind != "vector":
            raise Stuck("mask")
        both = P("{0} followed by {1}", a, b) if str(b) not in ("an invalid value (poison)", "an unspecified value (undef)") else a
        if w.eat("zeroinitializer"):
            return P("a new group that repeats the first entry of {0}", a)
        if w.peek() in ("undef", "poison"):
            w.next()
            return P("a new group of entries that may be anything")
        w.need("<")
        picked = []
        while not w.eat(">"):
            if picked:
                w.need(",")
            self.type(w)
            picked.append(w.match(r"\d+|undef|poison"))
        shown = [p if p.isdigit() else P("any") for p in picked]
        return P("a new group made of the entries at positions {0} of {1}", few(shown, 16), both)

    # ---- Instructions ----
    def tail(self, w):
        """What may follow an instruction: its alignment and notes for the compiler."""
        while w.peek():
            if w.peek() == "," and (w.peek(1) == "align" or w.peek(1).startswith("!")):
                w.next()
                t = w.next()
                if t == "align":
                    w.match(WHOLE)
                else:
                    u = w.next()
                    if not u.startswith("!"):
                        raise Stuck(u)
                    if w.peek() in ("(", "{"):
                        w.skip_group()
            elif re.fullmatch(r"#\d+", w.peek()):
                w.next()
            else:
                raise Stuck(w.peek())

    def block(self, w):
        w.need("label")
        return bare(w.match(r"%.+"))

    def jump(self, name):
        return P("Go back to the part called {0}" if name in self.passed else "Continue at the part called {0}", name)

    def ordering(self, w):
        scope = None
        if w.eat("syncscope"):
            w.need("(")
            scope = w.match(r'"[^"]*"')[1:-1]
            w.need(")")
        t = w.next()
        if t not in ORDERINGS:
            raise Stuck(t)
        return ORDERINGS[t], scope

    def scoped(self, words, scope):
        return P("{0} (only towards the threads in the scope {1})", words, q(scope)) if scope is not None else words

    @staticmethod
    def put(result, value):
        return ("Action", P("Set {0} to {1}", result, value)) if result else ("Action", P("Work out {0}", value))

    def instruction(self, w, result):
        """(tag, sentence) of one instruction; Stuck when it is not one or is written wrongly."""
        op = w.next()
        tail = op if op in ("tail", "musttail", "notail") else None
        if tail:
            op = w.next()
            if op != "call":
                raise Stuck(op)
        if op in ("call", "invoke", "callbr"):
            return self.call(w, op, result, tail)
        if op in ARITHMETIC or op in CASTS or op in ("fneg", "icmp", "fcmp", "select", "getelementptr", "extractelement", "insertelement", "shufflevector"):
            found = self.put(result, self.operation(w, op))
        elif op == "load":
            found = self.load(w, result)
        elif op == "store":
            found = self.store(w)
        elif op == "alloca":
            flags = self.flags(w, ("inalloca", "swifterror"))
            kind = self.type(w)
            count = None
            if w.peek() == "," and w.peek(1) not in ("align", "addrspace") and not w.peek(1).startswith("!"):
                w.next()
                count = self.typed(w)[1]
            if w.peek() == "," and w.peek(1) == "align":
                w.i += 2
                w.match(WHOLE)
            if w.peek() == "," and w.peek(1) == "addrspace":
                w.i += 2
                w.skip_group()
            room = P("new room for {0} values, each {1}", count, kind.words) if count and count != "1" else P("new room for {0}", kind.words)
            if flags:
                room = P("{0}, marked {1}", room, " ".join(flags))
            found = self.put(result, P("the address of {0}", room))
        elif op == "phi":
            flags = self.flags(w, set(FAST))
            kind = self.type(w)
            choices = []
            while True:
                w.need("[")
                value = self.value(w, kind)
                w.need(",")
                block = w.match(r"%.+")
                w.need("]")
                choices.append(P("{0} if it came from {1}", value, bare(block)))
                if w.peek() == "," and w.peek(1) == "[":
                    w.next()
                    continue
                break
            found = self.put(result, self.noted(P("a value that depends on where the program came from: {0}", few(choices, 8)), flags))
        elif op == "freeze":
            found = self.put(result, P("{0}, or some fixed value if it is not valid", self.typed(w)[1]))
        elif op == "va_arg":
            where = self.typed(w)[1]
            w.need(",")
            found = self.put(result, P("the next extra value from the list {0}, read as {1}", where, self.type(w).words))
        elif op in ("extractvalue", "insertvalue"):
            found = self.field(w, op, result)
        elif op == "ret":
            if w.eat("void"):
                found = "Return", P("Leave this function")
            else:
                found = "Return", P("Return {0}", self.typed(w)[1])
        elif op == "br":
            if w.peek() == "label":
                found = "Exit", self.jump(self.block(w))
            else:
                kind = self.type(w)
                test = self.value(w, kind)
                w.need(",")
                yes = self.block(w)
                w.need(",")
                no = self.block(w)
                words = {"true": test, "false": test}.get(str(test)) or P("{0} is true", test)
                found = "Check", P("If {0}: {1}. Otherwise: {2}", words, inside(self.jump(yes)), inside(self.jump(no)))
        elif op == "indirectbr":
            where = self.typed(w)[1]
            w.need(",", "[")
            blocks = []
            while not w.eat("]"):
                if blocks:
                    w.need(",")
                blocks.append(self.block(w))
            found = "Exit", P("Continue at the address held in {0}, which is one of the parts: {1}", where, few(blocks, 12))
        elif op == "unreachable":
            found = "Exit", P("The program never gets here (if it did, anything could happen)")
        elif op == "resume":
            found = "Exit", P("Pass the error {0} on up to the caller", self.typed(w)[1])
        elif op == "landingpad":
            self.type(w)
            found = self.put(result, P("the error that was caught"))
            clauses = []
            while w.peek() in ("catch", "cleanup", "filter"):
                clauses.append(self.clause(w))
            if clauses:
                found = "Action", sentences(found[1], *clauses)
        elif op in ("catch", "cleanup", "filter") and not result:
            w.i -= 1
            found = "Check", self.clause(w)
        elif op == "catchswitch":
            w.need("within")
            w.next()
            w.need("[")
            blocks = []
            while not w.eat("]"):
                if blocks:
                    w.need(",")
                blocks.append(self.block(w))
            after = self.unwind(w)
            found = "Branch", P("Choose the handler for the error among the parts {0}. If none takes it, {1}", few(blocks, 8), after)
        elif op in ("catchpad", "cleanuppad"):
            w.need("within")
            w.next()
            w.need("[")
            given = []
            while not w.eat("]"):
                if given:
                    w.need(",")
                given.append(self.typed(w)[1])
            words = P("Begin handling an error here" if op == "catchpad" else "Begin the tidying up that is done when an error passes")
            if given:
                words = P("{0}, described by {1}", words, few(given))
            if result:
                words = P("{0}. It is known as {1}", words, result)
            found = "Check", words
        elif op == "catchret":
            w.need("from")
            w.next()
            w.need("to")
            found = "Exit", P("The error is dealt with. {0}", self.jump(self.block(w)))
        elif op == "cleanupret":
            w.need("from")
            w.next()
            found = "Exit", P("The tidying up is done. Now {0}", self.unwind(w))
        elif op == "fence":
            order, scope = self.ordering(w)
            found = "Action", self.scoped(P("Order the uses of memory around this point for other threads: {0}", order), scope)
        elif op == "cmpxchg":
            found = self.exchange(w, result)
        elif op == "atomicrmw":
            found = self.change(w, result)
        else:
            raise Stuck(op)
        self.tail(w)
        return found

    def unwind(self, w):
        w.need("unwind")
        if w.eat("to"):
            w.need("caller")
            return P("pass the error on to the caller")
        return P("continue with the error at the part called {0}", self.block(w))

    def clause(self, w):
        op = w.next()
        if op == "cleanup":
            return P("Errors of every kind stop here too, for tidying up")
        if op == "catch":
            value = self.typed(w)[1]
            return P("This catches every error") if str(value) == "nothing (null)" else P("This catches errors of the kind {0}", value)
        kind = self.type(w)
        return P("An error that is not one of {0} stops here", self.value(w, kind))

    def load(self, w, result):
        atomic, volatile = self.flags_of(w)
        first = self.type(w)
        kind, place = self.pointer(w, first)
        value = P("the value stored at {0}, read as {1}", place, kind.words)
        if atomic:
            order, scope = self.ordering(w)
            value = self.scoped(P("{0}, in one step that other threads cannot split ({1})", value, order), scope)
        if volatile:
            value = P("{0}, really reading memory every time", value)
        return self.put(result, value)

    def store(self, w):
        atomic, volatile = self.flags_of(w)
        value = self.typed(w)
        w.need(",")
        place = self.typed(w)[1]
        words = P("Store {0} at {1}", value[1], place)
        if value[1].__class__ is str and value[1].lstrip("-")[:1].isdigit() and value[0].kind == "int":
            words = P("Store {0}, as {1}, at {2}", value[1], value[0].words, place)
        if atomic:
            order, scope = self.ordering(w)
            words = self.scoped(P("{0}, in one step that other threads cannot split ({1})", words, order), scope)
        if volatile:
            words = P("{0}, really writing memory every time", words)
        return "Action", words

    def flags_of(self, w):
        atomic = bool(w.eat("atomic"))
        return atomic, bool(w.eat("volatile"))

    def field(self, w, op, result):
        kind, value = self.typed(w)
        new = None
        if op == "insertvalue":
            w.need(",")
            new = self.typed(w)[1]
        positions = []
        while w.peek() == "," and w.peek(1).isdigit():
            w.next()
            positions.append(w.next())
        if not positions:
            raise Stuck("no position")
        here = None
        for position in positions:
            kind = self.types.get(kind.short, kind) if kind and kind.kind == "named" else kind
            words = "item {0} of {1}" if kind and kind.kind == "array" else "field {0} of {1}"
            here = P(words, position, here or (value if new is None else P("it")))
            if kind and kind.kind == "struct" and int(position) < len(kind.of):
                kind = kind.of[int(position)]
            else:
                kind = kind.of if kind and kind.kind == "array" else None
        return self.put(result, here if new is None else P("a copy of {0} with {1} set to {2}", value, here, new))

    def exchange(self, w, result):
        flags = self.flags(w, ("weak", "volatile"))
        place = self.typed(w)[1]
        w.need(",")
        expected = self.typed(w)[1]
        w.need(",")
        new = self.typed(w)[1]
        order, scope = self.ordering(w)
        self.ordering(w)
        words = P("In one step: if the value at {0} equals {1}, store {2} there", place, expected, new)
        if result:
            words = P("{0}. Set {1} to the old value and whether it was replaced", words, result)
        if "weak" in flags:
            words = P("{0}. It may fail even when the values are equal", words)
        if "volatile" in flags:
            words = P("{0}, really writing memory every time", words)
        return "Action", self.scoped(P("{0} ({1})", words, order), scope)

    def change(self, w, result):
        volatile = w.eat("volatile")
        how = w.next()
        if how not in RMW:
            raise Stuck(how)
        place = self.typed(w)[1]
        w.need(",")
        value = self.typed(w)[1]
        order, scope = self.ordering(w)
        old = P("the value at {0}", place)
        new = value if how == "xchg" else P(RMW[how], old, value)
        words = P("In one step, replace the value at {0} with {1}", place, new)
        if result:
            words = P("{0}. Set {1} to the old value", words, result)
        if volatile:
            words = P("{0}, really writing memory every time", words)
        return "Action", self.scoped(P("{0} ({1})", words, order), scope)

    # ---- Calls ----
    def call(self, w, op, result, tail):
        flags = self.flags(w, set(FAST))
        while CALLING.match(w.peek()) or w.peek() == "cc":
            if w.next() == "cc":
                w.match(WHOLE)
        self.attributes(w)
        if w.eat("addrspace"):
            w.skip_group()
        self.type(w)
        assembly, name, held = None, None, None
        if w.eat("asm"):
            self.flags(w, ("sideeffect", "alignstack", "inteldialect", "unwind"))
            assembly = w.match(r'"[^"]*"')[1:-1]
            w.need(",")
            w.match(r'"[^"]*"')
        elif w.peek().startswith("@") and len(w.peek()) > 1:
            name = bare(w.next())
        else:
            held = self.value(w)
        w.need("(")
        args, raw = [], []
        while not w.eat(")"):
            if args:
                w.need(",")
            if w.eat("..."):
                args.append(P("the further values handed to this function"))
                raw.append(None)
                continue
            if w.eat("metadata"):
                if w.peek().startswith("!"):
                    t = w.next()
                    raw.append(t)
                    args.append(self.note_value(w, t))
                else:
                    kind, value = self.typed(w)
                    raw.append(value)
                    args.append(value)
                continue
            kind = self.type(w)
            notes = self.attributes(w)
            self.text_used = None
            value = self.value(w, kind)
            raw.append(self.text_used or w.t[w.i - 1])
            if "byval" in notes:
                value = P("a copy of what is at {0}", value)
            if "sret" in notes:
                value = P("{0} (where the result is to be written)", value)
            args.append(value)
        while w.peek():
            t = w.peek()
            if re.fullmatch(r"#\d+", t) or t in FUNCTION_ATTRS:
                w.next()
                if w.peek() == "(":
                    w.skip_group()
            elif t.startswith('"'):
                w.next()
                if w.eat("="):
                    w.next()
            else:
                break
        bundles = []
        if w.eat("["):
            while not w.eat("]"):
                if bundles:
                    w.need(",")
                tag = w.match(r'"[^"]*"')[1:-1]
                w.need("(")
                inside = []
                while not w.eat(")"):
                    if inside:
                        w.need(",")
                    inside.append(self.typed(w)[1])
                bundles.append(P("{0} with {1}", q(tag), few(inside)) if inside else q(tag))
        jumps = None
        if op == "invoke":
            w.need("to")
            normal = self.block(w)
            w.need("unwind")
            jumps = P("If it returns normally, continue at the part called {0}. If it raises an error, continue at the part called {1}", normal, self.block(w))
        elif op == "callbr":
            w.need("to")
            normal = self.block(w)
            w.need("[")
            others = []
            while not w.eat("]"):
                if others:
                    w.need(",")
                others.append(self.block(w))
            jumps = P("Then continue at the part called {0}, or jump to one of: {1}", normal, few(others)) if others else self.jump(normal)
        self.tail(w)
        tag = "Action"
        given = few(args, 8)
        value = words = None
        if assembly is not None:
            text = q(assembly)
            words = P("Run the processor instructions written here, {0}, with {1}", text, given) if args else P("Run the processor instructions written here, {0}", text)
            if result:
                words = P("{0}, and set {1} to what it gives back", words, result)
        elif held is not None:
            value = P("the result of the function whose address is in {0}, given {1}", held, given) if args else P("the result of the function whose address is in {0}", held)
            words = P("Call the function whose address is in {0} with {1}", held, given) if args else P("Call the function whose address is in {0}", held)
        else:
            if name.startswith("llvm.") and name not in self.defined and op == "call":
                found = self.intrinsic(name, args, raw, result)
                if found:
                    words = self.noted(found[1], flags) if flags else found[1]
                    if tail == "musttail":
                        words = P("{0}, which must reuse this function’s space", words)
                    if bundles:
                        words = P("{0}, with the extra note {1}", words, few(bundles))
                    return found[0], words
            if name in self.defined:
                self.calls.append(dict(name=name, line=w.lines[0], usr=None, wanted=[name], args=len(args)))
            elif not args or raw:
                words = self.library(name, args, raw, result)
            if words is None:
                value = P("the result of calling {0} with {1}", name, given) if args else P("the result of calling {0}", name)
                words = P("Call {0} with {1}", name, given) if args else P("Call {0}", name)
        if result and value is not None:
            words = self.put(result, self.noted(value, flags))[1]
        elif flags:
            words = self.noted(words, flags)
        if tail == "tail":
            words = P("{0}, reusing this function’s space if it can", words)
        elif tail == "musttail":
            words = P("{0}, which must reuse this function’s space", words)
        elif tail == "notail":
            words = P("{0}, keeping this function’s space", words)
        if bundles:
            words = P("{0}, with the extra note {1}", words, few(bundles))
        if jumps is not None:
            words = sentences(words, jumps)
            tag = "Check"
        return tag, words

    def library(self, name, args, raw, result):
        """A few functions of the C library, when this file does not define them itself."""
        words = None
        text = self.texts.get(raw[0]) if raw else None
        if name == "printf" and text:
            shown = q(decoded(text)[0])
            words = P("Print {0}", P("{0} filled in with {1}", shown, few(args[1:], 8)) if len(args) > 1 else shown)
        elif name == "puts" and len(args) == 1:
            words = P("Print {0}", q(decoded(text)[0]) if text else P("the text at {0}", args[0]))
        elif name == "free" and len(args) == 1 and not result:
            return P("Give back the memory of {0}", args[0])
        elif name in ("malloc", "calloc") and len(args) == (1 if name == "malloc" else 2) and result:
            made = P("new memory, as many bytes as {0}", args[0]) if name == "malloc" else P("new memory for {0} entries, each as many bytes as {1}, all zero", *args)
            return P("Set {0} to {1}", result, made)
        elif name == "exit" and len(args) == 1:
            return P("Stop the program with the code {0}", args[0])
        elif name == "abort" and not args:
            return P("Stop the program at once")
        return P("{0}, and set {1} to what it gives back", words, result) if words is not None and result else words

    def intrinsic(self, name, args, raw, result):
        """(tag, sentence) for the functions built into the compiler that have a plain meaning; None for the others."""
        parts = name.split(".")[1:]
        base = parts[0]
        n = len(args)

        def value(v):
            return self.put(result, v) if result else None

        if base == "dbg" and len(parts) > 1 and parts[1] in ("declare", "value", "addr") and (n == 3 or n == 4 and args[1] == "0"):  # old files also give a position
            return "Prepare", self.debug(parts[1], raw[0], args[0], raw[-2])
        if base == "lifetime" and len(parts) > 1 and parts[1] in ("start", "end") and n in (1, 2):
            return "Prepare", P("From here on the room at {0} is in use" if parts[1] == "start" else "From here on the room at {0} is no longer needed", args[-1])
        if base in ("memcpy", "memmove") and n == 4:
            words = P("Copy {2} bytes from {1} to {0}", args[0], args[1], args[2])
            if base == "memmove":
                words = P("{0}, even if the two places overlap", words)
            if parts[1:2] == ["inline"]:
                words = P("{0}, without calling another function", words)
            if str(args[3]) == "true":
                words = P("{0}, really writing memory every time", words)
            return "Action", words
        if base == "memset" and n == 4:
            words = P("Fill {2} bytes of {0} with {1}", args[0], args[1], args[2])
            if str(args[3]) == "true":
                words = P("{0}, really writing memory every time", words)
            return "Action", words
        if base == "assume" and n == 1:
            return "Prepare", P("From here on the compiler may take it that {0}", P("{0} is true", args[0]))
        if base == "trap" and not n:
            return "Exit", P("Stop the program at once")
        if base == "debugtrap" and not n:
            return "Action", P("Stop here so that a debugging tool can look")
        if base == "va_start" and n in (1, 2):
            return "Action", P("Get the list {0} of further values ready", args[0])
        if base == "va_end" and n == 1:
            return "Action", P("Finish with the list {0} of further values", args[0])
        if base == "va_copy" and n == 2:
            return "Action", P("Copy the list of further values {1} into {0}", *args)
        if base == "stacksave" and not n and result:
            return value(P("the present top of the stack"))
        if base == "stackrestore" and n == 1:
            return "Action", P("Put the top of the stack back to {0}", args[0])
        if base == "expect" and n == 2 and result:
            return value(P("{0} (usually expected to be {1})", *args))
        if base == "abs" and n == 2:
            words = P("{0} without its sign", args[0])
            return value(P("{0} (not valid for the most negative number)", words) if str(args[1]) == "true" else words)
        if base in ("ctlz", "cttz") and n == 2:
            words = P("how many zero bits are above the highest set bit of {0}" if base == "ctlz" else "how many zero bits are below the lowest set bit of {0}", args[0])
            return value(P("{0} (not valid if it is 0)", words) if str(args[1]) == "true" else words)
        if base in ("fshl", "fshr") and n == 3:
            if args[0] == args[1]:
                return value(P("{0} with its bits turned left by {1}" if base == "fshl" else "{0} with its bits turned right by {1}", args[0], args[2]))
            joined = P("{0} followed by {1}", args[0], args[1])
            return value(P("the upper half of {0} after moving its bits left by {1}" if base == "fshl" else "the lower half of {0} after moving its bits right by {1}", joined, args[2]))
        if len(parts) > 2 and base in OVERFLOW and parts[1:3] == ["with", "overflow"] and n == 2:
            words, how = OVERFLOW[base]
            check = "the pair of {0} and whether it did not fit as a signed number" if how == "signed" else "the pair of {0} and whether it did not fit as a number that is never negative"
            return value(P(check, P(words, *args)))
        if len(parts) > 1 and parts[1] == "sat" and base in OVERFLOW and n == 2:
            words, how = OVERFLOW[base]
            limit = "{0}, stopping at the largest or smallest signed number" if how == "signed" else "{0}, stopping at the largest number or at 0"
            return value(P(limit, P(words, *args)))
        if base in INTRINSIC_VALUES and INTRINSIC_VALUES[base][0] == n and all(re.fullmatch(r"v\d+[a-z]+\d+|nxv\w+|[if]\d+|f80|bf16|ppcf128", p) for p in parts[1:]):
            return value(P(INTRINSIC_VALUES[base][1], *args))
        return None

    def debug(self, what, raw, value, variable):
        """A note that ties a value to a variable of the source the program was made from."""
        name = self.variables.get(variable)
        if what == "declare":
            words = "For finding errors: {0} holds the address of the variable {1}" if name else "For finding errors: {0} holds the address of a variable"
        else:
            words = "For finding errors: from here, {0} is the value of the variable {1}" if name else "For finding errors: from here, {0} is the value of a variable"
        return P(words, value, q(name)) if name else P(words, value)

    def record(self, w):
        """#dbg_value(…) and its relatives, the newer way to write the same notes."""
        what = w.next()[5:]
        w.need("(")
        if what == "label":
            w.match(r"!\d+")
            found = P("For finding errors: a label of the source stands here")
        else:
            if what not in ("value", "declare", "assign", "declare_value"):
                raise Stuck(what)
            if w.peek().startswith("!"):
                raw = w.next()
                value = self.note_value(w, raw)
            else:
                raw = w.peek(1)
                value = self.typed(w)[1]
            w.need(",")
            variable = w.match(r"!\d+")
            found = self.debug("declare" if what == "declare" else "value", raw, value, variable)
        depth = 1
        while depth:
            t = w.next()
            depth += 1 if t == "(" else -1 if t == ")" else 0
        w.end()
        return found

    # ---- Outside functions ----
    def collect_types(self):
        self.types = {}
        for s in self.statements:
            if s.tokens[:1] and s.tokens[0].startswith("%") and s.tokens[1:3] == ["=", "type"]:
                w = Words(s.tokens[3:], s.lines[3:])
                try:
                    self.depth = 0
                    if w.peek() != "opaque":
                        self.types[s.tokens[0]] = self.type(w)
                        w.end()
                except Stuck:
                    self.types.pop(s.tokens[0], None)

    def header(self, w):
        """A "define" or "declare" line: (name, parameters, what it gives back, notes)."""
        kind_of = w.next()
        notes, linkage = [], None
        while True:
            t = w.peek()
            if t.startswith("!"):
                w.next()
                w.next()
            elif t in LINKAGE:
                linkage = w.next()
            elif t in SKIPPED or CALLING.match(t):
                w.next()
                if t == "spir_kernel":
                    notes.append(P("It is a kernel: it is started from outside, on a device such as a graphics processor"))
            elif t == "cc":
                w.i += 2
            else:
                break
        self.attributes(w)
        if w.eat("addrspace"):
            w.skip_group()
        # The type, but not "(…)" after it: that would be read as a function type only if a name did not stand between.
        gives = self.type(w)
        name = bare(w.match(r"@.+"))
        w.need("(")
        params, numbered = [], 0
        while not w.eat(")"):
            if params:
                w.need(",")
            if w.eat("..."):
                params.append((None, None, P("any number of further values")))
                continue
            kind = self.type(w)
            marks = self.attributes(w)
            given = w.next() if w.peek().startswith("%") else None
            if given is None and kind_of == "define":
                given = f"%{numbered}"
                numbered += 1
            elif given and given[1:].isdigit():
                numbered = int(given[1:]) + 1
            words = kind.words
            if "byval" in marks:
                words = P("a copy made for this call, reached through {0}", words)
            if "sret" in marks:
                words = P("{0}: where the result is to be written", words)
            params.append((given, kind, words))
        while w.peek() and w.peek() != "{":
            t = w.next()
            if t in FUNCTION_ATTRS:
                if w.peek() == "(":
                    w.skip_group()
                if t == "noreturn":
                    notes.append(P("It never returns"))
            elif t.startswith('"'):
                if w.eat("="):
                    w.next()
            elif re.fullmatch(r"#\d+", t) or t in ("unnamed_addr", "local_unnamed_addr"):
                pass
            elif t in ("section", "partition", "gc"):
                w.match(r'"[^"]*"')
            elif t == "align":
                w.match(WHOLE)
            elif t == "addrspace":
                w.skip_group()
            elif t == "comdat":
                if w.peek() == "(":
                    w.skip_group()
            elif t == "personality":
                helper = self.typed(w)[1]
                notes.append(P("Errors are handled with the help of {0}", helper))
            elif t in ("prefix", "prologue"):
                self.typed(w)
                notes.append(P("Extra data is placed beside its code"))
            elif t.startswith("!") and w.peek().startswith("!"):
                value = w.next()
                if value == "!" or value.startswith("!DI"):  # not the "{" that opens the body
                    w.skip_group()
            else:
                raise Stuck(t)
        if kind_of == "define":
            w.need("{")
        w.end()
        if linkage in ("private", "internal"):
            notes.insert(0, P("Only code in this file can use it"))
        elif linkage in ("weak", "linkonce", "weak_odr", "linkonce_odr", "extern_weak"):
            notes.insert(0, P("Other files may hold it too, and one copy is used"))
        elif linkage == "available_externally":
            notes.insert(0, P("It is here only to help the compiler, and the real one is elsewhere"))
        return name, params, gives, notes

    def takes(self, params):
        if not params:
            return P("nothing")
        return few([P("{0} ({1})", name, words) if name else words for name, _, words in params], 8)

    def top(self, w, s):
        """(tag, sentence) of one line that stands outside every function."""
        t = w.peek()
        if t == "declare":
            name, params, gives, notes = self.header(w)
            words = "The function {0} is built into the compiler. It takes {1} and gives back {2}" if name.startswith("llvm.") else "The function {0} is defined elsewhere. It takes {1} and gives back {2}"
            about = P(words, name, self.takes(params), gives.words)
            return "Prepare", sentences(about, *notes)
        if t == "source_filename":
            w.next()
            w.need("=")
            name = w.match(r'"[^"]*"')[1:-1]
            w.end()
            return "Prepare", P("This was made from the source file {0}", q(name))
        if t == "target":
            w.next()
            what = w.match(r"datalayout|triple")
            w.need("=")
            value = w.match(r'"[^"]*"')[1:-1]
            w.end()
            if what == "triple":
                return "Prepare", P("It is meant for the system {0}", q(value))
            return "Prepare", P("A note for the compiler on how the target computer stores values")
        if t == "module":
            w.next()
            w.need("asm")
            value = w.match(r'"[^"]*"')[1:-1]
            w.end()
            return "Prepare", P("Processor instructions placed in the file as they are: {0}", q(value))
        if t.startswith("%") and w.peek(1) == "=" and w.peek(2) == "type":
            w.i += 3
            if w.eat("opaque"):
                w.end()
                return "Prepare", P("The type {0} is described elsewhere", t)
            kind = self.type(w)
            w.end()
            if kind.kind != "struct":
                return "Prepare", P("The name {0} stands for {1}", t, kind.words)
            self.r.type(bare(t), (s.first, s.last), [(str(i), m.short, (s.first, s.last)) for i, m in enumerate(kind.of)])
            if not kind.of:
                return "Prepare", P("The type {0} is an empty record", t)
            fields = [P("{0}: {1}", str(i), m.words) for i, m in enumerate(kind.of)]
            said = P("The type {0} is a record with these fields, numbered from 0: {1}", t, few(fields, 8))
            return "Prepare", P("{0}, with no gaps between its fields", said) if getattr(kind, "packed", False) else said
        if t.startswith("$"):
            w.next()
            w.need("=", "comdat")
            w.match(r"any|exactmatch|largest|nodeduplicate|noduplicates|samesize")
            w.end()
            return "Prepare", P("A note for joining files: the group {0} is kept or dropped as a whole", t[1:])
        if t.startswith("@") and w.peek(1) == "=":
            return "Prepare", self.variable(w)
        if t == "attributes":
            w.next()
            name = w.match(r"#\d+")
            w.need("=")
            if w.peek() != "{" or w.t[-1] != "}":
                raise Stuck("attributes")
            inside = w.t[w.i :]
            if self.open(inside):
                raise Stuck("brackets")
            words = P("A note for the compiler: the list of properties {0} for functions", name)
            return "Prepare", P("{0}. Functions with it never return", words) if "noreturn" in inside else words
        if t.startswith("!") and w.peek(1) == "=":
            w.next()
            w.next()
            w.eat("distinct")
            head = w.next()
            if not head.startswith("!") or head == "!" and w.peek() != "{" or head.startswith("!DI") and w.peek() != "(":
                raise Stuck(head)
            if w.peek() in ("{", "("):
                w.skip_group()
            elif not head.startswith('!"'):
                raise Stuck(head)
            w.end()
            return "Note", t
        if t in ("uselistorder", "uselistorder_bb"):
            return "Prepare", self.order(w)
        if t.startswith("^"):
            w.next()
            w.need("=")
            w.match(r"module|gv|typeid|typeidCompatibleVTable|flags|blockcount")
            w.need(":")
            if w.peek() == "(":
                w.skip_group()
            else:
                w.match(WHOLE)
            w.end()
            return "Prepare", P("A summary note for joining files, number {0}", t)
        raise Stuck(t)

    def order(self, w):
        w.next()
        if w.t[-1] != "}" or self.open(w.t) or len(w.t) < 4:
            raise Stuck("uselistorder")
        w.i = len(w.t)
        return P("A note for the compiler: the order in which it keeps track of where a value is used")

    def variable(self, w):
        """A global: a place in memory with a name, or another name for something."""
        name = w.next()
        w.next()
        linkage, constant, thread = None, None, False
        while True:
            t = w.peek()
            if t in LINKAGE:
                linkage = w.next()
            elif t in SKIPPED:
                w.next()
            elif t == "thread_local":
                w.next()
                thread = True
                if w.peek() == "(":
                    w.skip_group()
            elif t == "addrspace":
                w.next()
                w.skip_group()
            elif t in ("alias", "ifunc"):
                w.next()
                self.type(w)
                w.need(",")
                target = self.typed(w)[1]
                while w.eat(","):
                    w.need("partition")
                    w.match(r'"[^"]*"')
                w.end()
                return P("{0} is another name for {1}", name, target) if t == "alias" else P("{0} is a function chosen when the program starts, by {1}", name, target)
            elif t in ("global", "constant"):
                constant = w.next() == "constant"
                break
            else:
                raise Stuck(t)
        kind = self.type(w)
        value = None
        if w.peek() not in ("", ",") and not re.fullmatch(r"#\d+", w.peek()):
            value = self.value(w, kind)
        elif linkage not in ("external", "extern_weak"):
            raise Stuck("no value")
        while w.eat(","):
            t = w.next()
            if t in ("section", "partition"):
                w.match(r'"[^"]*"')
            elif t == "align":
                w.match(WHOLE)
            elif t == "comdat":
                if w.peek() == "(":
                    w.skip_group()
            elif t.startswith("!"):
                w.match(r"!\d+")
            elif t in ("no_sanitize_address", "no_sanitize_hwaddress", "sanitize_address_dyninit", "sanitize_memtag", "code_model"):
                if t == "code_model":
                    w.match(r'"[^"]*"')
            else:
                raise Stuck(t)
        while re.fullmatch(r"#\d+", w.peek()):
            w.next()
        w.end()
        if isinstance(value, Phrase) and value.key == "({0})":  # nothing stands after it that it could run into
            value = value.parts[0]
        if value is None:
            words = P("{0} is a fixed value defined elsewhere: {1}" if constant else "{0} is a place in memory defined elsewhere, for {1}", name, kind.words)
        elif constant:
            words = P("{0} is the address of a value that never changes: {1}", name, value)
        else:
            words = P("{0} is the address of a place in memory for {1}, starting as {2}", name, kind.words, value)
        notes = []
        if linkage in ("private", "internal"):
            notes.append(P("Only code in this file can use it"))
        elif linkage in ("weak", "linkonce", "weak_odr", "linkonce_odr", "common"):
            notes.append(P("Other files may hold it too, and one copy is used"))
        elif linkage == "appending":
            notes.append(P("The lists of this name from all files are joined into one"))
        if thread:
            notes.append(P("Each thread has its own copy"))
        return sentences(words, *notes)

    # ---- The file ----
    def step(self, steps, s):
        """One instruction, label or note inside a function."""
        place = (s.first, s.last)
        if s.label or len(s.tokens) == 2 and s.tokens[1] == ":" and LABEL.match(s.text):
            name = s.label or bare(s.tokens[0])
            self.passed.add(name)
            steps.add("Prepare", P("The part below is called {0}", name), place)
            return
        w = Words(s.tokens, s.lines)
        self.depth = 0
        try:
            if w.peek().startswith("#dbg_"):
                steps.add("Prepare", self.record(w), place)
                return
            if w.peek() in ("uselistorder", "uselistorder_bb"):
                steps.add("Prepare", self.order(w), place)
                return
            result = None
            if w.peek().startswith("%") and w.peek(1) == "=":
                result = w.next()
                w.next()
            if w.peek() == "switch" and not result:
                self.switch(steps, w, s)
                return
            tag, words = self.instruction(w, result)
            steps.add(tag, words, place)
        except (Stuck, RecursionError):
            steps.unknown(place)

    def switch(self, steps, w, s):
        w.next()
        kind = self.type(w)
        value = self.value(w, kind)
        w.need(",")
        other = self.block(w)
        w.need("[")
        cases = []
        while not w.eat("]"):
            first = w.lines[w.i]
            self.type(w)
            case = self.value(w)
            w.need(",")
            block = self.block(w)
            cases.append((first, w.lines[w.i - 1], case, block))
        self.tail(w)
        head = P("Choose where to continue by the value of {0}. If no case matches: {1}", value, inside(self.jump(other)))
        steps.add("Branch", head, (s.first, cases[0][0] - 1 if cases and cases[0][0] > s.first else s.first))
        with steps.inside():
            for first, last, case, block in cases:
                steps.add("Case", P("For the value {0}, continue at {1}", case, block), (first, last))
        self.r.cover(s.first, s.last)

    def run(self):
        self.collect_types()
        top = Steps(self.r, "the program")
        statements, i = self.statements, 0
        notes = []  # a run of metadata lines, said as one

        def flush():
            if len(notes) == 1:
                top.add("Prepare", P("A note for the compiler or for finding errors, called {0}", notes[0][1]), notes[0][0])
            elif notes:
                top.add("Prepare", P("Notes for the compiler and for finding errors, {0} lines: {1} to {2}", str(len(notes)), notes[0][1], notes[-1][1]), (notes[0][0][0], notes[-1][0][1]))
            notes.clear()

        while i < len(statements):
            s = statements[i]
            i += 1
            t = s.tokens[0] if s.tokens else ""
            if t == "define":
                flush()
                i = self.define(top, s, i)
                continue
            if t == "}" and len(s.tokens) == 1:
                flush()
                top.unknown((s.first, s.last)) if not self.r.state[s.first] else None
                continue
            w = Words(s.tokens, s.lines)
            self.depth = 0
            try:
                if s.label:
                    raise Stuck("a label outside a function")
                tag, words = self.top(w, s)
            except (Stuck, RecursionError):
                flush()
                if not s.label:
                    top.unknown((s.first, s.last))
                continue
            if tag == "Note":
                if notes and any(self.r.state[n] for n in range(notes[-1][0][1] + 1, s.first)):
                    flush()
                notes.append(((s.first, s.last), words))
                continue
            flush()
            top.add(tag, words, (s.first, s.last))
        flush()
        if top.rows:
            self.r.top(top, False)

    def define(self, top, s, i):
        """One function: from "define" to its "}". A missing "}" ends it where the next definition begins."""
        statements = self.statements
        w = Words(s.tokens, s.lines)
        self.depth = 0
        try:
            name, params, gives, notes = self.header(w)
        except (Stuck, RecursionError):
            top.unknown((s.first, s.last))
            name = next((bare(x) for j, x in enumerate(s.tokens) if x.startswith("@") and s.tokens[j + 1 : j + 2] == ["("]), None)
            params, gives = [], None
            if not name or s.tokens[-1] != "{":
                return i
        end, last = i, s.last
        while end < len(statements):
            t = statements[end].tokens
            if t == ["}"]:
                last = statements[end].last
                break
            if t and (t[0] in ("define", "declare", "attributes", "target", "source_filename") or t[0][:1] in "@!$^" and t[1:2] == ["="]):
                end -= 1
                break
            last = statements[end].last
            end += 1
        steps = Steps(self.r, name)
        self.calls, self.passed = [], set()
        if gives is not None:
            about = P("Takes {0}. Gives back {1}", self.takes(params), gives.words)
            steps.add("Prepare", sentences(about, *notes), (s.first, s.last))
        for j in range(i, min(end + 1, len(statements))):
            if statements[j].tokens == ["}"]:
                break
            self.step(steps, statements[j])
        record = self.r.function(name, (s.first, last), steps, [p[0] for p in params if p[0]], None, None, start=name == "main")
        record["calls"] = self.calls
        return max(i, end + 1)


KEYWORDS = sorted(set(ARITHMETIC) | set(CASTS) | set("""define declare global constant type target attributes ret br switch indirectbr invoke resume unreachable fneg alloca
load store getelementptr fence cmpxchg atomicrmw icmp fcmp phi select freeze call va_arg landingpad catchpad cleanuppad catchswitch catchret cleanupret
extractvalue insertvalue extractelement insertelement shufflevector to label unwind tail musttail notail void ptr half float double null true false undef
poison zeroinitializer inbounds volatile atomic private internal external align""".split()))


def parse(reading):
    reading.runs = False
    Module(reading).run()
    return dict(words=KEYWORDS)
