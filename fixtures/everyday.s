// ============================================================
// ORIGINAL SOFTWARE
//
// Creator: Randy Vickers
// Software Architect: Randy Vickers
// Copyright (c) 2026 Randy Vickers
//
// License: MIT (see the LICENSE file)
// PlainSight is distributed under the MIT License, permitting use,
// modification, redistribution, and commercial application, subject to
// preservation of the original copyright and license notices.
// ============================================================
// A small weather log for 64-bit ARM Linux: finds the warmest day.

        .arch armv8-a
        .equ SYS_WRITE, 64
        .equ SYS_EXIT, 93
        .equ DAYS, 7

        .section .rodata
title:  .asciz "Weather log\n"
        .equ title_len, . - title
hot:    .ascii "It was a hot week\n"
        .equ hot_len, . - hot

        .data
temps:  .word 18, 21, 25, 19, 30, 27, 22

        .bss
        .align 3
warmest: .skip 4

        .text
        .global _start
        .type _start, %function

// The program starts here.
_start:
        adrp    x1, title
        add     x1, x1, :lo12:title
        mov     x2, #title_len
        bl      say

        ldr     x0, =temps
        mov     w1, #DAYS
        bl      largest
        ldr     x9, =warmest
        str     w0, [x9]

        cmp     w0, #28
        b.lt    finish
        ldr     x1, =hot
        mov     x2, #hot_len
        bl      say
finish:
        mov     x0, #0
        mov     x8, #SYS_EXIT
        svc     #0

// Returns the largest of w1 numbers at x0.
        .type largest, %function
largest:
        stp     x29, x30, [sp, #-16]!
        mov     x29, sp
        ldr     w2, [x0], #4
        subs    w1, w1, #1
        b.eq    2f
1:
        ldr     w3, [x0], #4
        cmp     w3, w2
        csel    w2, w3, w2, gt
        subs    w1, w1, #1
        b.ne    1b
2:
        mov     w0, w2
        ldp     x29, x30, [sp], #16
        ret

// Writes x2 bytes at x1 to the screen.
say:
        mov     x0, #1
        mov     x8, #SYS_WRITE
        svc     #0
        ret
