// x = input_int()
// y = x + 10
// print(y)
// x is spilled to the stack slot [x29, #-8].

	.globl main
	.align 2
main:
	stp x29, x30, [sp, #-16]!
	mov x29, sp
	sub sp, sp, #16
	b main_start

main_start:
	bl read_int
	str x0, [x29, #-8]
	ldr x9, [x29, #-8]
	add x0, x9, #10
	bl print_int
	mov x0, #0
	b main_conclusion

main_conclusion:
	add sp, sp, #16
	ldp x29, x30, [sp], #16
	ret
