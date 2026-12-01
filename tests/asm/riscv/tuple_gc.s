# live = ((2,), 40)
# i = 0
# while i != 100:
#     g = (i, i)
#     live[1] = live[1] + g[1]    # not Python, but shows that live moves
#     i = i + 1
# print(live[1] + live[0][0])
# print(number of calls to collect)
#
# The heap has 64 bytes, so every allocation of g calls collect. live is
# kept in the root stack (register s11) and is reloaded from it after each
# collection; if collect lost the update to live[1] then the sum is wrong.
# s1 holds i, s2 counts the collections.

	.globl main
	.align 2
main:
	addi sp, sp, -48
	sd ra, 40(sp)
	sd fp, 32(sp)
	sd s1, 24(sp)
	sd s2, 16(sp)
	sd s11, 8(sp)
	addi fp, sp, 48
	li a0, 65536
	li a1, 64
	call initialize
	ld s11, rootstack_begin
	sd zero, 0(s11)
	addi s11, s11, 8
	j main_start

main_start:
	li s2, 0
	ld t0, free_ptr
	addi t0, t0, 16
	ld t1, fromspace_end
	blt t0, t1, alloc_inner
	mv a0, s11
	li a1, 16
	call collect
	addi s2, s2, 1
	j alloc_inner

alloc_inner:
	ld t0, free_ptr
	addi t1, t0, 16
	sd t1, free_ptr, t2
	li t1, 3                # tag: length 1, no pointers
	sd t1, 0(t0)
	li t1, 2
	sd t1, 8(t0)
	sd t0, -8(s11)          # the root stack holds (2,)
	ld t0, free_ptr
	addi t0, t0, 24
	ld t1, fromspace_end
	blt t0, t1, alloc_live
	mv a0, s11
	li a1, 24
	call collect
	addi s2, s2, 1
	j alloc_live

alloc_live:
	ld t0, free_ptr
	addi t1, t0, 24
	sd t1, free_ptr, t2
	li t1, 133              # tag: length 2, field 0 is a pointer
	sd t1, 0(t0)
	ld t1, -8(s11)
	sd t1, 8(t0)
	li t1, 40
	sd t1, 16(t0)
	sd t0, -8(s11)          # the root stack holds live
	li s1, 0
	j loop

loop:
	li t0, 100
	beq s1, t0, done
	ld t0, free_ptr
	addi t0, t0, 24
	ld t1, fromspace_end
	blt t0, t1, alloc_g
	mv a0, s11
	li a1, 24
	call collect
	addi s2, s2, 1
	j alloc_g

alloc_g:
	ld t0, free_ptr
	addi t1, t0, 24
	sd t1, free_ptr, t2
	li t1, 5                # tag: length 2, no pointers
	sd t1, 0(t0)
	sd s1, 8(t0)
	sd s1, 16(t0)
	ld t1, -8(s11)          # live
	ld t2, 16(t1)
	ld t3, 16(t0)
	add t2, t2, t3
	sd t2, 16(t1)
	addi s1, s1, 1
	j loop

done:
	ld t0, -8(s11)          # live
	ld t1, 16(t0)
	ld t0, 8(t0)            # live[0]
	ld t2, 8(t0)
	add a0, t1, t2
	call print_int
	call print_space
	mv a0, s2
	call print_int
	li a0, 0
	j main_conclusion

main_conclusion:
	addi s11, s11, -8
	ld ra, 40(sp)
	ld fp, 32(sp)
	ld s1, 24(sp)
	ld s2, 16(sp)
	ld s11, 8(sp)
	addi sp, sp, 48
	ret
