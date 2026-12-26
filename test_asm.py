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
"""Assembly: x86, x64 and ARM, in the ways of writing they come in."""
import unittest

import analyze_code, filetypes
from language_checks import checks

DEEP = ("    mov eax, ", "(", "1", ")", "\n", "label:\n")
BAD = "    mov eax, ((( @@ ???\n"
INTEL = "bits 64\nsection .text\nf%d:\n    mov eax, %d\n    add eax, ebx\n    ret\n"
ARM = "        .text\n        .global f%d\nf%d:\n        add x0, x0, #%d\n        ret\n"
ATT = "        .text\n        .globl f%d\nf%d:\n        addl $%d, %%eax\n        ret\n"
THUMB = "        .thumb\n        .global f%d\nf%d:\n        adds r0, r0, #%d\n        bx lr\n"


class Good(str):
    """A part that is repeated, filled in with its number."""

    def __mod__(self, values):
        return str.__mod__(self, (values[0],) * (self.count("%d") - 1) + (values[1],))


X64 = checks("asm", "asm", links=("_start", "print_text"), good=Good(INTEL), bad=BAD, deep=DEEP, expected={
    "Definitions": ["The fixed value SYS_WRITE is 1", "greeting holds the text \"Tea counter\" then 10", "prices holds 250 then 300 then 180 then 420, in 4 bytes each",
                    "buffer holds 64 bytes of empty room", "What follows goes in the section .text"],
    "_start": ["With rsi set to the address of greeting and rdx set to greet_len, call print_text", "Set the memory at total to rax",
               "If rax is at most the memory at limit, counting both as never negative, continue at the part called .quiet", "Ask the system to end the program with the code 0"],
    "add_up": ["Save rbx on the stack", "Set eax to 0", "If ebx is at least ecx, continue at the part called .done", "Set edx to the memory at rdi+rbx*4", "Add rdx to rax",
               "Increase ebx by one", "Put back rbx from the stack", "Leave this function"],
    "print_text": ["Ask the system to write rdx bytes from rsi to the normal output"],
})
AARCH64 = checks("asm", "s", links=("_start", "largest"), good=Good(ARM), bad=BAD, deep=DEEP, expected={
    "Definitions": ["title holds the text \"Weather log\\n\", ended by a zero byte", "temps holds a list of 7 values, starting with 18, 21 and 25, in 4 bytes each"],
    "_start": ["Set x1 to the address of title", "With x0 set to the address of temps and w1 set to DAYS, call largest", "Set the 4 bytes of memory at x9 to w0",
               "If w0 is less than 28, continue at the part called finish", "Ask the system to end the program with the code 0"],
    "largest": ["Save x29 and x30 on the stack and use x29 to mark this function’s part of it", "Set w2 to the 4 bytes of memory at x0. Add 4 to x0",
                "Subtract 1 from w1. If w1 equals 0, continue at the mark 2 below", "Set w2 to w3 if w3 is greater than w2, otherwise w2",
                "Put back x29 and x30 from the stack"],
})
X86 = checks("asm", "s", sample="everyday-x86.s", links=("main", "count_out"), good=Good(ATT), bad=BAD, deep=DEEP, expected={
    "Definitions": ["welcome holds the text \"Library desk\", ended by a zero byte", "shelf holds 1 then 0 then 1 then 1 then 0 then 1, one byte each", "fine holds 25, in 4 bytes"],
    "main": ["Save ebp on the stack and use ebp to mark this function’s part of it", "Make room for 16 bytes on the stack", "Put the address of welcome on the stack, then call puts",
             "Set the 4 bytes of memory at ebp-4 to eax", "If eax equals 0, continue at the part called .Lnone", "Multiply eax by the 4 bytes of memory at fine",
             "Subtract 5 from eax", "Give back this function’s stack room and put back ebp"],
    "count_out": ["Set esi to the 4 bytes of memory at esp+8", "If edx is at least ecx, continue at the part called .Ldone",
                  "If the byte of memory at esi+edx is not equal to 1, continue at the part called .Lskip", "Increase eax by one"],
})
ARM32 = checks("asm", "s", sample="everyday-arm.s", links=("_start", "total_weight"), good=Good(THUMB), bad=BAD, deep=DEEP, expected={
    "Definitions": ["weights holds 120 then 80 then 250 then 95, in 2 bytes each", "heavy holds 0, in 4 bytes", "The fixed value MAX_LOAD is 500"],
    "_start": ["With r0 set to the address of weights and r1 set to PARCELS, call total_weight", "If r0 is at most MAX_LOAD, counting both as never negative, continue at the part called done",
               "Ask the system to end the program with the code 0"],
    "total_weight": ["Save r4, r5, r6 and lr on the stack", "If r1 equals 0, continue at the part called finish", "Set r2 to the 2 bytes of memory at r6. Add 2 to r6",
                     "Add r2 to r4", "If r2 is greater than 100, counting both as never negative: add 1 to r5", "Set the 4 bytes of memory at r3 to r5",
                     "Put back r4, r5 and r6 from the stack. Leave this function"],
})


def said(text, name="file"):
    report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["asm"], name)
    assert not report["build"]["faults"], report["build"]["faults"]
    return [x["body"] for f in report["functions"] for x in f["rows"]]


def x64(*lines):
    return said("bits 64\n" + "".join(f"    {line}\n" for line in lines))[1:]


def att(*lines):
    return said("".join(f"    {line}\n" for line in lines))


def a64(*lines):
    return said("    .arch armv8-a\n" + "".join(f"    {line}\n" for line in lines))[1:]


def a32(*lines):
    return said("    .syntax unified\n" + "".join(f"    {line}\n" for line in lines))[1:]


class Special(unittest.TestCase):
    maxDiff = None

    def test_reversed_order(self):
        for intel, gnu in ((("mov eax, ebx",), ("movl %ebx, %eax",)), (("sub eax, 5",), ("subl $5, %eax",)),
                           (("cmp eax, 10", "jl done"), ("cmpl $10, %eax", "jl done")), (("imul eax, ebx",), ("imull %ebx, %eax",)),
                           (("imul eax, ebx, 3",), ("imull $3, %ebx, %eax",))):
            with self.subTest(intel):
                self.assertEqual(x64(*intel), att(*gnu))
        self.assertEqual(att("movl %ebx, %eax"), ["Set eax to ebx"])
        self.assertEqual(att("subl $5, %eax"), ["Subtract 5 from eax"])
        self.assertEqual(att("cmpl $10, %eax", "jl done"), ["If eax is less than 10, continue at the part called done"])
        self.assertEqual(att("imull %ebx, %eax"), ["Multiply eax by ebx"])
        self.assertEqual(att("movq %rax, %rbx"), ["Set rbx to rax"])
        self.assertEqual(x64("mov rbx, rax"), ["Set rbx to rax"])

    def test_signed_and_unsigned(self):
        self.assertEqual(x64("cmp eax, ebx", "jg x"), ["If eax is greater than ebx, continue at the part called x"])
        self.assertEqual(x64("cmp eax, ebx", "ja x"), ["If eax is greater than ebx, counting both as never negative, continue at the part called x"])
        self.assertEqual(a32("cmp r0, r1", "blt x"), ["If r0 is less than r1, continue at the part called x"])
        self.assertEqual(a32("cmp r0, r1", "blo x"), ["If r0 is less than r1, counting both as never negative, continue at the part called x"])

    def test_test_and_flags(self):
        self.assertEqual(x64("test eax, eax", "js x"), ["If eax is negative, continue at the part called x"])
        self.assertEqual(x64("test al, 4", "jz x"), ["If al and 4 have no bit in common, continue at the part called x"])
        self.assertEqual(x64("cmp eax, 1", "mov eax, 2", "je x"), ["Compare eax with 1", "Set eax to 2", "If the last check says equal or zero, continue at the part called x"])
        self.assertEqual(x64("cmp ecx, 1", "mov eax, 2", "je x")[-1], "If ecx equals 1, continue at the part called x")
        self.assertEqual(x64("cmp eax, 1", "l:", "je x")[-1], "If the last check says equal or zero, continue at the part called x")

    def test_hidden_registers(self):
        self.assertEqual(x64("xor edx, edx", "div ecx"), ["Divide eax by ecx, counting both as never negative: the result goes into eax, the remainder into edx"])
        self.assertEqual(x64("cdq", "idiv ecx"), ["Divide eax by ecx: the result goes into eax, the remainder into edx"])
        self.assertEqual(x64("mul ecx"), ["Work out eax times ecx, counting both as never negative: the high half goes into edx, the low half into eax"])
        self.assertEqual(x64("rep movsb"), ["Copy rcx bytes from the memory at rsi to the memory at rdi"])

    def test_no_joining_across_other_things(self):
        self.assertEqual(x64("mov edi, 1", "inc ebx", "call f"), ["Set edi to 1", "Increase ebx by one", "Call f"])
        self.assertEqual(x64("mov edi, 1", "mov esi, edi", "call f")[-1], "With esi set to edi, call f")

    def test_arm_addresses(self):
        self.assertEqual(a64("ldr x0, [x1], #8"), ["Set x0 to the 8 bytes of memory at x1. Add 8 to x1"])
        self.assertEqual(a64("ldr x0, [x1, #8]!"), ["Add 8 to x1. Set x0 to the 8 bytes of memory at x1"])
        self.assertEqual(a64("ldr x0, [x1, #8]"), ["Set x0 to the 8 bytes of memory at x1+8"])
        self.assertEqual(a64("ldr x0, [x1, x2, lsl #3]"), ["Set x0 to the 8 bytes of memory at x1 plus (x2 with its bits moved left by 3)"])
        self.assertEqual(a32("ldr r0, =table"), ["Set r0 to the address of table"])
        self.assertEqual(a32("strb r1, [r0, #-1]"), ["Set the byte of memory at r0-1 to the lowest byte of r1"])

    def test_arm_shifts_and_conditions(self):
        self.assertEqual(a32("add r0, r1, r2, lsl #2"), ["Set r0 to r1 plus (r2 with its bits moved left by 2)"])
        self.assertEqual(a32("cmp r0, #0", "moveq r1, #1"), ["If r0 equals #0: set r1 to 1".replace("#", "")])
        self.assertEqual(a32("bxne lr"), ["If the last check says not equal or not zero: leave this function"])
        self.assertEqual(a64("cmp w0, #3", "cset w1, hi"), ["Set w1 to 1 if w0 is greater than 3, counting both as never negative, otherwise 0"])
        self.assertEqual(a64("tbnz x0, #3, out"), ["If bit 3 of x0 is 1, continue at the part called out"])

    def test_other_processors_are_refused(self):
        for text in ("    .set noreorder\n    addiu $sp, $sp, -32\n    sw $ra, 28($sp)\n    jr $ra\n", "    mflr r0\n    stw r0, 4(r1)\n    blr\n",
                     "    addi sp, sp, -16\n    sd ra, 8(sp)\n    jalr a0\n", "    stmg %r6, %r15, 48(%r15)\n    lgr %r2, %r3\n"):
            with self.subTest(text):
                report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["asm"], "x")
                rows = [x for f in report["functions"] for x in f["rows"]]
                self.assertTrue(rows and all(x["body"].startswith(("Not explained: ", "A setting")) for x in rows), rows)
                self.assertTrue(report["issues"])

    def test_unknown_is_not_guessed(self):
        self.assertEqual(x64("vpshufb ymm0, ymm1, ymm2"), ["Not explained: “vpshufb ymm0, ymm1, ymm2”"])
        self.assertEqual(x64("mov eax, [rbx+", "frobnicate eax"), ["Not explained: “mov eax, [rbx+”", "Not explained: “frobnicate eax”"])
        self.assertEqual(a64("whilelo p0.b, x3, x2"), ["Not explained: “whilelo p0.b, x3, x2”"])
        self.assertEqual(a64("SPECIAL x0, x1"), ["Not explained: “SPECIAL x0, x1”"])

    def test_data(self):
        self.assertEqual(said("section .data\nname db 'Ann', 0\nsizes: dw 1, 2\nroom resd 4\nblock: times 8 db 0\n")[1:],
                         ["name holds the text \"Ann\" then 0", "sizes holds 1 then 2, in 2 bytes each", "room holds 16 bytes of empty room", "block holds 0, in one byte, repeated 8 times"])

    def test_masm(self):
        rows = said(".model flat\n.data\ncount DWORD 5\n.code\nmain PROC\n    mov eax, count\n    mov ebx, OFFSET count\n    ret\nmain ENDP\nEND main\n")
        self.assertIn("Set eax to the memory at count", rows)
        self.assertIn("Set ebx to the address of count", rows)

    def test_build_switches(self):
        rows = said("#ifdef __aarch64__\n    add x0, x0, #1\n#else\n    addl $1, %eax\n#endif\n")
        self.assertEqual(rows, ["Only when the program is built with __aarch64__: line 2", "Add 1 to x0", "Otherwise: line 4", "Add 1 to eax"])

    def test_sixty_instructions_read_differently(self):
        cases = {
            x64: ["mov eax, ebx", "mov ebx, eax", "mov eax, [rbx]", "mov [rbx], eax", "lea rax, [rbx+4]", "add eax, ebx", "sub eax, ebx", "adc eax, ebx", "sbb eax, ebx", "and eax, ebx", "or eax, ebx",
                  "xor eax, ebx", "not eax", "neg eax", "inc eax", "dec eax", "imul eax, ebx", "shl eax, 1", "shr eax, 1", "sar eax, 1", "rol eax, 1", "ror eax, 1", "cmp eax, ebx", "test eax, ebx",
                  "xchg eax, ebx", "movzx eax, bl", "movsx eax, bl", "push rax", "pop rax", "call f", "jmp f", "ret", "nop", "cdq", "bswap eax", "bsf eax, ebx", "bsr eax, ebx", "popcnt eax, ebx",
                  "sete al", "setne al", "cmove eax, ebx", "movaps xmm0, xmm1", "addps xmm0, xmm1", "addss xmm0, xmm1", "paddd xmm0, xmm1", "pxor xmm0, xmm0", "rep stosb", "cld", "std", "pause"],
            a64: ["mov x0, x1", "mvn x0, x1", "add x0, x1, x2", "sub x0, x1, x2", "mul x0, x1, x2", "udiv x0, x1, x2", "sdiv x0, x1, x2", "madd x0, x1, x2, x3", "msub x0, x1, x2, x3", "lsl x0, x1, #2",
                  "lsr x0, x1, #2", "asr x0, x1, #2", "ldr x0, [x1]", "ldr w0, [x1]", "ldrb w0, [x1]", "ldrsb w0, [x1]", "str x0, [x1]", "ldp x0, x1, [x2]", "stp x0, x1, [x2]", "csel x0, x1, x2, eq",
                  "csinc x0, x1, x2, eq", "cbz x0, f", "cbnz x0, f", "clz x0, x1", "rbit x0, x1", "rev x0, x1", "sxtw x0, w1", "uxtb w0, w1", "br x3", "blr x3", "fadd d0, d1, d2", "fsub d0, d1, d2",
                  "scvtf d0, x1", "fcvtzs x0, d1", "dmb ish", "wfi"],
            a32: ["rsb r0, r1, r2", "bic r0, r1, r2", "orn r0, r1, r2", "teq r0, r1", "cmn r0, r1", "push {r0}", "pop {r0}", "ldmia r0, {r1, r2}", "stmia r0, {r1, r2}", "umull r0, r1, r2, r3"],
        }
        seen = {}
        for read, lines in cases.items():
            for line in lines:
                rows = read(line)
                self.assertEqual(len(rows), 1, (line, rows))
                self.assertNotIn("Not explained", rows[0], line)
                self.assertNotIn(rows[0], seen, (line, seen.get(rows[0])))
                seen[rows[0]] = line
        self.assertGreaterEqual(len(seen), 60)


    def test_instructions_that_differ_read_differently(self):
        pairs = {x64: [("movaps xmm0, [rsi]", "movq xmm0, [rsi]"), ("movaps xmm0, xmm1", "movq xmm0, xmm1"), ("comiss xmm0, xmm1", "comisd xmm0, xmm1"),
                       ("fnstcw [rsi]", "fnstenv [rsi]"), ("fldcw [rsi]", "fldenv [rsi]"), ("fprem", "fprem1")],
                 a64: [("add x0, x1, x2", "adds x0, x1, x2"), ("ldr x0, [x1]", "ldar x0, [x1]"), ("str x0, [x1]", "stlr x0, [x1]"), ("mov w0, w0", "nop"),
                       ("scvtf d0, x1", "ucvtf d0, x1"), ("fcvtzs x0, d1", "fcvtzu x0, d1"), ("add v0.8b, v1.8b, v2.8b", "add v0.8h, v1.8h, v2.8h"),
                       ("addp v0.8b, v1.8b, v2.8b", "addp v0.4s, v1.4s, v2.4s"), ("addp v0.2s, v1.2s, v2.2s", "addp v0.4s, v1.4s, v2.4s"), ("mov v0.8b, v1.8b", "mov v0.16b, v1.16b"), ("bsl v0.8b, v1.8b, v2.8b", "bsl v0.16b, v1.16b, v2.16b"), ("ld1 {v0.8b}, [x1]", "ld1 {v0.16b}, [x1]"), ("ldp x0, x2, [sp], #16", "ldpsw x0, x2, [sp], #16")],
                 a32: [("adds r0, r1, r2", "add r0, r1, r2"), ("vneg.s16 q0, q1", "vneg.s32 q0, q1")]}
        for read, two in pairs.items():
            for one, other in two:
                with self.subTest(one=one, other=other):
                    self.assertNotEqual(read(one), read(other))


    def test_fcomi_reads_differently_from_fcom(self):
        for one, other in (("fcom st1", "fcomi st0, st1"), ("fcomp st1", "fcomip st0, st1"), ("fucom st1", "fucomi st0, st1")):
            with self.subTest(one=one):
                self.assertNotEqual(x64(one), x64(other))


class Lines(unittest.TestCase):
    def test_a_semicolon_in_a_definition_is_no_remark(self):
        whole = ".text; .globl name; .type name,@function; .align 4; name:"
        for head in ("", "bits 64\n", "        .arch armv8-a\n", "        .syntax unified\n"):
            with self.subTest(head=head):
                self.assertIn("The shortcut ENTRY(name) stands for “" + whole + "”", said(head + "#define ENTRY(name) " + whole + "\n"))
                self.assertIn("The shortcut LOAD(a, b) stands for “{ LW a, b ; ADD b, b, 8 }”", said(head + "#define LOAD(a, b) \\\n  { LW a, b ; \\\n    ADD b, b, 8 }\n"))

    def test_a_line_ending_with_a_backslash_goes_on(self):
        for head in ("", "bits 64\n", "        .arch armv8-a\n"):
            with self.subTest(head=head):
                rows = said(head + "#include <tile.h>\n        addi FRAME_SIZE, STACK_ARG_BYTES, \\\n            REG_SIZE + REG_SIZE + LINKAGE_SIZE + 7\n")
                self.assertEqual([r for r in rows if "REG_SIZE" in r], [r for r in rows if "FRAME_SIZE" in r])
                self.assertEqual(len([r for r in rows if "LINKAGE_SIZE" in r]), 1)


class Proof(unittest.TestCase):
    maxDiff = None
    OTHERS = dict(
        superh="    mov.l r8,@-r15\n    sts.l pr,@-r15\n    mov r15,r14\n    mov r5,r3\n    add r3,r3\n    tst r5,r5\n    and r1,r0\n    rts\n",
        m68k="    move.l %a7,%a1\n    move.l (%sp)+,%d0\n    lea (%sp),%a0\n    addq.l #4,%sp\n    rts\n",
        microblaze="    addik r1, r1, -32\n    swi r15, r1, 0\n    add r7, r15, r0\n    rtsd r15, 8\n    nop\n",
        s390x="    stmg %r6, %r15, 48(%r15)\n    lgr %r2, %r3\n    svc 190\n    br %r14\n",
        vax="    pushl %r11\n    pushl %sp\n    movl $1, %r0\n    calls $0, foo\n    ret\n",
        avr32="    mov r0, sp\n    sub sp, r10\n    mov r1, r12\n    ld.w r2, sp[0]\n    ret r12\n",
        arc="    push_s blink\n    add sp, fp, -16\n    ld r0, [sp, 4]\n    bl helper\n    j_s [blink]\n",
        m32r="    push lr\n    sub sp, r2\n    add sp, lr\n    jl r3\n    jmp lr\n",
        meta="    MOV D1RtP, D0Re0\n    SETL [A0StP+#8], D0Ar2, D1Ar1\n    ADD A0StP, A0StP, #16\n    MOV PC, D1RtP\n",
        powerpc="    mflr r0\n    stw r0, 4(r1)\n    cmpw cr7, r3, r4\n    blr\n",
        mips="    addiu $sp, $sp, -32\n    sw $ra, 28($sp)\n    move $a0, $zero\n    jr $ra\n",
        riscv="    addi sp, sp, -16\n    sd ra, 8(sp)\n    add x1, x2, x3\n    jalr a0\n",
        sparc="    save %sp, -96, %sp\n    ld [%fp+68], %o0\n    ret\n    restore\n",
        alpha="    ldq $1, 0($16)\n    addq $1, 1, $1\n    ret $31, ($26), 1\n",
        loongarch="    addi.d $sp, $sp, -16\n    st.d $ra, $sp, 8\n    jr $ra\n",
        openrisc="    l.addi r1, r1, -16\n    l.sw 0(r1), r9\n    l.jr r9\n    l.nop\n",
        parisc="    stw %rp, -20(%sp)\n    ldo 64(%sp), %sp\n    bv %r0(%rp)\n",
        itanium="    alloc r35=ar.pfs,0,5,0,0\n    mov r8=r32\n    br.ret.sptk.many b0\n",
        csky="    subi sp, 16\n    stw r15, (sp, 0)\n    mov a0, r4\n    rts\n",
        xtensa="    entry a1, 32\n    l32i a2, a3, 0\n    addi a2, a2, 1\n    retw.n\n")

    def rows(self, text):
        report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["asm"], "x")
        return [x for f in report["functions"] for x in f["rows"]], report["issues"]

    def test_room_is_only_said_where_no_value_is_stored(self):
        rows, _ = self.rows(".386\n.model flat\n.data\nr1 dw 1000 dup(?)\nr2 db 9 dup(?)\nr3 dw 1 dup(?)\nr4 dw 10 dup(1)\nr5 dw 2 dup(3 dup(?))\nr6 dd 10 dup(0FFh)\n.code\ngo:\n    mov eax, 1\n    ret\nEND go, ds:r1, ss:r2\n")
        self.assertEqual([r["body"] for r in rows][3:9], ["r1 holds room for 1000 values of 2 bytes each", "r2 holds 9 bytes of empty room", "r3 holds no set value, repeated 1 times, in 2 bytes",
                         "r4 holds 1, repeated 10 times, in 2 bytes", "r5 holds no set value, repeated 3 times, repeated 2 times, in 2 bytes", "r6 holds 0FFh, repeated 10 times, in 4 bytes"])
        self.assertEqual(rows[-1]["body"], "The program starts at go")

    def test_twenty_processors_are_refused(self):
        for name, text in self.OTHERS.items():
            for head in ("", "#include <ffi.h>\n"):
                with self.subTest(name, head=head):
                    rows, issues = self.rows(head + text)
                    self.assertEqual([x["body"] for x in rows if x["tag"] not in ("Prepare", "Review")], [])
                    self.assertTrue(issues)

    def test_r_registers_prove_nothing(self):
        self.assertEqual(said("    mov r5, r3\n"), ["Not explained: “mov r5, r3”"])
        self.assertEqual(said("    .syntax unified\n    mov r5, r3\n")[1:], ["Set r5 to r3"])
        self.assertEqual(said("    mov r5, r3\n    bx lr\n")[0], "Set r5 to r3")

    def test_x86_proof(self):
        self.assertIn("Set the memory at 0x02 to cs", said("    mov %cs, 0x02\n"))
        self.assertIn("Set ax to 0", said(".code16\n    mov $0, %ax\n"))
        self.assertIn("Set EAX to CR0", said("    MOV EAX,CR0\n"))
        self.assertEqual(said("    int $128\n    ret\n")[-1], "Leave this function")

    def test_too_many_strange_words(self):
        rows = said("    mov %eax, %ebx\n    frob %eax\n    zork %ebx\n")
        self.assertTrue(all(r.startswith("Not explained") for r in rows), rows)

    def test_part_for_another_processor(self):
        rows = said("#ifdef __sh__\n    mov r5,r3\n#else\n    movl $1, %eax\n#endif\n")
        self.assertIn("Not explained: “mov r5,r3”", rows)
        self.assertIn("Set eax to 1", rows)

    def test_remarks_do_not_decide_the_order(self):
        self.assertEqual(said("    mov eax, dword ptr [rsp] ; movl (%rsp), %eax\n"), ["Set eax to the 4 bytes of memory at rsp"])


class Machine(unittest.TestCase):
    maxDiff = None

    def test_decimal_stack(self):
        top = "the top of the stack of decimal numbers"
        self.assertEqual(att("fldl 4(%esp)"), ["Put the decimal number at the 8 bytes of memory at esp+4 on top of the stack of decimal numbers"])
        self.assertEqual(att("fsubrl 4(%esp)"), [f"Set {top} to the 8 bytes of memory at esp+4 minus {top}"])
        self.assertEqual(att("fsubl 4(%esp)"), [f"Set {top} to {top} minus the 8 bytes of memory at esp+4"])
        self.assertEqual(att("fsub %st(1), %st"), [f"Set {top} to {top} minus st(1)"])
        self.assertEqual(att("fsub %st, %st(1)"), ["Not explained: “fsub %st, %st(1)”"])
        self.assertEqual(att("fsubp %st, %st(1)"), ["Not explained: “fsubp %st, %st(1)”"])
        self.assertEqual(x64("fsub st1, st0"), [f"Set st(1) to st(1) minus {top}"])
        self.assertEqual(att("faddp %st, %st(1)"), [f"Add {top} to st(1). Take the top number off that stack"])
        self.assertEqual(att("fstpl 4(%esp)"), [f"Set the 8 bytes of memory at esp+4 to {top}. Take the top number off that stack"])
        self.assertEqual(att(".code32", "fyl2x")[1:], [f"Set st(1) to st(1) times the logarithm of {top} to the base 2. Take the top number off that stack"])

    def test_system_instructions(self):
        self.assertEqual(att("ljmp $8, $.next"), ["Continue at .next in the code segment 8"])
        self.assertEqual(att("lgdt gdt_descriptor"), ["Load the table of memory segments from the description at gdt_descriptor"])
        self.assertEqual(att("lidt 8"), ["Load the table of interrupt handlers from the description at 8"])
        self.assertEqual(att("mov %cr0, %eax"), ["Set eax to cr0"])
        self.assertEqual(att("out %al, $0x20"), ["Send al to hardware port 0x20"])
        self.assertEqual(att(".code32", "sahf")[1:], ["Set the flags from ah"])
        self.assertEqual(att(".code16", "jmp .")[1:], ["Jump to this same line again and again"])
        self.assertEqual(att(".code16", "rep", "movsw")[1:], ["Copy cx pieces of 2 bytes from the memory at si to the memory at di"])
        self.assertEqual(att("movl %eax, %ebx", "call C(helper)")[-1], "Call helper")

    def test_shortcuts_from_other_files(self):
        head = '#include "x.h"\n    movl %eax, %ebx\n'
        self.assertEqual(said(head + "    cfi_startproc\n")[-1], "Use the shortcut cfi_startproc, defined in another file")
        self.assertEqual(said(head + "    E(L(table), KIND)\n")[-1], "Use the shortcut E with L(table) and KIND, defined in another file")
        self.assertEqual(said(head + "    PUT_IT eax\n")[-1], "Use the shortcut PUT_IT with eax, defined in another file")
        self.assertEqual(said(head + "    CLEAR\n")[-1], "Not explained: “CLEAR”")
        self.assertEqual(said("    movl %eax, %ebx\n    cfi_startproc\n")[-1], "Not explained: “cfi_startproc”")


class Look(unittest.TestCase):
    maxDiff = None

    def test_capital_arm_for_apple_is_64_bit(self):
        rows = said("    MOV X0, #1\n    ADR X1, hello\n    MOV X16, #4\n    SVC #0x80\n    MOV X16, #1\n    SVC #0x80\n")
        self.assertIn("Ask the system to end the program with the code X0", rows)

    def test_a_define_is_a_shortcut_of_this_file(self):
        rows = said('#include "x.h"\n#define leave_now ret\n    movl %eax, %ebx\n    leave_now\n')
        self.assertEqual(rows[-1], "Use the shortcut leave_now")

    def test_a_register_under_another_name(self):
        rows = said("#define arg0 %rdi\n    movq arg0, %rsp\n    movq %rbp, (arg0)\n")
        self.assertEqual(rows[1:], ["Set rsp to arg0", "Set the 8 bytes of memory at arg0 to rbp"])

    def test_wrapped_names(self):
        rows = said("    .globl C(start_it)\nC(start_it):\n    movl %eax, %ebx\n    jmp C(start_it)\n")
        self.assertIn("Let other files use start_it", rows)
        self.assertNotIn("Not explained: “C(start_it):”", rows)

    def test_macro_written_after_its_name(self):
        rows = said("#include <x.h>\nepilogue MACRO\n    leave\n    ret\n    ENDM\n    movl %eax, %ebx\n    epilogue\n")
        self.assertIn("The shortcut epilogue stands for the steps below", rows)
        self.assertEqual(rows[-1], "Use the shortcut epilogue")

    def test_a_remark_to_the_assembler_leaves_the_flags(self):
        rows = att("cmp %rdx, %rax", ".hidden other", "jae other")
        self.assertEqual(rows[-1], "If rax is at least rdx, counting both as never negative, continue at the part called other")

    def test_zero_register_in_a_choice(self):
        self.assertEqual(a64("cmp w1, 0", "csinc w0, w1, wzr, ne"), ["Set w0 to w1 if w1 is not equal to 0, otherwise 1"])

    def test_move_of_a_register_onto_itself(self):
        self.assertEqual(x64("mov eax, eax"), ["Set rax to eax, filled up with zeros"])

    def test_shortcut_written_with_a_space(self):
        rows = said('#include "x.h"\n    movl %eax, %ebx\n    cfi_offset (%ebp, 8);\n')
        self.assertEqual(rows[-1], "Use the shortcut cfi_offset with %ebp and 8, defined in another file")


class Counted(unittest.TestCase):
    maxDiff = None

    def test_a_number_counts_from_the_instruction(self):
        self.assertEqual(a64("adr x17, #16376"), ["Set x17 to the address 16376 bytes after this instruction"])
        self.assertEqual(a64("adr x0, -8"), ["Set x0 to the address 8 bytes before this instruction"])
        self.assertEqual(a64("adrp x0, #8192"), ["Set x0 to the address 8192 bytes after the start of this instruction’s 4096-byte block"])
        self.assertEqual(a64("ldr x0, #8"), ["Set x0 to the 8 bytes of memory at the address 8 bytes after this instruction"])
        self.assertEqual(a32("adr r0, #8"), ["Set r0 to the address 8 bytes after the program counter"])

    def test_the_dot_is_this_instruction(self):
        self.assertEqual(a64("b .+8"), ["Continue at the address 8 bytes after this instruction"])
        self.assertEqual(att(".code32", "jmp .-2")[1:], ["Continue at the address 2 bytes before this instruction"])
        self.assertEqual(x64("call $+5"), ["Call the address 5 bytes after this instruction"])
        self.assertEqual(x64("jmp $"), ["Jump to this same line again and again"])
        self.assertEqual(x64("mov rax, $"), ["Set rax to the address of this instruction"])
        self.assertEqual(a32("ldr r0, .+8"), ["Set r0 to the 4 bytes of memory at the address 8 bytes after this instruction"])

    def test_counted_from_rip(self):
        self.assertEqual(att("leaq 0(%rip), %rax"), ["Set rax to the address of the next instruction"])
        self.assertEqual(att("movq 8(%rip), %rax"), ["Set rax to the 8 bytes of memory at the address 8 bytes after the end of this instruction"])
        self.assertEqual(att("leaq value(%rip), %rax"), ["Set rax to the address of value"])
        self.assertEqual(x64("lea rax, [rip-7]"), ["Set rax to the address 7 bytes before the end of this instruction"])

    def test_graphics_chip_words_are_not_shortcuts(self):
        text = '.include "amd.inc"\n    s_mov_b32 s0, 1\n    v_add_f32 v0, v1, v2\n    s_endpgm\n    s_load_dword s0, s[2:3], 0\n'
        rows = said(text)[1:]
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r.startswith("Not explained") for r in rows), rows)
        self.assertEqual(said(text + "    KEEP(s0)\n")[-1], "Use the shortcut KEEP with s0, defined in another file")


if __name__ == "__main__":
    unittest.main()
