# python-student-support-code

Support code for students (Python version).

The test harness compiles `runtime.c` for the target architecture the
first time it needs it, into `runtime-x86.o`, `runtime-riscv.o` or
`runtime-arm.o` next to `runtime.c`, and again whenever `runtime.c`
changes. It is compiled with `-g`, so you can use the gdb (or lldb)
debugger on your compiled programs. On a Mac, x86 programs are built with
`gcc -arch x86_64`.

# Choosing the architecture

The test harness in `utils.py` reads the variable `arch` in your
`compiler.py`. If it is missing, the harness uses `'x86'`. With
`arch = 'riscv'`, the harness prints RISC-V assembly, links it with
`clang --target=riscv64-linux-gnu -static` and runs it with `qemu-riscv64`.
On Ubuntu, that needs the packages `clang`, `qemu-user`, and the target's
C library and linker: `libc6-dev-riscv64-cross`,
`libgcc-13-dev-riscv64-cross` and `binutils-riscv64-linux-gnu` (installing
`gcc-riscv64-linux-gnu` brings in all three). With `arch = 'arm'`, it
prints ARM (AArch64) assembly. On an Apple-silicon Mac it prints Apple's
flavor and links and runs natively with `gcc`; elsewhere it prints the
Linux flavor, links it with `clang --target=aarch64-linux-gnu -static` and
runs it with `qemu-aarch64` (Ubuntu packages `clang`, `qemu-user`,
`libc6-dev-arm64-cross`, `libgcc-13-dev-arm64-cross` and
`binutils-aarch64-linux-gnu`, or `gcc-aarch64-linux-gnu` for the last
three). The flavors differ in the `_` prefix of symbols and in how a
global is reached through `x16`:

```
adrp x16, free_ptr                   adrp x16, _free_ptr@PAGE
ldr x9, [x16, :lo12:free_ptr]        ldr x9, [x16, _free_ptr@PAGEOFF]
         (Linux)                              (Apple)
```

To print Apple's flavor elsewhere, set
`asm_ast.printers['arm'].apple = True`.

The assembly syntax tree is shared by all architectures (`asm_ast.py`,
which a compiler for RISC-V or ARM imports; a compiler for x86 imports
`x86_ast.py`, which adds the x86-only `ByteReg`).
Each architecture has a printer (`x86_printer.py`, `riscv_printer.py`,
`arm_printer.py`), and `str()` of a node uses the printer of the
architecture chosen by `arch`. On RISC-V and ARM, the operands of `Instr`
are in the order of the assembly syntax, destination first
(`Instr('add', [Reg('a0'), Reg('a0'), Immediate(1)])`), and
`Branch(cc, left, right, label)` is RISC-V's compare and branch
(`blt a0, a1, L`). ARM compares with `cmp` and then uses `JumpIf(cc, label)`
(`b.lt L`) or `cset`, whose condition is a string operand
(`Instr('cset', [Reg('x0'), 'lt'])`). Its prelude and conclusion use
`PreIndex` and `PostIndex` operands (`stp x29, x30, [sp, #-16]!` and
`ldp x29, x30, [sp], #16`).

The emulators `interp_riscv` in `eval_riscv.py` and `interp_arm` in
`eval_arm.py` run the RISC-V and ARM programs produced by instruction
selection, as `interp_x86` does for x86 (see below).

# Interpreting x86

The x86 interpreter `interp_x86`, defined in the [`interp_x86`](interp_x86)
directory, runs the x86 programs produced by every chapter's compiler: the
output of the select instructions pass, which is the final x86. Its
architecture-independent core (memory, registers, calls and the runtime
functions) is in `emulator.py`; the directory `interp_x86` holds the x86
instruction table, parser and converter. Add `interp_x86` to your
`interp_dict` for that pass:

```
from eval_x86 import interp_x86

interp_dict = {
    ...
    'select_instructions': interp_x86,
}
```

The interpreter's `collect` only enlarges the heap and never copies, so it
won't reveal mistakes in how your compiler uses the root stack. The tests
that run your compiled program with `runtime.c` will.

# Remove Jumps

If your compiler has a `remove_jumps` pass (the challenge of the
Booleans chapter), the test harness runs it on C right after
`explicate_control` and checks its output with the C type checker and
interpreter that you give for `remove_jumps` in `typecheck_dict` and
`interp_dict`, usually the ones for `explicate_control`.

# Allocating registers on C

A compiler gives each variable its home on C, before instruction
selection, so that `select_instructions` knows the home of each variable
and produces instructions that follow the rules of the architecture. In
the Variables chapter, the pass `assign_homes` renames each variable to a
stack location. From the Register Allocation chapter on, the passes
`lower_calls` (calls pass their arguments and results in registers, which
appear in C as names such as `%rdi` or `%a0`) and `allocate_registers`
(each variable is renamed to its home, a register or a stack location)
take its place. These passes come between `explicate_control` (or
`remove_complex_operands`) and `select_instructions`; the test harness
runs `allocate_registers` if the compiler has it, and `assign_homes`
otherwise. `interp_Creg` makes an interpreter for their output from the
chapter's C interpreter: registers are shared by caller and callee, and a
call destroys the caller-saved registers.

```
from interp_Creg import interp_Creg

interpCif_reg = interp_Creg(interp_Cif.InterpCif, arch)
interp_dict = {
    ...
    'lower_calls': interpCif_reg,
    'allocate_registers': interpCif_reg,
}
```

Here `arch` is an object with the register tables `arg_registers`,
`caller_save` and `callee_save` (lists or sets of register names without
`%`). A third argument lists the builtin functions that instruction
selection expands inline, which are not calls.
