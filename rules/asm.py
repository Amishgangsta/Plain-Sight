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
"""Assembly. No ready-made parser reads ordinary addresses, so PlainSight reads the text itself: first which processor
and which way of writing a file is for, then its routines, its data and its instructions (rules/asm_words.py).
Instructions that belong together become one step. A processor that is not x86 or ARM is never read as if it were."""
import re
from analyze_code import Steps
from phrases import P, Phrase, code, inside, listed, q, sentences
from rules.asm_words import (A32, A64, ARM_BASES, ARM_CONDS, FLAGGED, O, X86, X86_CONDS_JUMPS, Ins, arm, arm32_name, away, condition, counted, jump, memory, shifted, x86, x87, when)

NAME = r"(?:[A-Za-z_.$?@\\][\w.$?@\\]*)"
# ---- Which processor ----
# A processor is read only with positive proof that the file is for it: "nothing speaks against it" is guessing.
# Words that only other processors use; two of them decide against x86 and ARM unless those have more.
OTHERS = {
    "MIPS": "addiu lw sw jr li la move lui daddu daddiu sd ld bnez beqz jal jalr addu subu sll".split(),
    "PowerPC": "mflr mtlr stwu lwz blr li addi stw lis mtctr bctr bctrl std ld cmpwi cmpdi mfcr mtcr lfd stfd subi mr stdu".split(),
    "RISC-V": "addi jalr auipc ld sd lw sw li la mv beqz bnez ecall jr slli srli fld fsd".split(),
    "s390x": "lgr stmg lmg brasl larl aghi lghi br lg stg bcr llgc ag sgr la".split(),
    "LoongArch": "addi.d st.d ld.d jirl li.d move stptr.d ldptr.d fld.d fst.d or".split(),
    "SPARC": "save restore retl nop ld st ldx stx".split(),
    "Alpha": "ldq stq ldah lda bis jsr ldgp ldl stl".split(),
    "m68k": "move.l moveq rts jsr movem.l lea.l addq.l".split(),
    "PA-RISC": "ldw stw ldo bv copy ldil".split(),
    "AVR": "ldi rjmp reti sbi cbi lds sts rcall adiw".split(),
    "IA-64": "br.ret alloc adds st8 ld8 br.call br.cond".split(),
    "SuperH": "mov.l sts.l lds.l bsr rts.s".split(),
    "6502 or 6800": "lda sta ldx ldy inx dex jsr sec clc".split(),
}
OTHERS = {name: set(words) for name, words in OTHERS.items()}
# No x86 or ARM instruction is called like this, whatever its registers look like.
ONLY_THEIRS = (dict.fromkeys("mflr mtlr stwu lwz blr mtctr bctr bctrl stdu".split(), "PowerPC") | dict.fromkeys("stmg lmg lgr brasl larl aghi lghi llgc stg".split(), "s390x")
               | dict.fromkeys("flushw jmpl save restore".split(), "SPARC"))
# Register names only x86 has. "r0" to "r15" and "sp" prove nothing: many processors have them.
X86_REG = re.compile(r"(?<![\w.$])%?(?:[re](?:ax|bx|cx|dx|si|di|bp|sp)|ax|bx|cx|dx|si|di|al|ah|bl|bh|cl|ch|dl|dh|cs|ds|es|ss|fs|gs|[xyz]mm\d+|r(?:8|9|1[0-5])[dwb])(?![\w.])|%(?:st|rip)(?![\w.])", re.I)
X86_CONTROL = re.compile(r"(?<![\w.$])%?cr[02348](?![\w.])", re.I)  # PowerPC has a "cr0" too: proof only in a "mov"
# Instructions no other processor has under this name.
X86_ONLY = set("cpuid lgdt lidt lgdtl lidtl lgdtw lidtw ljmp ljmpl ljmpw pushal popal pushfl popfl pushfq popfq pushfw popfw iret iretq iretd iretw iretl leal leaq retq pushq popq endbr64 endbr32 emms rdtsc rdmsr wrmsr".split())
A64_REG = re.compile(r"(?<![\w%$.])(?:[xw](?:[12]?\d|30)|xzr|wzr|v(?:[12]?\d|3[01])\.\d+[bhsd])(?![\w])", re.I)
# Instructions only ARM has: with "x0" or "w0" among their values they prove 64-bit ARM.
A64_ONLY = set("ldp stp adrp adr cbz cbnz tbz tbnz ldr str ldrb strb ldrh strh ldrsw ldrsb ldrsh ldur stur ldar stlr ldxr stxr ldaxr stlxr movz movk movn sdiv udiv csel cset cinc cneg csinc madd msub svc mrs msr ld1 st1 ldnp stnp prfm".split())
# Decimal-number instructions on "d0" or "s0" are 64-bit ARM too (32-bit ARM writes them with a "v").
A64_FLOAT = re.compile(r"f(?:abs|neg|sqrt|add|sub|mul|div|madd|msub|nmadd|nmsub|min|max|minnm|maxnm|cmp|csel|mov|cvt\w*|rint\w)$")
A32_DIRECTIVES = r"^\s*(?:\.(?:syntax\s+unified|thumb\b|thumb_func|arm\b|fnstart|fpu\b|eabi_attribute|object_arch|code\s+(?:16|32)\b|arch\s+armv[2-7])|(?-i:THUMB|PRESERVE8|REQUIRE8)\s*$)"
A64_DIRECTIVES = r"^\s*\.(?:arch\s+armv[89]|cfi_b_key)|:lo12:|@PAGE\b"
X86_DIRECTIVES = r"\bsegment\b[^\n;]*\buse(?:16|32)\b|^\s*(?:%(?:include|macro|define)\b|\.intel_syntax|\.code(?:16|32|64)\b|\[?\s*(?:bits\s+(?:16|32|64)\b)|use(?:16|32)\b|\.model\s|\.386|\.686|org\s+0x7c00)"
# Real instructions PlainSight leaves unexplained: they do not make a file look like another processor's.
# Lanes worked together whose sentence does not already say how many there are.
UNCOUNTED = ("mov", "addp", "faddp", "umaxp", "uminp", "bit", "bif", "bsl")
RARE = re.compile(r"(?:v|p)[a-z0-9.]{3,}$|f(?:rint|cvt|mov|cm|max|min|madd|msub|nm|neg|abs|sqrt|recp|rsqrt|ml|ccmp)[a-z0-9.]*$|(?:ld|st)[1-4]\w*$|(?:ld|st)\w*(?:sve|x\d?|g|t)$|b\.\w+$|(?:while|ptrue|setffr|rdffr|wrffr|cnt|inc|dec|dup|index|brk|compact|last|match|cmp|and|orr|eor|rev|rb|uq|sq|uz|zip|trn|aes|sha|crc|sm|xpac|aut|pac|dc|ic|at|tlbi|sys|hint|mrs|msr|st2g|stz|irg|gmi|subp|addg|subg|uadd|sel|usub|uqsub|smla|smul|umaal|pkh|ssat|usat|qadd|qsub|mcr|mrc|cdp|ldc|stc|wfe|wfi|sev|clrex|cps|setend|swp|lock|lret|sysret|sysexit|syscall|swapgs|clts|invlpg|wbinvd|sfence|lfence|mfence|pause|rdrand|xgetbv|xsetbv|xsave|xrstor|fxsave|fxrstor|lmsw|smsw|str|ltr|lldt|sldt|verr|verw|arpl|bound|into|aaa|aad|aam|aas|daa|das|lahf|sahf|xlat|ins|outs|les|lds|lss|lfs|lgs|adcx|adox|mulx|shlx|shrx|sarx|rorx|andn|blsi|blsr|bzhi|pdep|pext|movbe|prefetch|clflush|movnti|endbr|ud2|rdpmc|rdtscp|serialize|monitor|mwait|enter|saveprev|rstor)[\w.]*$")


X87_WORD = re.compile(r"f(?:ld|st|ist|ild|add|sub|mul|div|i?com|ucom|xch|n|p|y|2x|sc|rn|sq|ch|abs|sin|cos|tst|xam|free|wait|clex|init|bld|bstp|cmov|iadd|imul|isub|idiv|decstp|incstp|xsave|xrstor)")


def detect(statements, text):
    """(processor: "x86", "a32", "a64", the name of another one, or None when nothing proves one; how many bits x86 works in)."""
    proof = dict.fromkeys(("x86", "a32", "a64"), 0)
    score = dict.fromkeys(OTHERS, 0)
    seen = {name: set() for name in OTHERS}
    sure = dict.fromkeys(OTHERS, False)  # a line for the assembler names the processor
    calls = 0
    for op, rest in statements:
        if op.startswith((".", "#", "%")) or not op:
            continue
        if op in ONLY_THEIRS:
            score[ONLY_THEIRS[op]] += 4
            seen[ONLY_THEIRS[op]].add(op)
            continue
        known = op in X86_KNOWN or op[-1:] in "bwlq" and op[:-1] in X86_KNOWN or op.startswith(("j", "cmov", "set", "f"))
        a32 = arm32_name(op)[0]
        if op in X86_ONLY or op == "int" and re.match(r"\$?\d", rest) or known and X86_REG.search(rest) or re.search(r"%[xyz]mm\d", rest) or op in ("mov", "movl") and X86_CONTROL.search(rest):
            proof["x86"] += 2
        elif (op in A64_ONLY or op.startswith("b.") and op[2:] in ARM_CONDS) and (A64_REG.search(rest) or op.startswith("b.")) and "%" not in rest and "$" not in rest:
            proof["a64"] += 2
        elif A64_FLOAT.match(op) and re.fullmatch(r"[dsqh](?:[12]?\d|3[01])(?:\s*,\s*(?:[dsqhwx](?:[12]?\d|3[01])|#[\d.]+|[a-z][a-z]))+", rest.strip(), re.I):
            proof["a64"] += 2
        elif "%" not in rest and "$" not in rest and (
                a32 in ("ldr", "str", "ldrb", "strb", "ldrh", "strh", "ldrd", "strd", "ldrex", "strex") and re.search(r"\[\s*\w+[^\]]*\]", rest)
                or a32 in ("push", "pop", "vpush", "vpop", "ldm", "ldmia", "ldmfd", "ldmdb", "stm", "stmia", "stmfd", "stmdb", "stmea", "vldmia", "vstmia") and re.search(r"\{\s*[a-z]\w*[^{}]*\}", rest)
                or a32 == "bx" and re.fullmatch(r"lr|ip|r\d+", rest.strip()) or a32 == "blx" and re.fullmatch(r"lr|ip|r\d+", rest.strip())
                 or op in ("mcr", "mrc") and re.match(r"p1[45]\s*,", rest)
                or op in ("dmb", "dsb", "isb") and rest.strip().lower() in ("ish", "sy", "ishst", "st")):
            proof["a32"] += 2
        if a32 == "svc" and re.match(r"#\s*\w+$|0$", rest.strip()):  # both ARMs have it; s390 writes "svc 190"
            calls += 2
        for name, words in OTHERS.items():
            if op in words and (rest or op in ("rts", "retl", "blr", "bctr", "restore")) and not X86_REG.search(rest) and not A64_REG.search(rest):
                if name in ("MIPS", "LoongArch") and "$" not in rest and op not in ("jal", "bnez"):
                    continue
                if name in ("RISC-V", "PowerPC") and "$" in rest or name == "m68k" and "%" not in rest and op != "rts":
                    continue
                seen[name].add(op)
                score[name] += 2 if not (name in ("PowerPC", "RISC-V", "s390x", "SPARC") and "{" in rest) else 0
    for pattern, arch in ((A32_DIRECTIVES, "a32"), (A64_DIRECTIVES, "a64"), (X86_DIRECTIVES, "x86")):
        proof[arch] += 20 * min(3, len(re.findall(pattern, text, re.M | re.I)))
    for pattern, arch in ((r"^\s*\.(?:set\s+(?:noreorder|mips)|abicalls|mips)", "MIPS"), (r"^\s*\.(?:abiversion|machine\s+(?:power|ppc))|@ha\b|@l\(r", "PowerPC"),
                          (r"^\s*\.option\s+(?:pic|rvc|norvc)|%pcrel_hi", "RISC-V"), (r"^\s*\.machine\s+\"?(?:z|arch)", "s390x")):
        found = len(re.findall(pattern, text, re.M | re.I))
        score[arch], sure[arch] = score[arch] + 20 * min(3, found), sure[arch] or found > 0
    wide = proof["a64"] or any(A64_REG.search(rest) for _, rest in statements)  # "x0" beside "svc": 64-bit ARM
    proof["a64" if wide else "a32"] += calls
    mine = max(("x86", "a64", "a32"), key=proof.get)
    other = max(OTHERS, key=score.get)
    arch = mine if proof[mine] and proof[mine] >= score[other] else other if score[other] else None
    # Many processors share words such as "ld" and "nop": one is named only when it stands out.
    if arch in OTHERS and (score[other] < 20 and len(seen[other]) < 4 or any(2 * score[o] > score[other] for o in OTHERS if o != other)
                           or not sure[other] and sum(op in OTHERS[other] for op, _ in statements) * 3 < sum(op[:1] not in ("", ".", "#", "%") for op, _ in statements)):
        arch = None
    bits = 64 if re.search(r"(?<![\w.])r(?:ax|bx|cx|dx|sp|bp|si|di|ip)\b|^\s*(?:bits\s+64|\.code64)", text, re.M | re.I) else 16 if re.search(r"^\s*(?:\[?\s*bits\s+16|\.code16|org\s+0x7c00|org\s+100h)", text, re.M | re.I) else 32
    return arch, bits


# Go has its own assembly language: other names, and the values the other way round from the processor maker's books.
GO = re.compile(r"^[ \t]*(?:TEXT|DATA|GLOBL)[ \t]+[^\n]*\(SB\)", re.M)
PREPROCESSOR = re.compile(r"\s*#\s*(if|ifdef|ifndef|elif|else|endif|include|define|undef|error|warning|pragma|line)\b\s*(.*)", re.S)
ARCH_MARKS = (("x86", r"__x86_64__|__amd64__|__amd64\b|_M_X64|__i386__|__i386\b|_M_IX86|__X86"), ("a64", r"__aarch64__|_M_ARM64"), ("a32", r"__arm__|_M_ARM\b|__thumb"),
              ("other", r"__(?:powerpc|ppc|PPC|mips|riscv|sh__|SH\d|m68k|sparc|alpha|s390|loongarch|hppa|ia64|microblaze|or1k|arc__|avr|csky|xtensa|m32r|vax|nios|metag|bfin|cris|tile|hexagon|kvx|frv)"))


# ---- Lines ----
def strip(lines, markers, hash_first, regions=()):
    """(code, comment) of every line: comments of /* */ kind, and from any of `markers` to the end."""
    out, inside_block = [], False
    def pattern_of(marks):
        return re.compile(r"\"(?:\\.|[^\"\\])*\"?|'(?:\\.|[^'\\])'|'[^']*'|/\*|" + "|".join(map(re.escape, marks)))

    patterns = {None: pattern_of(markers), "a32": pattern_of(("@", "//")), "a64": pattern_of(("//",))}
    plain = pattern_of(tuple(m for m in markers if m != "#") or ("//",))
    # The preprocessor hands on all of a definition: only C's own remarks are remarks in it, not ";", "#" or "@".
    defined = pattern_of(("//",))
    defining = False  # in the lines a "#define" goes on in
    for number, line in enumerate(lines):
        pre = PREPROCESSOR.match(line)
        define = defining or bool(pre) and pre[1] == "define"
        pattern = defined if define else plain if pre else patterns.get(regions[number] if regions else None, patterns[None])
        kept, remark, at = "", "", 0
        if not define and not inside_block and hash_first and line.lstrip().startswith("#") and not pre:
            out.append(("", line.lstrip()[1:]))
            continue
        while at < len(line):
            if inside_block:
                end = line.find("*/", at)
                remark += line[at:len(line) if end < 0 else end]
                at, inside_block = (len(line), True) if end < 0 else (end + 2, False)
                continue
            found = pattern.search(line, at)
            if not found:
                kept += line[at:]
                break
            kept += line[at:found.start()]
            if found[0] == "/*":
                inside_block, at = True, found.end()
                kept += " "
            elif found[0][0] in "\"'":
                kept += found[0]
                at = found.end()
            else:
                remark += line[found.end():]
                break
        defining = define and (kept.rstrip().endswith("\\") or inside_block)
        out.append((kept, remark))
    return out


def cut(text, sign=","):
    """The parts between the signs that are not inside brackets or quotes."""
    parts, depth, start = [], 0, 0
    for found in re.finditer(r"\"(?:\\.|[^\"\\])*\"?|'(?:\\.|[^'\\])*'?|[\[\]{}()<>]|" + re.escape(sign), text):
        mark = found[0]
        if mark in "[{(<":
            depth += 1
        elif mark in "]})>":
            depth -= 1
        elif mark == sign and depth <= 0:
            parts.append(text[start:found.start()].strip())
            start = found.end()
    parts.append(text[start:].strip())
    return parts if any(parts) else []


class Stmt:
    def __init__(self, first, last, text, labels=(), op="", rest=""):
        self.first, self.last, self.text, self.labels, self.op, self.rest = first, last, text, list(labels), op, rest
        self.low = op.lower()


def statement(first, last, text):
    """Labels, then one word and what stands after it."""
    labels, rest = [], text.strip()
    while found := re.match(rf"(?:(?:L|C|CNAME|SYMBOL_NAME)\(\s*({NAME})\s*\)|({NAME}|\d+))\s*::?(?![:\[])\s*", rest):
        label = found[1] or found[2]
        if label.lower() in ("cs", "ds", "es", "fs", "gs", "ss"):
            break
        labels.append(label)
        rest = rest[found.end():]
    parts = rest.split(None, 1)
    op = parts[0] if parts else ""
    if "(" in op and not op.startswith("("):  # ENTRY(name)
        op = op.split("(")[0]
    return Stmt(first, last, rest, labels, op, rest[len(op):].strip())


DATA_WORDS = dict(db=1, dw=2, dd=4, dq=8, dt=10, byte=1, sbyte=1, word=2, sword=2, dword=4, sdword=4, qword=8, sqword=8, real4=4, real8=8, dcb=1, dcw=2, dcd=4, dcq=8, dcdu=4, dcwu=2)
DOT_DATA = {".byte": 1, ".short": 2, ".hword": 2, ".2byte": 2, ".value": 2, ".long": 4, ".int": 4, ".4byte": 4, ".quad": 8, ".8byte": 8, ".xword": 8, ".dword": 8, ".float": 4, ".single": 4, ".double": 8, ".inst": 4, ".octa": 16}
STRINGS = (".ascii", ".asciz", ".string")
RESERVE = dict(resb=1, resw=2, resd=4, resq=8, rest=10)
SPACE = (".space", ".skip", ".zero", "space")
AFTER_NAME = {*DATA_WORDS, *RESERVE, "equ", "proc", "endp", "macro", "struct", "struc", "ends", "segment", "textequ", "proto", "label"}
SECTION_DATA = re.compile(r"\.?(?:r?o?data|bss|rdata|const|tbss|tdata)\b|data\b|__data|__const|__cstring|__bss|__literal|\breadonly\b.*\bdata|,\s*data\b", re.I)
SETTINGS = set(""".arch .arch_extension .cpu .fpu .syntax .thumb .arm .code .code16 .code32 .code64 .intel_syntax .att_syntax .eabi_attribute .thumb_func .option .abiversion .machine .altmacro .noaltmacro .subsections_via_symbols
.build_version .macosx_version_min .ios_version_min .force_thumb bits default cpu .model .386 .486 .586 .686 .686p .386p .xmm .mmx option assume .listing title subtitle page use16 use32 use64 thumb arm require8 preserve8 .nolist .list .p2align_""".split())
NOTES = set(""".file .loc .ident .size .endprolog .pushreg .allocstack .setframe .savereg .savexmm128 .seh_proc .seh_endproc .seh_endprologue .seh_pushreg .seh_stackalloc .seh_setframe .seh_savereg .seh_savexmm .seh_handler
.cantunwind .fnstart .fnend .save .vsave .pad .setfp .personality .handlerdata .addrsig .addrsig_sym .def .scl .endef .func .endfunc""".split())
SECTIONS = (".text", ".data", ".bss", ".rodata", ".const", ".const_data", ".cstring", ".data?")
EXPORTS = ("global", ".global", ".globl", "public", "export", "xdef", ".private_extern")
IMPORTS = ("extern", ".extern", "extrn", "externdef", "import", "xref")
CONDITIONALS = re.compile(r"(?:%|\.)?(if|ifdef|ifndef|ifb|ifnb|ifc|ifnc|ifeq|ifne|ifidn|ifidni|elif|elifdef|elifndef|elseif|else|endif)$", re.I)
MACRO_ENDS = ("%endmacro", "%endm", ".endm", ".endmacro", "endm")
CALLEE = dict(x86={"b", "bp", "r12", "r13", "r14", "r15", "si", "di"}, a32={*map(str, range(4, 12)), "14"}, a64={*map(str, range(19, 31)), *(f"v{i}" for i in range(8, 16))})
ARGUMENTS = dict(x86={"di", "si", "d", "c", "b", "r8", "r9"}, a32={"0", "1", "2", "3"}, a64={*map(str, range(8))})
NUMBER_REG = dict(x86={"a"}, a32={"7"}, a64={"8", "16"})
# Linux system calls by number, for each processor; macOS has its own.
CALLS = dict(x64={0: "read", 1: "write", 2: "open", 3: "close", 60: "exit", 231: "exit", 257: "open"}, x86={1: "exit", 3: "read", 4: "write", 5: "open", 6: "close", 252: "exit"},
             a32={1: "exit", 3: "read", 4: "write", 5: "open", 6: "close", 248: "exit"}, a64={63: "read", 64: "write", 57: "close", 56: "open", 93: "exit", 94: "exit"},
             mac={1: "exit", 3: "read", 4: "write", 5: "open", 6: "close"})


class Assembly:
    def __init__(self, reading):
        self.r = reading
        self.statements, self.comments = [], {}
        self.arch, self.bits, self.att, self.flavor = None, 32, False, "gnu"
        self.aliases, self.consts, self.data_names, self.code_names, self.externs, self.macros = {}, {}, set(), set(), set(), set()
        self.backwards = self.apple = self.included = self.old_thumb = False
        self.words = set()

    # ---- Reading the lines ----
    def read(self):
        lines = self.r.code
        rough = strip(lines, ("//",), False)
        rough_text = "\n".join(c for c, _ in rough)
        masm = re.search(r"^\s*(?:[\w$@?]+\s+(?:proc|endp|segment(?=\s+(?:rw|er|ro|eo|public|para|use16|use32)\b)|struc\s*$|ends\s*$)\b|\.model\b|\.code\s*(?:;|$)|end(?:\s+\w+)?\s*$|includelib\b)", rough_text, re.M | re.I)
        armasm = re.search(r"^\s*(?:AREA|EXPORT|IMPORT)\s", rough_text, re.M)
        gnu = len(re.findall(r"^\s*(?:[\w.$]+:\s*)?\.(?:globl|global|text|data|section|type|intel_syntax|asciz|string|byte|long|quad|word|syntax|align|p2align|macro|arch|bss|equ|set)\b|^\s*#\s*(?:include|define|if)|%(?:[re][a-ds][xip]|rip)\b", rough_text, re.M))
        nasm = len(re.findall(r"^\s*(?:section\s|global\s|extern\s|%(?:define|macro|include|if)|\[?bits\s|org\s|default\s|[\w.$]+:?\s+(?:d[bwdq]|res[bwdq]|equ)\s)", rough_text, re.M | re.I))
        self.flavor = "armasm" if armasm else "masm" if masm and masm[0].strip().lower() != "end" and gnu <= 2 else "nasm" if nasm > gnu else "gnu"
        first = strip(lines, (";", "@ ", "//") if self.flavor != "gnu" else ("//", "# ", "@ ", ";"), True)
        found = [statement(i, i, c) for i, (c, _) in enumerate(first, 1) if c.strip() and not PREPROCESSOR.match(c)]
        given = dict(re.findall(r"^\s*#\s*define\s+(\w+)\s+(%?[a-z]{1,3}\d{0,2})\s*$", rough_text, re.M) + re.findall(r"^\s*(\w+)\s+\.req\s+(\w+)", rough_text, re.M))
        uses = re.compile(r"\b(?:" + "|".join(map(re.escape, given)) + r")\b") if given else None
        stack, named, theirs = [], set(), set()
        for number, line in enumerate(lines, 1):
            if pre := PREPROCESSOR.match(line):
                self.region(stack, "#" + pre[1], pre[2])
            elif any(stack):
                (theirs if "other" in stack else named).add(number)

        def proven(without):
            part = [(s.low, uses.sub(lambda m: given[m[0]], s.rest) if uses else s.rest) for s in found if s.op and s.first not in without]
            return detect(part, rough_text)

        self.arch, self.bits = proven(named | theirs)
        if GO.search(rough_text):
            self.arch = "Go"
        if self.arch is None:  # the whole file may stand inside "#ifdef __x86_64__"
            self.arch, self.bits = proven(theirs)
        if self.flavor == "gnu":
            markers = {"a32": ("@", "//"), "a64": ("//",), "x86": ("#", "//")}.get(self.arch, ("#", "//", "; "))
            # Apple's assembler for ARM uses ";" for comments; elsewhere it stands between two instructions.
            self.apple = bool(re.search(r"^\s*\.(?:globa?l\s+_\w|subsections_via_symbols)|@PAGE\b", rough_text, re.M))
            if self.apple and self.arch in ("a32", "a64"):
                markers += (";",)
        else:
            markers = (";",) if self.flavor in ("masm", "armasm") else (";", "//")
        regions = []
        stack = []
        for line in lines:
            if pre := PREPROCESSOR.match(line):
                self.region(stack, "#" + pre[1], pre[2])
            regions.append(next((a for a in reversed(stack) if a), None))
        clean = strip(lines, markers, True, regions)
        # GNU's assembler reads AT&T's way unless told otherwise; Intel's shows by "[...]" or "ptr".
        intel = bool(re.search(r"\bptr\s*\[|\.intel_syntax\s+noprefix", rough_text, re.I))  # "%rsp" then stands only in remarks
        registers = re.search(r"%(?:rip|[re]?(?:ax|bx|cx|dx|si|di|bp|sp)|r\d+[dwb]?|[xyz]?mm\d|[a-d][lh]|[c-g]s|ss|cr\d|dr\d|st)\b", rough_text)
        values = " ".join(s.rest for s in found)
        bare = "[" in values or re.search(r"(?<![%\w.$])(?:[re]?(?:ax|bx|cx|dx)|[re](?:si|di|sp|bp)|[a-d][lh]|cr\d)\b", values, re.I)
        self.att = self.arch == "x86" and self.flavor == "gnu" and not intel and bool(registers or not bare)
        self.semicolon_remarks = intel
        i = 0
        while i < len(lines):
            number, text = i + 1, clean[i][0]
            i += 1
            while text.rstrip().endswith("\\") and i < len(lines):
                text = text.rstrip()[:-1].rstrip() + " " + clean[i][0].strip()
                i += 1
            if not text.strip():
                if clean[number - 1][1].strip() or "*/" in lines[number - 1] or "/*" in lines[number - 1]:
                    self.comments[number] = clean[number - 1][1]
                continue
            if pre := PREPROCESSOR.match(text):
                self.statements.append(Stmt(number, i, text.strip(), (), "#" + pre[1], pre[2].strip()))
                continue
            if self.semicolon_remarks:
                text = text.split(";")[0]
            for part in cut(text, ";") if self.flavor == "gnu" and ";" in text and not (self.apple and self.arch != "x86") else [text]:
                if part:
                    self.statements.append(self.fix(statement(number, i, part)))
        for at in range(len(self.statements) - 2, -1, -1):
            s, after = self.statements[at], self.statements[at + 1]
            if s.low in ("rep", "repe", "repz", "repne", "repnz", "lock") and not s.rest and after.op and not after.labels:
                self.statements[at:at + 2] = [Stmt(s.first, after.last, f"{s.op} {after.text}", s.labels, s.op, after.text)]
        self.r.pieces = [(s.first, s.last, s.text if s.op else " ".join(s.labels)) for s in self.statements]

    def fix(self, s):
        """NASM, MASM and ARM's own assembler also write a name without a colon: "msg db 1", "main PROC"."""
        if s.op and s.rest.startswith("=") and not s.rest.startswith("=="):  # name = value
            fixed = Stmt(s.first, s.last, s.text, [*s.labels, s.op], "=", s.rest[1:].strip())
            fixed.named = True
            return fixed
        if s.op and not s.op.startswith(".") and s.rest.lower().split()[:1] == ["macro"]:  # "epilogue MACRO", also in a .S file
            fixed = Stmt(s.first, s.last, s.text, [*s.labels, s.op], s.rest.split()[0], s.rest[5:].strip())
            fixed.named = True
            return fixed
        if self.flavor == "gnu" or not s.op:
            return s
        rest = s.rest.split(None, 1)
        word = rest[0].lower().rstrip(",") if rest else ""
        instruction = s.low in X86_KNOWN or s.low in ARM_BASES or s.low.startswith(("cmov", "set")) or re.match(r"\w+\s*(?:\[|ptr\b)", s.rest, re.I)
        if not instruction and s.low not in AFTER_NAME and s.low not in ("include", "end", "extern", "public", "invoke", "times") and (word in AFTER_NAME or word == "=" or self.flavor == "armasm" and word in (*SPACE, "function")):
            fixed = Stmt(s.first, s.last, s.text, [*s.labels, s.op], rest[0], rest[1] if len(rest) > 1 else "")
            fixed.named = True
            return fixed
        if self.flavor == "armasm" and not s.rest and self.r.code[s.first - 1][:1] not in (" ", "\t") and s.low not in ("endp", "end", "endfunc", "thumb", "arm", "ltorg"):
            return Stmt(s.first, s.last, s.text, [*s.labels, s.op])
        return s

    # ---- What the names stand for ----
    def names(self):
        """Which names are registers under another name, fixed values, data, routines."""
        registers = X86 if self.arch == "x86" else A64 if self.arch == "a64" else A32
        section, entries, pending = False, set(), []
        for s in self.statements:
            op, rest = s.low, s.rest
            if op in ("#define", "%define", "%xdefine", ".set", ".equ", "equ", "=", "textequ"):
                if s.labels and op in ("equ", "=", "textequ"):
                    name, value = s.labels[-1], rest
                else:
                    name, value = (re.split(r"\s*,\s*" if op.startswith(".") else r"(?<!,)\s+", rest, maxsplit=1) + [""])[:2]
                name, value = name.strip().split("(")[0], value.strip()
                if op == "#define":
                    self.macros.add(name)
                if value.lower().lstrip("%") in registers or value in self.aliases:
                    self.aliases[name] = value
                else:
                    self.consts[name] = value
            elif op == ".req" or rest.startswith(".req "):
                name, value = (s.op, rest.split()[-1]) if rest.startswith(".req") else (s.labels[-1] if s.labels else "", rest)
                self.aliases[name] = value
            elif s.text and re.match(r"\S+\s+\.req\s", s.text):
                self.aliases[s.text.split()[0]] = s.text.split()[-1]
            elif op in IMPORTS:
                self.externs.update(x.split(":")[0].strip() for x in cut(rest))
            elif op in EXPORTS:
                entries.update(self.bare_name(x) for x in cut(rest))
            elif op == ".type" and re.search(r"function", rest, re.I):
                entries.add(rest.split(",")[0].strip())
            elif op in ("call", "callq", "calll", "bl", "blx"):
                entries.add(self.plain_target(rest))
            elif op == "entry" or op == "end" and rest:
                entries.add(rest.strip("() "))
            elif op in ("%macro", ".macro"):
                self.macros.add(re.split(r"[\s,]+", rest)[0])
            elif op == "macro" and s.labels:
                self.macros.add(s.labels[-1])
            elif op == "#define":
                self.macros.add(re.split(r"[\s(]", rest)[0])
            # Which labels stand before data and which before code.
            section = self.section_is_data(s, section)
            pending += [l for l in s.labels if not l.isdigit()]
            if s.op:
                if self.is_data(s):
                    self.data_names.update(pending)
                    pending = []
                elif not s.op.startswith((".", "#", "%")) and op not in ("align", "even"):
                    (self.data_names if section else self.code_names).update(pending)
                    pending = []
        for name in list(self.aliases):
            value, seen = self.aliases[name], set()
            while value in self.aliases and value not in seen:
                seen.add(value)
                value = self.aliases[value]
            self.aliases[name] = value
        return entries

    def is_data(self, s):
        return s.low in DOT_DATA or s.low in STRINGS or s.low in DATA_WORDS or s.low in RESERVE or s.low in (*SPACE, ".word", ".fill", ".comm", ".lcomm") or s.low == "times" and bool(re.search(r"\s(?:d[bwdq]|res[bwdq])\s", " " + s.rest, re.I))

    def section_is_data(self, s, now):
        op = s.low
        if op in ("section", ".section", "segment", "area", ".pushsection"):
            return bool(SECTION_DATA.search(s.rest))
        if op == "segment" or op in SECTIONS:
            return op != ".text"
        return False if op == ".code" else now

    def bare_name(self, text):
        """The name in "name:type", "(name)" or "C(name)"."""
        return self.plain_target(re.sub(r"^\((.*)\)$", r"\1", text.split(":")[0].strip()))

    def plain_target(self, text):
        text = re.sub(r"^(?:qword|dword|near|far|short)\s+(?:ptr\s+)?", "", text.strip(), flags=re.I)
        text = re.sub(r"\s+wrt\s+\.\.\w+$|@(?:PLT|plt)$|\((?:PLT|plt)\)$", "", text)
        return re.sub(r"^(?:L|C|CNAME|SYMBOL_NAME)\(\s*([\w.$]+(?:\(.*\))?)\s*\)$", r"\1", text)

    # ---- Operands ----
    def reg(self, word):
        """The operand for a register's name, or None."""
        name = self.aliases.get(word, word).lstrip("%")
        table = X86 if self.arch == "x86" else A64 if self.arch == "a64" else A32
        found = table.get(name.lower())
        if not found:
            return None
        shown = word.lstrip("%")
        return O("reg", shown, {found[0]}, found[1], name=name.lower(), float=self.arch != "x86" and name[0].lower() in "sdqvhb" and name[1:].isdigit(), lanes=0)

    def label_words(self, text):
        if text not in (".", "$") and (there := counted(text)):
            return O("local", there)
        if found := re.fullmatch(r"(\d+)([bf])", text):
            return O("local", P("the mark {0} above" if found[2] == "b" else "the mark {0} below", found[1]))
        return O("name", text)

    def symbol(self, text, immediate):
        """A name or sum of names used as a number."""
        if there := counted(text):
            return O("imm", there, placed=True)
        if text in self.consts:
            return O("imm", text)
        if text in self.data_names or text in self.externs or immediate and text in self.code_names or self.flavor == "masm" and text in self.code_names:
            return O("imm", P("the address of {0}", text), symbol=text)
        return O("imm", text, symbol=text)

    def target(self, text):
        """Where a jump or call goes."""
        text = text.strip()
        indirect = text.startswith("*")
        text = text.lstrip("*").strip()
        plain = self.plain_target(text)
        if o := self.reg(plain):
            return o
        if "[" in plain or "(" in plain or indirect or re.match(r"(?:qword|dword)\b", text, re.I) or self.arch == "x86" and plain in self.data_names and self.flavor == "masm":
            o = self.x86_att(plain) if self.att else self.x86_intel(plain)
            return O("mem", o.words, o.regs) if o else None
        return self.label_words(plain) if re.fullmatch(rf"{NAME}(?:\s*[+-]\s*\w+)?|\d+[bf]", plain) else None

    def number(self, text):
        return re.fullmatch(r"-?(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[0-9a-fA-F_]*[hH]|\d[\d_]*[qobdQOBD]?|\d+\.\d*(?:[eE][+-]?\d+)?)|'(?:\\.|[^'\\])'?|\"(?:\\.|[^\"\\])\"", text)

    def expression(self, text):
        """A sum worked out while the file is assembled, shown as it is."""
        return re.fullmatch(r"(?:[\w.$?]|\\\w|%\d|\s|[-+*/()<>|&~^!]|'[^']*')+", text) and not re.search(r"[\w)]\s+[\w(]", text)

    def x86_address(self, text):
        """The address inside square brackets, without the words that only say how to assemble it."""
        text = re.sub(r"\b(?:rel|abs|nosplit|qword|dword)\s+|\s+wrt\s+\.\.\w+", "", text.strip(), flags=re.I)
        text = re.sub(r"%(\w+)", r"\1", text)
        regs = set()
        for word in re.findall(r"[A-Za-z_]\w*", text):
            if o := self.reg(word):
                regs |= o.regs
        return re.sub(r"\s*([-+*:])\s*", r"\1", text), regs

    def memory_operand(self, address, regs, size, value=None, bare=None):
        value = value if value is not None else P("the address of {0}", bare) if bare else address
        return O("mem", memory(address, size), regs, size, address=address, value=value, base="", writeback="")

    def x86_intel(self, text):
        if re.fullmatch(r"%\d|\\\w+", text):
            return self.stand_in(text)
        size = 0
        sizes = dict(byte=1, word=2, dword=4, qword=8, tword=10, oword=16, xmmword=16, ymmword=32, zmmword=64)
        while found := re.match(r"(byte|word|dword|qword|tword|oword|xmmword|ymmword|zmmword|short|near|far|strict)\b\s*(?:ptr\b)?\s*", text, re.I):
            size = sizes.get(found[1].lower(), size)
            text = text[found.end():]
        if o := self.reg(text):
            return o
        if there := counted(text):
            return O("imm", there, size=size, placed=True)
        if found := re.fullmatch(r"(?:([c-gs]s)\s*:\s*)?([\w.$@?]*)\s*\[(.*)\]([\w.+\-]*)", text, re.I):
            segment, before, body, after = found.groups()
            address, regs = self.x86_address(body)
            if segment or ":" in address:
                address = f"{segment}:{address}" if segment else address
            elif before or after:
                address = f"{before}[{address}]{after}"
            if found := re.fullmatch(r"rip(?:([+-])(\w+))?", address, re.I):
                there = away(found[1] + found[2], "end") if found[1] and found[2] != "0" else P("the address of the next instruction")
            else:
                there = counted(address)
            if there:
                return self.memory_operand(there, regs, size)
            bare = address if re.fullmatch(NAME, address) and not regs and address not in self.consts else None
            return self.memory_operand(address, regs, size, bare=bare)
        if found := re.fullmatch(r"(?:offset|OFFSET)\s+(?:flat\s*:\s*)?(.+)", text):
            return O("imm", P("the address of {0}", found[1]))
        if found := re.fullmatch(r"([c-gs]s)\s*:\s*(\w+)", text, re.I):
            return self.memory_operand(f"{found[1]}:{found[2]}", set(), size)
        if self.number(text):
            return O("imm", text, size=size)
        if re.fullmatch(NAME, text):
            if self.flavor != "nasm" and text in self.data_names and text not in self.consts:
                return self.memory_operand(text, set(), size)
            return self.symbol(text, False)
        if re.fullmatch(r"__\?*\w+\?*__|\$\$?", text) or self.expression(text) and not any(self.reg(w) for w in re.findall(r"[A-Za-z_]\w*", text)):
            return O("imm", text)
        return None

    def x86_att(self, text):
        if text in self.aliases:  # "#define arg0 %rdi"
            return self.reg(text)
        if re.fullmatch(r"\\\w+", text):
            return self.stand_in(text)
        if text.startswith("$"):
            text = text[1:].strip()
            if there := counted(text):
                return O("imm", there, placed=True)
            if self.number(text):
                return O("imm", text)
            if re.fullmatch(NAME, text):
                return self.symbol(text, True)
            return O("imm", text) if self.expression(text) else None
        if re.fullmatch(r"%\w+", text):
            return self.reg(text)
        if found := re.fullmatch(r"(?:%([c-gs]s)\s*:\s*)?(.*?)\s*(?:\(\s*(%?\w*)\s*(?:,\s*(%?\w+)\s*(?:,\s*(\d+)\s*)?)?\))?", text):
            segment, offset, base, index, scale = found.groups()
            if offset and "%" in offset:
                return None
            offset = offset.strip()
            if base and self.number(base) and not offset and not index:
                offset, base = base, None
            regs, parts = set(), []
            for name, factor in ((base, None), (index, scale)):
                if not name:
                    continue
                o = self.reg(name)
                if not o:
                    return None
                if o.words != "rip":
                    regs |= o.regs
                    parts.append(f"{o.words}*{factor}" if factor and factor != "1" else o.words)
            address = "+".join(parts)
            rip = base and base.lstrip("%").lower() == "rip" and not index and not segment
            if there := rip and (offset in ("", "0") and P("the address of the next instruction") or away(offset, "end")) or not parts and not segment and counted(offset):
                return self.memory_operand(there, regs, 0)
            if offset:
                address = offset if not address else f"{address}{offset}" if offset.startswith("-") else f"{address}+{offset}" if self.number(offset) else f"{offset}+{address}"
            if segment:
                address = f"{segment}:{address}"
            bare = offset if offset and not parts and not segment and not self.number(offset) else None
            return self.memory_operand(address, regs, 0, bare=bare) if address else None
        return None

    def arm_value(self, text):
        """What stands after "#", or a bare number or name."""
        text = text.strip().lstrip("#").strip()
        if there := counted(text):
            return O("imm", there, placed=True)
        if found := re.fullmatch(r":(lower16|upper16|lo12|got|got_lo12|tprel_lo12_nc|tprel_hi12):\s*(.+)", text):
            return O("imm", P("the {0} of the address of {1}", P(dict(lower16="low half", upper16="high half", lo12="low part", got_lo12="low part").get(found[1], "part")), found[2]), part=found[1], symbol=found[2])
        if found := re.fullmatch(r"(.+)@(?:GOT)?PAGEOFF", text):
            return O("imm", P("the {0} of the address of {1}", P("low part"), found[1]), part="lo12", symbol=found[1])
        if self.number(text):
            return O("imm", text)
        if re.fullmatch(NAME, text):
            return O("imm", text, symbol=text)
        return O("imm", text) if self.expression(text) or re.fullmatch(r"[\w\s()+\-*/<>|&~]+", text) else None

    def stand_in(self, text):
        """A parameter of a shortcut, or a register named in a file that is taken in: it may be any register."""
        return O("reg", text, {"*"}, 0, name=text.lower(), float=False, lanes=0)

    def arm_operand(self, text):
        """One ARM operand, but for shifts, which belong to the one before."""
        if o := self.reg(text):
            return o
        if re.fullmatch(r"\\\w+", text):
            return self.stand_in(text)
        if self.included and re.fullmatch(r"[A-Za-z_]\w*", text) and text not in self.consts and text not in self.data_names | self.code_names | self.externs and not text.isupper():
            return self.stand_in(text)
        if re.fullmatch(r"\d+[bf]", text):
            return self.label_words(text)
        if text.endswith(("!", "^")):
            o = self.reg(text[:-1].strip())
            if o:
                o.bang = text.endswith("!")
                return o if o.bang else None
        if found := re.fullmatch(r"(\w+)\.(\d+)([bhsdBHSD])", text):
            o = self.reg(found[1])
            if o:
                o.lanes, o.words, o.each = int(found[2]), found[1], dict(b=8, h=16, s=32, d=64)[found[3].lower()]
                return o
        if found := re.fullmatch(r"(\w+)(?:\.\d*[bhsdBHSD])?\[\d*\]", text):
            o = self.reg(found[1])
            return O("element", text, o.regs, lanes=0, float=True) if o else None
        if text.startswith("{") and text.rstrip("!^").endswith("}"):
            items, total = [], 0
            for part in cut(text.rstrip("!^")[1:-1]):
                arranged = re.search(r"\.(\d+)([bhsd])$", part.strip(), re.I)
                before = len(items)
                ends = [self.reg(re.sub(r"\.\d*[bhsd]$", "", x.strip())) for x in part.split("-")]
                if not all(ends) or len(ends) > 2:
                    return None
                if len(ends) == 2:
                    a, b = (re.fullmatch(r"([a-z]+)(\d+)", e.words) for e in ends)
                    if not (a and b and a[1] == b[1] and int(a[2]) <= int(b[2])):
                        return None
                    items += [self.reg(f"{a[1]}{i}") for i in range(int(a[2]), int(b[2]) + 1)]
                else:
                    items.append(ends[0])
                if arranged:  # "v0.8b" is 8 bytes of the register
                    total += (len(items) - before) * int(arranged[1]) * dict(b=1, h=2, s=4, d=8)[arranged[2].lower()]
            return O("list", listed(i.words for i in items), set().union(*(i.regs for i in items)) if items else (), items=items, total=total) if items else None
        if text.startswith("="):
            value = text[1:].strip()
            if there := counted(value):
                return O("literal", there)
            if self.number(value) or value in self.consts:
                return O("literal", value)
            return O("literal", P("the address of {0}", value), symbol=value)
        if found := re.fullmatch(r"\[(.*)\](!?)", text):
            return self.arm_memory(cut(found[1]), found[2])
        if there := counted(text):
            return O("name", there, placed=True)
        if text.startswith(("#", ":", "~", "(", "-")) or self.number(text) or text.endswith("@PAGEOFF"):
            return self.arm_value(text)
        if re.fullmatch(rf"{NAME}(?:@\w+)?(?:\s*[+-]\s*\w+)?|:got:\w+", text):
            return O("name", self.plain_target(text), symbol=text)
        return None

    def arm_shift(self, o, text):
        """"r1, lsl #3" and "w0, uxtb": the value changed on its way in."""
        found = re.fullmatch(r"(lsl|lsr|asr|ror|[su]xt[bhwx]|msl)\s*(?:#?\s*(\w+))?", text, re.I)
        if not found:
            return None
        kind, amount = found[1].lower(), found[2]
        if kind in ("lsl", "lsr", "asr", "ror"):
            if amount is None:
                by = self.reg(text.split()[-1])
                return O("shift", P("({0})", shifted(kind, o.words, by.words)), o.regs | by.regs, o.size, amount="", value=o.words, float=False, lanes=0) if by else None
            if self.reg(amount):
                by = self.reg(amount)
                return O("shift", P("({0})", shifted(kind, o.words, by.words)), o.regs | by.regs, o.size, amount="", value=o.words, float=False, lanes=0)
            return O("shift", P("({0})", shifted(kind, o.words, amount)), o.regs, o.size, amount=amount, value=o.words, float=False, lanes=0)
        if kind == "msl":
            return None
        value = o.words
        if kind[-1] != "x":
            words = "the lowest byte of {0}" if kind[-1] == "b" else "the lowest {1} bytes of {0}"
            value = P(words, value) if kind[-1] == "b" else P(words, value, str(dict(h=2, w=4)[kind[-1]]))
            if kind[0] == "s":
                value = P("{0}, keeping its sign", value)
        if amount and amount != "0":
            value = shifted("lsl", value, amount)
        if value is not o.words:
            value = P("({0})", value)
        return O("shift", value, o.regs, o.size, amount=amount or "", value=o.words, float=False, lanes=0)

    def arm_memory(self, parts, bang):
        if not parts:
            return None
        base = self.reg(re.sub(r"\s*(?:@\d+|:\d+)$", "", parts[0]))
        if not base:
            return None
        address, regs, offset = base.words, set(base.regs), ""
        if len(parts) > 1:
            other = self.reg(parts[1].lstrip("-"))
            value = other or self.arm_value(parts[1])
            if value is None or len(parts) > 3:
                return None
            minus = parts[1].lstrip("#").strip().startswith("-")
            regs |= value.regs
            if len(parts) > 2:
                value = self.arm_shift(value, parts[2])
                if value is None:
                    return None
            words = value.words
            if isinstance(words, str) and words.startswith("-"):
                words, minus = words[1:], True
            offset = value.words
            plain = isinstance(words, str) and re.fullmatch(r"\w+", words)
            if getattr(value, "part", "") == "lo12":
                address = O("imm", P("{0} plus {1}", address, words)).words
            elif plain and not other:
                address = address if words == "0" else f"{address}{'-' if minus else '+'}{words}"
            else:
                address = P("{0} minus {1}" if minus else "{0} plus {1}", address, words)
        o = O("mem", memory(address), regs, 0, address=address, base=base.words if base.words != base.name else base.name, offset=offset, writeback="before" if bang else "", base_regs=base.regs, parts=parts)
        if "13" in base.regs or "sp" in base.regs:
            o.base = "sp"
        return o

    def arm_operands(self, op, parts):
        ops = []
        for i, part in enumerate(parts):
            if ops and re.match(r"(?:lsl|lsr|asr|ror|[su]xt[bhwx]|msl)\b", part, re.I):
                o = self.arm_shift(ops[-1], part)
                if o is None or ops[-1].kind not in ("reg", "imm"):
                    return None
                if ops[-1].kind == "imm":
                    o.value = ops[-1].words
                ops[-1] = o
                continue
            if i == len(parts) - 1 and re.match(r"(?:csel|csinc|csinv|csneg|cset|csetm|cinc|cinv|cneg|ccmp|ccmn|fcsel)$", op) and part.lower() in ARM_CONDS:
                ops.append(O("cond", part, cond=ARM_CONDS[part.lower()]))
                continue
            if ops and ops[-1].kind == "mem" and i == len(parts) - 1 and not ops[-1].offset and not ops[-1].writeback and (part.startswith("#") or self.reg(part) or self.number(part)) and op.startswith(("ld", "st", "vld", "vst")) and op[:3] not in ("ldp", "stp") + (() if len(ops) > 1 else ()):
                value = self.reg(part) or self.arm_value(part)
                ops[-1].offset, ops[-1].writeback = value.words, "after"
                continue
            if ops and ops[-1].kind == "mem" and i == len(parts) - 1 and not ops[-1].offset and not ops[-1].writeback and op[:3] in ("ldp", "stp"):
                value = self.arm_value(part)
                if value:
                    ops[-1].offset, ops[-1].writeback = value.words, "after"
                    continue
            o = self.arm_operand(part)
            if o is None:
                return None
            ops.append(o)
        return ops

    # ---- One instruction ----
    def x86_instruction(self, s):
        op, rest, prefix = s.low, s.rest, ""
        lock = False
        if op in ("lock", "rep", "repe", "repz", "repne", "repnz", "bnd", "notrack"):
            parts = rest.split(None, 1)
            if not parts:
                return None
            lock, prefix = op == "lock", op if op.startswith("rep") else ""
            op, rest = parts[0].lower(), parts[1] if len(parts) > 1 else ""
        parts = cut(rest)
        size = 0
        sizes = dict(b=1, w=2, l=4, q=8)
        if op in ("ljmp", "ljmpl", "ljmpw", "lcall") and len(parts) == 2:
            values = [p.strip().lstrip("$") for p in parts]
            words = P("Continue at {0} in the code segment {1}" if op != "lcall" else "Call {0} in the code segment {1}", self.label_words(values[1]).words, values[0])
            return Ins(words, "Exit" if op != "lcall" else "Action", flags="lost")
        if op[:1] in "fw" and not prefix and (found := self.x87(op, parts)):
            return found
        if self.att:
            conversions = dict(cltd="cdq", cqto="cqo", cwtl="cwde", cltq="cdqe", cwtd="cwd", cbtw="cbw")
            op = conversions.get(op, op)
            if found := re.fullmatch(r"mov([sz])([bwl])([wlq])", op):
                op, size = ("movsx" if found[1] == "s" else "movzx"), sizes[found[2]]
            elif op == "movslq":
                op, size = "movsxd", 4
            elif op.startswith("movabs"):
                op = "movabs"
            elif re.fullmatch(r"cvtt?s[sdi]2s[sdi][lq]", op):
                op = op[:-1]
            elif not self.known_x86(op) and op[-1:] in sizes and self.known_x86(op[:-1]):
                op, size = op[:-1], sizes[op[-1]]
            elif op in ("movsl",) and not parts:
                op = "movsd"
        if op in ("call", "jmp") or op in X86_CONDS_JUMPS or op.startswith("loop") or op in ("jecxz", "jrcxz", "jcxz"):
            target = self.target(rest)
            if not target:
                return None
            ins = x86(self, op, [target], 0, "")
            if ins and op in ("call", "jmp") and target.kind == "name":
                ins.callee = target.words
            return ins
        if not parts and op in ("movsd", "cmpsd") and self.att:
            pass
        ops = [self.x86_att(p) if self.att else self.x86_intel(p) for p in parts]
        if not all(ops):
            return None
        if self.att:
            ops.reverse()
            if size:
                for i, o in enumerate(ops):
                    if o.kind == "mem" and op != "lea":
                        given = size if op in ("movzx", "movsx", "movsxd") else size
                        ops[i] = O("mem", memory(o.address, given), o.regs, given, address=o.address, value=o.value, base="", writeback="")
                    elif o.kind == "reg" and op in ("movzx", "movsx", "movsxd") and i == 1:
                        o.size = size
        if op in ("movzx", "movsx", "movsxd") and len(ops) == 2 and not ops[1].size:
            return None
        ins = x86(self, op, ops, size if op not in ("movzx", "movsx", "movsxd") else 0, prefix)
        if ins:
            ins.operands = ops
            if not ins.reads:
                for o in ops[1:]:
                    ins.reads |= o.regs
            if lock:
                text = ins.text
                if text is None:
                    return None
                ins.text = P("{0}, as one step that other processors cannot interrupt", text)
        return ins

    def x87(self, op, parts):
        """The decimal number stack is named "st", "st(1)" or "st0"; anything else is a place in memory."""
        ops, size = [], 0
        for p in parts:
            if found := re.fullmatch(r"%?st(?:\(?([0-7])\)?)?", p.strip(), re.I):
                ops.append(("st", int(found[1] or 0)))
                continue
            if p.strip().lower() == "%ax" or p.strip().lower() == "ax":
                return x87(op, [], self.att, 0) if op in ("fnstsw", "fstsw") else None
            o = self.x86_att(p) if self.att else self.x86_intel(p)
            if not o or o.kind != "mem":
                return None
            ops.append(("mem", o.address))
            size = o.size
        ins = x87(op, ops, self.att, size)
        if ins:
            ins.operands = []
        return ins

    def known_x86(self, op):
        return op in X86_KNOWN or op in X86_CONDS_JUMPS or op.startswith(("set", "cmov"))

    def arm_instruction(self, s):
        op = s.low
        cond, flags = None, False
        if self.arch == "a32":
            name, cond, flags = arm32_name(op.split(".")[0] if op.startswith("v") else op)
            if op.startswith("v"):
                base = op.split(".", 1)
                name, cond, flags = arm32_name(base[0])
                name = f"{name}.{base[1]}" if name and len(base) > 1 else name
        else:
            name = op
            if op.startswith("b.") and op[2:] in ARM_CONDS:
                name, cond = "b", ARM_CONDS[op[2:]]
            elif len(op) == 3 and op[0] == "b" and op[1:] in ARM_CONDS and op != "bic":
                name, cond = "b", ARM_CONDS[op[1:]]
            elif op in ("adds", "subs", "ands", "bics", "negs", "adcs", "sbcs"):
                name, flags = op[:-1], True
        if not name:
            return None
        if name in ("b", "bl") or name in ("blx",) and not self.reg(s.rest):
            target = self.target(s.rest)
            if not target or target.kind == "mem":
                return None
            if name == "b":
                ins = jump(target, None if cond == "al" else cond)
            else:
                ins = when(cond, arm(self, name, [target], None, False))
            if target.kind == "name":
                ins.callee = target.words
            return ins
        parts = cut(s.rest)
        if name in ("cbz", "cbnz", "tbz", "tbnz") and len(parts) >= 2:
            ops = self.arm_operands(name, parts[:-1])
            target = self.target(parts[-1])
            ops = ops + [target] if ops is not None and target else None
        else:
            ops = self.arm_operands(name, parts)
        if ops is None:
            return None
        for i, o in enumerate(ops):  # the zero register reads as what it gives
            if (i or name.startswith(("st", "cmp", "msr"))) and o.kind == "reg" and "zr" in o.regs:
                ops[i] = O("reg", "0", o.regs, o.size, name=o.name, float=False, lanes=0)
        if self.arch == "a64" and name in ("ldr", "ldrsw") and len(ops) == 2 and ops[1].kind == "imm" and (there := away(ops[1].words)):
            ops[1] = O("name", there, placed=True)  # a number here counts from the instruction
        ins = arm(self, name, ops, cond, flags)
        if ins is None:
            return None
        vector = any(getattr(o, "lanes", 0) or o.kind == "element" for o in ops)
        if vector and name.split(".")[0] not in ("mov", "fmov", "movi", "dup", "add", "sub", "mul", "and", "orr", "eor", "not", "mvn", "bic", "orn", "cmeq", "cmhi", "cmhs", "cmgt", "cmge", "addp", "faddp", "umaxp", "uminp", "addv", "umaxv", "uminv", "bit", "bif", "bsl", "shrn", "shl", "ushr", "sshr", "fadd", "fsub", "fmul", "fdiv", "ld1", "st1", "umov", "ldr", "str", "ldp", "stp"):
            return None
        if ins.text:
            # What tells two instructions apart and is not in the operands' names.
            each = max((o.each for o in ops if getattr(o, "lanes", 0)), default=0)
            if each and name.split(".")[0] in UNCOUNTED:
                count = max(o.lanes for o in ops if getattr(o, "lanes", 0))
                ins.text = P("{0}, in {1} pieces of {2} bits", ins.text, str(count), str(each))
            elif each:
                ins.text = P("{0}, in pieces of {1} bits", ins.text, str(each))
            if name.startswith("lda"):
                ins.text = P("{0}, keeping later uses of memory after it", ins.text)
            if name.startswith("stl"):
                ins.text = P("{0}, keeping earlier uses of memory before it", ins.text)
            if flags and name in FLAGGED:
                ins.plain = ins.text  # said when a condition that uses the flags follows in the same step
                ins.text = P("{0}, setting the flags from the result", ins.text)
        ins.operands = ops
        if not ins.reads:
            for o in ops[1:] if ins.writes else ops:
                ins.reads |= o.regs
        return when(cond, ins)

    # ---- Data and directives ----
    def item(self, text):
        """One value in a list of data."""
        if found := re.fullmatch(r"(.+?)\s+dup\s*\((.*)\)", text, re.I):
            inner = self.item(found[2].strip())
            return P("{0}, repeated {1} times", inner, found[1]) if inner else None
        if len(text) > 1 and text[0] in "\"'`" and text[-1] == text[0]:
            inner = text[1:-1]
            return P("the text {0}", q(inner)) if len(inner) != 1 or text[0] == '"' else text
        if text == "?":
            return P("no set value")
        if found := re.fullmatch(r"(?:\$|\.)\s*-\s*([A-Za-z_.][\w.]*)", text):
            return P("the number of bytes from {0} to here", found[1])
        if found := re.fullmatch(r"<?(.*?)>?", text):
            text = found[1]
        return text if text and (self.expression(text) or re.fullmatch(NAME, text) or re.fullmatch(r"offset\s+\w+", text, re.I)) else None

    def contents(self, s):
        """What a line of data puts there, in words; None when it cannot be told."""
        op, parts = s.low, cut(s.rest)
        if op == "times":
            found = re.fullmatch(r"(.+?)\s+((?:d[bwdqt]|res[bwdqt])\b.*)", s.rest, re.I | re.S)
            if not found:
                return None
            inner = self.contents(statement(s.first, s.last, found[2]))
            return P("{0}, repeated {1} times", inner, found[1]) if inner else None
        if not parts:
            return None
        if op in STRINGS:
            items = [self.item(p) if p[:1] == '"' else None for p in parts]
            if not all(items):
                return None
            if op != ".ascii":
                items = [P("{0}, ended by a zero byte", i) for i in items]
            return self.joined(items)
        if op in RESERVE:
            number = self.number(parts[0]) and parts[0].isdigit()
            size = RESERVE[op]
            return P("{0} bytes of empty room", str(int(parts[0]) * size)) if number else P("room for {0} values of {1} bytes each", parts[0], str(size)) if size > 1 else P("{0} bytes of empty room", parts[0])
        if op in SPACE:
            fill = parts[1] if len(parts) > 1 else "0" if op == ".zero" else ""
            return P("{0} bytes, each set to {1}", parts[0], fill) if fill else P("{0} bytes of empty room", parts[0])
        if op == ".fill":
            size = parts[1] if len(parts) > 1 else "1"
            value = P("{0}, in {1} bytes", parts[2] if len(parts) > 2 else "0", size) if size != "1" else P("{0}, in one byte", parts[2] if len(parts) > 2 else "0")
            return P("{0}, repeated {1} times", value, parts[0])
        if op in (".comm", ".lcomm"):
            return P("{0} bytes of empty room", parts[1]) if len(parts) > 1 else None
        size = DOT_DATA.get(op) or DATA_WORDS.get(op)
        if op == ".word":
            size = 2 if self.arch == "x86" else 4 if self.arch in ("a32", "a64") else 0
        items = [self.item(p) for p in parts]
        if not all(items):
            return None
        text = any(isinstance(i, Phrase) and i.key == "the text {0}" for i in items)
        if len(items) > 6 and not text:
            value = P("a list of {0} values, starting with {1}", str(len(items)), listed(items[:3]))
        else:
            value = self.joined(items)
        if text or not size:
            return value
        if len(items) == 1 and isinstance(items[0], Phrase) and items[0].key == "{0}, repeated {1} times":
            # Only dup(?) is room without a value; dup(5) stores the value, and a dup inside a dup counts twice.
            what, count = items[0].parts
            if isinstance(what, Phrase) and what.key == "no set value" and count != "1":
                return P("{0} bytes of empty room", count) if size == 1 else P("room for {0} values of {1} bytes each", count, str(size))
        if len(items) > 1:
            return P("{0}, one byte each", value) if size == 1 else P("{0}, in {1} bytes each", value, str(size))
        return P("{0}, in one byte", value) if size == 1 else P("{0}, in {1} bytes", value, str(size))

    def joined(self, items):
        text = items[0]
        for i in items[1:8]:
            text = P("{0} then {1}", text, i)
        return P("{0} and {1} more", text, str(len(items) - 8)) if len(items) > 8 else text

    def directive(self, s):
        """The words for a line that tells the assembler something, or None."""
        op, rest = s.low, s.rest
        name = s.labels[-1] if s.labels else ""
        parts = cut(rest)
        if op in ("#include", "%include", ".include", "include"):
            return P("The contents of {0} are placed here", rest.strip()) if rest else None
        if op in ("get", "includelib", ".incbin", "incbin"):
            return P("Use what {0} offers", rest.strip()) if rest else None
        if op in ("#define", "%define", "%xdefine", "%assign", "%idefine"):
            found = re.match(r"(\w+(?:\([^)]*\))?)\s*(.*)", rest, re.S)
            if not found:
                return None
            word, value = found[1], found[2].strip()
            if not value:
                return P("The shortcut {0} stands for nothing", word)
            if self.number(value):
                return P("The fixed value {0} is {1}", word, value)
            return P("The shortcut {0} stands for {1}", word, code(value, len(value)))  # all of it
        if op in ("#undef", "%undef", ".unreq", ".purgem", ".unset"):
            return P("Forget the shortcut {0}", rest)
        if op in ("#error", "%error", ".error", ".err", "%fatal"):
            return P("Stop building with the message {0}", rest.strip('"') and q(rest.strip('"'))) if rest else P("Stop building here")
        if op in ("#warning", "%warning", ".warning"):
            return P("Warn while building: {0}", q(rest.strip('"')))
        if op in ("#pragma", "#line"):
            return P("A setting for the code below: {0}", code(s.text))
        if op in ("equ", ".equ", ".set", "=", ".equiv", "textequ", "%assign"):
            word, value = (name, rest) if not op.startswith(".") else (parts[0] if parts else "", ", ".join(parts[1:]))
            if op == ".set" and len(parts) < 2:
                return P("A setting for the code below: {0}", code(s.text))
            value = self.item(value.strip())
            return P("The fixed value {0} is {1}", word, value) if word and value else None
        if op == ".req" or rest.startswith(".req") or " .req " in f" {s.text} ":
            words = s.text.split()
            return P("The name {0} stands for {1}", words[0], words[-1]) if len(words) == 3 else None
        if op in EXPORTS:
            return P("Let other files use {0}", listed(self.bare_name(p) for p in parts)) if parts else None
        if op in IMPORTS:
            return P("Use {0}, defined in another file", listed(p.split(":")[0].strip() for p in parts)) if parts else None
        if op in (".weak", ".weak_definition", ".weak_reference"):
            return P("Another file may replace {0} with its own", rest)
        if op in (".hidden", ".internal", ".protected", ".local"):
            return P("Keep {0} out of reach of other programs", rest)
        if op == ".type" and len(parts) == 1:
            return P("A note for tools that examine the program: {0}", code(s.text))
        if op == ".type" and len(parts) == 2:
            return P("Mark {0} as a function" if "function" in parts[1].lower() else "Mark {0} as data", parts[0])
        if op in ("section", ".section", "area", ".pushsection") or op == "segment":
            where = name if op == "segment" and name else parts[0] if parts else rest.split(None, 1)[0] if rest else ""
            return P("What follows goes in the section {0}", where.split()[0]) if where else None
        if op in SECTIONS or op == ".code" and not rest:
            return P("What follows goes in the section {0}", op)
        if op in (".previous", ".popsection"):
            return P("Go back to the section used before")
        if op in ("align", ".align", ".balign", ".p2align", "alignb", ".even", "even"):
            if op in (".even", "even"):
                return P("Start what follows at a multiple of {0} bytes", "2")
            if not parts:
                return P("A setting for the code below: {0}", code(s.text))
            power = op == ".p2align" or op == ".align" and (self.arch in ("a32", "a64") or self.apple)
            if power:
                return P("Start what follows at a multiple of {0} bytes", str(2 ** int(parts[0]))) if parts[0].isdigit() and int(parts[0]) < 32 else None
            if op == ".align" and self.arch not in ("x86",):
                return P("A setting for the code below: {0}", code(s.text))
            return P("Start what follows at a multiple of {0} bytes", parts[0])
        if op in (".org", "org", "[org"):
            return P("Place what follows at address {0}", rest.rstrip("]"))
        if op in (".ltorg", ".pool", "ltorg"):
            return P("Store the fixed values that are waiting here")
        if op.startswith(".cfi_") or op in NOTES:
            return P("A note for tools that examine the program: {0}", code(s.text))
        if op in SETTINGS or op.startswith(("[bits", "[section", "[default")):
            return P("A setting for the code below: {0}", code(s.text))
        if op in (".end", "end"):
            if op == "end" and rest:
                return P("The program starts at {0}", rest.split(",")[0].strip())
            return P("The file ends here")
        if op == "proto" and name:
            return P("Use {0}, defined in another file", name)
        return None

    # ---- The file as a whole ----
    def region(self, stack, word, rest):
        """Follow "#if" and its kin: the processor each open branch names, if it names one."""
        if word in ("#if", "#ifdef", "#ifndef", "#elif", "#else", "#endif"):
            clear = None
            if word in ("#if", "#ifdef", "#elif") and "!" not in rest:
                found = [arch for arch, marks in ARCH_MARKS if re.search(marks, rest)]
                clear = found[0] if len(found) == 1 else None
            if word in ("#if", "#ifdef", "#ifndef"):
                stack.append(clear)
            elif stack:
                stack[-1] = clear
                if word == "#endif":
                    stack.pop()

    def arches(self):
        """The processor of every statement: inside "#ifdef __aarch64__" it is the one named there."""
        stack, out = [], []
        for s in self.statements:
            self.region(stack, s.low, s.rest)
            out.append(next((a for a in reversed(stack) if a), self.arch))
        return out

    def doubt_parts(self):
        """A part with many instruction words its processor does not have is not that processor's: all of it is refused."""
        branch, parts, number = [], {}, 0
        for i, s in enumerate(self.statements):
            if s.low in ("#if", "#ifdef", "#ifndef"):
                number += 1
                branch.append(number)
            elif s.low in ("#elif", "#else") and branch:
                number += 1
                branch[-1] = number
            elif s.low == "#endif" and branch:
                branch.pop()
            op = s.op
            if not op or i in self.opened or "_" in op or op.startswith((".", "#", "%", "[")) or "(" in s.text.split()[0] or op in self.macros or op in BLOCK_OPENERS or self.is_data(s) or self.arch_of[i] not in ("x86", "a32", "a64"):
                continue
            if op in ("proc", "endp", "end", "align", "even", "section", "segment", "global", "extern", "org", "ends", "equ", "ltorg", "times", "default", "bits"):
                continue
            strange = op == op.lower() and self.translate(i, self.arch_of[i])[0] == "unknown" and (op in ONLY_THEIRS or not RARE.match(op) and not self.known_word(op, self.arch_of[i]))
            for key in ("file", branch[-1] if branch else "outside"):
                entry = parts.setdefault(key, [set(), set(), []])
                entry[0].add(op.lower())
                if strange:
                    entry[1].add(op.lower())
                entry[2].append(i)
        for total, strange, members in parts.values():
            if len(strange) >= 2 and len(strange) * 4 > len(total):
                for i in members:
                    self.arch_of[i] = None

    def known_word(self, op, arch):
        if arch == "x86":
            return op in X86_KNOWN or op in X86_ONLY or op[-1:] in "bwlq" and op[:-1] in X86_KNOWN or op.startswith(("j", "cmov", "set", "rep", "loop")) or bool(X87_WORD.match(op))
        return op in ARM_BASES or op in A64_ONLY or bool(arm32_name(op)[0]) or op in ("ret", "br", "blr", "eret", "nop", "b", "bl")

    def switches(self):
        """For each line that opens a branch of "#if": the words for the lines it decides about."""
        stack, found = [], {}
        for i, s in enumerate(self.statements):
            match = CONDITIONALS.match(s.low.lstrip("#"))
            if not match or s.low[:1] not in "#%." and self.flavor not in ("masm", "nasm"):
                continue
            word = match[1].lower()
            if word.startswith("if"):
                stack.append(i)
                found[i] = None
                continue
            if stack:
                at = stack[-1]
                opened = self.statements[at]
                first, last = opened.last + 1, s.first - 1
                lines = P("lines {0} to {1}", str(first), str(last)) if last > first else P("line {0}", str(max(first, 1)))
                found[at] = self.switch(opened, lines)
                if word == "endif":
                    stack.pop()
                    found[i] = ""
                else:
                    stack[-1] = i
                    found[i] = None
        for i in stack:
            opened = self.statements[i]
            found[i] = self.switch(opened, P("lines {0} to {1}", str(opened.last + 1), str(len(self.r.code))))
        return found

    def switch(self, s, lines):
        word = CONDITIONALS.match(s.low.lstrip("#"))[1].lower()
        rest = s.rest.strip()
        other = word.startswith("el")
        if word == "else":
            return P("Otherwise: {0}", lines)
        plain = re.fullmatch(r"(!?)\s*(?:defined\s*\(?\s*)?([A-Za-z_]\w*)\s*\)?", rest)
        if not plain or word not in ("if", "ifdef", "ifndef", "elif", "elifdef", "elifndef", "elseif"):
            condition_ = code(rest if word in ("if", "ifdef", "ifndef", "elif") else s.text)
            return P("Otherwise, only when this holds while the program is built, {0}: {1}" if other else "Only when this holds while the program is built, {0}: {1}", condition_, lines)
        if word in ("ifndef", "elifndef") or plain[1]:
            return P("Otherwise, only when the program is built without {0}: {1}" if other else "Only when the program is built without {0}: {1}", plain[2], lines)
        if word in ("if", "elif", "elseif") and "defined" not in rest:
            return P("Otherwise, only when this holds while the program is built, {0}: {1}" if other else "Only when this holds while the program is built, {0}: {1}", code(rest), lines)
        return P("Otherwise, only when the program is built with {0}: {1}" if other else "Only when the program is built with {0}: {1}", plain[2], lines)

    def routines(self, entries):
        """(name, first statement, one past the last) of every routine."""
        out, current, section, macro = [], None, False, 0
        statements = self.statements
        for i, s in enumerate(statements):
            op = s.low
            if op in ("%macro", ".macro", "macro"):
                macro += 1
            elif op in MACRO_ENDS:
                macro = max(0, macro - 1)
            if macro:
                continue
            before = section
            section = self.section_is_data(s, section)
            if section and not before and current:
                out.append((current[0], current[1], i))
                current = None
            name = None
            if op in ("proc", "function") and s.labels:
                name = s.labels[-1]
            elif op in ("entry", "entry_align", "func", "leaf_entry", "nested_entry") and s.rest.startswith("("):
                name = s.rest[1:].split(")")[0].split(",")[0].strip()
            elif op == "proc" and s.rest:
                name = s.rest.split()[0]
            elif not section:
                for label in s.labels:
                    local = label.isdigit() or label.startswith((".", "\\", "%", "@@"))
                    if label in self.data_names or label in self.consts:
                        continue
                    if label in entries or label in ("_start", "main", "_main") or not current and not local:
                        name = label
                        break
            if name and not (current and current[0] == name):
                # The lines that only announce it belong to it.
                start = i
                while start and start - 1 >= (current[1] + 1 if current else out[-1][2] if out else 0):
                    above = statements[start - 1]
                    words = {name, *(p for p in cut(above.rest))}
                    if not above.labels and (above.low in (*EXPORTS, ".type", ".weak", ".hidden") and name in words or above.low in (".align", ".p2align", ".balign", ".thumb_func", ".cfi_startproc", "align")):
                        start -= 1
                    else:
                        break
                if current:
                    out.append((current[0], current[1], start))
                current = (name, start)
            if current and (op in ("endp", "endfunc", ".endfunc", "endfunction", ".end_function") or op in ("end", "leaf_end", "nested_end") and s.rest.startswith("(") or op == ".size" and s.rest.split(",")[0].strip() == current[0]):
                out.append((current[0], current[1], i + 1))
                current = None
        if current:
            out.append((current[0], current[1], len(statements)))
        return out

    # ---- Steps ----
    def translate(self, i, arch):
        """What statement i is: ("ins", Ins), ("row", tag, words), ("skip",) or ("unknown",)."""
        s = self.statements[i]
        op = s.low
        if i in self.opened:
            words = self.opened[i]
            return ("row", "Prepare", words) if words else ("skip",)
        if op.startswith("#") and op[1:] in ("if", "ifdef", "ifndef", "elif", "else", "endif"):
            return ("skip",)
        if op == ".inst" and s.rest:
            return ("row", "Action", P("An instruction written as its number: {0}", code(s.rest)))
        if self.is_data(s):
            value = self.contents(s)
            return ("data", value) if value else ("unknown",)
        if op in ("proc", "function", "endp", "endfunc", "endfunction") or op in ("entry", "entry_align", "end", "func", "leaf_entry", "nested_entry", "leaf_end", "nested_end", "endfunc") and s.rest.startswith("("):
            name = s.rest.strip("() ").split(",")[0] if s.rest.startswith("(") else s.labels[-1] if s.labels else (s.rest.split() or [""])[0]
            if op in ("endp", "endfunction") or op in ("end", "leaf_end", "nested_end", "endfunc"):
                return ("row", "Prepare", P("The part called {0} ends here", name) if name else P("The part ends here"))
            return ("row", "Prepare", P("The part below is called {0}", name)) if name else ("unknown",)
        if op == "entry_alias" and s.rest.startswith("("):
            return ("row", "Prepare", P("Give the part below the second name {0}", s.rest.strip("() ")))
        if op in BLOCK_OPENERS:
            return ("row", "Prepare", None)
        words = self.directive(s)
        if words is not None:
            return ("row", "Prepare", words)
        if s.op in self.macros or s.text.split("(")[0] in self.macros:
            name = s.op
            given = [p for p in cut(s.rest[1:-1] if s.rest.startswith("(") and s.rest.endswith(")") else s.rest)]
            return ("ins", Ins(P("Use the shortcut {0} with {1}", name, listed(given)) if given else P("Use the shortcut {0}", name), writes={"*"}, flags="lost"))
        if shortcut := self.from_elsewhere(s, arch in ("x86", "a32", "a64")):
            return ("ins", shortcut)
        if arch not in ("x86", "a32", "a64") or s.op.startswith((".", "%", "#", "[")):
            return ("unknown",)
        kept = self.arch, self.att
        if arch != self.arch:
            self.arch, self.att = arch, arch == "x86" and "%" in s.rest
        try:
            if self.arch == "a32" and re.fullmatch(r"it[te]{0,3}", op):
                return ("it", len(op) - 1)
            ins = self.x86_instruction(s) if self.arch == "x86" else self.arm_instruction(s)
        finally:
            self.arch, self.att = kept
        return ("ins", ins) if ins else ("unknown",)

    def from_elsewhere(self, s, proven):
        """A name with brackets right behind it is no instruction anywhere. A plain word with "_" is none on x86
        and ARM, but other processors have such instructions: there the processor must be proven. In a file
        that includes others, such a word is a shortcut defined in one of them."""
        written = re.fullmatch(r"(\w+)\s*\((.*)\)\s*;?", s.text, re.S)
        if not self.included or not re.fullmatch(r"[A-Za-z_]\w*", s.op) or not (written or "_" in s.op) or not (proven or re.match(r"\w+\(", s.text)):
            return None
        name = written[1] if written else s.op
        given = cut(written[2] if written else s.rest)
        words = P("{0} with {1}", name, listed(given)) if given else name
        return Ins(P("Use the shortcut {0}, defined in another file", words), writes={"*"}, flags="lost")

    def put(self, steps, first, last, tag, words):
        steps.add(tag, words, (first, last))

    def review(self, steps, s):
        self.r.doubt()
        steps.add("Review", P("Not explained: {0}", code(s.text or " ".join(s.labels), 120)), (s.first, s.last))

    def steps_of(self, steps, start, end, routine):
        """The statements of one routine, or of what stands outside them, as steps."""
        rows = []  # (statement index, what it is)
        arches = self.arch_of
        for i in range(start, end):
            s = self.statements[i]
            for label in s.labels:
                if not getattr(s, "named", False) and label != routine and s.low not in ("equ", "=", "textequ"):
                    rows.append((i, ("label", label)))
            if s.op:
                rows.append((i, self.translate(i, arches[i])))
        self.emit(steps, rows, routine, arches)

    def emit(self, steps, rows, routine, arches):
        state, involved = None, (set(), False)  # what set the flags, and what that reads
        saved, at, start = set(), 0, True
        self.places = {}
        labels = []  # labels waiting for the data below them
        while at < len(rows):
            i, what = rows[at]
            s = self.statements[i]
            kind = what[0]
            if kind == "label":
                state, start = None, False
                after = next((w for _, w in rows[at + 1:] if w[0] != "label"), ("",))
                if after[0] == "data":
                    labels.append((what[1], s.first))
                else:
                    self.put(steps, s.first, s.first, "Prepare", P("This is the mark {0}" if what[1].isdigit() else "The part below is called {0}", what[1]))
                at += 1
                continue
            if kind == "data":
                name = labels[-1][0] if labels else s.labels[-1] if getattr(s, "named", False) else s.rest.split(",")[0] if s.low in (".comm", ".lcomm") else ""
                first = labels[0][1] if labels else s.first
                self.put(steps, first, s.last, "Prepare", P("{0} holds {1}", name, what[1]) if name else P("Store here: {0}", what[1]))
                labels = []
                at += 1
                continue
            if kind == "skip":
                self.r.cover(s.first, s.last)
                at += 1
                continue
            if kind == "unknown":
                self.review(steps, s)
                state = None
                at += 1
                continue
            if kind == "row":
                low = s.low
                if low in ("%macro", ".macro", "macro"):
                    low = "macro"
                if what[2] is None:
                    at = self.block(steps, rows, at, what)
                else:
                    self.put(steps, s.first, s.last, what[1], what[2])
                    at += 1
                    if what[1] == "Prepare" and s.low.startswith(".") and not CONDITIONALS.match(s.low):
                        continue  # a remark to the assembler leaves the flags as they are
                state = None
                continue
            if kind == "it":
                if at + 1 < len(rows) and rows[at + 1][1][0] == "ins" and rows[at + 1][1][1].cond:
                    ins = rows[at + 1][1][1]
                    after = self.statements[rows[at + 1][0]]
                    self.put(steps, s.first, after.last, ins.tag, ins.make(self.test(ins.cond, state)))
                    state, involved = self.after(ins, state, involved)
                    at += 2
                else:
                    self.put(steps, s.first, s.last, "Check", P("Some of the next {0} instructions run only if their condition holds", str(what[1])))
                    at += 1
                continue
            ins = what[1]
            used, text = self.join(rows, at, state, saved, start)
            if used:
                last = self.statements[rows[at + used - 1][0]].last
                self.put(steps, s.first, last, text[0], text[1])
                for j in range(at, at + used):
                    self.note_call(rows[j][1][1], self.statements[rows[j][0]])
                    state, involved = self.after(rows[j][1][1], state, involved)
                at += used
                start = start and text[0] == "Prepare"
                continue
            self.note_call(ins, s)
            text = ins.make(self.test(ins.cond, state)) if ins.cond else ins.text
            if ins.kind == "syscall":
                text = self.system_call(ins, {}, arches[i])
            if getattr(ins, "callee", None) in self.routine_names and ins.kind == "jump" and ins.callee != routine and not ins.cond:
                text = P("Continue in {0} and do not come back here", ins.callee)
            self.put(steps, s.first, s.last, ins.tag, text)
            if not getattr(ins, "keeps", False):
                state, involved = self.after(ins, state, involved)
            start = start and s.low in ("endbr64", "endbr32", "bti", "paciasp", "pacibsp")
            at += 1
        for name, line in labels:
            self.put(steps, line, line, "Prepare", P("The part below is called {0}", name))

    def block(self, steps, rows, at, what):
        """A shortcut, a repeated part or a structure: its lines below the one that opens it."""
        i = rows[at][0]
        s = self.statements[i]
        low = s.low
        opening = ("%macro", ".macro", "macro") if "macro" in low else ("%rep",) if low == "%rep" else (".rept", ".irp", ".irpc", ".rep") if low.startswith(".") else ("struc", "struct")
        closing = MACRO_ENDS if "macro" in low else ("%endrep",) if low == "%rep" else (".endr",) if low.startswith(".") else ("endstruc", "ends")
        depth, end = 0, at
        while end < len(rows):
            w = self.statements[rows[end][0]].low
            if rows[end][1][0] != "label":
                depth += (w in opening) - (w in closing)
                if not depth:
                    break
            end += 1
        parts = [p for p in re.split(r"[\s,]+", s.rest) if p]
        name = s.labels[-1] if low in ("macro", "struct") and s.labels else parts[0] if parts else ""
        if "macro" in low:
            words = P("The shortcut {0} stands for the steps below", name)
        elif low in ("%rep", ".rept", ".rep"):
            words = P("Write the steps below {0} times over", s.rest)
        elif low in (".irp", ".irpc") and len(parts) > 1:
            words = P("Write the steps below once for each of {1}, calling it {0}", parts[0], listed(parts[1:]))
        else:
            words = P("Define the structure {0}", name)
        self.put(steps, s.first, s.last, "Function" if "macro" in low else "Prepare", words)
        with steps.inside(words):
            self.emit(steps, rows[at + 1:end], None, self.arch_of)
        if end < len(rows):
            closer = self.statements[rows[end][0]]
            self.r.cover(closer.first, closer.last)
            if low in ("struc", "struct"):
                fields = [(x.labels[-1], x.op, (x.first, x.last)) for x in (self.statements[j] for j, w in rows[at + 1:end] if w[0] != "label") if x.labels]
                self.r.type(name, (s.first, closer.last), fields)
        return end + 1

    def test(self, cond, state):
        return condition(cond, state, self.arch != "x86")

    def after(self, ins, state, involved):
        """What is known about the flags once this instruction has run."""
        if ins.flags is not None:
            if ins.flags == "lost":
                return None, (set(), False)
            kind = ins.flags[0]
            if kind == "bit":
                return ins.flags, (set(ins.reads), False)
            if kind in ("result", "and"):
                return ins.flags, (set(ins.writes), ins.stores)
            operands = getattr(ins, "operands", [])
            regs = set(ins.reads).union(*(o.regs for o in operands))
            return ins.flags, (regs, any(o.kind == "mem" for o in operands))
        regs, in_memory = involved
        if self.old_thumb and self.arch == "a32" and ins.writes:  # there "add" and "sub" set the flags without saying so
            return None, (set(), False)
        if "*" in ins.writes or ins.writes & regs or ins.stores and in_memory:
            return None, (set(), False)
        return state, involved

    def note_call(self, ins, s):
        callee = getattr(ins, "callee", None)
        if callee and (ins.kind == "call" or callee in self.routine_names):
            self.calls.append(dict(name=callee, line=s.first, usr=None, wanted=[callee], args=0))

    def saves(self, ins):
        """The registers this instruction keeps on the stack for later, or None."""
        if ins.cond:
            return None
        if ins.kind in ("push", "save"):
            regs = ins.regs
        else:
            ops = getattr(ins, "operands", [])
            stored = ins.stores and len(ops) == 2 and ops[1].kind == "mem" and getattr(ops[1], "base", "") == "sp" and ops[0].kind == "reg"
            regs = [ops[0]] if stored else []
        keep = CALLEE.get(self.arch, set())
        return regs if regs and all(o.regs <= keep for o in regs) else None

    def frame(self, ins):
        """"mov rbp, rsp", "mov x29, sp", "add r7, sp, #0": the register that marks this function's part of the stack."""
        ops = getattr(ins, "operands", [])
        if len(ops) < 2 or ops[0].kind != "reg" or ops[1].kind != "reg" or ins.cond:
            return None
        marks = {"x86": {"bp"}, "a32": {"7", "11"}, "a64": {"29"}}.get(self.arch, set())
        stack = {"x86": "sp", "a32": "13", "a64": "sp"}.get(self.arch)
        if not (ops[0].regs <= marks and ops[1].regs == {stack}):
            return None
        return ops[0].words if ins.writes else None

    def place_of(self, ins, regs):
        """Where on the stack these registers were put or are taken from."""
        at = getattr(ins, "at", None) or str(ins.operands[1].address)
        return at, frozenset().union(*(o.regs for o in regs))

    def restores(self, ins, saved):
        if ins.cond:
            return None
        ops = getattr(ins, "operands", [])
        if ins.kind == "pop":
            regs = ins.regs
        elif ins.kind == "unsave":
            regs = ins.regs if self.place_of(ins, ins.regs) in self.places else []
        else:
            single = ins.kind == "set" and len(ops) == 2 and ops[1].kind == "mem" and getattr(ops[1], "base", "") == "sp"
            regs = [ops[0]] if single and self.place_of(ins, [ops[0]]) in self.places else []
        return regs if regs and all(o.regs <= saved for o in regs) else None

    def join(self, rows, at, state, saved, start):
        """(how many rows from `at` make one step, (tag, words)); (0, None) when this one stands alone."""
        def ins_at(j):
            return rows[j][1][1] if j < len(rows) and rows[j][1][0] == "ins" else None

        ins = ins_at(at)
        arch = self.arch_of[rows[at][0]]
        if arch != self.arch:
            return 0, None
        following = ins_at(at + 1)
        # Saving registers at the start of a function.
        if start and self.saves(ins):
            regs, j = [], at
            while (one := ins_at(j)) and self.saves(one):
                regs += self.saves(one)
                j += 1
            saved.update(*(o.regs for o in regs))
            for one in (ins_at(k) for k in range(at, j)):
                if one.kind != "push":
                    self.places[self.place_of(one, self.saves(one))] = True
            names = listed(o.words for o in regs)
            if (one := ins_at(j)) and (mark := self.frame(one)):
                return j + 1 - at, ("Prepare", P("Save {0} on the stack and use {1} to mark this function’s part of it", names, mark))
            return j - at, ("Prepare", P("Save {0} on the stack", names))
        if self.restores(ins, saved):
            regs, j = [], at
            while (one := ins_at(j)) and self.restores(one, saved):
                regs += self.restores(one, saved)
                j += 1
            return j - at, ("Prepare", P("Put back {0} from the stack", listed(o.words for o in regs)))
        if ins.kind == "ret" and not ins.cond and getattr(ins, "regs", None):
            others = [o for o in ins.regs if "15" not in o.regs]
            if others and all(o.regs <= saved for o in others):
                return 1, ("Return", sentences(P("Put back {0} from the stack", listed(o.words for o in others)), P("Leave this function")))
        if following is None or self.arch_of[rows[at + 1][0]] != arch:
            return 0, None
        # A comparison with what depends on it.
        if following.cond and isinstance(ins.flags, tuple):
            if not ins.writes and not ins.stores:
                return 2, (following.tag, following.make(self.test(following.cond, ins.flags)))
            usable = ins.flags[0] == "and" or ins.flags[0] == "cmp" or ins.flags[0] == "result" and following.cond in ("eq", "ne", "mi", "pl")
            if usable and following.kind == "jump" and ins.text is not None and not ins.cond:
                return 2, (following.tag, sentences(getattr(ins, "plain", ins.text), following.make(self.test(following.cond, ins.flags))))
        # Two instructions that make one value.
        divides = following.kind == "divide" and not following.cond
        if ins.kind == "widen" and divides and following.signed:
            a, d = {2: ("ax", "dx"), 4: ("eax", "edx"), 8: ("rax", "rdx")}[ins.size]
            return 2, ("Action", P("Divide {0} by {1}: the result goes into {2}, the remainder into {3}", a, following.operands[0].words, a, d))
        if ins.kind == "set" and divides and not following.signed:
            dest, value = ins.dest, ins.value
            if dest.regs == {"d"} and str(value.words) == "0" and dest.size >= 4:
                a, d = {4: ("eax", "edx"), 8: ("rax", "rdx")}[X86[following.operands[0].name][1] if following.operands[0].kind == "reg" else following.operands[0].size or dest.size]
                return 2, ("Action", P("Divide {0} by {1}, counting both as never negative: the result goes into {2}, the remainder into {3}", a, following.operands[0].words, a, d))
        if ins.kind == "page" and not following.cond:
            ops = getattr(following, "operands", [])
            if len(ops) == 3 and ops[1].regs == ins.dest.regs and ops[0].regs == ins.dest.regs and getattr(ops[2], "part", "") == "lo12" and str(following.text).startswith(("Set ", "Add ")) and ops[2].symbol.split("+")[0] == ins.symbol.split("+")[0]:
                return 2, ("Action", P("Set {0} to {1}", ins.dest.words, P("the address of {0}", ops[2].symbol)))
            if len(ops) == 2 and ops[1].kind == "mem" and following.kind == "set" and ops[1].base_regs == ins.dest.regs and ops[0].regs == ins.dest.regs:
                offset = str(ops[1].offset)
                if offset.endswith(ins.symbol) and "low part" in offset:
                    return 2, ("Action", P("Set {0} to {1}", ops[0].words, memory(ins.symbol)))
        if ins.kind == "set" and following.kind == "high" and ins.dest.regs == following.dest.regs and getattr(ins.value, "part", "") == "lower16" and getattr(following.value, "part", "") == "upper16" and ins.value.symbol == following.value.symbol:
            return 2, ("Action", P("Set {0} to {1}", ins.dest.words, P("the address of {0}", ins.value.symbol)))
        # Values put in place and then a call.
        arguments = ARGUMENTS.get(arch, set()) | NUMBER_REG.get(arch, set())
        values, dests, j = [], set(), at
        while (one := ins_at(j)) and one.kind == "set" and not one.cond and one.dest.kind == "reg" and one.dest.regs and one.dest.regs <= arguments and not one.dest.regs & dests and not (one.value.regs & dests) and not getattr(one.dest, "lanes", 0):
            values.append(one)
            dests |= one.dest.regs
            j += 1
        last = ins_at(j)
        if values and last and last.kind in ("call", "syscall") and not last.cond:
            setting = {r: one for one in values for r in one.dest.regs}
            if last.kind == "syscall":
                return j + 1 - at, ("Action", self.system_call(last, setting, arch, listed(self.setting(o) for o in values)))
            if last.target.kind == "name" and not dests & (NUMBER_REG.get(arch, set()) - ARGUMENTS.get(arch, set()) | ({"b"} if arch == "x86" else set())):
                return j + 1 - at, ("Action", P("With {0}, call {1}", listed(self.setting(o) for o in values), last.target.words))
        if arch == "x86" and ins.kind == "push":
            pushed, j = [], at
            while (one := ins_at(j)) and one.kind == "push" and not one.cond:
                pushed.append(one.regs[0])
                j += 1
            last = ins_at(j)
            if last and last.kind == "call" and last.target.kind == "name" and not last.cond:
                return j + 1 - at, ("Action", P("Put {0} on the stack, then call {1}", listed(o.words for o in pushed), last.target.words))
        return 0, None

    def setting(self, ins):
        """"x0 set to 5", with the way it is loaded said in full."""
        d, value = ins.dest, ins.value
        words = value.words
        if value.kind == "mem" and self.arch != "x86" and getattr(value, "writeback", ""):
            words = ins.text
        return P("{0} set to {1}", d.words, words)

    def system_call(self, ins, setting, arch, given=None):
        """What is asked of the system, when the number was set just before."""
        number_reg = dict(x86="a", a32="7", a64="8").get(arch)
        mac = arch == "a64" and getattr(ins, "number", None) == 0x80
        number_reg = "16" if mac else number_reg
        if arch == "x86" and getattr(ins, "number", None) is None and self.bits != 64 and "r11" in ins.writes:
            number_reg = None
        kind = "mac" if mac else arch
        args = dict(x86=("b", "c", "d"), a32=("0", "1", "2"), a64=("0", "1", "2"))[arch]
        if arch == "x86" and "r11" in ins.writes:
            kind, args = "x64", ("di", "si", "d")
        plain = P("Ask the system for a service")
        chosen = setting.get(number_reg)
        value = None
        if chosen is not None:
            number, seen = str(chosen.value.words), set()
            while number in self.consts and number not in seen:  # a name given to the number
                seen.add(number)
                number = self.consts[number].strip()
            found = re.fullmatch(r"(0x[0-9a-fA-F]+|\d+)", number)
            value = int(found[1], 0) if found else None
        if value is None:
            name = dict(x86="eax" if kind != "x64" else "rax", a32="r7", a64="x16" if mac else "x8")[arch]
            words = P("Ask the system for the service whose number is in {0}", str(chosen.value.words) if chosen is not None and chosen.value.kind == "imm" else name) if number_reg else plain
            return P("With {0}: {1}", given, inside(words)) if given else words
        if kind == "x64" and value >= 0x2000000:
            kind, service = "mac", CALLS["mac"].get(value - 0x2000000)
        else:
            service = CALLS[kind].get(value)
        names = dict(x86=("ebx", "ecx", "edx"), x64=("rdi", "rsi", "rdx"), a32=("r0", "r1", "r2"), a64=("x0", "x1", "x2"), mac=("x0", "x1", "x2"))[kind]
        if chosen is not None and str(chosen.dest.words).isupper():  # named the way the file writes them
            names = tuple(n.upper() for n in names)
        shown = [setting[a].value.words if a in setting else names[i] for i, a in enumerate(args)]
        channel = str(shown[0])
        if service == "write":
            to = P("the normal output") if channel == "1" else P("the error output") if channel == "2" else P("file number {0}", shown[0])
            return P("Ask the system to write {0} bytes from {1} to {2}", shown[2], shown[1], to)
        if service == "read":
            source = P("the normal input") if channel == "0" else P("file number {0}", shown[0])
            return P("Ask the system to read up to {0} bytes from {1} into {2}", shown[2], source, shown[1])
        if service == "exit":
            code = setting.get(args[0])
            if code is not None and code.value.kind == "mem":
                return P("With {0}: {1}", self.setting(code), inside(P("Ask the system to end the program with the code {0}", code.dest.words)))
            return P("Ask the system to end the program with the code {0}", shown[0])
        if service == "close":
            return P("Ask the system to close file number {0}", shown[0])
        if service == "open":
            words = P("Ask the system to open a file (service {0})", str(value))
        else:
            words = P("Ask the system for service number {0}", str(value))
        rest = [self.setting(o) for r, o in setting.items() if r != number_reg]
        return P("With {0}: {1}", listed(rest), inside(words)) if rest else words

    # ---- Handing in ----
    def summary(self, first):
        """The comment directly above line `first`."""
        lines, n = [], first - 1
        while n > 0 and n in self.comments:
            lines.insert(0, self.comments[n])
            n -= 1
        text = " ".join(t for t in (l.strip().strip("-=*#;/@ ").strip() for l in lines) if t)
        return text[:600] if any(c.isalpha() for c in text) and not re.search(r"Copyright|ORIGINAL SOFTWARE|SPDX-", text) else None

    def run(self):
        self.read()
        entries = self.names()
        self.included = any(s.low in ("#include", ".include", "%include") for s in self.statements)
        self.backwards = any(s.low == "std" for s in self.statements)
        thumb = any(s.low in (".thumb", ".thumb_func") or s.low == ".code" and s.rest == "16" for s in self.statements)
        self.old_thumb = thumb and not any(s.low == ".syntax" and "unified" in s.rest for s in self.statements)
        self.arch_of = self.arches()
        self.opened = self.switches()
        self.doubt_parts()
        routines = self.routines(entries)
        self.routine_names = {name for name, _, _ in routines}
        outside, at = [], 0
        for name, start, end in routines:
            outside.append((at, start))
            at = end
        outside.append((at, len(self.statements)))
        for name, start, end in routines:
            steps = Steps(self.r, name)
            self.calls = []
            first, last = self.statements[start].first, max(s.last for s in self.statements[start:end])
            head = next((i for i in range(start, end) if name in self.statements[i].labels), start)
            self.steps_of(steps, start, end, name)
            self.r.cover(self.statements[head].first, self.statements[head].first)
            record = self.r.function(name, (first, last), steps, (), name, self.summary(first), start=name in ("_start", "main", "_main") or self.flavor == "masm" and any(s.low == "end" and s.rest == name for s in self.statements))
            record["calls"] = self.calls
        top = Steps(self.r, "the program")
        self.calls = []
        for start, end in outside:
            self.steps_of(top, start, end, None)
        if top.rows:
            record = self.r.top(top, False)
            record["calls"] = self.calls
        unread = [s for s, a in zip(self.statements, self.arch_of) if a not in ("x86", "a32", "a64") and s.op and not s.op.startswith((".", "#", "%")) and not self.is_data(s)]
        if unread and self.arch == "Go":
            self.r.notice(P("This file is written in Go’s own assembly language, which PlainSight does not read, so its instructions are not explained."))
        elif unread and self.arch not in ("x86", "a32", "a64", None):
                self.r.notice(P("This file is written for a processor PlainSight does not read ({0}), so its instructions are not explained.", self.arch))
        elif unread:
            self.r.notice(P("PlainSight cannot tell which processor this file is written for, so its instructions are not explained."))
        comments = {"a32": ["@", "//"], "a64": ["//"], "x86": ["#", "//"]}.get(self.arch, ["#", "//"]) if self.flavor == "gnu" else [";"]
        return dict(words=sorted({s.low for s in self.statements if re.fullmatch(r"[a-z]{2,}\d*", s.low)})[:300], comments=comments, anycase=True)


BLOCK_OPENERS = ("%macro", ".macro", "macro", "%rep", ".rept", ".rep", ".irp", ".irpc", "struc", "struct")
X86_KNOWN = set("""rdssp incssp rstorssp stmxcsr ldmxcsr fnstcw fldcw cmc clc stc cld std cli sti mov movabs lea xchg add sub adc sbb and or xor not neg inc dec mul imul div idiv shl sal shr sar rol ror cmp test push pop call jmp ret leave int bt bts btr btc bsf bsr tzcnt lzcnt popcnt bswap xadd cmpxchg
loop nop pusha popa pushf popf movsb movsw movsd movsq stosb stosw stosd stosq lodsb lodsw lodsd lodsq scasb scasw scasd cmpsb cmpsw cmpsd cbw cwde cdqe cwd cdq cqo enter iret in out hlt""".split())


def parse(reading):
    return Assembly(reading).run()
