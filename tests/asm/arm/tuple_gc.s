// live = ((2,), 40)
// i = 0
// while i != 100:
//     g = (i, i)
//     live[1] = live[1] + g[1]    # not Python, but shows that live moves
//     i = i + 1
// print(live[1] + live[0][0])
// print(number of calls to collect)
//
// The heap has 64 bytes, so every allocation of g calls collect. live is
// kept in the root stack (register x28) and is reloaded from it after each
// collection; if collect lost the update to live[1] then the sum is wrong.
// x19 holds i, x20 counts the collections. Globals are reached through x16.

	.globl main
	.align 2
main:
	stp x29, x30, [sp, #-16]!
	mov x29, sp
	stp x19, x20, [sp, #-16]!
	str x28, [sp, #-16]!
	mov x0, #65536
	mov x1, #64
	bl initialize
	adrp x16, rootstack_begin
	ldr x28, [x16, :lo12:rootstack_begin]
	str xzr, [x28], #8
	b main_start

main_start:
	mov x20, #0
	adrp x16, free_ptr
	ldr x9, [x16, :lo12:free_ptr]
	add x9, x9, #16
	adrp x16, fromspace_end
	ldr x10, [x16, :lo12:fromspace_end]
	cmp x9, x10
	b.lt alloc_inner
	mov x0, x28
	mov x1, #16
	bl collect
	add x20, x20, #1
	b alloc_inner

alloc_inner:
	adrp x16, free_ptr
	ldr x9, [x16, :lo12:free_ptr]
	add x10, x9, #16
	str x10, [x16, :lo12:free_ptr]
	mov x10, #3             // tag: length 1, no pointers
	str x10, [x9]
	mov x10, #2
	str x10, [x9, #8]
	str x9, [x28, #-8]      // the root stack holds (2,)
	adrp x16, free_ptr
	ldr x9, [x16, :lo12:free_ptr]
	add x9, x9, #24
	adrp x16, fromspace_end
	ldr x10, [x16, :lo12:fromspace_end]
	cmp x9, x10
	b.lt alloc_live
	mov x0, x28
	mov x1, #24
	bl collect
	add x20, x20, #1
	b alloc_live

alloc_live:
	adrp x16, free_ptr
	ldr x9, [x16, :lo12:free_ptr]
	add x10, x9, #24
	str x10, [x16, :lo12:free_ptr]
	mov x10, #133           // tag: length 2, field 0 is a pointer
	str x10, [x9]
	ldr x10, [x28, #-8]
	str x10, [x9, #8]
	mov x10, #40
	str x10, [x9, #16]
	str x9, [x28, #-8]      // the root stack holds live
	mov x19, #0
	b loop

loop:
	cmp x19, #100
	b.eq done
	adrp x16, free_ptr
	ldr x9, [x16, :lo12:free_ptr]
	add x9, x9, #24
	adrp x16, fromspace_end
	ldr x10, [x16, :lo12:fromspace_end]
	cmp x9, x10
	b.lt alloc_g
	mov x0, x28
	mov x1, #24
	bl collect
	add x20, x20, #1
	b alloc_g

alloc_g:
	adrp x16, free_ptr
	ldr x9, [x16, :lo12:free_ptr]
	add x10, x9, #24
	str x10, [x16, :lo12:free_ptr]
	mov x10, #5             // tag: length 2, no pointers
	str x10, [x9]
	str x19, [x9, #8]
	str x19, [x9, #16]
	ldr x10, [x28, #-8]     // live
	ldr x11, [x10, #16]
	ldr x12, [x9, #16]
	add x11, x11, x12
	str x11, [x10, #16]
	add x19, x19, #1
	b loop

done:
	ldr x9, [x28, #-8]      // live
	ldr x10, [x9, #16]
	ldr x9, [x9, #8]        // live[0]
	ldr x11, [x9, #8]
	add x0, x10, x11
	bl print_int
	bl print_space
	mov x0, x20
	bl print_int
	mov x0, #0
	b main_conclusion

main_conclusion:
	sub x28, x28, #8
	ldr x28, [sp], #16
	ldp x19, x20, [sp], #16
	ldp x29, x30, [sp], #16
	ret
