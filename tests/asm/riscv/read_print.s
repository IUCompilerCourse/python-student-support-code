# x = input_int()
# y = x + 10
# print(y)
# x is spilled to the stack slot -24(fp).

	.globl main
	.align 2
main:
	addi sp, sp, -32
	sd ra, 24(sp)
	sd fp, 16(sp)
	addi fp, sp, 32
	j main_start

main_start:
	call read_int
	sd a0, -24(fp)
	ld t0, -24(fp)
	addi a0, t0, 10
	call print_int
	li a0, 0
	j main_conclusion

main_conclusion:
	ld ra, 24(sp)
	ld fp, 16(sp)
	addi sp, sp, 32
	ret
