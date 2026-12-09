# The RISC-V instruction table of the emulator (emulator.py). It runs the
# assembly syntax tree of a program, not assembly text, so it checks the
# output of select_instructions and prelude_and_conclusion. It accepts any
# operand in any position, such as a stack location or a global
# (add a0, -8(fp), 5), so it does not check the operand rules of RISC-V.

from lark import Tree

from asm_ast import *
from emulator import Emulator, RETURN
from utils import add64, sub64, mul64, and64, or64, xor64, shiftl64, \
    shiftra64, to_signed, to_unsigned, trunc_div


def interp_riscv(program, check_regs=False):
    RiscVEmulator(logging=False, check_regs=check_regs).run(program)


class RiscVEmulator(Emulator):
    stack_pointer = 'sp'
    frame_pointer = 'fp'
    root_stack_register = 's11'
    return_register = 'a0'
    arg_registers = ['a' + str(i) for i in range(8)]
    callee_saves = ['sp', 'fp'] + ['s' + str(i) for i in range(1, 11)]  # omit s11
    caller_saves = ['t' + str(i) for i in range(7)] + arg_registers
    return_address_bytes = 0  # a call puts the return address in ra
    zero_register = 'zero'

    # instruction -> (first source, second source) -> destination
    binary_ops = {
        'add': add64, 'sub': sub64, 'mul': mul64,
        'and': and64, 'or': or64, 'xor': xor64,
        'sll': shiftl64, 'sra': shiftra64,
        'slt': lambda a, b: int(a < b),
        'sltu': lambda a, b: int(to_unsigned(a) < to_unsigned(b)),
        # rounding toward zero; division by zero gives -1 and remainder a
        'div': lambda a, b: to_signed(trunc_div(a, b)) if b else -1,
        'rem': lambda a, b: a - b * trunc_div(a, b) if b else a,
    }
    # with an immediate as the second source
    for op in ['add', 'and', 'or', 'xor', 'sll', 'sra', 'slt']:
        binary_ops[op + 'i'] = binary_ops[op]
    binary_ops['sltiu'] = binary_ops['sltu']
    del op

    branches = {'beq': lambda a, b: a == b, 'bne': lambda a, b: a != b,
                'blt': lambda a, b: a < b, 'bge': lambda a, b: a >= b,
                'bltu': lambda a, b: to_unsigned(a) < to_unsigned(b)}

    @staticmethod
    def convert_instr(i):
        match i:
            case Instr(op, args):
                return Tree(op, list(args))
            case DirectCall(f):
                return Tree('call', [f])
            case IndirectCall(f):
                return Tree('jalr', [f])
            case Jump(label):
                return Tree('j', [label])
            case IndirectJump(target):
                return Tree('jr', [target])
            case TailJump(f):
                return Tree('tail_jmp', [f])
            case Branch(cc, left, right, label):
                return Tree('b' + cc, [left, right, label])
            case _:
                raise Exception('convert_instr: unhandled ' + repr(i))

    # Run one instruction. Returns None to go on with the next instruction,
    # or else the instructions to continue with (RETURN to return).
    def execute(self, instr, blocks, output):
        op, args = instr.data, instr.children
        if op in self.binary_ops:
            (d, a, b) = args
            self.store(d, self.binary_ops[op](self.value(a), self.value(b)))
        elif op in ('mv', 'li', 'la', 'ld'):
            self.store(args[0], self.value(args[1]))
        elif op == 'sd':  # sd source, memory (, address register for a global)
            self.store(args[1], self.value(args[0]))
        elif op in self.branches:
            (left, right, label) = args
            if self.branches[op](self.value(left), self.value(right)):
                return self.jump(label, blocks)
        elif op == 'j':
            return self.jump(args[0], blocks)
        elif op == 'call':
            self.call_label(args[0], blocks, output)
        elif op == 'jalr':
            self.call(self.function(args[0]), blocks, output)
        elif op == 'jr':
            return blocks[self.function(args[0])]
        elif op == 'tail_jmp':  # before prelude_and_conclusion
            # emulated as a call followed by a return
            self.call_function(self.function(args[0]), blocks, output)
            return RETURN
        elif op == 'ret':
            return RETURN
        else:
            raise RuntimeError(f'Unknown instruction: {op}')
