/*
 * ZV-1 2.01 Min SS in-place byte writer (ARM Linux EABI, raw syscalls).
 *
 * Modes:
 *   default : stock -> Min SS patch   (apply forward hunks)
 *   RESTORE : Min SS -> stock         (apply reverse hunks)
 *
 * Safety contract:
 *   1) open /usr/lib/viewUnified2.so O_RDWR
 *   2) seek/read/compare ALL old byte strings before writing anything
 *   3) write each new byte string, fsync after each hunk
 *   4) read back and compare ALL new byte strings
 *   5) close and exit 0 only if everything matched
 *
 * Exit codes: 0 ok, 10 open, 11 seek, 12 read, 13 old-byte mismatch,
 *             14 write, 15 fsync, 16 verify mismatch.
 */
.syntax unified
.arm
.global _start
.section .text
_start:
    ldr     r0, =filename
    mov     r1, #2              @ O_RDWR
    mov     r2, #0
    mov     r7, #5              @ open
    svc     #0
    cmp     r0, #0
    blt     fail_open
    mov     r4, r0              @ fd
    ldr     r5, =hunk_table

    @ ---- pass 1: verify every old hunk ----
    mov     r6, r5
pass1_loop:
    ldr     r1, [r6, #0]        @ offset
    cmp     r1, #0xffffffff
    beq     pass2_start
    mov     r0, r4
    mov     r2, #0
    mov     r7, #19             @ lseek
    svc     #0
    cmp     r0, #0
    blt     fail_seek
    mov     r0, r4
    ldr     r1, =iobuf
    ldr     r2, [r6, #4]        @ len
    mov     r7, #3              @ read
    svc     #0
    ldr     r2, [r6, #4]
    cmp     r0, r2
    bne     fail_read
    ldr     r1, =iobuf
    ldr     r2, [r6, #8]        @ old_ptr
    ldr     r3, [r6, #4]
pass1_cmp:
    cmp     r3, #0
    beq     pass1_next
    ldrb    r0, [r1], #1
    ldrb    r12, [r2], #1
    cmp     r0, r12
    bne     fail_compare
    subs    r3, r3, #1
    b       pass1_cmp
pass1_next:
    add     r6, r6, #16
    b       pass1_loop

    @ ---- pass 2: write new hunks, fsync each ----
pass2_start:
    mov     r6, r5
pass2_loop:
    ldr     r1, [r6, #0]
    cmp     r1, #0xffffffff
    beq     pass3_start
    mov     r0, r4
    mov     r2, #0
    mov     r7, #19             @ lseek
    svc     #0
    cmp     r0, #0
    blt     fail_seek
    mov     r0, r4
    ldr     r1, [r6, #12]       @ new_ptr
    ldr     r2, [r6, #4]        @ len
    mov     r7, #4              @ write
    svc     #0
    ldr     r2, [r6, #4]
    cmp     r0, r2
    bne     fail_write
    mov     r0, r4
    mov     r7, #118            @ fsync
    svc     #0
    cmp     r0, #0
    bne     fail_sync
    add     r6, r6, #16
    b       pass2_loop

    @ ---- pass 3: read back every new hunk ----
pass3_start:
    mov     r6, r5
pass3_loop:
    ldr     r1, [r6, #0]
    cmp     r1, #0xffffffff
    beq     success
    mov     r0, r4
    mov     r2, #0
    mov     r7, #19             @ lseek
    svc     #0
    cmp     r0, #0
    blt     fail_seek
    mov     r0, r4
    ldr     r1, =iobuf
    ldr     r2, [r6, #4]
    mov     r7, #3              @ read
    svc     #0
    ldr     r2, [r6, #4]
    cmp     r0, r2
    bne     fail_verify
    ldr     r1, =iobuf
    ldr     r2, [r6, #12]       @ new_ptr
    ldr     r3, [r6, #4]
pass3_cmp:
    cmp     r3, #0
    beq     pass3_next
    ldrb    r0, [r1], #1
    ldrb    r12, [r2], #1
    cmp     r0, r12
    bne     fail_verify
    subs    r3, r3, #1
    b       pass3_cmp
pass3_next:
    add     r6, r6, #16
    b       pass3_loop

success:
    mov     r0, r4
    mov     r7, #6              @ close
    svc     #0
    mov     r0, #0
    b       exit
fail_open:    mov r0, #10; b exit
fail_seek:    mov r0, #11; b exit
fail_read:    mov r0, #12; b exit
fail_compare: mov r0, #13; b exit
fail_write:   mov r0, #14; b exit
fail_sync:    mov r0, #15; b exit
fail_verify:  mov r0, #16; b exit
exit:
    mov     r7, #1              @ exit
    svc     #0

.section .data
.align 2
filename: .asciz "/usr/lib/viewUnified2.so"
.align 2
hunk_table:
.ifdef RESTORE
    @ offset, len, expected_ptr, replacement_ptr (reverse direction)
    .word 0x16b2b5, 2, new1, old1
    .word 0x16b46d, 2, new2, old2
    .word 0x16b6fd, 2, new3, old3
    .word 0x16c0ed, 1, new4, old4
    .word 0x16c29d, 2, new5, old5
    .word 0x16c3e5, 1, new6, old6
    .word 0x2f2fdc, 2, new8, old8
    .word 0x2f2a2c, 1, new7, old7
.else
    @ offset, len, expected_ptr, replacement_ptr (forward direction)
    .word 0x16b2b5, 2, old1, new1
    .word 0x16b46d, 2, old2, new2
    .word 0x16b6fd, 2, old3, new3
    .word 0x16c0ed, 1, old4, new4
    .word 0x16c29d, 2, old5, new5
    .word 0x16c3e5, 1, old6, new6
    .word 0x2f2fdc, 2, old8, new8
    .word 0x2f2a2c, 1, old7, new7
.endif
    .word 0xffffffff, 0, 0, 0

old1: .byte 0x13, 0x03
new1: .byte 0x9c, 0x06
old2: .byte 0xc8, 0x02
new2: .byte 0x06, 0x06
old3: .byte 0xd3, 0x06
new3: .byte 0x99, 0x03
old4: .byte 0xee
new4: .byte 0xe9
old5: .byte 0x51, 0x01
new5: .byte 0x0b, 0x04
old6: .byte 0xb9
new6: .byte 0x63
old7: .byte 0x05
new7: .byte 0x06
old8: .byte 0x58, 0xd8
new8: .byte 0x60, 0x7e

.section .bss
.align 2
iobuf: .space 8
