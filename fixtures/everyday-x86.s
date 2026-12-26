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
# A library desk for 32-bit Linux: counts the books that are out.

    .section .rodata
welcome:
    .string "Library desk"
report:
    .ascii  "Books are out\n"
    .set    report_len, . - report

    .data
shelf:  .byte   1, 0, 1, 1, 0, 1
    .equ    BOOKS, 6
fine:   .long   25

    .text
    .globl  main
    .type   main, @function

# The program starts here.
main:
    pushl   %ebp
    movl    %esp, %ebp
    subl    $16, %esp

    pushl   $welcome
    call    puts
    addl    $4, %esp

    pushl   $BOOKS
    pushl   $shelf
    call    count_out
    addl    $8, %esp
    movl    %eax, -4(%ebp)

    testl   %eax, %eax
    je      .Lnone
    movl    $4, %eax
    movl    $1, %ebx
    movl    $report, %ecx
    movl    $report_len, %edx
    int     $0x80
    movl    -4(%ebp), %eax
    imull   fine, %eax
    subl    $5, %eax
    jmp     .Lend
.Lnone:
    xorl    %eax, %eax
.Lend:
    leave
    ret

# How many of the books have a 1, which means "out".
    .type   count_out, @function
count_out:
    pushl   %esi
    movl    8(%esp), %esi
    movl    12(%esp), %ecx
    xorl    %eax, %eax
    xorl    %edx, %edx
.Lloop:
    cmpl    %ecx, %edx
    jge     .Ldone
    cmpb    $1, (%esi,%edx,1)
    jne     .Lskip
    incl    %eax
.Lskip:
    incl    %edx
    jmp     .Lloop
.Ldone:
    popl    %esi
    ret
    .size   count_out, .-count_out
