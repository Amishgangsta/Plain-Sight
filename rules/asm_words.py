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
"""Assembly: what the instructions of x86/x64 and of ARM (32 bit with Thumb, and 64 bit) mean. rules/asm.py reads the
file and works out which processor and which way of writing it is; here one instruction at a time is put into words.
Operands arrive with the destination first, whatever order the file writes them in."""
import re
from phrases import BINARY, P, Phrase, inside, listed, sentences, set_to


class O:
    """One operand: its words, the registers it uses (under one name each), and for memory or numbers more about it."""

    def __init__(self, kind, words, regs=(), size=0, **more):
        self.kind, self.words, self.regs, self.size = kind, words, frozenset(regs), size
        self.__dict__.update(more)


class Ins:
    """One instruction in words. `flags`: None leaves them alone, "lost" or (kind, a, b) says what they tell about.
    A conditional one has `cond` and `make`, which is given the test in words."""

    def __init__(self, text=None, tag="Action", writes=(), flags=None, **more):
        self.text, self.tag, self.writes, self.flags = text, tag, set(writes), flags
        self.cond = self.make = self.kind = None
        self.reads, self.stores = set(), False
        self.__dict__.update(more)


# ---- Registers ----
X86 = {}  # name -> (the register it is part of, bytes)
for full, names in dict(a="rax eax ax al ah".split(), b="rbx ebx bx bl bh".split(), c="rcx ecx cx cl ch".split(), d="rdx edx dx dl dh".split(),
                        si="rsi esi si sil".split(), di="rdi edi di dil".split(), bp="rbp ebp bp bpl".split(), sp="rsp esp sp spl".split()).items():
    for i, name in enumerate(names):
        X86[name] = (full, (8, 4, 2, 1, 1)[i])
for i in range(8, 16):
    for suffix, size in (("", 8), ("d", 4), ("w", 2), ("b", 1)):
        X86[f"r{i}{suffix}"] = (f"r{i}", size)
for i in range(32):
    for prefix, size in (("xmm", 16), ("ymm", 32), ("zmm", 64)):
        X86[f"{prefix}{i}"] = (f"v{i}", size)
for i in range(8):
    X86[f"mm{i}"] = (f"mm{i}", 8)
for name in "cs ds es fs gs ss".split():
    X86[name] = (name, 2)
for name in "cr0 cr2 cr3 cr4 cr8 dr0 dr1 dr2 dr3 dr6 dr7 rip eip".split():
    X86[name] = (name, 8)

A32 = {f"r{i}": (str(i), 4) for i in range(16)}
A32 |= dict(sb=("9", 4), sl=("10", 4), fp=("11", 4), ip=("12", 4), sp=("13", 4), lr=("14", 4), pc=("15", 4))
A32 |= {f"a{i + 1}": (str(i), 4) for i in range(4)} | {f"v{i + 1}": (str(i + 4), 4) for i in range(8)}
A32 |= {f"{k}{i}": (f"{k}{i}", n) for k, n in (("s", 4), ("d", 8), ("q", 16)) for i in range(32)}

A64 = {f"{k}{i}": (str(i), n) for k, n in (("x", 8), ("w", 4)) for i in range(31)}
A64 |= dict(sp=("sp", 8), wsp=("sp", 4), xzr=("zr", 8), wzr=("zr", 4), lr=("30", 8), fp=("29", 8), ip0=("16", 8), ip1=("17", 8))
A64 |= {f"{k}{i}": (f"v{i}", n) for k, n in (("b", 1), ("h", 2), ("s", 4), ("d", 8), ("q", 16), ("v", 16)) for i in range(32)}


# ---- Conditions ----
# The names of x86 and ARM for the same thing.
X86_CONDS = dict(e="eq", z="eq", ne="ne", nz="ne", l="lt", nge="lt", le="le", ng="le", g="gt", nle="gt", ge="ge", nl="ge",
                 b="lo", c="c", nae="lo", be="ls", na="ls", a="hi", nbe="hi", ae="hs", nb="hs", nc="nc", s="mi", ns="pl", o="vs", no="vc", p="pe", pe="pe", np="po", po="po")
ARM_CONDS = dict(eq="eq", ne="ne", cs="hs", hs="hs", cc="lo", lo="lo", mi="mi", pl="pl", vs="vs", vc="vc", hi="hi", ls="ls", ge="ge", lt="lt", gt="gt", le="le", al="al")
OPPOSITE_COND = dict(eq="ne", ne="eq", lt="ge", ge="lt", gt="le", le="gt", lo="hs", hs="lo", hi="ls", ls="hi", mi="pl", pl="mi", vs="vc", vc="vs", pe="po", po="pe")
SAYS = dict(eq=P("equal or zero"), ne=P("not equal or not zero"), lt=P("less than"), le=P("at most"), gt=P("greater than"), ge=P("at least"), lo=P("less than, without a sign"),
            ls=P("at most, without a sign"), hi=P("greater than, without a sign"), hs=P("at least, without a sign"), mi=P("negative"), pl=P("not negative"),
            vs=P("too large for the signed number"), vc=P("not too large for the signed number"), pe=P("an even number of one bits"), po=P("an odd number of one bits"))
UNSIGNED = dict(lo="{0} is less than {1}, counting both as never negative", ls="{0} is at most {1}, counting both as never negative",
                hi="{0} is greater than {1}, counting both as never negative", hs="{0} is at least {1}, counting both as never negative")
SIGNED = dict(eq="==", ne="!=", lt="<", le="<=", gt=">", ge=">=")


def condition(cond, state, arm=False):
    """The test a condition makes, from what set the flags: ("cmp", a, b), ("test", a, b), ("and", result, None),
    ("result", result, None), ("plus", a, b), ("float", a, b); or nothing that is known."""
    kind, a, b = state if isinstance(state, tuple) else (None, None, None)
    if kind == "test" and a == b:
        kind = "and"
    carry = cond in ("c", "nc")  # x86: "jc" and "jnc" ask about the carry flag itself
    if carry:
        cond = "lo" if cond == "c" else "hs"
    if cond in ("lo", "hs"):
        if kind == "bit":
            return P("bit {0} of {1} is {2}", a, b, "1" if cond == "lo" else "0")
        if kind != "cmp" and (carry or arm and kind in ("result", "plus")):
            return P("the carry flag is set" if (cond == "lo") != arm else "the carry flag is not set")
    if kind == "cmp":
        if cond in SIGNED:
            return P(BINARY[SIGNED[cond]], a, b)
        if cond in UNSIGNED:
            return P(UNSIGNED[cond], a, b)
        if cond in ("mi", "pl"):
            return P("{0} is negative" if cond == "mi" else "{0} is not negative", P("{0} minus {1}", a, b))
    if kind == "float" and cond in ("eq", "ne", "lt", "le", "gt", "ge", "lo", "ls", "hi", "hs"):
        return P(BINARY[SIGNED[{"lo": "lt", "ls": "le", "hi": "gt", "hs": "ge"}.get(cond, cond)]], a, b)
    if kind in ("and", "result", "test", "plus"):
        value = P("{0} plus {1}", a, b) if kind == "plus" else P("the bits set in both {0} and {1}", a, b) if kind == "test" else a
        if cond in ("eq", "ne") or kind == "and" and cond in ("ls", "hi"):
            zero = cond in ("eq", "ls")
            if kind == "test":
                return P("{0} and {1} have no bit in common" if zero else "{0} and {1} have a bit in common", a, b)
            return P(BINARY["==" if zero else "!="], value, "0")
        if cond in ("mi", "pl"):
            return P("{0} is negative" if cond == "mi" else "{0} is not negative", value)
        if kind == "and" and cond in ("lt", "le", "gt", "ge"):
            return P(BINARY[SIGNED[cond]], value, "0")
    return P("the last check says {0}", SAYS[cond])


def when(cond, ins):
    """The same instruction, done only if the condition holds."""
    if cond in (None, "al"):
        return ins
    text, make = ins.text, ins.make
    ins.cond, ins.flags = cond, "lost" if ins.flags else None
    ins.make = lambda test: P("If {0}: {1}", test, inside(make(test) if make else text))
    return ins


# ---- Small pieces of sentences ----
def put(d, shown, **more):
    return Ins(P("Set {0} to {1}", d.words, shown), writes=d.regs if d.kind != "mem" else (), stores=d.kind == "mem", **more)


def change(words, d, *values, **more):
    """A sentence about changing `d` itself; {0} is d."""
    return Ins(P(words, d.words, *values), writes=d.regs if d.kind != "mem" else (), stores=d.kind == "mem", **more)


# ---- Places counted from the instruction itself ----
NUMBER = r"(0[xX][0-9a-fA-F]+|\d+)"


def away(number, base="here"):
    """A bare number where a place is wanted says how far off it is, not which address: None if it is no number."""
    found = re.fullmatch(r"([+-]?)\s*" + NUMBER, str(number).strip())
    if not found:
        return None
    back, n = found[1] == "-", found[2]
    if base == "end":
        return P("the address {0} bytes before the end of this instruction", n) if back else P("the address {0} bytes after the end of this instruction", n)
    if base == "block":
        return P("the address {0} bytes before the start of this instruction’s 4096-byte block", n) if back else P("the address {0} bytes after the start of this instruction’s 4096-byte block", n)
    if base == "counter":
        return P("the address {0} bytes before the program counter", n) if back else P("the address {0} bytes after the program counter", n)
    return P("the address {0} bytes before this instruction", n) if back else P("the address {0} bytes after this instruction", n)


def counted(text):
    """"." and "$" are the place of the instruction they stand in: ".+8" is 8 bytes further on."""
    found = re.fullmatch(r"[.$](?:\s*([+-])\s*" + NUMBER + ")?", str(text))
    if not found:
        return None
    return away(found[1] + found[2]) if found[1] else P("the address of this instruction")


def memory(address, size=0):
    if size == 1:
        return P("the byte of memory at {0}", address)
    return P("the {0} bytes of memory at {1}", str(size), address) if size else P("the memory at {0}", address)


def sides(value, count, decimal=False):
    """Several small numbers in one wide register, each worked on by itself."""
    return P("{0}, {1} decimal numbers side by side" if decimal else "{0}, {1} pieces side by side", value, str(count))


def shifted(kind, value, by):
    words = dict(lsl="{0} with its bits moved left by {1}", sal="{0} with its bits moved left by {1}", lsr="{0} with its bits moved right by {1}, filling with zeros",
                 shl="{0} with its bits moved left by {1}", shr="{0} with its bits moved right by {1}, filling with zeros",
                 asr="{0} with its bits moved right by {1}, keeping its sign", sar="{0} with its bits moved right by {1}, keeping its sign",
                 ror="{0} with its bits turned right by {1}", rol="{0} with its bits turned left by {1}")[kind]
    return P(words, value, by)


def low(value, size, signed):
    words = "the lowest byte of {0}" if size == 1 else "the lowest {1} bytes of {0}"
    part = P(words, value) if size == 1 else P(words, value, str(size))
    return P("{0}, keeping its sign", part) if signed else P("{0}, filled up with zeros", part)


def reads(ins, operands):
    for o in operands:
        ins.reads |= o.regs
    return ins


def jump(target, cond=None):
    if target.kind == "local":
        words = P("Continue at {0}", target.words)
    elif target.kind == "name" and str(target.words) in (".", "$"):
        words = P("Jump to this same line again and again")
    elif target.kind == "name":
        words = P("Continue at the part called {0}", target.words)
    else:
        words = P("Continue at the address held in {0}", target.words)
    ins = Ins(words, "Exit", kind="jump", target=target)
    if cond:
        ins.tag, ins.cond, ins.make = "Check", cond, lambda test: P("If {0}, {1}", test, inside(words))
    return ins


def call(target):
    words = P("Call {0}", target.words) if target.kind in ("name", "local") else P("Call the function whose address is in {0}", target.words)
    return Ins(words, flags="lost", kind="call", target=target, writes={"*"})


def leave():
    return Ins(P("Leave this function"), "Return", kind="ret")


NOTHING = lambda: Ins(P("Do nothing"), "Prepare")
STOP = lambda: Ins(P("Stop the program at once"), "Exit")


def reg(o):
    return o.kind == "reg"


def int_of(o):
    text = str(o.words).replace("_", "").lower()
    try:
        if re.fullmatch(r"-?[0-9][0-9a-f]*h", text):
            return int(text[:-1], 16)
        return int(text, 0)
    except ValueError:
        return None


# ---- x86 and x64 ----
# name -> (wording for "destination, source", what the flags then tell)
X86_TWO = dict(add=("Add {1} to {0}", "result"), sub=("Subtract {1} from {0}", "result"), adc=("Add {1} and the carry flag to {0}", "result"),
               sbb=("Subtract {1} and the carry flag from {0}", "result"))
X86_BITS = {"and": "the bits set in both {0} and {1}", "or": "the bits set in {0} or {1}", "xor": "the bits set in only one of {0} and {1}"}
FLAG_SETTERS = dict(clc="Clear the carry flag", stc="Set the carry flag", cmc="Flip the carry flag", cld="Make the instructions on runs of bytes work forwards",
                    std="Make the instructions on runs of bytes work backwards", cli="Stop the processor from reacting to interrupts", sti="Let the processor react to interrupts again")
# SSE and AVX: name -> (what, bytes of each piece, pieces side by side)
PACKED = {}
for name, what in (("add", "+"), ("sub", "-"), ("mul", "*"), ("div", "/"), ("min", "min"), ("max", "max")):
    for suffix, size, side in (("ps", 4, True), ("pd", 8, True), ("ss", 4, False), ("sd", 8, False)):
        PACKED[name + suffix] = (what, size, side)
for name, what in (("padd", "+"), ("psub", "-")):
    for suffix, size in (("b", 1), ("w", 2), ("d", 4), ("q", 8)):
        PACKED[name + suffix] = (what, size, True)
PACKED |= dict(pmulld=("*", 4, True), pmullw=("*", 2, True), pand=("and", 0, False), andps=("and", 0, False), andpd=("and", 0, False), por=("or", 0, False), orps=("or", 0, False),
               orpd=("or", 0, False), pxor=("xor", 0, False), xorps=("xor", 0, False), xorpd=("xor", 0, False), pandn=("andn", 0, False), andnps=("andn", 0, False))
SSE_COPY = {"movaps", "movups", "movapd", "movupd", "movdqa", "movdqu", "lddqu", "movntdq", "movntps", "movq", "movd"}
STRING_SIZES = dict(b=1, w=2, d=4, q=8)


def times(n):
    return P("{0} times {1}", *n)


def x86_mul_div(c, op, ops, size):
    """The one-operand forms, which use registers that are not written."""
    if not size:
        return None
    low_name, high = {1: ("al", "ah"), 2: ("ax", "dx"), 4: ("eax", "edx"), 8: ("rax", "rdx")}[size]
    value = ops[0].words
    writes = {"a", "d"}
    if op in ("mul", "imul"):
        product = P("{0} times {1}", low_name, value)
        if op == "mul":
            product = P("{0}, counting both as never negative", product)
        if size == 1:
            return Ins(P("Set {0} to {1}", "ax", product), writes={"a"}, flags="lost")
        return Ins(P("Work out {0}: the high half goes into {1}, the low half into {2}", product, high, low_name), writes=writes, flags="lost")
    signed = op == "idiv"
    if size == 1:
        words = "Divide {0} by {1}: the result goes into {2}, the remainder into {3}"
        if not signed:
            words = "Divide {0} by {1}, counting both as never negative: the result goes into {2}, the remainder into {3}"
        return Ins(P(words, "ax", value, "al", "ah"), writes={"a"}, flags="lost")
    words = "Divide the number whose high half is {0} and low half is {1} by {2}: the result goes into {1}, the remainder into {0}"
    if not signed:
        words = "Divide the number whose high half is {0} and low half is {1} by {2}, counting them as never negative: the result goes into {1}, the remainder into {0}"
    return Ins(P(words, high, low_name, value), writes=writes, flags="lost", kind="divide", signed=signed)


def x86_string(c, op, prefix):
    base, size = op[:-1], STRING_SIZES[op[-1]]
    if c.backwards or size == 8 and c.bits != 64:
        return None
    si, di, cx = {64: ("rsi", "rdi", "rcx"), 32: ("esi", "edi", "ecx"), 16: ("si", "di", "cx")}[c.bits]
    acc = {1: "al", 2: "ax", 4: "eax", 8: "rax"}[size]
    amount = P("one byte") if size == 1 else P("{0} bytes", str(size))
    if base == "movs":
        if prefix == "rep":
            words = P("Copy {2} bytes from {1} to {0}", memory(di), memory(si), cx) if size == 1 else P("Copy {0} pieces of {1} bytes from {2} to {3}", cx, str(size), memory(si), memory(di))
            return Ins(words, writes={"si", "di", "c"}, stores=True)
        return None if prefix else Ins(P("Copy {0} from {1} to {2}, then move {3} and {4} on past it", amount, memory(si), memory(di), si, di), writes={"si", "di"}, stores=True)
    if base == "stos":
        if prefix == "rep":
            words = P("Fill {2} bytes of {0} with {1}", memory(di), acc, cx) if size == 1 else P("Fill {0} pieces of {1} bytes at {2} with {3}", cx, str(size), memory(di), acc)
            return Ins(words, writes={"di", "c"}, stores=True)
        return None if prefix else Ins(P("Set {0} to {1}, then move {2} on past it", memory(di, size), acc, di), writes={"di"}, stores=True)
    if base == "lods" and not prefix:
        return Ins(P("Set {0} to {1}, then move {2} on past it", acc, memory(si, size), si), writes={"a", "si"})
    if base == "scas" and prefix in ("repne", "repnz"):
        return Ins(P("Look from {0} on for {1}, piece by piece, at most {2} pieces", memory(di), acc, cx), writes={"di", "c"}, flags="lost")
    if base == "scas" and not prefix:
        return Ins(P("Compare {0} with {1}, then move {2} on", acc, memory(di, size), di), writes={"di"}, flags=("cmp", acc, memory(di, size)))
    if base == "cmps" and prefix in ("repe", "repz", "rep"):
        return Ins(P("Compare {0} with {1}, piece by piece, while they are equal, at most {2} pieces", memory(si), memory(di), cx), writes={"si", "di", "c"}, flags="lost")
    return None


# ---- The stack of decimal numbers (x87) ----
X87_CONSTANTS = dict(fld1=P("1"), fldz=P("0"), fldpi=P("pi"), fldl2e=P("the logarithm of {0} to the base {1}", "e", "2"), fldl2t=P("the logarithm of {0} to the base {1}", "10", "2"),
                     fldlg2=P("the logarithm of {0} to the base {1}", "2", "10"), fldln2=P("the logarithm of {0} to the base {1}", "2", "e"))
X87_SUMS = dict(add="+", mul="*", sub="-", subr="-", div="/", divr="/")


def x87(op, ops, att, size):
    """An instruction on the stack of decimal numbers. `ops`: ("st", place) or ("mem", address), as written."""
    top = P("the top of the stack of decimal numbers")
    pop = P("Take the top number off that stack")
    name = lambda o: top if o == ("st", 0) else f"st({o[1]})"
    ins = lambda words, **more: Ins(words, **more)
    n = len(ops)
    kinds = "".join(k[0] for k, _ in ops)
    at = lambda bytes_: memory(ops[0][1], bytes_)
    put_on = lambda value: ins(P("Put {0} on top of the stack of decimal numbers", value))
    suffix = dict(s=4, l=8, t=10)
    if op in X87_CONSTANTS and not n:
        return put_on(X87_CONSTANTS[op])
    # loading and storing
    found = re.fullmatch(r"fld([slt]?)", op)
    if found and n == 1:
        if kinds == "s":
            return put_on(P("a copy of {0}", name(ops[0])))
        return put_on(P("the decimal number at {0}", at(suffix.get(found[1], size))))
    found = re.fullmatch(r"fild(ll|[slq]?)", op)
    if found and kinds == "m":
        return put_on(P("{0} converted to {1}", at(dict(s=2, l=4, q=8, ll=8).get(found[1] or ("s" if att else ""), size)), P("a decimal number")))
    found = re.fullmatch(r"(fstp?)([slt]?)", op)
    if found and n == 1 and not (kinds == "s" and found[2]):
        pops = found[1] == "fstp"
        if kinds == "s" and ops[0] == ("st", 0):
            return ins(pop) if pops else None
        where = name(ops[0]) if kinds == "s" else at(suffix.get(found[2], size))
        text = P("Set {0} to {1}", where, top)
        return ins(sentences(text, pop) if pops else text, stores=kinds == "m")
    found = re.fullmatch(r"fist(t?)(p?)(ll|[slq]?)", op)
    if found and kinds == "m" and (not found[1] or found[2]):
        value = P("{0} converted to {1}", top, P("a whole number"))
        if found[1]:
            value = P("{0}, cut off toward zero", value)
        text = P("Set {0} to {1}", at(dict(s=2, l=4, q=8, ll=8).get(found[3] or ("s" if att else ""), size)), value)
        return ins(sentences(text, pop) if found[2] else text, stores=True)
    # sums
    found = re.fullmatch(r"f(i?)(add|mul|subr|sub|divr|div)(p?)([sl]?)", op)
    if found:
        whole, what, pops, width = found.groups()
        backwards = what in ("subr", "divr")
        sign = X87_SUMS[what]

        def work(target, other, reverse):
            first, second = (other, name(target)) if reverse else (name(target), other)
            if sign in "+*":
                return P("Add {1} to {0}" if sign == "+" else "Multiply {0} by {1}", name(target), other)
            return P("Set {0} to {1}", name(target), P(BINARY[sign], first, second))

        if kinds == "m" and not pops:
            value = at(dict(s=2 if whole else 4, l=4 if whole else 8).get(width, size))
            if whole:
                value = P("{0} converted to {1}", value, P("a decimal number"))
            return ins(work(("st", 0), value, backwards))
        if whole or width:
            return None
        plain = what in ("add", "mul")
        if not n and pops:  # "faddp" alone: into st(1)
            if att and not plain:
                return None  # AT&T assemblers swap these
            return ins(sentences(work(("st", 1), top, backwards), pop))
        if kinds == "s" and not pops:  # "fadd st(1)": into the top
            return ins(work(("st", 0), name(ops[0]), backwards))
        if kinds == "ss":
            target, other = (ops[1], ops[0]) if att else ops
            if ("st", 0) not in (target, other) or att and not plain and target != ("st", 0):
                return None  # AT&T assemblers swap "fsub" and "fdiv" when the result is not the top
            if pops and target == ("st", 0):
                return None
            text = work(target, name(other), backwards)
            return ins(sentences(text, pop) if pops else text)
        return None
    if op == "fxch" and (not n or kinds == "s"):
        return ins(P("Swap the values of {0} and {1}", top, name(ops[0]) if n else "st(1)"))
    ones = dict(fchs=P("negative {0}", top), fabs=P("{0} without its sign", top), fsqrt=P("the square root of {0}", top), frndint=P("{0} rounded to a whole number", top),
                fsin=P("the sine of {0}", top), fcos=P("the cosine of {0}", top), f2xm1=P("{0} minus {1}", P("{0} to the power {1}", "2", top), "1"))
    if op in ones and not n:
        return ins(P("Set {0} to {1}", top, ones[op]))
    below = "st(1)"
    pairs = dict(fpatan=P("the angle whose tangent is {0} divided by {1}", below, top), fyl2x=P("{0} times {1}", below, P("the logarithm of {0} to the base {1}", top, "2")),
                 fyl2xp1=P("{0} times {1}", below, P("the logarithm of {0} to the base {1}", P("({0})", P("{0} plus {1}", top, "1")), "2")))
    if op in pairs and not n:
        return ins(sentences(P("Set {0} to {1}", below, pairs[op]), pop))
    if op == "fscale" and not n:
        return ins(P("Multiply {0} by {1}", top, P("{0} to the power {1}", "2", P("{0} cut off to a whole number", below))))
    if op == "fprem" and not n:
        return ins(P("Set {0} to the remainder of {0} divided by {1}, or to a partly reduced value if they are very far apart", top, below))
    if op == "fprem1" and not n:
        return ins(P("Set {0} to the remainder of {0} divided by {1}, taking the nearest whole number of times, or to a partly reduced value if they are very far apart", top, below))
    # comparing and settings
    found = re.fullmatch(r"f(u?)com(p{0,2}|ip?)([sl]?)", op)
    if found:
        pops = found[2].count("p")
        if "i" in found[2]:  # the result goes straight to the processor's flags
            if "m" in kinds:
                return None
            other = [o for o in ops if o != ("st", 0)]
            other = name(other[0]) if other else "st(1)"
        elif kinds == "m":
            other = at(suffix.get(found[3], size))
        else:
            other = name(ops[-1]) if n else "st(1)"
        text = P("Compare {0} with {1}", top, other)
        if "i" in found[2]:  # "fcom" leaves the result in the unit itself, "fcomi" where a jump sees it
            text = P("{0}, setting the flags from the result", text)
        if pops:
            text = sentences(text, pop if pops == 1 else P("Take both numbers off that stack"))
        return Ins(text, "Check", flags="lost")
    if op == "ftst" and not n:
        return Ins(P("Compare {0} with {1}", top, "0"), "Check")
    if op == "fxam" and not n:
        return ins(P("Look at what kind of number {0} holds", top))
    if op in ("fnstsw", "fstsw") and n <= 1:
        where = P("the {0} bytes of memory at {1}", "2", ops[0][1]) if kinds == "m" else "ax"
        return ins(P("Set {0} to the status of the decimal number unit", where), writes={"a"} if kinds != "m" else set(), stores=kinds == "m")
    if op in ("fnstenv", "fstenv") and kinds == "m":
        return ins(P("Set {0} to the settings and state of the x87 arithmetic", memory(ops[0][1])), stores=True)
    if op == "fldenv" and kinds == "m":
        return ins(P("Set the settings and state of the x87 arithmetic from {0}", memory(ops[0][1])))
    if op in ("fnclex", "fclex") and not n:
        return ins(P("Clear the record of errors in the decimal arithmetic"))
    if op in ("fninit", "finit") and not n:
        return ins(P("Reset the decimal number unit"))
    if op == "ffree" and kinds == "s":
        return ins(P("Mark {0} as free", name(ops[0])))
    if op in ("fwait", "wait") and not n:
        return ins(P("Wait until the decimal number unit is finished"))
    return None


def x86_vector(c, op, ops):
    vex = op.startswith("v")
    name = op[1:] if vex else op
    wide = max((o.size for o in ops if o.kind == "reg" and o.words and str(o.words)[:3] in ("xmm", "ymm", "zmm")), default=0)
    if not wide:
        return None
    if name in ("movd", "movq") and len(ops) == 2:
        d, s = ops
        size = 4 if name == "movd" else 8
        value = memory(s.address, size) if s.kind == "mem" else s.words
        if s.kind == "reg" and s.size >= 16:  # only the lowest part of a wide register is moved
            value = P("the lowest {1} bytes of {0}", s.words, str(size))
        if d.kind == "reg" and d.size >= 16:
            return put(d, P("{0}, filled up with zeros", value))
        return Ins(P("Set {0} to {1}", memory(d.address, size), value), stores=True) if d.kind == "mem" else put(d, value)
    if name in SSE_COPY and len(ops) == 2:
        d, s = ops
        return put(d, s.words)
    if name in ("movss", "movsd") and len(ops) == 2:
        d, s = ops
        size = 4 if name == "movss" else 8
        if d.kind == "reg" and s.kind == "reg":
            return Ins(P("Set the lowest {0} bytes of {1} to {2}", str(size), d.words, P("the lowest {1} bytes of {0}", s.words, str(size))), writes=d.regs)
        if d.kind == "mem":
            return Ins(P("Set {0} to {1}", memory(d.address, size), s.words), stores=True)
        return put(d, memory(s.address, size) if s.kind == "mem" else s.words)
    if name in ("sqrtss", "sqrtsd", "sqrtps", "sqrtpd") and len(ops) == 2:
        value = P("the square root of {0}", ops[1].words)
        size = 4 if name[-1] == "s" else 8
        return put(ops[0], sides(value, wide // size, True) if name[-2] == "p" else P("{0}, as a decimal number of {1} bytes", value, str(size)))
    if name in PACKED and len(ops) == (3 if vex else 2):
        what, size, side = PACKED[name]
        d, a, b = ops if vex else (ops[0], ops[0], ops[1])
        if what == "xor" and a.words == b.words:
            return put(d, "0")
        if what == "andn":
            value = P("{0} without the bits set in {1}", b.words, a.words)
        elif what in ("and", "or", "xor"):
            value = P(X86_BITS[what], a.words, b.words)
        elif what in ("min", "max"):
            value = P("the smaller of {0} and {1}" if what == "min" else "the larger of {0} and {1}", a.words, b.words)
        else:
            value = P(BINARY[what], a.words, b.words)
        floating = name[-2:] in ("ps", "pd", "ss", "sd") and not name.startswith("p")
        if side:
            return put(d, sides(value, wide // size, floating))
        if what in ("+", "-", "*", "/", "min", "max"):
            words = {"+": "Add {1} to {0}", "-": "Subtract {1} from {0}", "*": "Multiply {0} by {1}", "/": "Divide {0} by {1}"}.get(what) if not vex else None
            made = change(words, d, b.words) if words else put(d, value)
            made.text = P("{0}, as a decimal number of {1} bytes", made.text, str(size))
            return made
        return put(d, value)
    convert = re.fullmatch(r"cvt(t?)(si|ss|sd|ps|pd|dq)2(si|ss|sd|ps|pd|dq)", name)
    if convert and len(ops) == 2:
        to = convert[3]
        kind = P("a whole number") if to in ("si", "dq") else P("a decimal number")
        value = P("{0} converted to {1}", ops[1].words, kind)
        return put(ops[0], sides(value, 4) if convert[2] in ("ps", "dq") and to in ("ps", "dq") else value)
    if name in ("comiss", "comisd", "ucomiss", "ucomisd") and len(ops) == 2:
        a, b = ops[0].words, ops[1].words
        text = P("{0}, as a decimal number of {1} bytes", P("Compare {0} with {1}", a, b), "4" if name.endswith("ss") else "8")
        return Ins(text, "Check", flags=("float", a, b))
    return None


def x86(c, op, ops, size, prefix):
    """One instruction, destination first. None: not known."""
    n = len(ops)
    kinds = "".join(o.kind[0] for o in ops)
    d, s = (ops + [None, None])[:2]
    if not size:
        size = next((o.size for o in ops if o.kind in ("reg", "mem") and o.size), 0)
    target = d is not None and d.kind in ("reg", "mem")
    if op in X86_CONDS_JUMPS and n == 1:
        return jump(d, X86_CONDS[op[1:]])
    if op.startswith("set") and op[3:] in X86_CONDS and n == 1 and target:
        ins = Ins(writes=d.regs, stores=d.kind == "mem", cond=X86_CONDS[op[3:]])
        ins.make = lambda test: P("Set {0} to {1}", d.words, P("{0} if {1}, otherwise {2}", "1", test, "0"))
        return ins
    if op.startswith("cmov") and op[4:] in X86_CONDS and n == 2 and reg(d):
        return reads(when(X86_CONDS[op[4:]], put(d, s.words)), ops)
    if re.fullmatch(r"(movs|stos|lods|scas|cmps)[bwdq]", op) and not n:
        return x86_string(c, op, prefix)
    if re.fullmatch(r"l[gi]dt[lwq]?", op) and n == 1 and d.kind == "mem":
        words = "Load the table of memory segments from the description at {0}" if op[1] == "g" else "Load the table of interrupt handlers from the description at {0}"
        return Ins(P(words, d.address))
    if re.fullmatch(r"s[gi]dt[lwq]?", op) and n == 1 and d.kind == "mem":
        words = "Set {0} to the description of the table of memory segments" if op[1] == "g" else "Set {0} to the description of the table of interrupt handlers"
        return Ins(P(words, memory(d.address)), stores=True)
    if op in ("sahf", "lahf") and not n:
        return Ins(P("Set the flags from {0}", "ah"), flags="lost") if op == "sahf" else Ins(P("Set {0} from the flags", "ah"), writes={"a"})
    if prefix == "rep" and op == "ret" and not n:
        return leave()
    if prefix:
        return None
    if op in ("mov", "movabs") and n == 2 and target and not (d.kind == "mem" and s.kind == "mem"):
        if reg(d) and reg(s) and c.bits == 64 and d.size == 4 and str(d.words) == str(s.words):  # "movl %eax, %eax"
            full = next(name for name, (whole, size) in X86.items() if size == 8 and {whole} == d.regs)
            return put(d, P("{0}, filled up with zeros", s.words)) if full is None else Ins(P("Set {0} to {1}", full, P("{0}, filled up with zeros", s.words)), writes=d.regs)
        return reads(put(d, s.words, kind="set", dest=d, value=s), [s])
    if op == "lea" and n == 2 and reg(d) and s.kind == "mem":
        value = s.value
        return reads(put(d, value, kind="set", dest=d, value=O("imm", value, s.regs)), [s])
    if op == "xchg" and n == 2 and target and s.kind in ("reg", "mem"):
        return Ins(P("Swap the values of {0} and {1}", d.words, s.words), writes=d.regs | s.regs, stores="m" in kinds)
    if op in ("movzx", "movsx", "movsxd") and n == 2 and reg(d) and s.size and s.size < d.size:
        signed = op != "movzx"
        value = P("{0}, keeping its sign" if signed else "{0}, filled up with zeros", s.words)
        return put(d, value)
    wide = dict(cbw=("al", "ax"), cwde=("ax", "eax"), cdqe=("eax", "rax"))
    if op in wide and not n:
        a, b = wide[op]
        return Ins(P("Set {0} to {1}", b, P("{0}, keeping its sign", a)), writes={"a"})
    copies = dict(cwd=("ax", "dx"), cdq=("eax", "edx"), cqo=("rax", "rdx"))
    if op in copies and not n:
        a, b = copies[op]
        return Ins(P("Copy the sign of {0} into every bit of {1}", a, b), writes={"d"}, kind="widen", size=X86[a][1])
    if op in X86_TWO and n == 2 and target:
        words, flags = X86_TWO[op]
        value = d.words
        if op == "sbb" and d.words == s.words:
            return Ins(P("Set {0} to {1}", d.words, P("negative {0}", P("the carry flag"))), writes=d.regs, flags="lost")
        if d.regs == {"sp"} and reg(d) and s.kind == "imm" and op in ("add", "sub"):
            number = int_of(s)
            if number is not None:
                room = (number < 0) == (op == "add")
                words = "Make room for {0} bytes on the stack" if room else "Give back {0} bytes of stack room"
                return Ins(P(words, str(abs(number))), "Prepare", writes={"sp"}, flags="lost", kind="room" if room else "free")
        return reads(change(words, d, s.words, flags=(flags, value, None) if op in ("add", "sub") else (flags, value, None)), ops)
    if op in X86_BITS and n == 2 and target:
        if op == "xor" and d.words == s.words and reg(d):
            return put(d, "0", kind="set", dest=d, value=O("imm", "0"), flags=("and", d.words, None))
        number = int_of(s) if s.kind == "imm" else None
        if d.regs == {"sp"} and op == "and" and number is not None and number < 0 and not (-number) & (-number - 1):
            return Ins(P("Move {0} down to a multiple of {1}", d.words, str(-number)), "Prepare", writes={"sp"}, flags="lost")
        if op == "or" and d.words == s.words:
            return Ins(P("Leave {0} as it is, setting the flags from it", d.words), "Check", flags=("and", d.words, None))
        return reads(put(d, P(X86_BITS[op], d.words, s.words), flags=("and", d.words, None)), ops)
    if op in ("inc", "dec") and n == 1 and target:
        return change("Increase {0} by one" if op == "inc" else "Decrease {0} by one", d, flags=("result", d.words, None))
    if op == "neg" and n == 1 and target:
        return put(d, P("negative {0}", d.words), flags=("result", d.words, None))
    if op == "not" and n == 1 and target:
        return put(d, P("{0} with every bit flipped", d.words))
    if op in ("mul", "imul", "div", "idiv") and n == 1:
        return x86_mul_div(c, op, ops, size)
    if op == "imul" and n in (2, 3) and reg(d):
        if n == 2:
            return reads(change("Multiply {0} by {1}", d, s.words, flags="lost"), ops)
        return put(d, P("{0} times {1}", s.words, ops[2].words), flags="lost")
    if op in ("shl", "sal", "shr", "sar", "rol", "ror") and n in (1, 2) and target:
        by = s.words if n == 2 else "1"
        return put(d, shifted(op, d.words, by), flags=("result", d.words, None) if op[0] == "s" and by != "cl" else "lost")
    if op == "cmp" and n == 2:
        return reads(Ins(P("Compare {0} with {1}", d.words, s.words), "Check", flags=("cmp", d.words, s.words)), ops)
    if op == "test" and n == 2:
        flags = ("test", d.words, s.words)
        return reads(Ins(P("Check the bits set in both {0} and {1}", d.words, s.words), "Check", flags=flags), ops)
    if op == "bt" and n == 2:
        return Ins(P("Copy bit {0} of {1} into the carry flag", s.words, d.words), "Check", flags=("bit", s.words, d.words))
    if op in ("bts", "btr", "btc") and n == 2 and target:
        words = dict(bts="Set bit {1} of {0} to 1", btr="Set bit {1} of {0} to 0", btc="Flip bit {1} of {0}")[op]
        return change(words, d, s.words, flags="lost")
    if op in ("bsf", "tzcnt", "bsr", "popcnt", "lzcnt") and n == 2 and reg(d):
        words = dict(bsf="the number of the lowest bit that is set in {0}", bsr="the number of the highest bit that is set in {0}", popcnt="how many bits are set in {0}",
                     tzcnt="how many zero bits are below the lowest set bit of {0}", lzcnt="how many zero bits are above the highest set bit of {0}")[op]
        return put(d, P(words, s.words), flags="lost")
    if op == "bswap" and n == 1 and reg(d):
        return change("Reverse the order of the bytes in {0}", d)
    if op == "xadd" and n == 2 and target:
        return Ins(P("Add {1} to {0}, and set {1} to what {0} was before", d.words, s.words), writes=d.regs | s.regs, stores=d.kind == "mem", flags="lost")
    if op == "cmpxchg" and n == 2 and target and size:
        acc = {1: "al", 2: "ax", 4: "eax", 8: "rax"}[size]
        return Ins(P("If {0} equals {1}, set {1} to {2}; otherwise set {0} to {1}", acc, d.words, s.words), writes=d.regs | {"a"}, stores=d.kind == "mem", flags="lost")
    if op == "push" and n == 1:
        return Ins(P("Put {0} on the stack", d.words), kind="push", regs=[d], writes={"sp"})
    if op == "pop" and n == 1 and target:
        return Ins(P("Take {0} off the stack", d.words), kind="pop", regs=[d], writes=d.regs | {"sp"})
    if op in ("pusha", "pushad", "popa", "popad") and not n:
        return Ins(P("Put all the general registers on the stack" if op.startswith("push") else "Take all the general registers back off the stack"), writes={"*"} if op.startswith("pop") else {"sp"})
    if op in ("pushf", "pushfd", "pushfq") and not n:
        return Ins(P("Put the flags on the stack"), writes={"sp"})
    if op in ("popf", "popfd", "popfq") and not n:
        return Ins(P("Take the flags back off the stack"), writes={"sp"}, flags="lost")
    if op == "call" and n == 1:
        return call(d)
    if op == "jmp" and n == 1:
        return jump(d)
    if op in ("jcxz", "jecxz", "jrcxz") and n == 1:
        name = dict(jcxz="cx", jecxz="ecx", jrcxz="rcx")[op]
        return Ins(P("If {0}, {1}", P(BINARY["=="], name, "0"), inside(jump(d).text)), "Check", kind="jump", target=d)
    if op in ("loop", "loope", "loopne", "loopz", "loopnz") and n == 1:
        cx = {64: "rcx", 32: "ecx", 16: "cx"}[c.bits]
        test = P(BINARY["!="], cx, "0")
        if op != "loop":
            test = P("{0} and {1}", test, P("the last check says {0}", SAYS["eq" if op in ("loope", "loopz") else "ne"]))
        return Ins(sentences(P("Subtract {1} from {0}", cx, "1"), P("If {0}, {1}", test, inside(jump(d).text))), "Loop", writes={"c"}, kind="jump", target=d)
    if op in ("ret", "retn", "retf"):
        if not n:
            return leave()
        return Ins(P("Leave this function and take {0} more bytes off the stack", d.words), "Return", kind="ret")
    if op == "leave" and not n:
        bp, sp = ("rbp", "rsp") if c.bits == 64 else ("ebp", "esp")
        return Ins(P("Give back this function’s stack room and put back {0}", bp), "Prepare", writes={"bp", "sp"})
    if op == "enter" and n == 2 and int_of(s) == 0:
        bp = "rbp" if c.bits == 64 else "ebp"
        return Ins(P("Save {0}, use it to mark this function’s part of the stack and make room for {1} bytes there", bp, d.words), "Prepare", writes={"bp", "sp"})
    if op in ("iret", "iretd", "iretq") and not n:
        return Ins(P("Return from the interrupt"), "Return", kind="ret")
    if op in ("int3",) and not n or op == "int" and n == 1 and int_of(d) == 3:
        return Ins(P("Stop here so that a debugging tool can look"), flags="lost")
    if op == "int" and n == 1:
        if int_of(d) == 0x80:
            return Ins(None, kind="syscall", writes={"a"}, flags="lost")
        return Ins(P("Interrupt the program with number {0}, which hands control to the system", d.words), writes={"*"}, flags="lost")
    if op == "syscall" and not n:
        return Ins(None, kind="syscall", writes={"a", "c", "r11"}, flags="lost")
    if op in ("nop",):
        return NOTHING()
    if op == "hlt" and not n:
        return Ins(P("Stop the processor until an interrupt wakes it"))
    if op == "ud2" and not n:
        return STOP()
    if op == "pause" and not n:
        return Ins(P("Tell the processor that this is a waiting loop"), "Prepare")
    if op in ("endbr64", "endbr32") and not n:
        return Ins(P("Mark a place that jumps and calls are allowed to land on"), "Prepare")
    if op in ("cpuid",) and not n:
        return Ins(P("Ask the processor about itself"), writes={"a", "b", "c", "d"})
    if op in ("rdtsc", "rdtscp") and not n:
        return Ins(P("Read the processor’s cycle counter into {0} and {1}", "edx", "eax"), writes={"a", "c", "d"})
    if op in ("mfence", "lfence", "sfence") and not n:
        words = dict(mfence="Wait until earlier reads and writes of memory are finished", lfence="Wait until earlier reads of memory are finished", sfence="Wait until earlier writes to memory can be seen")
        return Ins(P(words[op]))
    if op in FLAG_SETTERS and not n:
        flags = "lost" if op in ("clc", "stc", "cmc") else None
        return Ins(P(FLAG_SETTERS[op]), "Prepare", flags=flags)
    if op in ("rdsspd", "rdsspq") and n == 1 and reg(d):
        return put(d, P("the pointer of the shadow stack, which guards the return addresses"))
    if op in ("incsspd", "incsspq") and n == 1:
        return Ins(P("Move the pointer of the shadow stack past {0} entries", d.words))
    if op == "rstorssp" and n == 1 and d.kind == "mem":
        return Ins(P("Switch to the shadow stack that is described at {0}", d.address), flags="lost")
    if op == "saveprevssp" and not n:
        return Ins(P("Leave a note on the previous shadow stack so that it can be switched back to"))
    if op in ("stmxcsr", "fnstcw", "fstcw") and n == 1 and d.kind == "mem":
        words = "Set {0} to the settings of the SSE arithmetic" if op == "stmxcsr" else "Set {0} to the settings of the x87 arithmetic"
        return Ins(P(words, d.words), stores=True)
    if op in ("ldmxcsr", "fldcw") and n == 1 and d.kind == "mem":
        words = "Set the settings of the SSE arithmetic from {0}" if op == "ldmxcsr" else "Set the settings of the x87 arithmetic from {0}"
        return Ins(P(words, d.words))
    if op == "in" and n == 2 and reg(d):
        return put(d, P("what hardware port {0} sends", s.words))
    if op == "out" and n == 2:
        return Ins(P("Send {0} to hardware port {1}", s.words, d.words))
    return x86_vector(c, op, ops) if n in (2, 3) else None


X86_CONDS_JUMPS = {"j" + k for k in X86_CONDS}


# ---- ARM, 32 and 64 bit ----
ARM_BASES = """mov movs mvn movw movt movz movk movn add adc sub sbc rsb rsc neg mul mla mls and orr eor bic orn eon lsl lsr asr ror rrx cmp cmn tst teq ldr str ldrb strb ldrh strh
ldrsb ldrsh ldrd strd ldm ldmia ldmib ldmda ldmdb ldmfd ldmea ldmed ldmfa stm stmia stmib stmda stmdb stmfd stmea stmed stmfa push pop b bl bx blx svc swi nop wfi wfe sev yield dmb dsb isb
cbz cbnz adr vldmia vstmia vldmdb vstmdb uadd8 sel hint vld1 vst1 vcmpe clz rbit rev rev16 revsh uxtb uxth sxtb sxth ubfx sbfx bfi bfc udiv sdiv umull smull umlal smlal mrs msr pld ldrex strex fmrx fmxr vmsr bkpt vldr vstr vmov vadd vsub vmul vdiv vcmp vmrs vpush vpop vcvt vneg vabs vsqrt""".split()
FLAGGED = set("mov mvn add adc sub sbc rsb rsc neg mul mla and orr eor bic orn lsl lsr asr ror rrx umull smull".split())
LOADS = dict(ldr=(0, False), ldrb=(1, False), ldrh=(2, False), ldrsb=(1, True), ldrsh=(2, True), ldrsw=(4, True), ldur=(0, False), ldurb=(1, False), ldurh=(2, False), ldursb=(1, True),
             ldursh=(2, True), ldursw=(4, True), ldar=(0, False), ldarb=(1, False), ldarh=(2, False))
STORES = dict(str=0, strb=1, strh=2, stur=0, sturb=1, sturh=2, stlr=0, stlrb=1, stlrh=2)


def arm32_name(op):
    """(plain name, condition, sets flags, mode) of an ARM 32 mnemonic, such as addseq or ldreqb."""
    op = re.sub(r"\.[wn]$", "", op)
    if op in ARM_BASES:
        return (op[:-1], None, True) if op == "movs" else (op, None, False)
    for base in sorted(ARM_BASES, key=len, reverse=True):
        if not op.startswith(base):
            continue
        rest = op[len(base):]
        flag = "s" if base in FLAGGED else ""
        if flag and rest == "s":
            return base, None, True
        if rest in ARM_CONDS:
            return base, ARM_CONDS[rest], False
        if flag and len(rest) == 3 and rest[0] == "s" and rest[1:] in ARM_CONDS:
            return base, ARM_CONDS[rest[1:]], True
        if flag and len(rest) == 3 and rest[2] == "s" and rest[:2] in ARM_CONDS:
            return base, ARM_CONDS[rest[:2]], True
    old = re.fullmatch(r"(ldr|str)(\w\w)(b|h|sb|sh|d)", op) or re.fullmatch(r"(ldm|stm)(\w\w)(ia|ib|da|db|fd|ea|ed|fa)", op)
    if old and old[2] in ARM_CONDS:
        return old[1] + old[3], ARM_CONDS[old[2]], False
    return None, None, False


def arm_address(c, o, size):
    """The words for the memory an ARM load or store uses, and what changes its base: (words, step before, step after)."""
    before = after = None
    address = o.address
    if o.writeback == "before":
        address = o.base  # it has been moved by then
    if o.writeback:
        down = str(o.offset).startswith("-")
        step = P("Subtract {1} from {0}", o.base, str(o.offset)[1:]) if down else P("Add {1} to {0}", o.base, o.offset)
        if o.writeback == "before":
            before = step
        else:
            after = step
    return memory(address, size), before, after


def chain(*steps):
    steps = [s for s in steps if s]
    return sentences(steps[0], *steps[1:])


def arm_move(c, op, ops, size_of):
    """Loads and stores."""
    d = ops[0]
    if op in LOADS and len(ops) >= 2 and reg(d):
        s = ops[1]
        size, signed = LOADS[op]
        size = size or d.size
        if s.kind == "literal":
            return reads(put(d, s.words, kind="set", dest=d, value=s), [s]) if op == "ldr" else None
        if s.kind in ("name", "local") and len(ops) == 2 and op == "ldr":
            return put(d, memory(s.words, size), kind="set", dest=d, value=s)
        if s.kind != "mem" or len(ops) != 2:
            return None
        words, before, after = arm_address(c, s, size)
        if s.base == "sp" and s.writeback == "after" and not signed and size == d.size and (int_of(O("imm", s.offset)) or 0) > 0:
            return Ins(P("Take {0} off the stack", d.words), kind="pop", regs=[d], writes=d.regs | {"sp"})
        value = P("{0}, keeping its sign", words) if signed else words
        set_ = P("Set {0} to {1}", d.words, value)
        if "15" in d.regs and c.arch == "a32":
            return None if op != "ldr" else Ins(P("Continue at the address held in {0}", words), "Exit", kind="ret")
        ins = Ins(chain(before, set_, after), writes=d.regs | (s.base_regs if s.writeback else set()))
        if not s.writeback:
            ins.kind, ins.dest, ins.value = "set", d, s
        return reads(ins, [s])
    if op in STORES and len(ops) == 2 and reg(d) and ops[1].kind == "mem":
        size = STORES[op] or d.size
        words, before, after = arm_address(c, ops[1], size)
        if ops[1].base == "sp" and ops[1].writeback == "before" and size == d.size and (int_of(O("imm", ops[1].offset)) or 0) < 0:
            return Ins(P("Put {0} on the stack", d.words), kind="push", regs=[d], writes={"sp"})
        value = d.words if size >= d.size else low(d.words, size, False).parts[0]
        return Ins(chain(before, P("Set {0} to {1}", words, value), after), writes=ops[1].base_regs if ops[1].writeback else (), stores=True)
    if op in ("ldp", "stp", "ldrd", "strd", "ldpsw", "ldnp", "stnp") and len(ops) == 3 and reg(d) and reg(ops[1]) and ops[2].kind == "mem":
        e, m = ops[1], ops[2]
        total = str(8 if op in ("ldrd", "strd", "ldpsw") else d.size * 2)
        words, before, after = arm_address(c, m, 0)
        words = P("the {0} bytes of memory at {1}", total, m.base if m.writeback == "before" else m.address)
        load = op.startswith("ld")
        if m.base == "sp" and m.writeback and op != "ldpsw":
            number = int_of(O("imm", m.offset))
            if number is not None and (number < 0) != load:
                return Ins(P("Take {0} off the stack" if load else "Put {0} on the stack", P("{0} and {1}", d.words, e.words)), kind="pop" if load else "push", regs=[d, e], writes=(d.regs | e.regs if load else set()) | {"sp"})
        text = P("Set {0} and {1} from {2}, one after the other", d.words, e.words, words) if load else P("Set {0} to {1} and {2}, one after the other", words, d.words, e.words)
        ins = Ins(chain(before, text, after), writes=(d.regs | e.regs if load else set()) | (m.base_regs if m.writeback else set()), stores=not load)
        if m.base == "sp" and not m.writeback:
            ins.kind, ins.regs, ins.at = "unsave" if load else "save", [d, e], str(m.address)
        return ins
    return None


def arm_many(c, op, ops, listed_regs):
    """push, pop, ldm and stm."""
    if op in ("push", "vpush") and len(ops) == 1 and ops[0].kind == "list":
        return Ins(P("Put {0} on the stack", listed(o.words for o in ops[0].items)), kind="push", regs=ops[0].items, writes={"13"})
    if op in ("pop", "vpop") and len(ops) == 1 and ops[0].kind == "list":
        return pop(c, ops[0].items)
    m = re.fullmatch(r"v?(ldm|stm)(ia|ib|da|db|fd|ea|ed|fa)?", op)
    if not m or len(ops) != 2 or ops[1].kind != "list" or not reg(ops[0]):
        return None
    base, mode, items = ops[0], m[2] or "ia", ops[1].items
    load = m[1] == "ldm"
    mode = dict(fd="ia" if load else "db", ea="db" if load else "ia", ed="ib" if load else "da", fa="da" if load else "ib").get(mode, mode)
    if mode not in ("ia", "db"):
        return None
    back = getattr(base, "bang", False)
    if base.regs == {"13"} and back and (load and mode == "ia" or not load and mode == "db"):
        return pop(c, items) if load else Ins(P("Put {0} on the stack", listed(o.words for o in items)), kind="push", regs=items, writes={"13"})
    values = listed(o.words for o in items)
    start = memory(base.words)
    if len(items) == 1 and mode == "ia":
        text = P("Set {0} to {1}", values, start) if load else P("Set {0} to {1}", start, values)
        if back:
            text = sentences(text, P("Then move {0} past it", base.words))
        return Ins(text, writes=(items[0].regs if load else set()) | (base.regs if back else set()), stores=not load)
    if mode == "db":
        start = P("the memory just before {0}", base.words)
    text = P("Set {0} from {1}, one after the other", values, start) if load else P("Set {0}, one after the other, to {1}", start, values)
    if back:
        text = sentences(text, P("Then move {0} past them", base.words))
    writes = set().union(*(o.regs for o in items)) if load else set()
    return Ins(text, writes=writes | (base.regs if back else set()), stores=not load)


def pop(c, items):
    names = listed(o.words for o in items if "15" not in o.regs)
    writes = set().union(*(o.regs for o in items)) | {"13"}
    if any("15" in o.regs for o in items):
        words = sentences(P("Take {0} off the stack", names), P("Leave this function")) if names else P("Leave this function")
        return Ins(words, "Return", writes=writes, kind="ret", regs=items)
    return Ins(P("Take {0} off the stack", names), kind="pop", regs=items, writes=writes)


ARM_PLAIN = dict(add="+", sub="-", mul="*", orr="|", eor="^")


def arm_value(o):
    return o.words


def arm_math(c, op, ops, flags):
    """Sums and bit work. `flags`: the flags are set from the result."""
    d = ops[0]
    if not reg(d) or len(ops) < 2:
        return None
    if len(ops) == 2 and op in ("add", "adc", "sub", "sbc", "and", "orr", "eor", "bic", "mul", "lsl", "lsr", "asr", "ror"):
        ops = [d, d, ops[1]]
    s = ops[1]
    t = ops[2] if len(ops) > 2 else None
    state = ("result", d.words, None) if flags else None
    zr = "zr" in d.regs
    if op in ("add", "sub") and len(ops) == 3:
        if flags and op == "sub":
            state = ("cmp", s.words, t.words) if d.regs != s.regs and d.regs != t.regs and not zr else ("result", d.words, None)
        if d.regs & {"sp", "13"} and c.arch in ("a32", "a64") and d.words == "sp" and s.words == "sp" and t.kind == "imm" and int_of(t) is not None:
            number = int_of(t)
            room = (number < 0) == (op == "add")
            return Ins(P("Make room for {0} bytes on the stack" if room else "Give back {0} bytes of stack room", str(abs(number))), "Prepare", writes=d.regs, kind="room" if room else "free")
        if d.words == s.words:
            return reads(change("Add {1} to {0}" if op == "add" else "Subtract {1} from {0}", d, t.words, flags=state), ops[1:])
        return reads(put(d, P(BINARY[ARM_PLAIN[op]], s.words, t.words), flags=state), ops[1:])
    values = dict(adc="{0} plus {1} plus the carry flag", sbc="{0} minus {1}, minus 1 more if the carry flag is clear", rsb="{1} minus {0}", rsc="{1} minus {0}, minus 1 more if the carry flag is clear",
                  orr="the bits set in {0} or {1}", eor="the bits set in only one of {0} and {1}", bic="{0} without the bits set in {1}", orn="{0} combined with {1} with every bit flipped",
                  eon="the bits set in only one of {0} and {1} with every bit flipped", mul="{0} times {1}")
    values["and"] = "the bits set in both {0} and {1}"
    if op in values and len(ops) == 3:
        if op == "mul" and s.words == d.words:
            return reads(change("Multiply {0} by {1}", d, t.words, flags=state), ops[1:])
        if op == "rsb" and t.kind == "imm" and int_of(t) == 0:
            return put(d, P("negative {0}", s.words), flags=state)
        if flags and op in ("and", "bic"):
            state = ("and", d.words, None)
        return reads(put(d, P(values[op], s.words, t.words), flags=state), ops[1:])
    if op in ("lsl", "lsr", "asr", "ror") and len(ops) == 3:
        return put(d, shifted(op, s.words, t.words), flags=state)
    if op in ("neg", "mvn") and len(ops) == 2:
        return put(d, P("negative {0}" if op == "neg" else "{0} with every bit flipped", s.words), flags=state)
    if op in ("mla", "madd", "mls", "msub") and len(ops) == 4:
        product = P("{0} times {1}", s.words, t.words)
        add = op in ("mla", "madd")
        return put(d, P("{0} plus {1}", product, ops[3].words) if add else P("{0} minus {1}", ops[3].words, P("({0})", product)), flags=state)
    if op in ("mneg",) and len(ops) == 3:
        return put(d, P("negative {0}", P("({0})", P("{0} times {1}", s.words, t.words))))
    if op in ("sdiv", "udiv") and len(ops) in (2, 3):
        a, b = (d, s) if len(ops) == 2 else (s, t)
        value = P("{0} divided by {1}, dropping the remainder", a.words, b.words)
        return put(d, P("{0}, counting both as never negative", value) if op == "udiv" else value)
    if op in ("smulh", "umulh") and len(ops) == 3:
        value = P("the upper half of {0} times {1}", s.words, t.words)
        return put(d, P("{0}, counting both as never negative", value) if op == "umulh" else value)
    if c.arch == "a64" and op in ("smull", "umull", "smnegl", "umnegl") and len(ops) == 3:
        product = P("{0} times {1}", s.words, t.words)
        if op[0] == "u":
            product = P("{0}, counting both as never negative", product)
        return put(d, P("negative {0}", P("({0})", product)) if "neg" in op else product)
    if op in ("smaddl", "umaddl", "smsubl", "umsubl") and len(ops) == 4:
        product = P("{0} times {1}", s.words, t.words)
        if op[0] == "u":
            product = P("{0}, counting both as never negative", product)
        return put(d, P("{0} plus {1}", P("({0})", product), ops[3].words) if "add" in op else P("{0} minus {1}", ops[3].words, P("({0})", product)))
    if op in ("umull", "smull", "umlal", "smlal") and len(ops) == 4 and reg(s):
        product = P("{0} times {1}", t.words, ops[3].words)
        if op[0] == "u":
            product = P("{0}, counting both as never negative", product)
        if op.endswith("lal"):
            return Ins(P("Add {0} to the number whose low half is {1} and high half is {2}", product, d.words, s.words), writes=d.regs | s.regs)
        return Ins(P("Work out {0}: the high half goes into {1}, the low half into {2}", product, s.words, d.words), writes=d.regs | s.regs, flags=("result", d.words, None) if flags else None)
    return None


def arm(c, name, ops, suffix_cond, flags):
    """One ARM instruction without its condition. `name` is the plain mnemonic."""
    n = len(ops)
    d, s = (ops + [None, None])[:2]
    a64 = c.arch == "a64"
    if name in ("push", "pop", "vpush", "vpop") or re.fullmatch(r"v?(ldm|stm)(ia|ib|da|db|fd|ea|ed|fa)?", name):
        return arm_many(c, name, ops, None)
    if name in LOADS or name in STORES or name in ("ldp", "stp", "ldrd", "strd", "ldpsw", "ldnp", "stnp"):
        return arm_move(c, name, ops, None) if ops else None
    if name in ("vldr", "vstr") and n == 2 and reg(d):
        return arm_move(c, "ldr" if name == "vldr" else "str", ops, None)
    if name == "nop" and not n:
        return NOTHING()
    if name == "b" and n == 1:
        return jump(d)
    if name == "bl" and n == 1:
        return call(d)
    if name == "blx" and n == 1:
        return call(d)
    if name in ("bx", "br") and n == 1:
        if "14" in d.regs and c.arch == "a32" or "30" in d.regs and a64:
            return leave()
        return jump(d) if reg(d) else None
    if name == "blr" and n == 1 and reg(d):
        return call(d)
    if name in ("ret", "retaa", "retab") and a64:
        if not n or "30" in d.regs:
            return leave()
        return jump(d)
    if name == "eret" and not n:
        return Ins(P("Return from the interrupt"), "Return", kind="ret")
    if name in ("cbz", "cbnz") and n == 2 and reg(d):
        return reads(Ins(P("If {0}, {1}", P(BINARY["==" if name == "cbz" else "!="], d.words, "0"), inside(jump(s).text)), "Check", kind="jump", target=s), [d])
    if name in ("tbz", "tbnz") and n == 3:
        test = P("bit {0} of {1} is {2}", s.words, d.words, "0" if name == "tbz" else "1")
        return Ins(P("If {0}, {1}", test, inside(jump(ops[2]).text)), "Check", kind="jump", target=ops[2])
    if name in ("svc", "swi") and n == 1 and int_of(d) not in (0, 0x80):
        return Ins(P("Ask the system for a service, with the number {0} in the instruction", d.words), writes={"0"}, flags="lost")
    if name in ("svc", "swi") and n == 1:
        return Ins(None, kind="syscall", writes={"0"}, flags="lost", number=int_of(d))
    if name in ("cmp", "cmn", "tst", "teq") and n == 2:
        if name == "cmp":
            return reads(Ins(P("Compare {0} with {1}", d.words, s.words), "Check", flags=("cmp", d.words, s.words)), ops)
        if name == "cmn":
            return reads(Ins(P("Compare {0} with {1}", d.words, P("negative {0}", s.words)), "Check", flags=("plus", d.words, s.words)), ops)
        if name == "tst":
            return reads(Ins(P("Check the bits set in both {0} and {1}", d.words, s.words), "Check", flags=("test", d.words, s.words)), ops)
        value = P("the bits set in only one of {0} and {1}", d.words, s.words)
        return reads(Ins(P("Check {0}", value), "Check", flags=("result", value, None)), ops)
    if name == "mov" and n == 2 and reg(d):
        if "15" in d.regs and c.arch == "a32":
            return leave() if "14" in s.regs else None
        if d.words == s.words and not flags:
            if c.arch == "a64" and d.size == 4:  # writing a "w" register clears the upper half of the whole one
                return put(d, P("{0}, filled up with zeros", s.words))
            return NOTHING()
        return reads(put(d, s.words, flags=("result", d.words, None) if flags else None, kind="set", dest=d, value=s), [s])
    if name == "movw" and n == 2 and reg(d):
        return put(d, s.words, kind="set", dest=d, value=s)
    if name in ("movz", "movn") and n == 2 and reg(d):
        value = s.words if name == "movz" else P("{0} with every bit flipped", s.words)
        return put(d, value, kind="set", dest=d, value=s)
    if name == "movk" and n == 2 and reg(d) and s.kind == "shift":
        first = int_of(O("imm", s.amount))
        if first is None:
            return None
        return Ins(P("Put {0} into bits {1} to {2} of {3}, keeping the others", s.value, str(first), str(first + 15), d.words), writes=d.regs)
    if name == "movk" and n == 2 and reg(d):
        return Ins(P("Put {0} into bits {1} to {2} of {3}, keeping the others", s.words, "0", "15", d.words), writes=d.regs)
    if name == "movt" and n == 2 and reg(d):
        return Ins(P("Put {0} into bits {1} to {2} of {3}, keeping the others", s.words, "16", "31", d.words), writes=d.regs, kind="high", dest=d, value=s)
    if name == "adr" and n == 2 and reg(d):  # 32-bit ARM counts from the program counter, which is a little ahead
        value = away(s.words, "here" if a64 else "counter") or (s.words if getattr(s, "placed", False) else P("the address of {0}", s.words))
        return put(d, value, kind="set", dest=d, value=O("imm", value))
    if name == "adrp" and n == 2 and reg(d):
        value = away(s.words, "block") or P("the address of the 4096-byte block that holds {0}", re.sub(r"@PAGE$", "", str(s.words)))
        return put(d, value, kind="page", dest=d, value=O("imm", value), symbol=re.sub(r"@(?:GOT)?PAGE$|^:got:", "", str(s.words)))
    if name in ("csel", "csinc", "csinv", "csneg") and n == 4 and reg(d) and ops[3].kind == "cond":
        cond = ops[3].cond
        other = dict(csel="{0}", csinc="{0} plus 1", csinv="{0} with every bit flipped", csneg="negative {0}")[name]
        if "zr" in ops[2].regs or str(ops[2].words) == "0" and name != "csel":
            other = dict(csel="{0}", csinc="1", csinv="{0} with every bit flipped", csneg="negative {0}")[name]
        value = ops[2].words if name == "csel" else P(other, ops[2].words)
        ins = Ins(writes=d.regs, cond=cond)
        ins.make = lambda test: P("Set {0} to {1}", d.words, P("{0} if {1}, otherwise {2}", ops[1].words, test, value))
        return ins
    if name in ("cset", "csetm") and n == 2 and reg(d) and s.kind == "cond":
        ins = Ins(writes=d.regs, cond=s.cond)
        ins.make = lambda test: P("Set {0} to {1}", d.words, P("{0} if {1}, otherwise {2}", "1" if name == "cset" else "-1", test, "0"))
        return ins
    if name in ("cinc", "cinv", "cneg") and n == 3 and reg(d) and ops[2].kind == "cond":
        other = dict(cinc="{0} plus 1", cinv="{0} with every bit flipped", cneg="negative {0}")[name]
        ins = Ins(writes=d.regs, cond=ops[2].cond)
        ins.make = lambda test: P("Set {0} to {1}", d.words, P("{0} if {1}, otherwise {2}", P(other, s.words), test, s.words))
        return ins
    if name in ("ccmp", "ccmn") and n == 4 and ops[3].kind == "cond":
        other = s.words if name == "ccmp" else P("negative {0}", s.words)
        ins = Ins(tag="Check", cond=ops[3].cond, flags="lost")
        ins.make = lambda test: P("If {0}: compare {1} with {2}. Otherwise set the flags to {3}", test, d.words, other, ops[2].words)
        return ins
    if name in ("uxtb", "uxth", "uxtw", "sxtb", "sxth", "sxtw") and n == 2 and reg(d):
        return put(d, low(s.words, dict(b=1, h=2, w=4)[name[-1]], name[0] == "s"))
    if name in ("clz", "rbit", "rev", "rev16", "rev32", "revsh") and n == 2 and reg(d):
        words = dict(clz="how many zero bits are above the highest set bit of {0}", rbit="{0} with the order of its bits reversed", rev="{0} with the order of its bytes reversed",
                     rev16="{0} with the two bytes in each 2-byte piece swapped", rev32="{0} with the order of the bytes reversed in each 4-byte half",
                     revsh="the two lowest bytes of {0} swapped, keeping the sign")[name]
        return put(d, P(words, s.words))
    if name in ("ubfx", "sbfx") and n == 4 and reg(d):
        value = P("{1} bits of {0}, starting at bit {2}", s.words, ops[3].words, ops[2].words)
        return put(d, P("{0}, keeping its sign", value) if name == "sbfx" else value)
    if name == "bfi" and n == 4 and reg(d):
        return change("Put the lowest {2} bits of {1} into {0}, starting at bit {3}", d, s.words, ops[3].words, ops[2].words)
    if name == "bfxil" and n == 4 and reg(d):
        return change("Put {2} bits of {1}, starting at bit {3}, into the lowest bits of {0}", d, s.words, ops[3].words, ops[2].words)
    if name == "bfc" and n == 3 and reg(d):
        return change("Set {1} bits of {0} to 0, starting at bit {2}", d, ops[2].words, s.words)
    if name in ("ubfiz", "sbfiz") and n == 4 and reg(d):
        value = P("the lowest {1} bits of {0}, moved left by {2}", s.words, ops[3].words, ops[2].words)
        return put(d, P("{0}, keeping its sign", value) if name == "sbfiz" else value)
    if name == "rrx" and n == 2 and reg(d):
        return put(d, P("{0} moved right by one bit, with the carry flag coming in at the top", s.words), flags="lost" if flags else None)
    if name == "extr" and n == 4 and reg(d):
        return put(d, P("the bits of {0} and {1} joined, taken from bit {2} on", s.words, ops[2].words, ops[3].words))
    if name in ("ldrex", "ldxr", "ldaxr", "ldrexb", "ldxrb", "ldaxrb", "ldrexh", "ldxrh", "ldaxrh") and n == 2 and reg(d) and s.kind == "mem":
        size = 1 if name.endswith("b") else 2 if name.endswith("h") else d.size
        return put(d, P("{0}, watching whether others change it", memory(s.address, size)))
    if name in ("strex", "stxr", "stlxr", "strexb", "stxrb", "stlxrb", "strexh", "stxrh", "stlxrh") and n == 3 and reg(d) and ops[2].kind == "mem":
        size = 1 if name.endswith("b") else 2 if name.endswith("h") else s.size
        return Ins(P("Set {0} to {1} if nothing else changed it since it was read. Set {2} to 0 if that worked, otherwise 1", memory(ops[2].address, size), s.words, d.words), writes=d.regs, stores=True)
    if name in ("prfm", "pld", "pldw", "prfum") and n >= 1:
        m = ops[-1]
        return Ins(P("Tell the processor that {0} will be needed soon", memory(m.address)), "Prepare") if m.kind == "mem" else None
    waits = dict(dmb="Keep earlier and later uses of memory in that order", dsb="Wait until earlier uses of memory are finished", isb="Make the processor fetch the following instructions afresh")
    if name in waits and n <= 1:
        return Ins(P(waits[name]))
    if name in ("wfi", "wfe") and not n:
        return Ins(P("Wait for an interrupt" if name == "wfi" else "Wait for an event"))
    if name == "sev" and not n:
        return Ins(P("Wake other processors that are waiting for an event"))
    if name == "yield" and not n:
        return Ins(P("Tell the processor that this is a waiting loop"), "Prepare")
    if name in ("brk", "bkpt"):
        return Ins(P("Stop here so that a debugging tool can look"), flags="lost")
    if name == "udf":
        return STOP()
    if name == "uadd8" and n == 3 and reg(d):
        return put(d, sides(P("{0} plus {1}", s.words, ops[2].words), 4), flags="lost")
    if name == "sel" and n == 3 and reg(d):
        return put(d, P("each byte from {0} where the sum before set its mark, otherwise from {1}", s.words, ops[2].words))
    if name == "hint" and n == 1 and int_of(d) in (32, 34, 36, 38):
        return Ins(P("Mark a place that jumps and calls are allowed to land on"), "Prepare")
    if name == "bti" and n <= 1:
        return Ins(P("Mark a place that jumps and calls are allowed to land on"), "Prepare")
    if name in ("paciasp", "pacibsp") and not n:
        return Ins(P("Sign the return address, so that changing it can be noticed"), "Prepare", writes={"30"})
    if name in ("autiasp", "autibsp") and not n:
        return Ins(P("Check that the return address was not changed"), "Prepare", writes={"30"})
    if name in ("mrs", "fmrx", "vmrs") and n == 2 and reg(d) and str(s.words).lower() != "fpscr" or name == "fmrx" and n == 2 and reg(d):
        return put(d, P("the processor setting {0}", s.words))
    if name in ("msr", "fmxr", "vmsr") and n == 2:
        return Ins(P("Set the processor setting {0} to {1}", d.words, s.words), flags="lost")
    return arm_float(c, name, ops) or (arm_math(c, name, ops, flags) if ops else None)


def arm_float(c, name, ops):
    """Decimal numbers and the wide registers."""
    n = len(ops)
    if not n:
        return None
    d, s = (ops + [None])[:2]
    plain, kind = (name.split(".", 1) + [""])[:2]
    lanes = d.lanes if hasattr(d, "lanes") else 0
    if plain in ("fmov", "vmov") and n == 2:
        return put(d, s.words)
    if plain == "vmov" and n == 3 and reg(d):
        return Ins(P("Set {0} and {1} to {2} and {3}", d.words, s.words, ops[2].words, ops[2].words), writes=d.regs | s.regs) if False else None
    if plain == "mov" and lanes and n == 2:
        return put(d, s.words)
    if plain in ("not", "mvn") and n == 2 and lanes:
        return put(d, sides(P("{0} with every bit flipped", s.words), lanes))
    if plain in ("bic", "orn") and n == 3 and lanes:
        value = P("{0} without the bits set in {1}", s.words, ops[2].words) if plain == "bic" else P("the bits set in {0} or {1}", s.words, P("{0} with every bit flipped", ops[2].words))
        return put(d, sides(value, lanes))
    if plain in ("movi", "dup") and n == 2 and lanes:
        return Ins(P("Set each of the {0} pieces of {1} to {2}", str(lanes), d.words, s.words), writes=d.regs)
    if plain in ("fadd", "fsub", "fmul", "fdiv", "vadd", "vsub", "vmul", "vdiv", "add", "sub", "mul", "and", "orr", "eor") and n in (2, 3):
        vector = plain[0] in "fv" or lanes
        if not vector or not (reg(d) and (d.float or lanes)):
            return None
        a, b = (d, s) if n == 2 else (s, ops[2])
        what = dict(add="+", sub="-", mul="*", div="/").get(plain.lstrip("fv"))
        value = P(BINARY[what], a.words, b.words) if what else P({"and": "the bits set in both {0} and {1}", "orr": "the bits set in {0} or {1}", "eor": "the bits set in only one of {0} and {1}"}[plain], a.words, b.words)
        floating = plain[0] == "f" or kind.startswith("f")
        if plain[0] == "v":
            sizes = {"8": 1, "16": 2, "32": 4, "64": 8}
            each = sizes.get(re.sub(r"\D", "", kind))
            lanes = d.size // each if each and d.size > each else 0
        return put(d, sides(value, lanes, floating) if lanes else value)
    if lanes and reg(d):
        return arm_lanes(name, ops, lanes)
    if plain in ("addv", "umaxv", "uminv") and n == 2 and reg(d) and getattr(s, "lanes", 0):
        words = dict(addv="the sum of the {0} pieces of {1}", umaxv="the largest of the {0} pieces of {1}, without a sign", uminv="the smallest of the {0} pieces of {1}, without a sign")[plain]
        return put(d, P(words, str(s.lanes), s.words))
    if name == "fcvt" and n == 2 and reg(d):
        return put(d, P("{0} converted to {1}", s.words, P("a decimal number of {0} bytes", str(d.size))))
    if name == "dc" and n == 2 and str(d.words).lower() == "zva":
        return Ins(P("Fill the block of memory that holds address {0} with zeros", s.words), stores=True)
    if plain in ("fmadd", "fmsub") and n == 4 and reg(d):
        product = P("{0} times {1}", s.words, ops[2].words)
        return put(d, P("{0} plus {1}", product, ops[3].words) if plain == "fmadd" else P("{0} minus {1}", ops[3].words, P("({0})", product)))
    if plain in ("fsqrt", "vsqrt", "fabs", "vabs", "fneg", "vneg") and n == 2 and reg(d) and not lanes:
        words = "the square root of {0}" if "sqrt" in plain else "{0} without its sign" if "abs" in plain else "negative {0}"
        whole = re.fullmatch(r"[siu](8|16|32|64)", kind)  # several whole numbers in one wide register
        if whole and plain in ("vabs", "vneg") and d.size * 8 > int(whole[1]):
            return put(d, sides(P(words, s.words), d.size * 8 // int(whole[1])))
        return put(d, P(words, s.words))
    if plain in ("scvtf", "ucvtf", "fcvtzs", "fcvtzu") and n == 2 and reg(d) and not lanes:
        value = s.words if plain != "ucvtf" else P("the never negative number {0}", s.words)
        kind_ = P("a decimal number") if plain.endswith("cvtf") else P("a whole number that is never negative" if plain == "fcvtzu" else "a whole number")
        return put(d, P("{0} converted to {1}", value, kind_))
    if plain in ("fcmp", "fcmpe", "vcmp", "vcmpe") and n == 2:
        return Ins(P("Compare {0} with {1}", d.words, s.words), "Check", flags=("float", d.words, s.words))
    if plain == "vmrs" and n == 2 and str(s.words).lower() == "fpscr" and str(d.words).lower() == "apsr_nzcv":
        return Ins(P("Use the outcome of the last comparison of decimal numbers for the next conditions"), "Prepare", keeps=True)
    if plain in ("ld1", "vld1", "st1", "vst1") and n == 2 and d.kind == "list" and s.kind == "mem":
        values = listed(o.words for o in d.items)
        words, before, after = arm_address(c, s, getattr(d, "total", 0))
        load = "ld" in plain
        text = P("Set {0} from {1}, one after the other", values, words) if load else P("Set {0}, one after the other, to {1}", words, values)
        return Ins(chain(before, text, after), writes=(set().union(*(o.regs for o in d.items)) if load else set()) | (s.base_regs if s.writeback else set()), stores=not load)
    return None


def arm_lanes(name, ops, lanes):
    """The rest of the work on several small numbers side by side."""
    n = len(ops)
    d, s, t = (ops + [None, None])[:3]
    count = str(lanes)
    if name in ("cmeq", "cmhi", "cmhs", "cmgt", "cmge") and n == 3:
        other = "0" if t.kind == "imm" and int_of(t) == 0 else t.words
        test = P(UNSIGNED[name[-2:]], s.words, other) if name in ("cmhi", "cmhs") else P(BINARY[dict(cmeq="==", cmgt=">", cmge=">=")[name]], s.words, other)
        return Ins(P("Set each of the {0} pieces of {1} to all one bits where {2} for that piece, otherwise to zero bits", count, d.words, test), writes=d.regs)
    if name in ("addp", "faddp", "umaxp", "uminp") and n == 3:
        words = dict(addp="the sums of the neighbouring pieces of {0} and of {1}", faddp="the sums of the neighbouring decimal numbers of {0} and of {1}", umaxp="the larger of each two neighbouring pieces of {0} and of {1}, without a sign",
                     uminp="the smaller of each two neighbouring pieces of {0} and of {1}, without a sign")[name]
        return put(d, P(words, s.words, t.words))
    if name == "shrn" and n == 3:
        return put(d, P("the {0} pieces of {1}, each moved right by {2} and cut to half its width", count, s.words, t.words))
    if name in ("shl", "ushr", "sshr") and n == 3:
        return put(d, sides(shifted(dict(shl="lsl", ushr="lsr", sshr="asr")[name], s.words, t.words), lanes))
    if name in ("bit", "bif") and n == 3:
        return change("Copy into {0} the bits of {1} where {2} has a one" if name == "bit" else "Copy into {0} the bits of {1} where {2} has a zero", d, s.words, t.words)
    if name == "bsl" and n == 3:
        return change("In {0}, take each bit from {1} where {0} has a one, otherwise from {2}", d, s.words, t.words)
    return None
