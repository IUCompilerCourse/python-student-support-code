// x = input_int()
// y = 1234567890123
// print(1 if x < y else 0)
// print(y - x if x < y else x - y)
// A constant too big for an immediate, and a compare-and-branch.

	.globl main
	.align 2
main:
	stp x29, x30, [sp, #-16]!
	mov x29, sp
	stp x19, x20, [sp, #-16]!
	b main_start

main_start:
	bl read_int
	mov x19, x0
	movz x20, #0x04cb
	movk x20, #0x71fb, lsl #16
	movk x20, #0x011f, lsl #32
	cmp x19, x20
	cset x0, lt
	bl print_int
	bl print_space
	cmp x19, x20
	b.lt block_less
	b block_not_less

block_less:
	sub x0, x20, x19
	b block_print

block_not_less:
	sub x0, x19, x20
	b block_print

block_print:
	bl print_int
	mov x0, #0
	b main_conclusion

main_conclusion:
	ldp x19, x20, [sp], #16
	ldp x29, x30, [sp], #16
	ret
