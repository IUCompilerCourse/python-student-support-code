# Author: Joe Near
# License: GPLv3
# Notice of modifications as per license:
# Modified 9/22 Andrew Tolmach to use 64-bit machine arithmetic
# Modified 10/22 Andrew Tolmach to support test that callee-save registers are preserved by top-level function
# Modified 12/26 to split the x86 emulator into this architecture-independent
# core and an instruction table per architecture (interp_x86/eval_x86.py)

from collections import defaultdict
from dataclasses import dataclass

from lark import Tree

from utils import input_int, to_signed, add64, TrappedError
from asm_ast import X86Program, X86ProgramDefs, Reg, Variable, Immediate, \
    Deref, Global


@dataclass
class FunPointer:
    fun_name: str

# A garbage register value; each one is equal only to itself.
@dataclass(eq=False)
class Bogus:
    pass

# What Emulator.execute returns for an instruction that returns from the
# current call: continuing with no instructions does exactly that.
RETURN = ()

# The emulator's memory, registers, labels, calls and runtime functions
# (read_int, print_int, the garbage collector's hooks, the tuple, array and
# proxy functions of runtime.c). A subclass per architecture supplies
#  * the register names: stack_pointer, frame_pointer, root_stack_register,
#    return_register, arg_registers, callee_saves (checked when check_regs
#    is set; the stack and frame pointers start at 1000), caller_saves
#    (trashed by runtime calls when check_regs is set), and
#    return_address_bytes (pushed on the stack by a call);
#  * execute(instr, blocks, output), its instruction table;
#  * convert_program, from the assembly syntax tree to the parse trees that
#    execute runs (or convert_instr, for one instruction, as for RISC-V and
#    ARM, whose emulators run only syntax trees), and parse_program and
#    parse_instrs, from assembly text.
class Emulator:
    def __init__(self, logging=True, check_regs=False):
        self.registers = defaultdict(lambda: None)
        self.memory = defaultdict(lambda: None)
        self.variables = defaultdict(lambda: None)
        self.logging = logging
        self.check_regs = check_regs
        bogus = Bogus()
        self.initial_callee_save_values = \
            [1000 if r in (self.stack_pointer, self.frame_pointer) else bogus
             for r in self.callee_saves]
        for r,v in zip(self.callee_saves, self.initial_callee_save_values):
            self.registers[r] = v
        self.global_vals = {}
        # function name -> num_root_spills, for programs that are lists of
        # functions without their prelude and conclusion
        self.functions = {}

    def log(self, s):
        if self.logging:
            print(s)

    def trash_caller_saves(self):
        if self.check_regs:
            for r in self.caller_saves:
                self.registers[r] = Bogus()

    # Run a program given as a syntax tree and print its output.
    def run(self, program):
        if isinstance(program, X86ProgramDefs):
            # before prelude_and_conclusion: run the functions' blocks together
            self.functions = {d.name: getattr(d, 'num_root_spills', 0) for d in program.defs}
            program = X86Program({l: ss for d in program.defs for (l, ss) in d.body.items()})
        output = self.eval_program(self.convert_program(program),
                                   getattr(program, 'num_root_spills', 0))
        for s in output:
            print(s, end='')

    # Run assembly given as text, such as the contents of a .s file.
    def parse_and_eval_program(self, s):
        return self.eval_program(self.parse_program(s))

    def initialize(self, rootstack_size, heap_size):
        rs_begin = 2000
        fromspace_begin = 100000
        self.global_vals = { **self.global_vals,
            'rootstack_begin': rs_begin,
            'rootstack_end': rs_begin + rootstack_size,
            'free_ptr': fromspace_begin,
            'fromspace_begin': fromspace_begin,
            'fromspace_end': fromspace_begin + heap_size
        }

    # Stack space given to each call of a function without a prelude
    frame_size = 8 * 1024

    def call_function(self, f, blocks, output):
        # Do the work of f's (missing) prelude and conclusion: give the call
        # its own variables, stack frame and root-stack slots, and restore
        # the callee-saved registers when it returns.
        sp, rs = self.stack_pointer, self.root_stack_register
        saved = {r: self.registers[r] for r in self.callee_saves + [rs]}
        saved_variables = self.variables
        self.variables = defaultdict(lambda: None)
        self.registers[sp] -= self.return_address_bytes
        self.registers[self.frame_pointer] = self.registers[sp]
        self.registers[sp] -= self.frame_size
        self.registers[rs] += 8 * self.functions[f]
        self.eval_instrs(blocks[f + '_start'], blocks, output)
        self.registers.update(saved)
        self.variables = saved_variables

    def call(self, f, blocks, output):
        if f in self.functions:
            self.call_function(f, blocks, output)
        else:
            self.registers[self.stack_pointer] -= self.return_address_bytes
            self.eval_instrs(blocks[f], blocks, output)
            self.registers[self.stack_pointer] += self.return_address_bytes

    # A call of a label: a runtime function or a block of the program.
    def call_label(self, target, blocks, output):
        a0, a1 = self.arg_registers[0:2]
        if target == 'print_int':
            self.log(f'CALL TO print_int: {self.registers[a0]}')
            output.append(self.registers[a0])
            if self.logging:
                print(self.print_state())
            self.trash_caller_saves()

        elif target == 'read_int':
            self.trash_caller_saves()
            self.registers[self.return_register] = input_int()
            self.log(f'CALL TO read_int: {self.registers[self.return_register]}')
            if self.logging:
                print(self.print_state())

        elif target == 'initialize':
            self.log(f'CALL TO initialize: {self.registers[a0]}, {self.registers[a1]}')
            self.initialize(self.registers[a0], self.registers[a1])
            if self.logging:
                print(self.print_state())
            self.trash_caller_saves()

        elif target == 'get_vec_length':
            length = self.vec_length(self.registers[a0])
            self.trash_caller_saves()
            self.registers[self.return_register] = length
            self.log(f'CALL TO get_vec_length: {length}')

        elif target == 'exit':
            # a run-time error (such as an index out of bounds, a failed
            # cast or a division by zero): print the output so far
            for s in output:
                print(s, end='')
            raise TrappedError('the program called exit')

        elif target.startswith('proxy_'):
            result = self.call_proxy_runtime(target, blocks, output)
            self.trash_caller_saves()
            self.registers[self.return_register] = result
            self.log(f'CALL TO {target}: {result}')

        elif target == 'collect':
            self.log(f'CALL TO collect: need {self.registers[a1]} bytes')

            needed = self.registers[a1]
            fsb = self.global_vals['fromspace_begin']
            fse = self.global_vals['fromspace_end']

            current_space = fse - fsb

            new_space = current_space
            while new_space - current_space < needed:
                new_space = new_space * 2

            new_fse = fsb + new_space
            self.global_vals['fromspace_end'] = new_fse

            if self.logging:
                print(self.print_state())
            self.trash_caller_saves()

        else:
            self.call(target, blocks, output)

    # The instructions to continue with after a jump to target.
    def jump(self, target, blocks):
        if target in blocks.keys():
            return blocks[target]
        elif target.endswith('conclusion'):  # before prelude_and_conclusion
            return RETURN
        else:
            raise Exception('jump to invalid target ' + target)

    # The runtime functions for tuples, arrays and proxies, as in runtime.c

    @staticmethod
    def vec_length(tag):
        if (tag >> 62) & 1:  # an array
            return to_signed(tag << 2) >> 4
        else:  # a tuple
            return (tag & 126) >> 1

    def is_proxy(self, vec):
        return (self.memory[vec] >> 63) & 1 == 1

    def apply_closure(self, clos, arg, blocks, output):
        self.registers[self.arg_registers[0]] = clos
        self.registers[self.arg_registers[1]] = arg
        self.call(self.memory[clos + 8].fun_name, blocks, output)
        return self.registers[self.return_register]

    # vecof says whether vec is an array (else a tuple). A proxy holds the
    # proxied vector at offset 8 and the read and write closures at 16 and 24:
    # one each for an array, a tuple of them for a tuple.
    def proxy_closure(self, vec, offset, vecof, i):
        clos = self.memory[vec + offset]
        return clos if vecof else self.memory[clos + 8 * (i + 1)]

    def proxy_ref(self, vec, i, vecof, blocks, output):
        if self.is_proxy(vec):
            val = self.proxy_ref(self.memory[vec + 8], i, vecof, blocks, output)
            rd = self.proxy_closure(vec, 16, vecof, i)
            return self.apply_closure(rd, val, blocks, output)
        return self.memory[vec + 8 * (i + 1)]

    def proxy_set(self, vec, i, arg, vecof, blocks, output):
        while self.is_proxy(vec):
            wr = self.proxy_closure(vec, 24, vecof, i)
            arg = self.apply_closure(wr, arg, blocks, output)
            vec = self.memory[vec + 8]
        self.memory[vec + 8 * (i + 1)] = arg
        return 0

    def proxy_length(self, vec):
        while self.is_proxy(vec):
            vec = self.memory[vec + 8]
        return self.vec_length(self.memory[vec])

    def call_proxy_runtime(self, f, blocks, output):
        # f is proxy_vector_op, proxy_vecof_op or proxy_vec_op, where op is
        # ref, set or length. proxy_vec_op works on both tuples and arrays.
        kind, op = f.rsplit('_', 1)
        vec, i, arg = (self.registers[r] for r in self.arg_registers[0:3])
        if kind == 'proxy_vec':
            vecof = (self.memory[vec] >> 62) & 1 == 1
        else:
            vecof = kind == 'proxy_vecof'
        if op == 'ref':
            return self.proxy_ref(vec, i, vecof, blocks, output)
        elif op == 'set':
            return self.proxy_set(vec, i, arg, vecof, blocks, output)
        else:
            return self.proxy_length(vec)

    # For the emulators that run the assembly syntax tree (RISC-V and ARM),
    # not assembly text: the parse tree of an instruction is its mnemonic
    # (convert_instr) with its operands, and zero_register is the register
    # that reads as 0 and ignores writes.
    zero_register = None

    def convert_program(self, p):
        blocks = p.body if isinstance(p.body, dict) else {'main': p.body}
        return Tree('prog', [Tree('block', [l] + [self.convert_instr(i) for i in ss])
                             for (l, ss) in blocks.items()])

    def function(self, a) -> str:
        v = self.value(a)
        assert isinstance(v, FunPointer), v
        return v.fun_name

    def value(self, a):
        match a:
            case Reg(r) if r == self.zero_register:
                return 0
            case Reg(r):
                return self.registers[r]
            case Variable(x):
                return self.variables[x]
            case Immediate(n):
                return n
            case Deref(r, offset):
                return self.memory[add64(self.registers[r], offset)]
            case Global(name):
                return self.global_vals[name]
            case _:
                raise RuntimeError(f'Unknown operand: {a}')

    def store(self, a, v):
        match a:
            case Reg(r) if r == self.zero_register:
                pass
            case Reg(r):
                self.registers[r] = v
            case Variable(x):
                self.variables[x] = v
            case Deref(r, offset):
                self.memory[add64(self.registers[r], offset)] = v
            case Global(name):
                self.global_vals[name] = v
            case _:
                raise RuntimeError(f'Unknown destination: {a}')

    def eval_program(self, p, num_root_spills=0):
        assert p.data == 'prog'
        blocks = {}
        output = []

        # transform the program into a dict of blocks
        for b in p.children:
            assert b.data == 'block'
            block_name, *instrs = b.children
            name = str(block_name)
            blocks[name] = instrs
            self.global_vals[name] = FunPointer(name)

        self.log('========== STARTING EXECUTION ==============================')

        # start evaluating at "main", or at "start" or the function main
        # before prelude_and_conclusion
        if 'main' in blocks.keys():
            self.eval_instrs(blocks['main'], blocks,
                             output)
        else:
            # Set up the heap and root stack as main would, like the Racket
            # emulator does.
            rs = self.root_stack_register
            self.initialize(2 ** 16, 2 ** 16)
            self.registers[rs] = self.global_vals['rootstack_begin']
            if self.functions:
                for f in self.functions:
                    self.global_vals[f] = FunPointer(f)
                self.call_function('main', blocks, output)
            elif 'start' in blocks.keys():
                self.registers[rs] += 8 * num_root_spills
                self.eval_instrs(blocks['start'], blocks,
                                 output)


        self.log('FINAL STATE:')
        if self.logging:
            print(self.print_state())

        self.log(f'OUTPUT: {output}')
        self.log('========== FINISHED EXECUTION ==============================')

        if self.check_regs:
            for r,v in zip(self.callee_saves, self.initial_callee_save_values):
                if self.registers[r] != v:
                    print(f'OOPS: initial callee save value overwritten: {r} {self.registers[r]}') # will show as a diff with .golden

        return output

    def eval_instrs(self, instrs, blocks, output):
        # A jump continues with the target block in this loop, rather than
        # recursing, so long-running loops do not use up the Python stack.
        while True:
            for instr in instrs:
                if self.logging:
                    self.log(f'Evaluating instruction: {instr.pretty()}')
                next_instrs = self.execute(instr, blocks, output)
                if next_instrs is not None:
                    break
                if self.logging:
                    print(self.print_state())
            else:
                return
            instrs = next_instrs

    def eval_instructions(self, s):
        import pandas as pd

        p = self.parse_instrs(s)

        assert p.data == 'instrs'
        blocks = {}
        output = []

        orig_memory = self.memory.copy()
        orig_registers = self.registers.copy()
        orig_variables = self.variables.copy()



        self.log('Executing instructions:')
        self.log(s)

        self.log('========== STARTING EXECUTION ==============================')

        # start evaluating at "main"
        self.eval_instrs(p.children, blocks, output)

        self.log('FINAL STATE:')
        if self.logging:
            print(self.print_state())

        self.log(f'OUTPUT: {output}')
        self.log('========== FINISHED EXECUTION ==============================')

        changes_memory = [[ f'mem {k}', orig_memory[k], self.memory[k] ] \
                          for k in self.diff_dicts(self.memory, orig_memory) ]
        changes_registers = [[ f'reg {k}',orig_registers[k],self.registers[k] ]\
                             for k in \
                             self.diff_dicts(self.registers, orig_registers) ]
        changes_variables =[[ f'var {k}',orig_variables[k],self.variables[k] ] \
                             for k in \
                             self.diff_dicts(self.variables, orig_variables) ]

        all_changes = changes_memory + changes_registers + changes_variables

        changes_df = pd.DataFrame(all_changes,
                                  columns=['Location', 'Old', 'New'])

        return changes_df

    def diff_dicts(self, d_after, d_orig):
        keys_diff = []
        for k in d_after.keys():
            if d_orig[k] != d_after[k]:
                keys_diff.append(k)
        return keys_diff

    def print_state(self):
        import pandas as pd

        pd.set_option("display.max_rows", None)
        memory = [[ f'mem {k}', self.memory[k] ] \
                  for k in sorted(self.memory.keys()) ]
        registers = [[ f'reg {k}', self.registers[k] ] \
                     for k in self.registers.keys() ]
        variables = [[ f'var {k}', self.variables[k] ] \
                     for k in self.variables.keys() ]
        gvals = [[ f'{k}', self.global_vals[k] ] \
                 for k in self.global_vals.keys() ]

        all_state = memory + registers + variables + gvals

        state_df = pd.DataFrame(all_state, columns=['Location', 'Value'])

        return state_df
