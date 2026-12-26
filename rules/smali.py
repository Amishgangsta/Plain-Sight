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
"""Smali: the readable form of Android program code, one instruction per line, so it is read here without a parser.
The instructions are those of the published Dalvik bytecode description. What is not in it (the shortened forms a phone
makes for itself, such as iget-quick) is left as "Not explained"."""
import re
from analyze_code import Steps
from phrases import BINARY, P, THIS, call, few, item, listed, member, new, q, sentences, set_to

# The words of a line up to its comment. A quote that never closes stops the match early.
BEFORE_COMMENT = re.compile(r"""(?:[^#"']+|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')*""")
TOKEN = re.compile(r""""(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\.end [a-z]+|->|[{}=,]|(?:[^\s{}=,"'()-]|-(?!>)|\([^)\s]*\))+""")
DESCRIPTOR = re.compile(r"\[*(?:[ZBSCIJFDV]|L[^;\s()]+;)")
CLASS = re.compile(r"L([^;\s\"'()<>:]+);")
METHOD = re.compile(r"(\[*L[^;\s]+;|\[+[ZBSCIJFD])->([^\s(:]+)\(([^)\s]*)\)(\[*(?:[ZBSCIJFDV]|L[^;\s]+;))$")
FIELD = re.compile(r"(L[^;\s]+;)->([^\s(:]+):(\[*(?:[ZBSCIJFD]|L[^;\s]+;))$")
REGISTER = re.compile(r"[vp]\d{1,5}$")
NUMBER = re.compile(r"(-?)(0[xX][0-9a-fA-F]+|\d+)[LlSsTt]?$")
DECIMAL = re.compile(r"-?(?:(?:\d+\.\d*|\.\d+)(?:[eE][-+]?\d+)?[fFdD]?|\d+[eE][-+]?\d+[fFdD]?|\d+[fFdD]|Infinity[fFdD]?|NaN[fFdD]?|0x[0-9a-fA-F.]+[pP]-?\d+[fFdD]?)$")
LABEL = re.compile(r":[\w$]+$")

PRIMITIVES = {"V": "nothing", "Z": "true or false", "B": "byte", "S": "small whole number", "C": "character", "I": "whole number",
              "J": "large whole number", "F": "number with decimals", "D": "double-precision number"}
WORD_TYPES = {"V": P("nothing"), "Z": P("true or false"), "B": P("byte-sized whole number"), "S": P("small whole number"), "C": P("character"),
              "I": P("whole number"), "J": P("large whole number"), "F": P("number with decimals"), "D": P("double-precision number")}
# The same, several of them: what a list holds.
PLURALS = {"Z": "true or false values", "B": "bytes", "S": "small whole numbers", "C": "characters", "I": "whole numbers",
           "J": "large whole numbers", "F": "numbers with decimals", "D": "double-precision numbers"}
WORD_PLURALS = {"Z": P("true or false values"), "B": P("byte-sized whole numbers"), "S": P("small whole numbers"), "C": P("characters"),
                "I": P("whole numbers"), "J": P("large whole numbers"), "F": P("numbers with decimals"), "D": P("double-precision numbers")}
FLAGS = {
    "public": P("open to all code"), "private": P("only for this class"), "protected": P("for its package and the classes based on it"),
    "static": P("belonging to the class itself, not to one object"), "final": P("cannot be changed"), "abstract": P("only described here, with the details written elsewhere"),
    "synchronized": P("used by one thread at a time"), "declared-synchronized": P("used by one thread at a time"), "volatile": P("always read fresh by every thread"),
    "transient": P("left out when the object is saved"), "native": P("carried out by code outside this file"), "synthetic": P("made by the compiler"),
    "bridge": P("a go-between made by the compiler"), "varargs": P("able to take any number of values"), "strictfp": P("strict about numbers with decimals"),
}
MARKERS = {"interface", "enum", "annotation", "constructor"}
ACCESS = MARKERS | set(FLAGS) | {"whitelist", "greylist", "blacklist", "greylist-max-o", "greylist-max-p", "greylist-max-q", "greylist-max-r", "core-platform-api", "test-api"}
ARITHMETIC = {"add": "+", "sub": "-", "mul": "*", "div": "/", "rem": "%", "and": "&", "or": "|", "xor": "^", "shl": "<<", "shr": ">>", "ushr": ">>>"}
BINARY_OP = re.compile(r"(add|rsub|sub|mul|div|rem|and|or|xor|shl|shr|ushr)-(int|long|float|double)(/2addr|/lit8|/lit16)?$")
CONVERT = re.compile(r"(int|long|float|double)-to-(int|long|float|double|byte|char|short)$")
CONVERTED = {"int": "I", "long": "J", "float": "F", "double": "D", "byte": "B", "char": "C", "short": "S"}
ACCESSOR = re.compile(r"([ais])(get|put)(-wide|-object|-boolean|-byte|-char|-short)?$")
INVOKE = re.compile(r"invoke-(virtual|super|direct|static|interface)(/range)?$")
IF = re.compile(r"if-(eq|ne|lt|ge|gt|le)(z?)$")
TESTS = {"eq": "==", "ne": "!=", "lt": "<", "ge": ">=", "gt": ">", "le": "<="}
MOVE = re.compile(r"move(-wide|-object)?(/from16|/16)?$")
CONSTANT = re.compile(r"const(?:/4|/16|/high16)?$|const-wide(?:/16|/32|/high16)?$")
HANDLES = {
    "invoke-static": "a stored way to call {0}", "invoke-instance": "a stored way to call {0} on an object", "invoke-interface": "a stored way to call {0} on an object, through its interface",
    "invoke-direct": "a stored way to call exactly {0} on an object", "invoke-constructor": "a stored way to make a new object with {0}", "static-get": "a stored way to read {0}",
    "static-put": "a stored way to change {0}", "instance-get": "a stored way to read {0} of an object", "instance-put": "a stored way to change {0} of an object",
}
LOG = {"d": "Write a debug note to the app’s log under {0}: {1}", "e": "Write an error to the app’s log under {0}: {1}", "i": "Write a note to the app’s log under {0}: {1}",
       "w": "Write a warning to the app’s log under {0}: {1}", "v": "Write a detailed note to the app’s log under {0}: {1}"}
# Instructions whose first register is only read. Every other one puts a result there.
READS_FIRST = re.compile(r"[isa]put|if-|return|throw|monitor|invoke|goto|packed-switch|sparse-switch|fill|check-cast|nop")
TABLES = (".packed-switch", ".sparse-switch", ".array-data")
# Notes for debuggers: they belong to the step beside them.
FORWARD = (".line", ".prologue", ".epilogue", ".source")
BACKWARD = (".local", ".end local", ".restart local")


class Stuck(Exception):
    pass


class Line:
    __slots__ = ("n", "text", "op", "rest", "tokens")

    def __init__(self, n, text):
        self.n, self.text = n, text
        parts = text.split(None, 1)
        self.op, self.rest = parts[0], parts[1] if len(parts) > 1 else ""
        if self.op in (".end", ".restart") and self.rest:
            words = self.rest.split(None, 1)
            # In a list, the comma to the next entry stands right against ".end subannotation".
            word = words[0].rstrip(",")
            self.op, self.rest = f"{self.op} {word}", words[0][len(word) :] + (words[1] if len(words) > 1 else "")
        self.tokens = None

    def words(self):
        if self.tokens is None:
            self.tokens = TOKEN.findall(self.rest)
        return self.tokens


def operands(text):
    """The values of an instruction, split at the commas outside quotes, braces and brackets."""
    if '"' not in text and "'" not in text and "{" not in text and "(" not in text:
        return [p.strip() for p in text.split(",")] if text else []
    parts, at, depth, i = [], 0, 0, 0
    for m in re.finditer(r""""(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[{}(),]""", text):
        c = m[0]
        if c in "{(":
            depth += 1
        elif c in "})":
            depth -= 1
        elif c == "," and depth <= 0:
            parts.append(text[at : m.start()].strip())
            at = m.end()
    parts.append(text[at:].strip())
    return parts


def types_of(text):
    """The types of a list such as ILjava/lang/String;[J."""
    found = DESCRIPTOR.findall(text)
    if "".join(found) != text:
        raise Stuck(text)
    return found


class Method:
    """What is known about the registers of the function being read."""

    def __init__(self):
        self.base = None  # the register that p0 is
        self.this = False
        self.names = {}  # p number -> name
        self.written = set()
        self.kinds = {}  # register -> "bool", "int", "obj", "this" or "out"/"err", in a straight line only

    def slot(self, reg):
        number = int(reg[1:])
        if reg[0] == "v":
            return number
        return self.base + number if self.base is not None else reg


class Smali:
    def __init__(self, reading, lines):
        self.r, self.lines = reading, lines
        self.i = 0
        self.closing = self.pair()
        short = {}
        for found in CLASS.findall("\n".join(reading.code)):
            short.setdefault(found.rsplit("/", 1)[-1], set()).add(found)
        self.shared = {name for name, full in short.items() if len(full) > 1}
        self.m = Method()
        self.cls, self.owner, self.base = None, None, None
        self.fields = []

    # ---- Names and types ----
    def class_name(self, descriptor):
        full = descriptor[1:-1]
        short = full.rsplit("/", 1)[-1]
        return full.replace("/", ".") if short in self.shared else short

    def kind(self, d):
        """A type in everyday words. A class keeps its name."""
        depth = len(d) - len(d.lstrip("["))
        if depth > 6 or not DESCRIPTOR.fullmatch(d):
            raise Stuck(d)
        inner = d[depth:]
        words = self.class_name(inner) if inner[0] == "L" else (WORD_PLURALS if depth else WORD_TYPES)[inner]
        if not depth:
            return words
        words = P("list of {0}", words)
        for _ in range(depth - 1):
            words = P("list of {0}", words)
        return words

    def short_type(self, d):
        """A type as it stands in a signature line."""
        depth = len(d) - len(d.lstrip("["))
        inner = d[depth:]
        words = self.class_name(inner) if inner[0] == "L" else (PLURALS if depth else PRIMITIVES)[inner]
        return "list of " * depth + words

    def member_ref(self, text):
        """Class.name of a method or field written as LClass;->name…"""
        m = METHOD.match(text) or FIELD.match(text)
        if not m:
            raise Stuck(text)
        return f"{self.kind_text(m[1])}.{m[2]}"

    def kind_text(self, d):
        return self.class_name(d) if d[0] == "L" else self.short_type(d)

    def method_name(self, name):
        if re.match(r"(?:access\$\d|lambda\$|-\$\$)", name):
            return P("the compiler-made function {0}", name)
        return name

    # ---- Values ----
    def literal(self, text):
        """A value written in the source."""
        if text.startswith('"') and len(text) > 1 and text.endswith('"'):
            return q(text[1:-1])
        if len(text) > 2 and text[0] == "'" == text[-1]:
            return P("the character {0}", q(text[1:-1]))
        m = NUMBER.match(text)
        if m:
            number = int(m[2], 0) if m[2][:2].lower() == "0x" else int(m[2])
            # Large hexadecimal numbers are usually marks such as resource numbers: they stay as written.
            return m[1] + str(number) if number < 65536 else m[1] + m[2]
        if DECIMAL.match(text):
            return text
        if text in ("true", "false"):
            return P(text)
        if text == "null":
            return P("nothing (null)")
        raise Stuck(text)

    @staticmethod
    def whole_number(op, text):
        """const/high16 gives the upper part of a number. Older tools wrote only that part (0x3fc0 for 0x3fc00000); it
        cannot be mistaken, because a number written in full ends in that many zeros."""
        m = NUMBER.match(text) if op.endswith("/high16") else None
        if not m:
            return text
        number = int(m[2], 0) if m[2][:2].lower() == "0x" else int(m[2])
        return f"{m[1]}0x{number << (48 if 'wide' in op else 16):x}" if number & 0xFFFF else text

    def reg(self, text):
        if not REGISTER.match(text):
            raise Stuck(text)
        m = self.m
        if text[0] == "p" and m.slot(text) not in m.written:
            number = int(text[1:])
            if m.this and number == 0:
                return THIS
            return m.names.get(number, text)
        return text

    def register_list(self, text):
        """{v0, v1} or {v0 .. v5}: the registers as written."""
        if not (text.startswith("{") and text.endswith("}")):
            raise Stuck(text)
        inner = text[1:-1].strip()
        if not inner:
            return []
        if ".." in inner:
            a, _, b = (p.strip() for p in inner.partition(".."))
            if not (REGISTER.match(a) and REGISTER.match(b) and a[0] == b[0] and 0 <= int(b[1:]) - int(a[1:]) < 256):
                raise Stuck(text)
            return [f"{a[0]}{n}" for n in range(int(a[1:]), int(b[1:]) + 1)]
        found = [p.strip() for p in inner.split(",")]
        if not all(map(REGISTER.match, found)):
            raise Stuck(text)
        return found

    def arguments(self, registers, types, receiver):
        """One register per value: a large number takes two of them and is named by the first."""
        at, found = 0, []
        if receiver:
            if not registers:
                raise Stuck("receiver")
            at = 1
        for t in types:
            if at >= len(registers):
                raise Stuck("few")
            found.append(self.reg(registers[at]))
            at += 2 if t in ("J", "D") else 1
        if at != len(registers):
            raise Stuck("left")
        return found

    def known(self, reg):
        return self.m.kinds.get(self.m.slot(reg))

    def learn(self, reg, kind, wide=False):
        slot = self.m.slot(reg)
        self.m.kinds.pop(slot, None)
        if kind:
            self.m.kinds[slot] = kind
        if wide and isinstance(slot, int):
            self.m.kinds.pop(slot + 1, None)

    @staticmethod
    def sort(d):
        return "obj" if d[0] in "L[" else "bool" if d == "Z" else "int" if d in "IBSC" else None

    # ---- One instruction ----
    def instruction(self, line):
        """(tag, sentence) of one instruction; Stuck when it is not one of the published ones or is written wrongly."""
        op = line.op
        if op in ("invoke-custom", "invoke-custom/range"):
            return "Action", self.custom(line.rest)[0]
        if op in ("invoke-polymorphic", "invoke-polymorphic/range"):
            return "Action", self.polymorphic(line.rest)[0]
        a = operands(line.rest)
        n = len(a)

        def need(count):
            if n != count:
                raise Stuck(line.text)

        def put(reg, value, kind=None, wide=False):
            text = P("Set {0} to {1}", self.reg_after(reg), value)
            self.learn(reg, kind, wide)
            return "Action", text

        m = MOVE.match(op)
        if m:
            need(2)
            value = self.reg(a[1])
            if m[1] == "-wide":
                return put(a[0], P("the large value in {0}", value), None, True)
            return put(a[0], value, self.known(a[1]))
        if op.startswith("move-result") and op[11:] in ("", "-wide", "-object"):
            need(1)
            return put(a[0], P("the result of the call just made"), "obj" if op == "move-result-object" else None, op == "move-result-wide")
        if op == "move-exception":
            need(1)
            return put(a[0], P("the error that was caught"), "obj")
        if op == "return-void":
            need(0)
            return "Return", P("Leave this function")
        if op in ("return", "return-wide", "return-object"):
            need(1)
            return "Return", P("Return {0}", self.reg(a[0]))
        if CONSTANT.match(op):
            need(2)
            wide = op.startswith("const-wide")
            value = self.literal(self.whole_number(op, a[1]))
            return put(a[0], P("the large number {0}", value) if wide else value, None, wide)
        if op in ("const-string", "const-string/jumbo"):
            need(2)
            if not a[1].startswith('"'):
                raise Stuck(line.text)
            return put(a[0], self.literal(a[1]), "obj")
        if op == "const-class":
            need(2)
            return put(a[0], P("the type {0}", self.kind(a[1])), "obj")
        if op == "const-method-handle":
            need(2)
            how, _, target = a[1].partition("@")
            if how not in HANDLES:
                raise Stuck(line.text)
            return put(a[0], P(HANDLES[how], self.member_ref(target)), "obj")
        if op == "const-method-type":
            need(2)
            takes, gives = self.prototype(a[1])
            return put(a[0], P("the shape of a function that takes {0} and gives {1}", takes, gives), "obj")
        if op in ("monitor-enter", "monitor-exit"):
            need(1)
            words = "Take the lock of {0}, waiting while another thread has it" if op == "monitor-enter" else "Give the lock of {0} back"
            return "Action", P(words, self.reg(a[0]))
        if op == "check-cast":
            need(2)
            text = P("Make sure {0} fits the type {1}, raising an error if it does not", self.reg(a[0]), self.kind(a[1]))
            self.learn(a[0], "obj")
            return "Check", text
        if op == "instance-of":
            need(3)
            return put(a[0], P("whether {0}", P(BINARY["kind"], self.reg(a[1]), self.kind(a[2]))), "bool")
        if op == "array-length":
            need(2)
            return put(a[0], P("the number of items in {0}", self.reg(a[1])), "int")
        if op == "new-instance":
            need(2)
            return put(a[0], P("a new {0}, not set up yet", self.kind(a[1])), "obj")
        if op == "new-array":
            need(3)
            return put(a[0], P("a new {0} with room for {1} items", self.kind(a[2]), self.reg(a[1])), "obj")
        if op in ("filled-new-array", "filled-new-array/range"):
            need(2)
            return "Action", P("Make {0}", self.filled(a))
        if op == "fill-array-data":
            need(2)
            return "Action", P("Fill {0} with the values stored at {1}", self.reg(a[0]), self.label(a[1]))
        if op == "throw":
            need(1)
            return "Exit", P("Raise {0}", self.reg(a[0]))
        if op in ("goto", "goto/16", "goto/32"):
            need(1)
            return "Exit", P("Go back to {0}" if self.backward(a[0], line) else "Continue at {0}", self.label(a[0]))
        if op in ("packed-switch", "sparse-switch"):
            need(2)
            return "Branch", P("Choose where to continue using {0}, by the table at {1}. If no value matches, go on below", self.reg(a[0]), self.label(a[1]))
        m = re.match(r"cmp([lg])-(float|double)$", op)
        if m or op == "cmp-long":
            need(3)
            x, y = self.reg(a[1]), self.reg(a[2])
            words = "-1, 0 or 1 as {0} is less than, equal to or greater than {1}"
            value = P(words, x, y)
            if m:
                value = P("{0} (-1 if either is not a number)" if m[1] == "l" else "{0} (1 if either is not a number)", value)
            return put(a[0], value, "int")
        m = IF.match(op)
        if m:
            need(2 if m[2] else 3)
            if m[2]:
                test = self.against_zero(m[1], a[0])
            else:
                sign = TESTS[m[1]]
                if sign in ("==", "!=") and {"obj", "this"} & {self.known(a[0]), self.known(a[1])}:
                    sign = "same" if sign == "==" else f"not {'same'}"  # the key in BINARY, not a wording
                test = P(BINARY[sign], self.reg(a[0]), self.reg(a[1]))
            return self.jump(test, a[-1], line)
        m = ACCESSOR.match(op)
        if m:
            return self.access(m, a, need)
        m = INVOKE.match(op)
        if m:
            need(2)
            return self.invoke(m[1], a)[:2]
        if op in ("neg-int", "neg-long", "neg-float", "neg-double"):
            need(2)
            return put(a[0], P("negative {0}", self.reg(a[1])), "int" if op == "neg-int" else None, op in ("neg-long", "neg-double"))
        if op in ("not-int", "not-long"):
            need(2)
            return put(a[0], P("{0} with every bit flipped", self.reg(a[1])), "int" if op == "not-int" else None, op == "not-long")
        m = CONVERT.match(op)
        if m and m[1] != m[2] and (m[2] not in ("byte", "char", "short") or m[1] == "int"):
            need(2)
            to = CONVERTED[m[2]]
            return put(a[0], P("{0} converted to {1}", self.reg(a[1]), WORD_TYPES[to]), self.sort(to), to in "JD")
        return self.sum(op, a, need)

    def sum(self, op, a, need):
        m = BINARY_OP.match(op)
        if not m:
            raise Stuck(op)
        name, of, form = m.groups()
        reverse = name == "rsub"  # the number written last is what is subtracted from
        if reverse:
            if of != "int" or form not in (None, "/lit8"):
                raise Stuck(op)
            name, form = "sub", form or "/lit16"
        elif op == "sub-int/lit16":
            raise Stuck(op)
        bits = name in ("and", "or", "xor", "shl", "shr", "ushr")
        lit = form in ("/lit8", "/lit16")
        if bits and of in ("float", "double") or lit and of != "int" or form == "/lit16" and name in ("shl", "shr", "ushr"):
            raise Stuck(op)
        need(2 if form == "/2addr" else 3)
        first = a[0] if form == "/2addr" else a[1]
        x = self.reg(first)
        y = self.literal(a[-1]) if lit else self.reg(a[-1])
        sign = ARITHMETIC[name]
        if reverse:
            x, y = y, x
        whole = of in ("int", "long")
        target = self.reg_after(a[0])
        kind = "int" if of == "int" and not (name in ("and", "or", "xor")) else None
        self.learn(a[0], kind, of in ("long", "double"))
        if not reverse and first == a[0] and target == x and sign in "+-*/" and not (sign == "/" and whole):
            words = {"+": "Add {1} to {0}", "-": "Subtract {1} from {0}", "*": "Multiply {0} by {1}", "/": "Divide {0} by {1}"}[sign]
            return "Action", P(words, target, y)
        if sign == "/" and whole:
            value = P("{0} divided by {1}, dropping the remainder", x, y)
        elif sign == "|":
            value = P("the bits set in {0} or {1}", x, y)
        else:
            value = P(BINARY[sign], x, y)
        return "Action", P("Set {0} to {1}", target, value)

    def reg_after(self, reg):
        """A register that is given a new value keeps its register name; a parameter's own name is for what was handed over."""
        if not REGISTER.match(reg):
            raise Stuck(reg)
        return reg

    def against_zero(self, op, reg):
        value, kind = self.reg(reg), self.known(reg)
        if op in ("eq", "ne"):
            if kind == "bool":
                return P("{0} is true" if op == "ne" else "{0} is not true", value)
            if kind in ("obj", "this", "out", "err"):
                return P("{0} is set" if op == "ne" else "{0} is not set", value)
            if kind == "int":
                return P(BINARY[TESTS[op]], value, "0")
            return P("{0} is not 0, false or nothing" if op == "ne" else "{0} is 0, false or nothing", value)
        return P(BINARY[TESTS[op]], value, "0")

    def jump(self, test, label, line):
        return "Check", P("If {0}, go back to {1}" if self.backward(label, line) else "If {0}, continue at {1}", test, self.label(label))

    def label(self, text):
        if not LABEL.match(text):
            raise Stuck(text)
        return text

    def backward(self, label, line):
        return self.targets.get(label, line.n + 1) < line.n

    def access(self, m, a, need):
        array, get, what = m[1] == "a", m[2] == "get", m[3]
        wide = what == "-wide"
        if array:
            need(3)
            entry = item(self.reg(a[2]), self.reg(a[1]), True)
            if get:
                text = P("Set {0} to {1}", self.reg_after(a[0]), entry)
                self.learn(a[0], {"-object": "obj", "-boolean": "bool", "-byte": "int", "-char": "int", "-short": "int"}.get(what), wide)
                return "Action", text
            return "Action", P("Set {0} to {1}", entry, self.reg(a[0]))
        static = m[1] == "s"
        need(2 if static else 3)
        f = FIELD.match(a[-1])
        if not f:
            raise Stuck(a[-1])
        name = f[2]
        where = member(name, self.class_name(f[1]) if static else self.reg(a[1]))
        if not get:
            return "Action", P("Set {0} to {1}", where, self.reg(a[0]))
        text = P("Set {0} to {1}", self.reg_after(a[0]), where)
        kind = self.sort(f[3])
        if static and f[1] == "Ljava/lang/System;" and name in ("out", "err"):
            kind = name
        self.learn(a[0], kind, wide)
        return "Action", text

    def filled(self, a):
        values = [self.reg(r) for r in self.register_list(a[0])]
        kind = self.kind(a[1])
        return P("a new {0} holding {1}", kind, few(values, 12)) if values else P("an empty {0}", kind)

    def prototype(self, text):
        m = re.match(r"\(([^)]*)\)(.+)$", text)
        if not m:
            raise Stuck(text)
        takes = [self.kind(t) for t in types_of(m[1])]
        return (few(takes, 8) if takes else P("nothing")), self.kind(m[2])

    def invoke(self, how, a):
        """A call: (tag, sentence), the value it gives, the type it gives."""
        registers = self.register_list(a[0])
        m = METHOD.match(a[1])
        if not m:
            raise Stuck(a[1])
        owner, name, gives = m[1], m[2], m[4]
        types = types_of(m[3])
        static = how == "static"
        args = self.arguments(registers, types, not static)
        on = self.class_name(owner) if static and owner[0] == "L" else self.kind(owner) if static else self.reg(registers[0])
        if name == "<init>":
            if static or gives != "V":
                raise Stuck(a[1])
            using = listed(args)
            # p0, or a register this object was copied into: the object being set up is not a new one.
            if self.m.this and (self.known(registers[0]) == "this" or self.m.slot(registers[0]) == self.m.base and self.m.base not in self.m.written):
                if owner == self.cls:
                    words = P("Start with another setup of this class")
                else:
                    words = P("Start with the setup of the class this one is based on")
                return "Action", P("{0}, using {1}", words, using) if args else words, None, None
            kind = self.kind(owner)
            return "Action", P("Set up the new {0} in {1} using {2}", kind, on, using) if args else P("Set up the new {0} in {1}", kind, on), None, None
        if not re.match(r"[^<>]+$", name):
            raise Stuck(name)
        shown = self.method_name(name)
        value = call(shown, on, args)
        result = self.sort(gives) if gives != "V" else None
        words = None
        if name == "println" and owner == "Ljava/io/PrintStream;" and len(args) == 1 and self.known(registers[0]) in ("out", "err"):
            words = P("Print {0}" if self.known(registers[0]) == "out" else "Print the error {0}", args[0])
        elif static and owner == "Landroid/util/Log;" and name in LOG and m[3] == "Ljava/lang/String;Ljava/lang/String;":
            words = P(LOG[name], *args)
        if words is None:
            words = P("Call {0} on {1} with {2}", shown, on, listed(args)) if args else P("Call {0} on {1}", shown, on)
        if how == "super":
            base = "{0}, using the version in the class this one is based on"
            words, value = P(base, words), P(base, value)
        return "Action", words, value, result

    def polymorphic(self, text):
        a = operands(text)
        if len(a) != 3:
            raise Stuck(text)
        registers = self.register_list(a[0])
        m = METHOD.match(a[1])
        if not m:
            raise Stuck(a[1])
        takes, gives = self.prototype(a[2])
        args = self.arguments(registers, types_of(a[2][1 : a[2].index(")")]), True)
        on = self.reg(registers[0])
        kind = self.sort(a[2].rpartition(")")[2])
        if m[1] == "Ljava/lang/invoke/MethodHandle;" and m[2] in ("invoke", "invokeExact"):
            words = P("Call the function held in {0} with {1}", on, listed(args)) if args else P("Call the function held in {0}", on)
            value = P("the result of the function held in {0}, given {1}", on, listed(args)) if args else P("the result of the function held in {0}", on)
            if m[2] == "invokeExact":
                words = P("{0}, with types that must match exactly", words)
                value = P("{0}, with types that must match exactly", value)
        else:
            words = P("Call {0} on {1} with {2}", m[2], on, listed(args)) if args else P("Call {0} on {1}", m[2], on)
            value = call(m[2], on, args)
        both = "{0} (taking {1} and giving {2})"
        return P(both, words, takes, gives), P(both, value, takes, gives), kind

    def custom(self, text):
        m = re.match(r"(\{[^}]*\})\s*,\s*[\w$]*\((.*)\)@(.+)$", text)
        if not m:
            raise Stuck(text)
        inside = operands(m[2])
        if len(inside) < 2 or not inside[0].startswith('"'):
            raise Stuck(text)
        end = inside[1].index(")")
        args = self.arguments(self.register_list(m[1]), types_of(inside[1][1:end]), False)
        name, by = inside[0][1:-1], self.member_ref(m[3])
        if args:
            words = P("Call {0}, which {1} supplies while the program runs, with {2}", name, by, listed(args))
            value = P("the result of calling {0}, which {1} supplies while the program runs, with {2}", name, by, listed(args))
        else:
            words = P("Call {0}, which {1} supplies while the program runs", name, by)
            value = P("the result of calling {0}, which {1} supplies while the program runs", name, by)
        return words, value, self.sort(inside[1][end + 1 :])

    # ---- Annotations and written values ----
    def pair(self):
        """Where each .annotation ends, found in one pass so that a file full of unfinished ones is still read quickly."""
        ends, opened = {}, []
        for i, line in enumerate(self.lines):
            if line.op == ".annotation":
                opened.append(i)
            elif line.op == ".end annotation" and opened:
                ends[opened.pop()] = i
            elif line.op in (".method", ".end method", ".class"):
                opened.clear()
        return ends

    @staticmethod
    def all_words(line):
        return ([line.op] if line.op.startswith(".") else TOKEN.findall(line.op)) + line.words()

    def annotation_value(self, words, at, depth=0):
        """(value in words, where it ends) of one written value."""
        if depth > 12:
            raise Stuck("deep")
        w = words[at]
        if w == "{":
            found, at = [], at + 1
            while words[at] != "}":
                nested = words[at] in ("{", ".subannotation")
                value, at = self.annotation_value(words, at, depth + 1)
                found.append(P("({0})", value) if nested else value)
                if words[at] == ",":
                    at += 1
                elif words[at] != "}":
                    raise Stuck(words[at])
            return (P("the list {0}", few(found, 12)) if found else P("an empty list")), at + 1
        if w == ".subannotation":
            kind, found, at = self.kind(words[at + 1]), [], at + 2
            while words[at] != ".end subannotation":
                if words[at + 1] != "=":
                    raise Stuck(words[at])
                value, after = self.annotation_value(words, at + 2, depth + 1)
                found.append(set_to(words[at], value))
                at = after
            return (P("{0} with {1}", kind, few(found, 12)) if found else kind), at + 1
        if w == ".enum":
            at, w = at + 1, words[at + 1]
        if at + 2 < len(words) and words[at + 1] == "->":
            w, at = f"{w}->{words[at + 2]}", at + 2
        if "->" in w:
            return self.member_ref(w), at + 1
        if DESCRIPTOR.fullmatch(w):
            return self.kind(w), at + 1
        return self.literal(w), at + 1

    def annotation(self, steps, end, of=None):
        """One .annotation block as one step. `of` names the field or value it belongs to."""
        first = self.lines[self.i]
        head = first.words()
        try:
            if len(head) != 2 or head[0] not in ("build", "runtime", "system"):
                raise Stuck(first.text)
            words = [w for line in self.lines[self.i + 1 : end] for w in self.all_words(line)]
            pairs, at = [], 0
            while at < len(words):
                if words[at + 1] != "=":
                    raise Stuck(words[at])
                value, after = self.annotation_value(words, at + 2)
                pairs.append((words[at], value, words[at + 2 : after]))
                at = after
            text = self.system(head[1], pairs) if head[0] == "system" else None
            if text is None:
                name = self.kind(head[1])
                if pairs:
                    given = few([set_to(k, v) for k, v, _ in pairs], 8)
                    text = P("Mark {0} with {1}: {2}", of, name, given) if of else P("Mark the definition with {0}: {1}", name, given)
                else:
                    text = P("Mark {0} with {1}", of, name) if of else P("Mark the definition with {0}", name)
            elif of:
                text = P("About {0}: {1}", of, text)
        except (Stuck, IndexError, ValueError):
            text = None
        if text is None:
            steps.unknown((first.n, self.lines[end].n))
        else:
            steps.add("Prepare", text, (first.n, self.lines[end].n))
        self.i = end + 1

    def system(self, kind, pairs):
        """The notes the compiler itself writes."""
        given = {k: (v, raw) for k, v, raw in pairs}
        name = kind[1:-1].rsplit("/", 1)[-1] if kind.startswith("Ldalvik/annotation/") else None
        value = given.get("value", (None, []))
        texts = [w[1:-1] for w in value[1] if w.startswith('"')]
        if name == "Signature" and texts:
            return P("Fuller description of the types, kept for tools: {0}", q("".join(texts)))
        if name == "Throws" and value[0] is not None:
            return P("It may raise {0}", listed([self.kind(w) for w in value[1] if w.startswith("L")]))
        if name == "EnclosingClass" and value[0] is not None:
            return P("Written inside the class {0}", value[0])
        if name == "EnclosingMethod" and value[0] is not None:
            return P("Written inside the function {0}", value[0])
        if name == "InnerClass" and "name" in given:
            raw = given["name"][1]
            return P("It has no name of its own") if raw == ["null"] else P("Its name inside the outer class is {0}", raw[0].strip('"'))
        if name == "MemberClasses" and value[0] is not None:
            return P("Classes written inside this one: {0}", few([self.kind(w) for w in value[1] if w.startswith("L")], 8))
        if name == "AnnotationDefault" and value[0] is not None:
            return P("Values used when none are given: {0}", value[0])
        return None

    def annotations(self, steps, closing, of):
        """The annotations of a .field or .param, which end with `closing`. Without that line they are not its own."""
        j = self.i
        while j < len(self.lines) and self.lines[j].op == ".annotation":
            if j not in self.closing:
                return
            j = self.closing[j] + 1
        if j < len(self.lines) and self.lines[j].op == closing:
            while self.i < j:
                self.annotation(steps, self.closing[self.i], of)
            self.r.cover(self.lines[j].n, self.lines[j].n)
            if steps.rows and steps.rows[-1]["end"] >= self.lines[j].n - 1:
                steps.rows[-1]["end"] = self.lines[j].n
            self.i = j + 1

    # ---- The class ----
    def flags(self, words):
        # A go-between is always marked "synthetic" too: saying both would say "made by the compiler" twice.
        found = [FLAGS[w] for w in words if w in FLAGS and not (w == "synthetic" and "bridge" in words)]
        return P("Marked as: {0}", listed(found)) if found else None

    def file(self):
        top = Steps(self.r, "")
        heading = None
        while self.i < len(self.lines):
            line = self.lines[self.i]
            if line.op == ".method":
                self.method()
                continue
            if line.op == ".annotation":
                end = self.closing.get(self.i)
                if end is not None:
                    self.annotation(top, end)
                    continue
            if line.op == ".field":
                self.field(top, line)
                continue
            self.i += 1
            words = line.words()
            try:
                if line.op == ".class" and words and all(w in ACCESS for w in words[:-1]):
                    descriptor = words[-1]
                    if not CLASS.fullmatch(descriptor):
                        raise Stuck(descriptor)
                    self.finish_class()
                    self.cls, self.base, name = descriptor, None, self.class_name(descriptor)
                    following = self.lines[self.i].words() if self.i < len(self.lines) and self.lines[self.i].op == ".super" else []
                    if following and CLASS.fullmatch(following[0]) and following[0] != "Ljava/lang/Object;":
                        self.base = following[0]
                    flags = set(words[:-1])
                    wording = "Define the label {0}, to mark other code with" if "annotation" in flags else "Define the interface {0}" if "interface" in flags else "Define the set of choices {0}" if "enum" in flags else "Define the class {0}"
                    text = P(wording, name)
                    about = self.flags(words[:-1])
                    top.add("Prepare", sentences(text, about) if about else text, (line.n, line.n))
                    inner = re.match(r"(.+)\$\d+$", name)
                    if inner:
                        top.add("Prepare", P("The compiler made this class for a piece of code written inside {0}", inner[1]), (line.n, line.n))
                    heading = (name, line.n)
                    self.owner = self.r.usr(name)
                elif line.op in (".super", ".implements") and len(words) == 1 and CLASS.fullmatch(words[0]):
                    wording = "It is based on {0}" if line.op == ".super" else "It offers what {0} asks for"
                    if line.op == ".super":
                        self.base = words[0]
                    elif heading:
                        self.bases.append(words[0][1:-1].rsplit("/", 1)[-1])
                    top.add("Prepare", P(wording, self.class_name(words[0])), (line.n, line.n))
                elif line.op == ".source" and len(words) == 1 and words[0].startswith('"'):
                    top.add("Prepare", P("Made from the source file {0}", words[0].strip('"')), (line.n, line.n))
                else:
                    raise Stuck(line.text)
                if heading:
                    self.heading = heading
            except Stuck:
                top.unknown((line.n, line.n))
        self.finish_class()
        if top.rows:
            self.r.top(top, False)

    heading, bases = None, ()

    def finish_class(self):
        if self.heading:
            name, at = self.heading
            bases = ([self.base[1:-1].rsplit("/", 1)[-1]] if self.base and self.base != "Ljava/lang/Object;" else []) + list(self.bases)
            self.r.names[name] -= 1  # so that the class gets the same identity its functions were given
            self.r.type(name, (at, at), self.fields, None, bases)
        self.heading, self.bases, self.fields = None, [], []

    def field(self, steps, line):
        self.i += 1
        words, last = list(line.words()), line.n
        # A starting value such as a .subannotation goes on over several lines.
        opened = words.count("{") + words.count(".subannotation") - words.count("}") - words.count(".end subannotation")
        while opened > 0 and self.i < len(self.lines) and self.lines[self.i].op not in (".method", ".field", ".class", ".annotation"):
            more = self.all_words(self.lines[self.i])
            opened += more.count("{") + more.count(".subannotation") - more.count("}") - more.count(".end subannotation")
            words += more
            last = self.lines[self.i].n
            self.i += 1
        try:
            at = 0
            while at < len(words) and words[at] in ACCESS and not (at + 1 == len(words) or words[at + 1] == "="):
                at += 1
            name, colon, descriptor = words[at].partition(":")
            if not colon or not name:
                raise Stuck(line.text)
            kind, value = self.kind(descriptor), None
            rest = words[at + 1 :]
            if rest:
                if rest[0] != "=":
                    raise Stuck(line.text)
                value, end = self.annotation_value(rest, 1)
                if end != len(rest):
                    raise Stuck(line.text)
            flags = words[:at]
            has = P("All objects of the class share {0} ({1})" if "static" in flags else "Each object has {0} ({1})", name, kind)
            if value is not None:
                has = P("{0}, starting as {1}", has, value)
            about = self.flags([f for f in flags if f != "static"])
            steps.add("Prepare", sentences(has, about) if about else has, (line.n, last))
            self.fields.append((name, self.short_type(descriptor), (line.n, line.n)))
        except (Stuck, IndexError):
            name = None
            steps.unknown((line.n, last))
        self.annotations(steps, ".end field", name)

    # ---- One function ----
    def comment_above(self, n):
        found = []
        for i in range(n - 2, -1, -1):
            text = self.r.code[i].strip()
            if not text.startswith("#"):
                break
            found.append(text.lstrip("# "))
        text = " ".join(reversed([t for t in found if t]))
        if re.search(r"direct methods|virtual methods|=\(|Copyright|ORIGINAL SOFTWARE|=====", text):
            return None
        return text or None

    def method(self):
        start = self.i
        first = self.lines[start]
        end, closed = start + 1, False
        while end < len(self.lines):
            op = self.lines[end].op
            if op in (".method", ".class"):
                break
            end += 1
            if op == ".end method":
                closed = True
                break
        body = self.lines[start + 1 : end - 1 if closed else end]
        words = first.words()
        m = re.match(r"([^\s(]+)\(([^)\s]*)\)(\S+)$", words[-1]) if words else None
        try:
            if not m or not all(w in ACCESS for w in words[:-1]):
                raise Stuck(first.text)
            name, types, gives = m[1], types_of(m[2]), m[3]
            self.kind(gives)
            shorts = [self.short_type(t) for t in types]
        except (Stuck, KeyError, IndexError):
            steps = Steps(self.r, "")
            last = self.lines[end - 1].n
            steps.unknown((first.n, last))
            self.r.function(f"line {first.n}", (first.n, last), steps, owner=self.owner)
            self.i = end
            return
        flags = words[:-1]
        cls = self.class_name(self.cls) if self.cls else "?"
        plain = cls if name == "<init>" else "(setup)" if name == "<clinit>" else name
        full = f"{cls}.{plain}" if self.cls else plain
        last = self.lines[end - 1].n
        if not closed:
            self.r.trouble.append(last)

        m_ = self.m = Method()
        m_.this = "static" not in flags
        sizes = [2 if t in ("J", "D") else 1 for t in types]
        total = sum(sizes) + m_.this
        for line in body:
            if line.op in (".registers", ".locals") and NUMBER.match(line.rest.strip()):
                number = int(line.rest.strip(), 0)
                m_.base = number - total if line.op == ".registers" else number
                break
        # The names of the parameters, in the new form, the old form or as local names.
        slots, at = [], int(m_.this)
        for size in sizes:
            slots.append(at)
            at += size
        old = 0
        for line in body:
            if line.op in (".param", ".local"):
                found = re.match(r'p(\d+)\s*,\s*"((?:[^"\\]|\\.)*)"', line.rest)
                if found and found[2] != "this":
                    m_.names.setdefault(int(found[1]), found[2])
            elif line.op == ".parameter":
                found = re.match(r'"((?:[^"\\]|\\.)*)"', line.rest)
                if found and old < len(slots):
                    m_.names[slots[old]] = found[1]
                old += 1
        for number, given in list(m_.names.items()):
            if REGISTER.match(given) or list(m_.names.values()).count(given) > 1:
                m_.names[number] = P("{0} (register {1})", given, f"p{number}")
        for slot, t in zip(slots, types):
            kind = self.sort(t)
            if kind and m_.base is not None:
                m_.kinds[m_.base + slot] = kind
        if m_.this and m_.base is not None:
            m_.kinds[m_.base] = "this"
        entry = dict(m_.kinds)

        # Where the jumps and the guarded ranges lead.
        self.targets, self.starts, self.ends, self.jumped, self.table_of = {}, {}, set(), set(), {}
        for line in body:
            op = line.op
            if op[0] == ":":
                self.targets.setdefault(op, line.n)
            elif op == ".catch" or op == ".catchall":
                found = re.search(r"\{\s*(:\S+)\s*\.\.\s*(:\S+)\s*\}\s*(:\S+)", line.rest)
                if found:
                    self.starts.setdefault(found[1], found[2])
                    self.ends.add(found[2])
                    self.jumped.add(found[3])
            elif op.startswith(("if-", "goto")):
                self.jumped.add(line.rest.rsplit(",", 1)[-1].strip())
            elif op in ("packed-switch", "sparse-switch", "fill-array-data"):
                register, _, label = line.rest.partition(",")
                # A table used by two choices with different registers is described without naming one.
                if self.table_of.setdefault(label.strip(), register.strip()) != register.strip():
                    self.table_of[label.strip()] = None
        for line in body:  # the places a table leads to are jumped to as well
            if line.op[0] == ":" and not line.rest:
                continue
            if line.op.startswith(":"):
                self.jumped.add(line.op)
            elif "-> :" in line.text:
                self.jumped.add(line.text.split("->", 1)[1].strip())
        for line in body:
            op = line.op
            if not op.startswith((".", ":")) and not READS_FIRST.match(op):
                register = line.rest.split(",", 1)[0].strip()
                if REGISTER.match(register):
                    slot = m_.slot(register)
                    m_.written.add(slot)
                    if isinstance(slot, int) and ("-wide" in op or op.endswith(("-long", "-double")) or "-long/" in op or "-double/" in op):
                        m_.written.add(slot + 1)

        params = []
        for slot, short in zip(slots, shorts):
            given = m_.names.get(slot)
            params.append(f"{short} {given}" if given else short)
        signature = P("setup of the class, run once") if name == "<clinit>" else f"{plain}({', '.join(params)})"
        steps = Steps(self.r, full, self.owner)
        about = self.flags(flags)
        if about:
            steps.add("Prepare", about, (first.n, first.n))
        if name == "<clinit>":
            steps.add("Prepare", P("Once, when the class is first used"), (first.n, first.n))
        elif re.match(r"access\$\d", name):
            steps.add("Prepare", P("The compiler made this function so that an inner class can reach a private part"), (first.n, first.n))
        else:
            lambda_ = re.match(r"lambda\$(.+)\$\d+$", name)
            if lambda_:
                steps.add("Prepare", P("The compiler made this function from a small function written inside {0}", lambda_[1]), (first.n, first.n))

        self.i = start + 1
        stop = end - 1 if closed else end
        calls = []
        self.body(steps, stop, entry, calls)
        if closed:
            self.r.cover(last, last)
        start_here = name == "main" and m[2] == "[Ljava/lang/String;" and "static" in flags and "public" in flags
        record = self.r.function(full, (first.n, last), steps, params, signature, self.comment_above(first.n), self.owner, None, start_here)
        record["calls"] = calls
        if name == "<clinit>":
            record["words"] = dict(signature=signature.tree())
        self.i = end

    def body(self, steps, stop, entry, calls):
        """The steps between .method and .end method."""
        m = self.m
        # What a parameter is holds everywhere, as long as nothing else is put into its register.
        lasting = {slot: kind for slot, kind in entry.items() if slot not in m.written}
        waiting = []  # debugger notes that go with the next step
        lines = self.lines
        noted = set()

        def note_call(line):
            found = METHOD.match(line.rest.rsplit("}", 1)[-1].lstrip(", "))
            if not found or found[1][0] != "L" or found[1].startswith(("Ljava/", "Landroid/", "Ljavax/", "Lkotlin/", "Landroidx/", "Ldalvik/")):
                return
            owner, name = found[1][1:-1].rsplit("/", 1)[-1], found[2]
            if name == "<clinit>":
                return
            wanted = owner if name == "<init>" else name
            if (owner, wanted, line.n) not in noted:
                noted.add((owner, wanted, line.n))
                calls.append(dict(name=wanted, line=line.n, usr=None, wanted=[f"{self.class_name(found[1])}.{wanted}"], args=len(DESCRIPTOR.findall(found[3]))))

        def add(tag, text, first, last):
            if waiting:
                first = waiting[0]
                waiting.clear()
            if text is None:
                steps.unknown((first, last))
            else:
                steps.add(tag, text, (first, last))

        def following(j):
            """The next instruction with nothing in between that could be jumped to."""
            while j < stop and lines[j].op in (*FORWARD, *BACKWARD):
                j += 1
            return j if j < stop else None

        while self.i < stop:
            line = lines[self.i]
            op, n = line.op, line.n
            if op in FORWARD or op in BACKWARD:
                self.r.cover(n, n)
                if op in BACKWARD and steps.rows and not waiting and steps.rows[-1]["end"] >= lines[self.i - 1].n:
                    steps.rows[-1]["end"] = n
                else:
                    waiting.append(n)
                self.i += 1
            elif op in (".registers", ".locals") and NUMBER.match(line.rest.strip()):
                steps.add("Prepare", P("Places set aside for values: {0}" if op == ".registers" else "Places set aside for values, besides those handed in: {0}", line.rest.strip()), (n, n))
                self.i += 1
            elif op in (".param", ".parameter"):
                found = re.match(r'(p\d+)?\s*,?\s*(?:"((?:[^"\\]|\\.)*)")?', line.rest)
                self.r.cover(n, n)
                self.i += 1
                self.annotations(steps, ".end " + op[1:], found[2] or found[1] or P("a parameter"))
            elif op == ".annotation":
                end = self.closing.get(self.i)
                if end is None or end >= stop:
                    add("Review", None, n, n)
                    self.i += 1
                else:
                    waiting.clear()
                    self.annotation(steps, end)
            elif op in (".catch", ".catchall"):
                self.catch(line, add)
                self.i += 1
            elif op[0] == ":":
                m.kinds = dict(lasting)
                after = self.i + 1
                if after < stop and lines[after].op in TABLES:
                    self.table(steps, line, stop)
                    waiting.clear()
                    continue
                if line.rest or not LABEL.match(op):
                    add("Review", None, n, n)
                elif op in self.starts:
                    add("Try", P("{0}: from here to {1}, errors are caught", op, self.starts[op]), n, n)
                elif op in self.ends and op not in self.jumped:
                    add("Prepare", P("{0}: the part where errors are caught ends here", op), n, n)
                else:
                    add("Prepare", P("The part below is called {0}", op), n, n)
                self.i += 1
            elif op == "nop" and not line.rest:
                last = n
                while self.i < stop and lines[self.i].op == "nop" and not lines[self.i].rest:
                    last = lines[self.i].n
                    self.i += 1
                add("Prepare", P("Do nothing here"), n, last)
            else:
                self.i = self.step(line, add, following, note_call)
            if self.i < stop and lines[self.i - 1].op.startswith(("goto", "return", "throw")):
                m.kinds = dict(lasting)
        if waiting:
            if steps.rows:
                steps.rows[-1]["end"] = max(steps.rows[-1]["end"], waiting[-1])
            waiting.clear()

    def step(self, line, add, following, note_call):
        """One step for an instruction, or for two that belong together. Returns where to go on."""
        lines, op, at = self.lines, line.op, self.i
        kept = dict(self.m.kinds)
        try:
            invoke = INVOKE.match(op)
            later = op.removesuffix("/range") in ("invoke-custom", "invoke-polymorphic")
            if invoke or later or op in ("filled-new-array", "filled-new-array/range"):
                a = operands(line.rest)
                if len(a) != 2 and not later:
                    raise Stuck(line.text)
                if later:
                    text, value, result = self.custom(line.rest) if "custom" in op else self.polymorphic(line.rest)
                    tag = "Action"
                elif invoke:
                    note_call(line)
                    tag, text, value, result = self.invoke(invoke[1], a)
                else:
                    value, result = self.filled(a), "obj"
                    tag, text = "Action", P("Make {0}", value)
                j = following(at + 1)
                if j is not None and value is not None and lines[j].op in ("move-result", "move-result-wide", "move-result-object") and REGISTER.match(lines[j].rest.strip()):
                    register = lines[j].rest.strip()
                    self.learn(register, result, lines[j].op == "move-result-wide")
                    add(tag, P("Set {0} to {1}", register, value), line.n, lines[j].n)
                    return j + 1
                add(tag, text, line.n, line.n)
                return at + 1
            if op == "new-instance":
                j = following(at + 1)
                a = operands(line.rest)
                if j is not None and len(a) == 2 and lines[j].op in ("invoke-direct", "invoke-direct/range"):
                    b = operands(lines[j].rest)
                    registers = self.register_list(b[0]) if len(b) == 2 else []
                    found = METHOD.match(b[1]) if len(b) == 2 else None
                    if found and found[2] == "<init>" and found[1] == a[1] and registers[:1] == a[:1] and a[0] not in registers[1:] and found[4] == "V":
                        args = self.arguments(registers, types_of(found[3]), True)
                        value = new(self.kind(a[1]), args)
                        note_call(lines[j])
                        self.learn(a[0], "obj")
                        add("Action", P("Set {0} to {1}", a[0], value), line.n, lines[j].n)
                        return j + 1
            if op.startswith("cmp"):
                j = following(at + 1)
                a = operands(line.rest)
                jump = IF.match(lines[j].op) if j is not None else None
                if jump and jump[2] and len(a) == 3 and (op == "cmp-long" or re.match(r"cmp[lg]-(float|double)$", op)):
                    b = operands(lines[j].rest)
                    if len(b) == 2 and b[0] == a[0]:
                        x, y, sign = self.reg(a[1]), self.reg(a[2]), jump[1]
                        test = P(BINARY[TESTS[sign]], x, y)
                        # A value that is not a number compares as -1 (cmpl) or 1 (cmpg), which may make the test hold.
                        if op.startswith("cmpl") and sign in ("lt", "le") or op.startswith("cmpg") and sign in ("gt", "ge"):
                            test = P("{0}, or either is not a number", test)
                        self.learn(a[0], "int")
                        tag, text = self.jump(test, b[1], lines[j])
                        add(tag, text, line.n, lines[j].n)
                        return j + 1
            tag, text = self.instruction(line)
            add(tag, text, line.n, line.n)
        except (Stuck, IndexError, KeyError, ValueError):
            self.m.kinds = kept
            register = line.rest.split(",", 1)[0].strip()
            if REGISTER.match(register):
                self.learn(register, None, True)
            add("Review", None, line.n, line.n)
        return at + 1

    def catch(self, line, add):
        found = re.match(r"(\S+)?\s*\{\s*(:\S+)\s*\.\.\s*(:\S+)\s*\}\s*(:\S+)$", line.rest)
        text = None
        try:
            if found and (found[1] is None) == (line.op == ".catchall"):
                first, last, to = self.label(found[2]), self.label(found[3]), self.label(found[4])
                if found[1]:
                    text = P("If a step from {0} to {1} raises {2}, continue at {3}", first, last, self.kind(found[1]), to)
                else:
                    text = P("If a step from {0} to {1} raises any error, continue at {2}", first, last, to)
        except Stuck:
            text = None
        add("Catch", text, line.n, line.n)

    def table(self, steps, label, stop):
        """The list of a switch, or the values that fill a list, under its label."""
        lines = self.lines
        opening = lines[self.i + 1]
        closing = ".end " + opening.op[1:]
        end = self.i + 2
        while end < stop and lines[end].op != closing and not lines[end].op.startswith("."):
            end += 1
        if end >= stop or lines[end].op != closing:
            steps.unknown((label.n, opening.n))
            self.i += 2
            return
        entries = lines[self.i + 2 : end]
        self.i = end + 1
        register = self.table_of.get(label.op)
        shown = self.reg(register) if register and REGISTER.match(register) else None
        try:
            if opening.op == ".array-data":
                width = int(opening.rest.strip(), 0)
                values = [self.literal(v) for e in entries for v in e.text.split()]
                steps.add("Prepare", P("The values stored at {0}, {1} bytes each: {2}", label.op, width, few(values, 12)), (label.n, lines[end].n))
                return
            steps.add("Prepare", P("{0}: the table that says where to continue", label.op), (label.n, opening.n))
            key = int(opening.rest.strip(), 0) if opening.op == ".packed-switch" else None
            with steps.inside():
                for e in entries:
                    if key is None:
                        found = re.match(r"(\S+)\s*->\s*(:\S+)$", e.text)
                        if not found:
                            steps.unknown((e.n, e.n))
                            continue
                        value, to = self.literal(found[1]), self.label(found[2])
                    else:
                        value, to, key = str(key), self.label(e.text), key + 1
                    steps.add("Case", P("If {0} is {1}, continue at {2}", shown, value, to) if shown else P("For the value {0}, continue at {1}", value, to), (e.n, e.n))
            self.r.cover(lines[end].n, lines[end].n)
            steps.rows[-1]["end"] = lines[end].n
        except (Stuck, ValueError):
            steps.unknown((label.n, lines[end].n))


def parse(reading):
    lines = []
    for n, raw in enumerate(reading.code, 1):
        found = BEFORE_COMMENT.match(raw).end()
        if found < len(raw) and raw[found] != "#":  # a quote that never closes
            found = len(raw)
            reading.trouble.append(n)
        text = raw[:found].strip()
        if text:
            lines.append(Line(n, text))
    reading.pieces = [(l.n, l.n, l.text) for l in lines]
    reading.runs = False
    Smali(reading, lines).file()
    words = {l.op for l in lines if l.op[0] != ":"}
    return dict(words=sorted(w for w in words if w[0] == "." or re.match(r"[a-z]+(?:[-/][a-z0-9]+)*$", w)))
