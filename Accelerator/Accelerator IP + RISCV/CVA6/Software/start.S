.section .text.start
.global _start
_start:
 .option push
 .option norelax
 la sp, _stack_top
 la t0, trap
 csrw mtvec, t0
 .option pop
 call main
1: j 1b
trap:
 csrr t0, mcause
 li t1, 0x20000000
 li t2, 0x10000000
 or t0, t0, t2
 sw t0, 0(t1)
2: j 2b
