@ ============================================================
@ ORIGINAL SOFTWARE
@
@ Creator: Randy Vickers
@ Software Architect: Randy Vickers
@ Copyright (c) 2026 Randy Vickers
@
@ License: MIT (see the LICENSE file)
@ PlainSight is distributed under the MIT License, permitting use,
@ modification, redistribution, and commercial application, subject to
@ preservation of the original copyright and license notices.
@ ============================================================
@ A parcel scale for 32-bit ARM Linux: adds up weights and warns when the van is full.

        .syntax unified
        .arch armv7-a
        .thumb

        .equ SYS_EXIT, 1
        .equ SYS_WRITE, 4
        .equ MAX_LOAD, 500

        .section .rodata
warning:
        .ascii "The van is full\n"
        .equ warning_len, . - warning
weights:
        .hword 120, 80, 250, 95
        .equ PARCELS, 4

        .data
heavy:  .word 0

        .text
        .global _start
        .thumb_func

@ The program starts here.
_start:
        ldr     r0, =weights
        movs    r1, #PARCELS
        bl      total_weight

        cmp     r0, #MAX_LOAD
        bls     done
        movs    r0, #1
        ldr     r1, =warning
        movs    r2, #warning_len
        movs    r7, #SYS_WRITE
        svc     #0
done:
        movs    r0, #0
        movs    r7, #SYS_EXIT
        svc     #0

@ Adds r1 numbers of two bytes at r0, and counts the heavy parcels.
        .type total_weight, %function
        .thumb_func
total_weight:
        push    {r4, r5, r6, lr}
        movs    r4, #0
        movs    r5, #0
        mov     r6, r0
next:
        cbz     r1, finish
        ldrh    r2, [r6], #2
        add     r4, r4, r2
        cmp     r2, #100
        it      hi
        addhi   r5, r5, #1
        subs    r1, r1, #1
        b       next
finish:
        ldr     r3, =heavy
        str     r5, [r3]
        mov     r0, r4
        pop     {r4, r5, r6, pc}
        .ltorg
