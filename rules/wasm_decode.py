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
"""Compiled WebAssembly turned back into the text form, one instruction per line, so that rules/wasm.py can explain it.
Only what stands in the file is written out. A damaged part is reported and left out, never filled in."""
import math, re, struct
from phrases import P

MARK = ";; This text was decoded from a compiled WebAssembly file."
MOST = 90_000  # instructions written out; a file of 3 MB can hold a million
ITEMS = 20_000  # entries of one section written out

TYPES = {0x7F: "i32", 0x7E: "i64", 0x7D: "f32", 0x7C: "f64", 0x7B: "v128", 0x70: "funcref", 0x6F: "externref", 0x69: "exnref", 0x6E: "anyref",
         0x6D: "eqref", 0x6C: "i31ref", 0x6B: "structref", 0x6A: "arrayref", 0x73: "nullfuncref", 0x72: "nullexternref", 0x71: "nullref", 0x74: "nullexnref"}
HEAPS = {0x70: "func", 0x6F: "extern", 0x69: "exn", 0x6E: "any", 0x6D: "eq", 0x6C: "i31", 0x6B: "struct", 0x6A: "array", 0x73: "nofunc", 0x72: "noextern", 0x71: "none", 0x74: "noexn"}


def _numbered(start, names):
    return dict(enumerate(names.split(), start))


def _shapes(shape, names):
    return " ".join(f"{shape}.{n}" for n in names.split())


# One-byte instructions without anything after them.
PLAIN = {0x00: "unreachable", 0x01: "nop", 0x0A: "throw_ref", 0x0F: "return", 0x1A: "drop", 0x1B: "select", 0xD1: "ref.is_null", 0xD3: "ref.eq", 0xD4: "ref.as_non_null"}
_INT = "clz ctz popcnt add sub mul div_s div_u rem_s rem_u and or xor shl shr_s shr_u rotl rotr"
_FLOAT = "abs neg ceil floor trunc nearest sqrt add sub mul div min max copysign"
PLAIN |= _numbered(0x45, " ".join((
    "i32.eqz", _shapes("i32", "eq ne lt_s lt_u gt_s gt_u le_s le_u ge_s ge_u"), "i64.eqz", _shapes("i64", "eq ne lt_s lt_u gt_s gt_u le_s le_u ge_s ge_u"),
    _shapes("f32", "eq ne lt gt le ge"), _shapes("f64", "eq ne lt gt le ge"), _shapes("i32", _INT), _shapes("i64", _INT), _shapes("f32", _FLOAT), _shapes("f64", _FLOAT),
    "i32.wrap_i64 i32.trunc_f32_s i32.trunc_f32_u i32.trunc_f64_s i32.trunc_f64_u i64.extend_i32_s i64.extend_i32_u i64.trunc_f32_s i64.trunc_f32_u",
    "i64.trunc_f64_s i64.trunc_f64_u f32.convert_i32_s f32.convert_i32_u f32.convert_i64_s f32.convert_i64_u f32.demote_f64 f64.convert_i32_s",
    "f64.convert_i32_u f64.convert_i64_s f64.convert_i64_u f64.promote_f32 i32.reinterpret_f32 i64.reinterpret_f64 f32.reinterpret_i32 f64.reinterpret_i64",
    "i32.extend8_s i32.extend16_s i64.extend8_s i64.extend16_s i64.extend32_s")))
MEMORY = _numbered(0x28, "i32.load i64.load f32.load f64.load i32.load8_s i32.load8_u i32.load16_s i32.load16_u i64.load8_s i64.load8_u i64.load16_s "
                         "i64.load16_u i64.load32_s i64.load32_u i32.store i64.store f32.store f64.store i32.store8 i32.store16 i64.store8 i64.store16 i64.store32")
# The bytes that are followed by one number.
INDEXED = {0x08: "throw", 0x09: "rethrow", 0x0C: "br", 0x0D: "br_if", 0x10: "call", 0x12: "return_call", 0x14: "call_ref", 0x15: "return_call_ref", 0x20: "local.get",
           0x21: "local.set", 0x22: "local.tee", 0x23: "global.get", 0x24: "global.set", 0x25: "table.get", 0x26: "table.set", 0xD2: "ref.func", 0xD5: "br_on_null", 0xD6: "br_on_non_null"}
FC = _numbered(0, "i32.trunc_sat_f32_s i32.trunc_sat_f32_u i32.trunc_sat_f64_s i32.trunc_sat_f64_u i64.trunc_sat_f32_s i64.trunc_sat_f32_u i64.trunc_sat_f64_s "
                  "i64.trunc_sat_f64_u memory.init data.drop memory.copy memory.fill table.init elem.drop table.copy table.grow table.size table.fill")
_WHOLE = "eq ne lt_s lt_u gt_s gt_u le_s le_u ge_s ge_u"
SIMD = _numbered(0, " ".join((
    "v128.load v128.load8x8_s v128.load8x8_u v128.load16x4_s v128.load16x4_u v128.load32x2_s v128.load32x2_u v128.load8_splat v128.load16_splat",
    "v128.load32_splat v128.load64_splat v128.store v128.const i8x16.shuffle i8x16.swizzle i8x16.splat i16x8.splat i32x4.splat i64x2.splat f32x4.splat f64x2.splat",
    "i8x16.extract_lane_s i8x16.extract_lane_u i8x16.replace_lane i16x8.extract_lane_s i16x8.extract_lane_u i16x8.replace_lane i32x4.extract_lane i32x4.replace_lane",
    "i64x2.extract_lane i64x2.replace_lane f32x4.extract_lane f32x4.replace_lane f64x2.extract_lane f64x2.replace_lane",
    _shapes("i8x16", _WHOLE), _shapes("i16x8", _WHOLE), _shapes("i32x4", _WHOLE), _shapes("f32x4", "eq ne lt gt le ge"), _shapes("f64x2", "eq ne lt gt le ge"),
    "v128.not v128.and v128.andnot v128.or v128.xor v128.bitselect v128.any_true v128.load8_lane v128.load16_lane v128.load32_lane v128.load64_lane",
    "v128.store8_lane v128.store16_lane v128.store32_lane v128.store64_lane v128.load32_zero v128.load64_zero f32x4.demote_f64x2_zero f64x2.promote_low_f32x4",
    _shapes("i8x16", "abs neg popcnt all_true bitmask narrow_i16x8_s narrow_i16x8_u"), _shapes("f32x4", "ceil floor trunc nearest"),
    _shapes("i8x16", "shl shr_s shr_u add add_sat_s add_sat_u sub sub_sat_s sub_sat_u"), "f64x2.ceil f64x2.floor", _shapes("i8x16", "min_s min_u max_s max_u"),
    "f64x2.trunc i8x16.avgr_u i16x8.extadd_pairwise_i8x16_s i16x8.extadd_pairwise_i8x16_u i32x4.extadd_pairwise_i16x8_s i32x4.extadd_pairwise_i16x8_u",
    _shapes("i16x8", "abs neg q15mulr_sat_s all_true bitmask narrow_i32x4_s narrow_i32x4_u extend_low_i8x16_s extend_high_i8x16_s extend_low_i8x16_u extend_high_i8x16_u "
                     "shl shr_s shr_u add add_sat_s add_sat_u sub sub_sat_s sub_sat_u"), "f64x2.nearest",
    _shapes("i16x8", "mul min_s min_u max_s max_u ? avgr_u extmul_low_i8x16_s extmul_high_i8x16_s extmul_low_i8x16_u extmul_high_i8x16_u"),
    _shapes("i32x4", "abs neg ? all_true bitmask ? ? extend_low_i16x8_s extend_high_i16x8_s extend_low_i16x8_u extend_high_i16x8_u shl shr_s shr_u add ? ? sub ? ? ? mul "
                     "min_s min_u max_s max_u dot_i16x8_s ? extmul_low_i16x8_s extmul_high_i16x8_s extmul_low_i16x8_u extmul_high_i16x8_u"),
    _shapes("i64x2", "abs neg ? all_true bitmask ? ? extend_low_i32x4_s extend_high_i32x4_s extend_low_i32x4_u extend_high_i32x4_u shl shr_s shr_u add ? ? sub ? ? ? mul "
                     "eq ne lt_s gt_s le_s ge_s extmul_low_i32x4_s extmul_high_i32x4_s extmul_low_i32x4_u extmul_high_i32x4_u"),
    _shapes("f32x4", "abs neg ? sqrt add sub mul div min max pmin pmax"), _shapes("f64x2", "abs neg ? sqrt add sub mul div min max pmin pmax"),
    "i32x4.trunc_sat_f32x4_s i32x4.trunc_sat_f32x4_u f32x4.convert_i32x4_s f32x4.convert_i32x4_u i32x4.trunc_sat_f64x2_s_zero i32x4.trunc_sat_f64x2_u_zero",
    "f64x2.convert_low_i32x4_s f64x2.convert_low_i32x4_u",
    "i8x16.relaxed_swizzle i32x4.relaxed_trunc_f32x4_s i32x4.relaxed_trunc_f32x4_u i32x4.relaxed_trunc_f64x2_s_zero i32x4.relaxed_trunc_f64x2_u_zero",
    "f32x4.relaxed_madd f32x4.relaxed_nmadd f64x2.relaxed_madd f64x2.relaxed_nmadd i8x16.relaxed_laneselect i16x8.relaxed_laneselect i32x4.relaxed_laneselect",
    "i64x2.relaxed_laneselect f32x4.relaxed_min f32x4.relaxed_max f64x2.relaxed_min f64x2.relaxed_max i16x8.relaxed_q15mulr_s i16x8.relaxed_dot_i8x16_i7x16_s",
    "i32x4.relaxed_dot_i8x16_i7x16_add_s")))
SIMD = {k: v for k, v in SIMD.items() if not v.endswith("?")}
ATOMIC = _numbered(0, "memory.atomic.notify memory.atomic.wait32 memory.atomic.wait64 atomic.fence")
_SIZES = [("i32", ""), ("i64", ""), ("i32", "8"), ("i32", "16"), ("i64", "8"), ("i64", "16"), ("i64", "32")]
ATOMIC |= _numbered(0x10, " ".join([f"{t}.atomic.load{n}{'_u' if n else ''}" for t, n in _SIZES] + [f"{t}.atomic.store{n}" for t, n in _SIZES]
                                   + [f"{t}.atomic.rmw{n}.{op}{'_u' if n else ''}" for op in ("add", "sub", "and", "or", "xor", "xchg", "cmpxchg") for t, n in _SIZES]))
GC = _numbered(0, "struct.new struct.new_default struct.get struct.get_s struct.get_u struct.set array.new array.new_default array.new_fixed array.new_data array.new_elem "
                  "array.get array.get_s array.get_u array.set array.len array.fill array.copy array.init_data array.init_elem ref.test ref.test ref.cast ref.cast br_on_cast "
                  "br_on_cast_fail any.convert_extern extern.convert_any ref.i31 i31.get_s i31.get_u")


class Damaged(Exception):
    pass


class Unknown(Exception):
    pass


class Bytes:
    def __init__(self, data, at=0, end=None):
        self.d, self.i, self.end = data, at, len(data) if end is None else end

    def byte(self):
        if self.i >= self.end:
            raise Damaged(P("it ends too early at byte {0}", str(self.i)))
        self.i += 1
        return self.d[self.i - 1]

    def take(self, n):
        if n > self.end - self.i:
            raise Damaged(P("it ends too early at byte {0}", str(self.i)))
        self.i += n
        return self.d[self.i - n : self.i]

    def number(self, bits=32, signed=False):
        """LEB128, no longer and no larger than the size allows."""
        value, shift, start = 0, 0, self.i
        while True:
            b = self.byte()
            value |= (b & 0x7F) << shift
            shift += 7
            if b < 0x80:
                break
            if shift >= bits:
                raise Damaged(P("a number is too long at byte {0}", str(start)))
        if signed and b & 0x40:
            value -= 1 << shift
        if not (-(1 << bits - 1) <= value < 1 << bits - 1 if signed else value < 1 << bits):
            raise Damaged(P("a number is too large at byte {0}", str(start)))
        return value

    u32 = number

    def count(self):
        """How many follow. Each takes at least a byte, so more than are left means damage."""
        n = self.number()
        if n > self.end - self.i:
            raise Damaged(P("a count is larger than what is left at byte {0}", str(self.i)))
        return n

    def name(self):
        return bytes(self.take(self.count())).decode("utf-8", "replace")

    def heap(self):
        start = self.i
        if self.byte() in HEAPS:
            return HEAPS[self.d[start]]
        self.i = start
        n = self.number(33, True)
        if n < 0:
            raise Damaged(P("an unknown kind of value at byte {0}", str(start)))
        return str(n)

    def valtype(self):
        start, b = self.i, self.byte()
        if b in TYPES:
            return TYPES[b]
        if b in (0x63, 0x64):
            return f"(ref {'null ' if b == 0x63 else ''}{self.heap()})"
        raise Damaged(P("an unknown kind of value at byte {0}", str(start)))

    def blocktype(self):
        b = self.d[self.i] if self.i < self.end else None
        if b == 0x40:
            self.i += 1
            return ""
        if b in TYPES or b in (0x63, 0x64):
            return f" (result {self.valtype()})"
        n = self.number(33, True)
        if n < 0:
            raise Damaged(P("an unknown kind of block at byte {0}", str(self.i)))
        return f" (type {n})"

    def limits(self):
        flags = self.byte()
        if flags > 7:
            raise Damaged(P("unknown size limits at byte {0}", str(self.i - 1)))
        bits = 64 if flags & 4 else 32
        text = ("i64 " if flags & 4 else "") + str(self.number(bits))
        if flags & 1:
            text += f" {self.number(bits)}"
        return text + (" shared" if flags & 2 else "")


def quoted(raw):
    return '"' + "".join(chr(b) if 32 <= b < 127 and b not in (34, 92) else "\\%02x" % b for b in raw) + '"'


def escaped(text):
    return quoted(text.encode("utf-8"))


def real(raw):
    """A number with decimals, written so that reading it gives the same bits."""
    small = len(raw) == 4
    value = struct.unpack("<f" if small else "<d", raw)[0]
    if math.isnan(value):
        bits = int.from_bytes(raw, "little")
        payload, usual = bits & ((1 << (23 if small else 52)) - 1), 1 << (22 if small else 51)
        return ("-" if bits >> (31 if small else 63) else "") + ("nan" if payload == usual else f"nan:0x{payload:x}")
    if math.isinf(value):
        return "-inf" if value < 0 else "inf"
    if small:
        for digits in range(1, 10):
            text = f"{value:.{digits}g}"
            try:
                if struct.pack("<f", float(text)) == bytes(raw):
                    return repr(float(text))
            except OverflowError:
                pass
    return repr(value)


class Module:
    def __init__(self, data):
        self.d = data
        self.issues = []
        self.sizes = {}  # line of a shortened data text -> how many bytes it has
        self.subs, self.recs = {}, {}  # type number -> what stands before it, first number of a group -> its size
        self.types, self.funcs, self.imports, self.tables, self.memories, self.tags = [], [], [], [], [], []
        self.globals, self.exports, self.elements, self.datas, self.bodies = [], [], [], [], []
        self.start = None
        self.ids, self.other = {}, {}  # filled in once the name section has been read
        self.names = {0: {}}  # name subsection -> {index: name}
        self.locals = {}  # function index -> {local index: name}
        self.imported = dict(func=0, table=0, memory=0, global_=0, tag=0)

    capped = False

    def vector(self, b, one, what):
        n = b.count()
        for i in range(n):
            if i >= ITEMS:
                self.issues.append(P("The file has {0} entries in its {1} section; {2} of them are not shown.", str(n), what, str(n - ITEMS)))
                self.capped = True
                return
            one()

    # ---- Sections ----
    def read(self):
        b = Bytes(self.d, 8)
        order = []
        while b.i < b.end:
            at = b.i
            kind = b.byte()
            try:
                size = b.number()
                if size > b.end - b.i:
                    self.issues.append(P("The file is cut off: the part that begins at byte {0} says it has {1} bytes, but only {2} are there.", str(at), str(size), str(b.end - b.i)))
                    size = b.end - b.i
                part = Bytes(self.d, b.i, b.i + size)
                b.i += size
                read = getattr(self, f"section_{kind}", None)
                if not read:
                    self.issues.append(P("An unknown part (number {0}) at byte {1} is not read.", str(kind), str(at)))
                    continue
                if kind and kind in order:
                    self.issues.append(P("A part (number {0}) appears a second time at byte {1}. It is not read.", str(kind), str(at)))
                    continue
                order.append(kind)
                self.capped = False
                read(part)
                if kind and part.i != part.end and not self.capped:
                    self.issues.append(P("The part that begins at byte {0} has {1} bytes that are not read.", str(at), str(part.end - part.i)))
            except Damaged as e:
                self.issues.append(P("The part that begins at byte {0} is damaged: {1}.", str(at), e.args[0]))
            except Unknown as e:
                what, where = e.args
                self.issues.append(P("The part that begins at byte {0} holds an unknown instruction ({1}) at byte {2}. The rest of it is not read.", str(at), what, str(where)))

    def section_0(self, b):
        try:
            if b.name() != "name":
                return
            while b.i < b.end:
                sub, size = b.byte(), b.number()
                part = Bytes(self.d, b.i, b.i + min(size, b.end - b.i))
                b.i = part.end

                def names(into):
                    for _ in range(part.count()):
                        i = part.number()
                        into[i] = part.name()

                if sub == 1:
                    names(self.names[0])
                elif sub == 2:
                    for _ in range(part.count()):
                        i = part.number()
                        names(self.locals.setdefault(i, {}))
                elif sub in (4, 5, 6, 7, 11):  # types, tables, memories, shared values, error kinds
                    names(self.names.setdefault(sub, {}))
        except Damaged as e:
            self.issues.append(P("The names kept in the file are damaged: {0}.", e.args[0]))

    def functype(self, b):
        form = b.byte()
        if form in (0x50, 0x4F):
            above = [b.number() for _ in range(b.count())]
            inner = self.functype(b)
            self.subs[len(self.types)] = ("final " if form == 0x4F else "") + "".join(f"{n} " for n in above)
            return inner

        def field():
            start = b.i
            packed = b.byte()
            if packed in (0x78, 0x77):
                kind = "i8" if packed == 0x78 else "i16"
            else:
                b.i = start
                kind = b.valtype()
            return f"(field (mut {kind}))" if b.byte() else f"(field {kind})"

        if form == 0x5F:
            return f"(struct{''.join(' ' + field() for _ in range(b.count()))})"
        if form == 0x5E:
            return f"(array {field()})"
        if form != 0x60:
            raise Damaged(P("an unknown kind of type at byte {0}", str(b.i - 1)))
        takes = [b.valtype() for _ in range(b.count())]
        gives = [b.valtype() for _ in range(b.count())]
        return (takes, gives)

    def section_1(self, b):
        def one():
            if b.i < b.end and self.d[b.i] == 0x4E:
                b.i += 1
                n = b.count()
                self.recs[len(self.types)] = n
                for _ in range(n):
                    self.types.append(self.functype(b))
            else:
                self.types.append(self.functype(b))

        self.vector(b, one, "type")

    def tabletype(self, b):
        if b.i < b.end and self.d[b.i] == 0x40:  # a table with the value its entries start with
            b.take(2)
            kind = b.valtype()
            size = b.limits()
            return f"{size} {kind} {self.expression(b)}"
        kind = b.valtype()
        return f"{b.limits()} {kind}"

    def globaltype(self, b):
        kind = b.valtype()
        return f"(mut {kind})" if b.byte() else kind

    def section_2(self, b):
        def one():
            module, name, kind = b.name(), b.name(), b.byte()
            if kind == 0:
                entry = ("func", b.number())
                self.funcs.append(entry[1])
            elif kind == 1:
                entry = ("table", self.tabletype(b))
            elif kind == 2:
                entry = ("memory", b.limits())
            elif kind == 3:
                entry = ("global", self.globaltype(b))
            elif kind == 4:
                b.byte()
                entry = ("tag", b.number())
            else:
                raise Damaged(P("an unknown kind of import at byte {0}", str(b.i - 1)))
            self.imported["global_" if entry[0] == "global" else entry[0]] += 1
            self.imports.append((module, name, *entry))

        self.vector(b, one, "import")

    def section_3(self, b):
        self.vector(b, lambda: self.funcs.append(b.number()), "function")

    def section_4(self, b):
        self.vector(b, lambda: self.tables.append(self.tabletype(b)), "table")

    def section_5(self, b):
        self.vector(b, lambda: self.memories.append(b.limits()), "memory")

    def section_13(self, b):
        def one():
            b.byte()
            self.tags.append(b.number())

        self.vector(b, one, "tag")

    def section_6(self, b):
        def one():
            kind = self.globaltype(b)
            self.globals.append((kind, self.expression(b)))

        self.vector(b, one, "global")

    def section_7(self, b):
        def one():
            name, kind, index = b.name(), b.byte(), b.number()
            if kind > 4:
                raise Damaged(P("an unknown kind of export at byte {0}", str(b.i - 1)))
            self.exports.append((name, ("func", "table", "memory", "global", "tag")[kind], index))

        self.vector(b, one, "export")

    def section_8(self, b):
        self.start = b.number()

    def section_9(self, b):
        def one():
            flags = b.number()
            if flags > 7:
                raise Damaged(P("an unknown kind of element at byte {0}", str(b.i - 1)))
            table = b.number() if flags in (2, 6) else 0
            offset = None if flags & 1 else self.expression(b)
            kind = "funcref"
            if flags & 3:
                if flags & 4:
                    kind = b.valtype()
                elif b.byte() != 0:
                    raise Damaged(P("an unknown kind of element at byte {0}", str(b.i - 1)))
            values = [self.expression(b) if flags & 4 else b.number() for _ in range(b.count())]
            mode = "declare " if flags in (3, 7) else ""
            self.elements.append((mode, table, offset, kind, flags & 4, values))

        self.vector(b, one, "element")

    def section_12(self, b):
        b.number()

    def section_11(self, b):
        def one():
            flags = b.number()
            if flags > 2:
                raise Damaged(P("an unknown kind of data entry at byte {0}", str(b.i - 1)))
            memory = b.number() if flags == 2 else 0
            offset = None if flags == 1 else self.expression(b)
            self.datas.append((memory, offset, b.take(b.number())))

        self.vector(b, one, "data")

    def section_10(self, b):
        n = b.count()
        for i in range(n):
            size = b.number()
            if size > b.end - b.i:
                self.bodies.append((b.i, b.end))
                raise Damaged(P("function body {0} of {1} is cut off", str(i + 1), str(n)))
            self.bodies.append((b.i, b.i + size))
            b.i += size

    # ---- Instructions ----
    def expression(self, b):
        """A short fixed calculation, such as where data goes, in the folded form."""
        parts = []
        while True:
            op, text = self.instruction(b, {})
            if op == 0x0B:
                return " ".join(f"({p})" for p in parts)
            if op in (0x02, 0x03, 0x04, 0x05, 0x1F, 0x06):
                raise Damaged(P("a block stands where only a fixed value may stand, at byte {0}", str(b.i)))
            parts.append(text)

    def instruction(self, b, local):
        """(first byte, text) of the next instruction."""
        start = b.i
        op = b.byte()
        if op in PLAIN:
            return op, PLAIN[op]
        if op in INDEXED:
            n = b.number()
            return op, f"{INDEXED[op]} {self.ref(op, n, local)}"
        if op in MEMORY:
            return op, MEMORY[op] + self.memarg(b, MEMORY[op])
        if op == 0x0B:
            return op, "end"
        if op == 0x05:
            return op, "else"
        if op in (0x02, 0x03, 0x04, 0x06):
            return op, {2: "block", 3: "loop", 4: "if", 6: "try"}[op] + b.blocktype()
        if op == 0x41:
            return op, f"i32.const {b.number(32, True)}"
        if op == 0x42:
            return op, f"i64.const {b.number(64, True)}"
        if op == 0x43:
            return op, f"f32.const {real(b.take(4))}"
        if op == 0x44:
            return op, f"f64.const {real(b.take(8))}"
        if op == 0x0E:
            labels = [b.number() for _ in range(b.count() + 1)]
            return op, "br_table " + " ".join(map(str, labels))
        if op in (0x11, 0x13):
            kind, table = b.number(), b.number()
            return op, f"{'call_indirect' if op == 0x11 else 'return_call_indirect'} {f'{table} ' if table else ''}(type {kind})"
        if op in (0x3F, 0x40):
            n = b.number()
            return op, ("memory.size" if op == 0x3F else "memory.grow") + (f" {n}" if n else "")
        if op == 0x07:
            return op, f"catch {b.number()}"
        if op == 0x19:
            return op, "catch_all"
        if op == 0x18:
            return op, f"delegate {b.number()}"
        if op == 0x1C:
            return op, "select " + " ".join(f"(result {b.valtype()})" for _ in range(b.count()))
        if op == 0x1F:
            text = "try_table" + b.blocktype()
            for _ in range(b.count()):
                kind = b.byte()
                if kind > 3:
                    raise Damaged(P("an unknown kind of catch at byte {0}", str(b.i - 1)))
                tag = f"{b.number()} " if kind < 2 else ""
                text += f" ({('catch', 'catch_ref', 'catch_all', 'catch_all_ref')[kind]} {tag}{b.number()})"
            return op, text
        if op == 0xD0:
            return op, f"ref.null {b.heap()}"
        if op == 0xFC:
            sub = b.number()
            if sub not in FC:
                raise Unknown(f"0xfc {sub}", start)
            name = FC[sub]
            if sub in (8, 12):
                first, second = b.number(), b.number()  # written: what to copy from, then where to
                return op, f"{name} {f'{second} ' if second else ''}{first}"
            if sub in (10, 14):
                to, source = b.number(), b.number()
                return op, f"{name} {to} {source}" if to or source else name
            if sub >= 8:
                n = b.number()
                return op, name if sub == 11 and not n else f"{name} {n}"
            return op, name
        if op == 0xFD:
            sub = b.number()
            name = SIMD.get(sub)
            if not name:
                raise Unknown(f"0xfd {sub}", start)
            if sub <= 11 or sub in (92, 93):
                return op, name + self.memarg(b, name)
            if sub == 12:
                raw = b.take(16)
                return op, "v128.const i32x4 " + " ".join(f"0x{int.from_bytes(raw[i:i + 4], 'little'):08x}" for i in (0, 4, 8, 12))
            if sub == 13:
                return op, name + " " + " ".join(map(str, b.take(16)))
            if 21 <= sub <= 34:
                return op, f"{name} {b.byte()}"
            if 84 <= sub <= 91:
                arg = self.memarg(b, name)
                return op, f"{name}{arg} {b.byte()}"
            return op, name
        if op == 0xFE:
            sub = b.number()
            name = ATOMIC.get(sub)
            if not name:
                raise Unknown(f"0xfe {sub}", start)
            if sub == 3:
                b.byte()
                return op, name
            return op, name + self.memarg(b, name)
        if op == 0xFB:
            sub = b.number()
            name = GC.get(sub)
            if not name:
                raise Unknown(f"0xfb {sub}", start)
            if sub in (2, 3, 4, 5, 8, 9, 10, 17, 18, 19):
                return op, f"{name} {b.number()} {b.number()}"
            if sub in (0, 1, 6, 7, 11, 12, 13, 14, 16):
                return op, f"{name} {b.number()}"
            if 20 <= sub <= 23:
                return op, f"{name} (ref {'null ' if sub in (21, 23) else ''}{b.heap()})"
            if sub in (24, 25):
                flags = b.byte()
                return op, f"{name} {b.number()} (ref {'null ' if flags & 1 else ''}{b.heap()}) (ref {'null ' if flags & 2 else ''}{b.heap()})"
            return op, name
        raise Unknown(f"0x{op:02x}", start)

    def memarg(self, b, name):
        align = b.number()
        memory = 0
        if align & 0x40:
            align ^= 0x40
            memory = b.number()
        offset = b.number(64)
        text = f" {memory}" if memory else ""
        if offset:
            text += f" offset={offset}"
        width = re.search(r"(?:load|store|rmw)(\d+)(x\d)?", name)
        usual = 16 if name.startswith("v128") else 4 if name.startswith(("i32", "f32", "memory.atomic")) else 8
        if width:
            usual = int(width[1]) // 8 * (int(width[2][1:]) if width[2] else 1)
        elif name.endswith("wait64"):
            usual = 8
        if align < 16 and 1 << align != usual:
            text += f" align={1 << align}"
        return text

    # ---- Names ----
    def make_names(self):
        """A $name for each function that has one in the file; two that are the same get their number too."""
        taken, self.ids = {}, {}
        for i, name in sorted(self.names[0].items()):
            name = re.sub(r"[^0-9A-Za-z!#$%&'*+\-./:<=>?@\\^_`|~]", "_", name)[:200]
            if not name or i >= len(self.funcs):
                continue
            if name in taken:
                name = f"{name}_{i}"
            taken[name] = i
            self.ids[i] = "$" + name
        self.other = {}
        for sub, found in self.names.items():
            used = set()
            for i, name in sorted(found.items()) if sub else ():
                name = re.sub(r"[^0-9A-Za-z!#$%&'*+\-./:<=>?@\\^_`|~]", "_", name)[:200]
                if name and name not in used:
                    used.add(name)
                    self.other[sub, i] = "$" + name

    def ref(self, op, n, local):
        if op in (0x10, 0x12, 0xD2):
            return self.ids.get(n, str(n))
        if op in (0x20, 0x21, 0x22):
            return local.get(n, str(n))
        if op in (0x23, 0x24):
            return self.other.get((7, n), str(n))
        return str(n)

    def local_names(self, i):
        used, found = set(), {}
        for n, name in sorted(self.locals.get(i, {}).items()):
            name = re.sub(r"[^0-9A-Za-z!#$%&'*+\-./:<=>?@\\^_`|~]", "_", name)[:200]
            if name and name not in used:
                used.add(name)
                found[n] = "$" + name
        return found

    # ---- Text ----
    def kind(self, n):
        t = self.types[n] if n < len(self.types) else None
        return t if isinstance(t, tuple) else None

    def signature(self, n, local=()):
        t = self.kind(n)
        if not t:
            return ""
        takes, gives = t
        text = ""
        if takes and local:
            text = "".join(f" (param {local[i] + ' ' if i in local else ''}{k})" for i, k in enumerate(takes))
        elif takes:
            text = f" (param {' '.join(takes)})"
        return text + (f" (result {' '.join(gives)})" if gives else "")

    def text(self):
        self.make_names()
        out = [MARK, "(module"]
        add = out.append
        left = 0  # of the group being written
        for i, t in enumerate(self.types):
            if i in self.recs and self.recs[i]:
                add("  (rec")
                left = self.recs[i]
            body = f"(func{self.signature(i)})" if isinstance(t, tuple) else t
            if i in self.subs:
                body = f"(sub {self.subs[i]}{body})"
            add(f"{'    ' if left else '  '}(type (;{i};) {body})")
            if left:
                left -= 1
                if not left:
                    out[-1] += ")"
        count = dict(func=0, table=0, memory=0, global_=0, tag=0)
        for module, name, kind, what in self.imports:
            key = "global_" if kind == "global" else kind
            i = count[key]
            count[key] += 1
            if kind == "func":
                inner = f"(func {self.ids.get(i, f'(;{i};)')} (type {what}){self.signature(what)})"
            elif kind == "tag":
                inner = f"(tag (;{i};) (type {what}){self.signature(what)})"
            else:
                label = self.other.get(({"table": 5, "memory": 6, "global": 7}[kind], i), f"(;{i};)")
                inner = f"({kind} {label} {what})"
            add(f"  (import {escaped(module)} {escaped(name)} {inner})")
        for i, what in enumerate(self.tables, count["table"]):
            add(f"  (table {self.other.get((5, i), f'(;{i};)')} {what})")
        for i, what in enumerate(self.memories, count["memory"]):
            add(f"  (memory {self.other.get((6, i), f'(;{i};)')} {what})")
        for i, what in enumerate(self.tags, count["tag"]):
            add(f"  (tag {self.other.get((11, i), f'(;{i};)')} (type {what}){self.signature(what)})")
        for i, (kind, value) in enumerate(self.globals, count["global_"]):
            add(f"  (global {self.other.get((7, i), f'(;{i};)')} {kind} {value})")
        for name, kind, i in self.exports:
            target = self.ids.get(i, str(i)) if kind == "func" else self.other.get(({"global": 7, "table": 5, "memory": 6, "tag": 11}[kind], i), str(i))
            add(f"  (export {escaped(name)} ({kind} {target}))")
        if self.start is not None:
            add(f"  (start {self.ids.get(self.start, self.start)})")
        for mode, table, offset, kind, written, values in self.elements:
            head = f"  (elem {mode}" + (f"(table {table}) " if table else "") + (f"(offset {offset}) " if offset is not None else "")
            head += kind if written else "func"
            if written:
                words = [f"(item {v})" for v in values]
            else:
                words = [self.ids.get(v, str(v)) for v in values]
            add(head)
            for at in range(0, min(len(words), ITEMS), 10):
                add("    " + " ".join(words[at : at + 10]))
            if len(words) > ITEMS:
                self.issues.append(P("One element entry has {0} functions; {1} of them are not shown.", str(len(words)), str(len(words) - ITEMS)))
            out[-1] += ")"
        for memory, offset, raw in self.datas[:ITEMS]:
            head = "  (data " + (f"(memory {memory}) " if memory else "") + (f"(offset {offset}) " if offset is not None else "")
            if len(raw) > 200:
                add(f"{head}{quoted(raw[:200])}) ;; only the first 200 of its {len(raw)} bytes are written here")
                self.sizes[len(out)] = len(raw)
            else:
                add(f"{head}{quoted(raw)})")
        self.code(out)
        add(")")
        return "\n".join(out) + "\n"

    def code(self, out):
        first = self.imported["func"]
        written, total = 0, len(self.funcs) - first
        if len(self.bodies) != total:
            self.issues.append(P("The file lists {0} functions but holds {1} function bodies.", str(total), str(len(self.bodies))))
        for number, (start, end) in enumerate(self.bodies[: max(total, 0)]):
            i = first + number
            if written >= MOST:
                left = len(self.bodies) - number
                self.issues.append(P("This file has {0} functions. It is too large to explain in full: {1} of them, from function number {2} on, are not shown.", str(total), str(left), str(i)))
                out.append(f"  ;; {left} more functions are not shown.")
                return
            local = self.local_names(i)
            kind = self.funcs[i]
            out.append(f"  (func {self.ids.get(i, f'(;{i};)')} (type {kind}){self.signature(kind, local)}")
            b = Bytes(self.d, start, end)
            try:
                takes = self.kind(kind)
                at = len(takes[0]) if takes else 0
                for _ in range(b.count()):
                    n, t = b.number(), b.valtype()
                    if at + n > 50_000:
                        raise Damaged(P("it asks for more than 50000 variables"))
                    plain = []
                    for k in range(at, at + n):
                        if k in local:
                            out.append(f"    (local {local[k]} {t})")
                        else:
                            plain.append(t)
                    for k in range(0, len(plain), 16):
                        out.append(f"    (local {' '.join(plain[k:k + 16])})")
                    at += n
                depth = 1
                while depth:
                    if b.i >= b.end:
                        raise Damaged(P("its closing mark is missing"))
                    if written >= MOST:
                        after = len(self.bodies) - number - 1
                        self.issues.append((P("This file has {0} functions. It is too large to explain in full: function number {1} is shown only in part, and {2} after it are not shown.", str(total), str(i), str(after)) if after
                                               else P("This file is too large to explain in full: function number {0} is shown only in part.", str(i))))
                        out.append("    unknown.not-shown)")
                        return
                    op, text = self.instruction(b, local)
                    written += 1
                    if op == 0x0B:
                        depth -= 1
                        if not depth:
                            break
                    pad = depth - (op in (0x05, 0x07, 0x0B, 0x19, 0x18))
                    out.append("    " + "  " * min(max(pad - 1, 0), 20) + text)
                    if op in (0x02, 0x03, 0x04, 0x06, 0x1F):
                        depth += 1
                    elif op == 0x18:
                        depth -= 1
                if b.i != b.end:
                    self.issues.append(P("Function number {0}: {1} bytes after its end are not read.", str(i), str(b.end - b.i)))
                out[-1] += ")"
            except Unknown as e:
                what, at = e.args
                self.issues.append(P("Function number {0}: unknown instruction {1} at byte {2}. The rest of this function is not shown.", str(i), what, str(at)))
                out.append(f"    unknown.{what.replace(' ', '.')})")
            except Damaged as e:
                self.issues.append(P("Function number {0} is damaged: {1}. The rest of it is not shown.", str(i), e.args[0]))
                out.append("    unknown.damaged)")


def decode(data):
    """(text, problems, {line: bytes} of shortened data) of a compiled file. ValueError when it cannot be read at all."""
    if data[:4] != b"\0asm" or len(data) < 8:
        raise ValueError(str(P("This is not a whole compiled WebAssembly file.")))
    version = data[4:8]
    if version == b"\x0d\x00\x01\x00":
        raise ValueError(str(P("This is a WebAssembly component, a newer kind of compiled file. PlainSight does not read it yet.")))
    if version != b"\x01\x00\x00\x00":
        raise ValueError(str(P("This compiled WebAssembly file has a version that PlainSight does not know.")))
    module = Module(data)
    module.read()
    text = module.text()
    return text, module.issues, module.sizes
