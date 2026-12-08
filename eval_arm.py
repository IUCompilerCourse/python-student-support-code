# The ARM (AArch64) instruction table of the emulator (emulator.py). It runs
# the assembly syntax tree of a program, not assembly text, so it checks the
# output of select_instructions and prelude_and_conclusion. It accepts any
# operand in any position, such as a stack location or a global
# (add [x29, #-8], #40, #2), so it does not check the operand rules of ARM.

from lark import Tree

from asm_ast import *
from emulator import Emulator, RETURN
from utils import add64, sub64, mul64, and64, or64, xor64, shiftl64, \
    shiftra64, to_signed, to_unsigned, trunc_div


def interp_arm(program, check_regs=False):
    ArmEmulator(logging=False, check_regs=check_regs).run(program)


class ArmEmulator(Emulator):
    stack_pointer = 'sp'
    frame_pointer = 'x29'
    root_stack_register = 'x28'
    return_register = 'x0'
    arg_registers = ['x' + str(i) for i in range(8)]
    callee_saves = ['sp', 'x29'] + ['x' + str(i) for i in range(19, 28)]  # omit x28
    caller_saves = ['x' + str(i) for i in range(18)]
    return_address_bytes = 0  # a call puts the return address in x30
    zero_register = 'xzr'

    # instruction -> (first source, second source) -> destination
    binary_ops = {
        'add': add64, 'sub': sub64, 'mul': mul64,
        'and': and64, 'orr': or64, 'eor': xor64,
        'lsl': shiftl64, 'asr': shiftra64,
        # sdiv rounds toward zero; a division by zero gives 0
        'sdiv': lambda a, b: to_signed(trunc_div(a, b)) if b else 0,
    }

    # the conditions of cset and b.cond, on the operands of the last cmp
    conditions = {'eq': lambda a, b: a == b, 'ne': lambda a, b: a != b,
                  'lt': lambda a, b: a < b, 'le': lambda a, b: a <= b,
                  'gt': lambda a, b: a > b, 'ge': lambda a, b: a >= b,
                  # unsigned lower and higher
                  'lo': lambda a, b: to_unsigned(a) < to_unsigned(b),
                  'hi': lambda a, b: to_unsigned(a) > to_unsigned(b)}

    @staticmethod
    def convert_instr(i):
        match i:
            case Instr(op, args):
                return Tree(op, list(args))
            case DirectCall(f):
                return Tree('bl', [f])
            case IndirectCall(f):
                return Tree('blr', [f])
            case Jump(label):
                return Tree('b', [label])
            case JumpIf(cc, label):
                return Tree('b.cond', [cc, label])
            case IndirectJump(target):
                return Tree('br', [target])
            case TailJump(f):
                return Tree('tail_jmp', [f])
            case _:
                raise Exception('convert_instr: unhandled ' + repr(i))

    # The address of a memory operand of ldp or stp; a pre-index or
    # post-index operand also moves its register.
    def address(self, m, before: bool) -> int:
        match m:
            case Deref(r, offset):
                return add64(self.registers[r], offset)
            case PreIndex(r, offset) if before:
                self.registers[r] = add64(self.registers[r], offset)
            case PostIndex(r, offset) if not before:
                self.registers[r] = add64(self.registers[r], offset)
        return self.registers[m.reg]

    def condition(self, cc) -> bool:
        return self.conditions[cc](*self.flags)

    # Run one instruction. Returns None to go on with the next instruction,
    # or else the instructions to continue with (RETURN to return).
    def execute(self, instr, blocks, output):
        op, args = instr.data, instr.children
        if op in self.binary_ops:
            (d, a, b) = args
            self.store(d, self.binary_ops[op](self.value(a), self.value(b)))
        elif op in ('mov', 'ldr', 'adr'):
            self.store(args[0], self.value(args[1]))
        elif op == 'neg':
            self.store(args[0], sub64(0, self.value(args[1])))
        elif op in ('movz', 'movn', 'movk'):  # movk keeps the other bits
            (d, c, s) = (args[0], self.value(args[1]), self.value(args[2]))
            v = c << s
            if op == 'movn':
                v = ~v
            elif op == 'movk':
                v |= self.value(d) & ~(0xffff << s)
            self.store(d, to_signed(v))
        elif op == 'str':
            self.store(args[1], self.value(args[0]))
        elif op in ('stp', 'ldp'):
            (r1, r2, m) = args
            a = self.address(m, True)
            if op == 'stp':
                (self.memory[a], self.memory[a + 8]) = \
                    (self.value(r1), self.value(r2))
            else:
                self.store(r1, self.memory[a])
                self.store(r2, self.memory[a + 8])
            self.address(m, False)
        elif op == 'cmp':
            self.flags = (self.value(args[0]), self.value(args[1]))
        elif op == 'msub':  # msub d, n, m, a: d = a - n * m
            (d, n, m, a) = args
            self.store(d, sub64(self.value(a),
                                mul64(self.value(n), self.value(m))))
        elif op == 'cset':
            self.store(args[0], int(self.condition(args[1])))
        elif op == 'csneg':  # csneg d, n, m, cc: d = n if cc else -m
            (d, n, m, cc) = args
            self.store(d, self.value(n) if self.condition(cc)
                       else sub64(0, self.value(m)))
        elif op == 'b.cond':
            if self.condition(args[0]):
                return self.jump(args[1], blocks)
        elif op == 'b':
            return self.jump(args[0], blocks)
        elif op == 'bl':
            self.call_label(args[0], blocks, output)
        elif op == 'blr':
            self.call(self.function(args[0]), blocks, output)
        elif op == 'br':
            return blocks[self.function(args[0])]
        elif op == 'tail_jmp':  # before prelude_and_conclusion
            # emulated as a call followed by a return
            self.call_function(self.function(args[0]), blocks, output)
            return RETURN
        elif op == 'ret':
            return RETURN
        else:
            raise RuntimeError(f'Unknown instruction: {op}')
