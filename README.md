# python-student-support-code

Support code for students (Python version).

The `runtime.c` file needs to be compiled by doing the following
```
   gcc -c -g -std=c99 runtime.c
```
This will produce a file named `runtime.o`. The -g flag is to tell the
compiler to produce debug information that you may need to use
the gdb (or lldb) debugger.

On a Mac with an M1 (ARM) processor, use the `-arch x86_64` flag to
compile the runtime:
```
   gcc -c -g -std=c99 -arch x86_64 runtime.c
```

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
selection, patching and the prelude, as `interp_x86` does for x86 (see
below).

# Interpreting x86

The x86 interpreter `interp_x86`, defined in the [`interp_x86`](interp_x86)
directory, runs the x86 programs produced by every chapter's compiler, both
the final x86 and the x86-like languages produced by the select instructions,
assign homes and patch instructions passes. Its architecture-independent
core (memory, registers, calls and the runtime functions) is in
`emulator.py`; the directory `interp_x86` holds the x86 instruction table,
parser and converter. Add `interp_x86` to your `interp_dict` for those
passes:

```
from eval_x86 import interp_x86

interp_dict = {
    ...
    'select_instructions': interp_x86,
    'assign_homes': interp_x86,
    'patch_instructions': interp_x86,
}
```

Starting from the chapter on tuples, `interp_x86` needs to know how many
variables each program or function spills to the root stack:

* Up to Ltup, set the field `num_root_spills` of the `AsmProgram` to the
  number of tuple variables that have been spilled into the root stack.
* Beginning with Lfun, set the field `num_root_spills` of every `FunctionDef`
  in the same way.

The interpreter's `collect` only enlarges the heap and never copies, so it
won't reveal mistakes in how your compiler uses the root stack. The tests
that run your compiled program with `runtime.c` will.

# Allocating registers on C

A compiler may allocate registers on C instead of on x86. It then has the
passes `lower_calls` (calls pass their arguments and results in registers,
which appear in C as names such as `%rdi` or `%a0`) and `allocate_registers`
(each variable is renamed to its home) between `explicate_control` and
`select_instructions`, and no `assign_homes`. The harness runs these passes
only for a compiler without `assign_homes`. `interp_Creg` makes an
interpreter for their output from the chapter's C interpreter: registers are
shared by caller and callee, and a call destroys the caller-saved registers.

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
