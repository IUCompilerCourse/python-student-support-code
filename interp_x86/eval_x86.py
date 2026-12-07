# Author: Joe Near
# License: GPLv3
# Notice of modifications as per license:
# Modified 9/22 Andrew Tolmach to use 64-bit machine arithmetic
# Modified 10/22 Andrew Tolmach to support test that callee-save registers are preserved by top-level function
# Modified 12/26 to move the architecture-independent parts to emulator.py

from utils import *

from convert_x86 import convert_program
from emulator import Emulator, FunPointer, RETURN
from parser_x86 import x86_parser, x86_parser_instrs


def interp_x86(program, check_regs = False):
    X86Emulator(logging=False, check_regs=check_regs).run(program)

# The x86 instruction table of the emulator.
class X86Emulator(Emulator):
    stack_pointer = 'rsp'
    frame_pointer = 'rbp'
    root_stack_register = 'r15'
    return_register = 'rax'
    arg_registers = ['rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9']
    callee_saves = ['rsp','rbp','rbx','r12','r13','r14'] # omit 'r15'
    caller_saves = ['rax', 'rcx', 'rdx', 'rsi', 'rdi', 'r8', 'r9', 'r10'] # omit 'r11'
    return_address_bytes = 8

    def convert_program(self, p):
        return convert_program(p)

    def parse_program(self, s):
        return x86_parser.parse(s)

    def parse_instrs(self, s):
        return x86_parser_instrs.parse(s)

    # instruction -> (source value, destination value) -> new destination value
    binary_ops = {
        'addq': lambda s, d: add64(s, d),
        'subq': lambda s, d: sub64(d, s),
        'imulq': lambda s, d: mul64(s, d),
        'xorq': lambda s, d: xor64(s, d),
        'andq': lambda s, d: and64(s, d),
        'orq': lambda s, d: or64(s, d),
        'sarq': lambda s, d: shiftra64(d, s),
        'salq': lambda s, d: shiftl64(d, s),
    }

    # condition code -> the values of EFLAGS (set by cmpq) for which it holds.
    # EFLAGS records the signed comparison; b (unsigned below) instead uses
    # the carry flag CF, which cmpq sets when the destination is below the
    # source as unsigned numbers.
    condition_flags = {'e': ['e'], 'ne': ['g', 'l'], 'l': ['l'],
                       'le': ['l', 'e'], 'g': ['g'], 'ge': ['g', 'e'],
                       'b': None}

    def holds(self, cc):
        if cc == 'b':
            return self.registers['CF']
        return self.registers['EFLAGS'] in self.condition_flags[cc]

    # Run one instruction. Returns None to go on with the next instruction,
    # or else the instructions to continue with (RETURN to return).
    def execute(self, instr, blocks, output):
        op = instr.data
        if op in self.binary_ops:
            a1, a2 = instr.children
            v1 = self.eval_arg(a1)
            v2 = self.eval_arg(a2)
            self.store_arg(a2, self.binary_ops[op](v1, v2))

        elif op in ['movq', 'movzbq']:
            a1, a2 = instr.children
            v = self.eval_arg(a1)
            self.store_arg(a2, v)

        elif op == 'cqto':  # sign-extend %rax into %rdx:%rax
            self.registers['rdx'] = -1 if self.registers['rax'] < 0 else 0

        elif op == 'idivq':  # divide %rdx:%rax, rounding toward zero
            d = self.eval_arg(instr.children[0])
            n = (self.registers['rdx'] << 64) + to_unsigned(self.registers['rax'])
            q = trunc_div(n, d) if d != 0 else None
            if q is None or not is_int64(q):
                raise RuntimeError(f'idivq: divide error, {n} / {d}')
            self.registers['rax'] = q
            self.registers['rdx'] = n - q * d

        elif op[:4] == 'cmov' and op[4:-1] in self.condition_flags:
            if self.holds(op[4:-1]):
                a1, a2 = instr.children
                self.store_arg(a2, self.eval_arg(a1))

        elif op == 'negq':
            a1 = instr.children[0]
            v1 = self.eval_arg(a1)
            self.store_arg(a1, neg64(v1))

        elif op == 'pushq':
            a = instr.children[0]
            self.registers['rsp'] = self.registers['rsp'] - 8
            v = self.eval_arg(a)
            self.memory[self.registers['rsp']] = v

        elif op == 'popq':
            a = instr.children[0]
            v = self.memory[self.registers['rsp']]
            self.registers['rsp'] = self.registers['rsp'] + 8
            self.store_arg(a, v)

        elif op == 'jmp':
            return self.jump(str(instr.children[0]), blocks)

        elif op[0] == 'j' and op[1:] in self.condition_flags:
            if self.holds(op[1:]):
                return self.jump(str(instr.children[0]), blocks)

        elif op[:3] == 'set' and op[3:] in self.condition_flags:
            cc = op[3:]
            if cc == 'ne':  # unlike jne, also when no comparison was made
                holds = self.registers['EFLAGS'] != 'e'
            else:
                holds = self.holds(cc)
            self.store_arg(instr.children[0], 1 if holds else 0)

        elif op == 'callq':
            self.call_label(str(instr.children[0]), blocks, output)

        elif op == 'retq':
            return RETURN

        elif op == 'cmpq':
            a1, a2 = instr.children
            v1 = self.eval_arg(a1)
            v2 = self.eval_arg(a2)

            if type(v1) == int and type(v2) == int:
                self.registers['CF'] = to_unsigned(v2) < to_unsigned(v1)
            if v1 == v2:
                self.registers['EFLAGS'] = 'e'
            elif type(v1) == int and type(v2) == int and v2 < v1:
                self.registers['EFLAGS'] = 'l'
            elif type(v1) == int and type(v2) == int and v2 > v1:
                self.registers['EFLAGS'] = 'g'
            else:
                raise RuntimeError(f'failed comparison: {instr} {v1} {v2}')

        elif op == 'leaq':
            a1, a2 = instr.children
            v1 = self.eval_arg(a1)
            assert isinstance(v1, FunPointer)
            self.store_arg(a2, v1)

        elif op == 'indirect_callq':
            v = self.eval_arg(instr.children[0])
            assert isinstance(v, FunPointer)
            self.call(v.fun_name, blocks, output)

        elif op == 'tail_jmp':  # before prelude_and_conclusion
            v = self.eval_arg(instr.children[0])
            assert isinstance(v, FunPointer)
            # emulated as a call followed by a return
            self.call_function(v.fun_name, blocks, output)
            return RETURN

        elif op == 'indirect_jmp':
            v = self.eval_arg(instr.children[0])
            assert isinstance(v, FunPointer)
            return blocks[v.fun_name]

        else:
            raise RuntimeError(f'Unknown instruction: {instr.data}')

    def eval_imm(self, e) -> int:
        if e.data == 'int_a':
           v = int(e.children[0])
           if min_int64 <= v < 2**64:  # the assembler also accepts unsigned bit patterns
               return to_signed(v)
           else:
               raise Exception('eval_imm: invalid immediate:', v)
        elif e.data == 'neg_a':  # from the parser, e.g. -8 in -8(%rbp)
            return -self.eval_imm(e.children[0])
        else:
            raise Exception('eval_imm: unknown immediate:', e)


    def eval_arg(self, a):
        if a.data == 'reg_a':
            return self.registers[str(a.children[0])]
        elif a.data == 'var_a':
            return self.variables[str(a.children[0])]
        elif a.data == 'int_a':
            return self.eval_imm(a)
        elif a.data == 'neg_a':
            return neg64(self.eval_imm(a.children[0]))
        elif a.data == 'mem_a':
            offset, reg = a.children
            addr = self.registers[reg]
            offset_addr = add64(addr,self.eval_imm(offset))
            return self.memory[offset_addr]
        elif a.data == 'global_val_a':
            loc, reg = a.children
            assert str(reg) == 'rip', a
            return self.global_vals[str(loc)]
        else:
            raise RuntimeError(f'Unknown arg in eval_arg: {a}')

    def store_arg(self, a, v):
        if a.data == 'reg_a':
            self.registers[str(a.children[0])] = v
        elif a.data == 'var_a':
            self.variables[str(a.children[0])] = v
        elif a.data == 'mem_a':
            offset, reg = a.children
            addr = self.registers[reg]
            offset_addr = add64(addr,self.eval_imm(offset))
            self.memory[offset_addr] = v
        elif a.data == 'direct_mem_a':
            reg = a.children[0]
            addr = self.registers[reg]
            self.memory[addr] = v
        elif a.data == 'global_val_a':
            loc, reg = a.children
            assert str(reg) == 'rip', a
            self.global_vals[str(loc)] = v

        else:
            raise RuntimeError(f'Unknown arg in store_arg: {a}')


prog1 = """
 .globl main
main:
 pushq %rbp
 movq %rsp, %rbp
 subq $16, %rsp
 jmp start
start:
 movq $42, -8(%rbp)
 movq -8(%rbp), %rax
 jmp conclusion
conclusion:
 movq %rax, %rdi
 callq print_int
 movq $0, %rax
 addq $16, %rsp
 popq %rbp
 retq
"""

prog2 = """
 .globl main
main:
 pushq %rbp
 movq %rsp, %rbp
 subq $16, %rsp
 jmp start
start:
 movq $38, -8(%rbp)
 addq $4, -8(%rbp)
 movq -8(%rbp), %rax
 jmp conclusion
conclusion:
 movq %rax, %rdi
 callq print_int
 movq $0, %rax
 addq $16, %rsp
 popq %rbp
 retq
"""

prog3 = """
 .globl main
main:
 pushq %rbp
 movq %rsp, %rbp
 subq $16, %rsp
 jmp start
start:
 movq $34, -8(%rbp)
 addq $3, -8(%rbp)
 movq -8(%rbp), %rax
 movq %rax, -16(%rbp)
 addq $5, -16(%rbp)
 movq -16(%rbp), %rax
 jmp conclusion
conclusion:
 movq %rax, %rdi
 callq print_int
 movq $0, %rax
 addq $16, %rsp
 popq %rbp
 retq
"""

prog4 = """
 .globl main
main:
 pushq %rbp
 movq %rsp, %rbp
 subq $16, %rsp
 jmp start
start:
 movq $5, -8(%rbp)
 movq -8(%rbp), %rax
 movq %rax, -16(%rbp)
 addq $37, -16(%rbp)
 movq -16(%rbp), %rax
 jmp conclusion
conclusion:
 movq %rax, %rdi
 callq print_int
 movq $0, %rax
 addq $16, %rsp
 popq %rbp
 retq
"""

prog5 = """
 .globl main
main:
 pushq %rbp
 movq %rsp, %rbp
 subq $32, %rsp
 jmp start
start:
 movq $5, -8(%rbp)
 addq $6, -8(%rbp)
 movq -8(%rbp), %rax
 movq %rax, -16(%rbp)
 addq $3, -16(%rbp)
 movq -8(%rbp), %rax
 movq %rax, -24(%rbp)
 movq -16(%rbp), %rax
 addq %rax, -24(%rbp)
 movq -24(%rbp), %rax
 movq %rax, -32(%rbp)
 addq $17, -32(%rbp)
 movq -32(%rbp), %rax
 jmp conclusion
conclusion:
 movq %rax, %rdi
 callq print_int
 movq $0, %rax
 addq $32, %rsp
 popq %rbp
 retq
"""

instrs = ['movq $1, %rax',
          'addq $2, %rax',
          'addq $3, %rax',
          'addq $5, %rax\n movq %rax, %rdi',
          'movq $42, (%rax)']

if __name__ == "__main__":
    for prog in prog1, prog2, prog3, prog4, prog5:
        emu = X86Emulator(logging=False)
        output = emu.parse_and_eval_program(prog)
        assert output == [42], output
    print('all programs printed 42')

    emu = X86Emulator(logging=False)
    for i in instrs:
        print(emu.eval_instructions(i))
