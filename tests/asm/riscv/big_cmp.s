# x = input_int()
# y = 1234567890123
# print(1 if x < y else 0)
# print(y - x if x < y else x - y)
# A constant too big for an immediate, and a compare-and-branch.

	.globl main
	.align 2
main:
	addi sp, sp, -32
	sd ra, 24(sp)
	sd fp, 16(sp)
	sd s1, 8(sp)
	sd s2, 0(sp)
	addi fp, sp, 32
	j main_start

main_start:
	call read_int
	mv s1, a0
	li s2, 1234567890123
	slt a0, s1, s2
	call print_int
	call print_space
	blt s1, s2, block_less
	j block_not_less

block_less:
	sub a0, s2, s1
	j block_print

block_not_less:
	sub a0, s1, s2
	j block_print

block_print:
	call print_int
	li a0, 0
	j main_conclusion

main_conclusion:
	ld ra, 24(sp)
	ld fp, 16(sp)
	ld s1, 8(sp)
	ld s2, 0(sp)
	addi sp, sp, 32
	ret
