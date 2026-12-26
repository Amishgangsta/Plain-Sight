; ============================================================
; ORIGINAL SOFTWARE
;
; Creator: Randy Vickers
; Software Architect: Randy Vickers
; Copyright (c) 2026 Randy Vickers
;
; License: MIT (see the LICENSE file)
; PlainSight is distributed under the MIT License, permitting use,
; modification, redistribution, and commercial application, subject to
; preservation of the original copyright and license notices.
; ============================================================
; A tea counter for Linux: adds up today's orders and prints a line.
bits 64
default rel

%define SYS_WRITE 1
%define SYS_EXIT 60

section .data
greeting:   db "Tea counter", 10
greet_len:  equ $ - greeting
full_msg:   db "A busy day!", 10
full_len:   equ $ - full_msg
prices:     dd 250, 300, 180, 420
count:      equ 4
limit:      dq 1000

section .bss
total:      resq 1
buffer:     resb 64

section .text
global _start

; The program starts here.
_start:
    mov rsi, greeting
    mov rdx, greet_len
    call print_text

    lea rdi, [prices]
    mov ecx, count
    call add_up
    mov [total], rax

    cmp rax, [limit]
    jbe .quiet
    mov rsi, full_msg
    mov rdx, full_len
    call print_text

.quiet:
    mov rax, SYS_EXIT
    xor edi, edi
    syscall

; Adds up the prices: rdi is the list, ecx the number of entries.
add_up:
    push rbx
    xor eax, eax
    xor ebx, ebx
.next:
    cmp ebx, ecx
    jge .done
    mov edx, [rdi+rbx*4]
    add rax, rdx
    inc ebx
    jmp .next
.done:
    pop rbx
    ret

; Writes rdx bytes at rsi to the screen.
print_text:
    mov rax, SYS_WRITE
    mov rdi, 1
    syscall
    ret
