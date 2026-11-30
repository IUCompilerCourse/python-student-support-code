# Author: Joe Near
# License: GPLv3
# Notice of modifications as per license:
# Modified 9/22 Andrew Tolmach to use 64-bit machine arithmetic
# Modified 10/22 Andrew Tolmach to support test that callee-save registers are preserved by top-level function

from collections import defaultdict
from dataclasses import dataclass

from utils import *

from convert_x86 import convert_program
from parser_x86 import x86_parser, x86_parser_instrs
from x86_ast import X86Program, X86ProgramDefs


def interp_x86(program, check_regs = False):
    emu = X86Emulator(logging=False, check_regs=check_regs)
    if isinstance(program, X86ProgramDefs):
        # before prelude_and_conclusion: run the functions' blocks together
        emu.functions = {d.name: getattr(d, 'num_root_spills', 0) for d in program.defs}
        program = X86Program({l: ss for d in program.defs for (l, ss) in d.body.items()})
    x86_program = convert_program(program)
    x86_output = emu.eval_program(x86_program, getattr(program, 'num_root_spills', 0))
    for s in x86_output:
        print(s, end='')

@dataclass
class FunPointer:
    fun_name: str

# A garbage register value; each one is equal only to itself.
@dataclass(eq=False)
class Bogus:
    pass

class X86Emulator:
    def __init__(self, logging=True, check_regs=False):
        self.registers = defaultdict(lambda: None)
        self.memory = defaultdict(lambda: None)
        self.variables = defaultdict(lambda: None)
        self.logging = logging
        self.check_regs = check_regs
        self.callee_saves = ['rsp','rbp','rbx','r12','r13','r14'] # omit 'r15'
        bogus = Bogus()
        self.initial_callee_save_values = [1000,1000,bogus,bogus,bogus,bogus]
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
        caller_saves = ['rax', 'rcx', 'rdx', 'rsi', 'rdi', 'r8', 'r9', 'r10'] # omit 'r11'
        if self.check_regs:
            for r in caller_saves:
                self.registers[r] = Bogus()

    # Run x86 assembly given as text, such as the contents of a .s file.
    def parse_and_eval_program(self, s):
        return self.eval_program(x86_parser.parse(s))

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
        saved = {r: self.registers[r] for r in self.callee_saves + ['r15']}
        saved_variables = self.variables
        self.variables = defaultdict(lambda: None)
        self.registers['rsp'] -= 8  # the return address
        self.registers['rbp'] = self.registers['rsp']
        self.registers['rsp'] -= self.frame_size
        self.registers['r15'] += 8 * self.functions[f]
        self.eval_instrs(blocks[f + '_start'], blocks, output)
        self.registers.update(saved)
        self.variables = saved_variables

    def call(self, f, blocks, output):
        if f in self.functions:
            self.call_function(f, blocks, output)
        else:
            self.registers['rsp'] -= 8  # simulate push of RA
            self.eval_instrs(blocks[f], blocks, output)
            self.registers['rsp'] += 8  # and pop of RA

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
        self.registers['rdi'] = clos
        self.registers['rsi'] = arg
        self.call(self.memory[clos + 8].fun_name, blocks, output)
        return self.registers['rax']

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
        vec, i, arg = (self.registers[r] for r in ['rdi', 'rsi', 'rdx'])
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
            self.initialize(2 ** 16, 2 ** 16)
            self.registers['r15'] = self.global_vals['rootstack_begin']
            if self.functions:
                for f in self.functions:
                    self.global_vals[f] = FunPointer(f)
                self.call_function('main', blocks, output)
            elif 'start' in blocks.keys():
                self.registers['r15'] += 8 * num_root_spills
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

    def eval_instructions(self, s):
        import pandas as pd

        p = x86_parser_instrs.parse(s)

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

    def print_mem(self, mem):
        for k, v in mem.items():
            self.log(f' {k}:\t {v}')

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
        # elif a.data == 'int_a' or a.data == 'neg_a':
        #     return self.eval_imm(a)
        elif a.data == 'int_a':
            return self.eval_imm(a)
        elif a.data == 'neg_a':
            return neg64(self.eval_imm(a.children[0]))
        elif a.data == 'mem_a':
            offset, reg = a.children
            addr = self.registers[reg]
            offset_addr = add64(addr,self.eval_imm(offset))
            # offset_addr = addr + self.eval_imm(offset)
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
            #offset_addr = addr + self.eval_imm(offset)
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

    def eval_instrs(self, instrs, blocks, output):
        # A jump continues with the target block in this loop, rather than
        # recursing, so long-running loops do not use up the Python stack.
        while True:
            for instr in instrs:
                self.log(f'Evaluating instruction: {instr.pretty()}')
                if instr.data == 'pushq':
                    a = instr.children[0]
                    self.registers['rsp'] = self.registers['rsp'] - 8
                    v = self.eval_arg(a)
                    self.memory[self.registers['rsp']] = v

                elif instr.data == 'popq':
                    a = instr.children[0]
                    v = self.memory[self.registers['rsp']]
                    self.registers['rsp'] = self.registers['rsp'] + 8
                    self.store_arg(a, v)

                elif instr.data == 'movq':
                    a1, a2 = instr.children
                    v = self.eval_arg(a1)
                    self.store_arg(a2, v)

                elif instr.data == 'movzbq':
                    a1, a2 = instr.children
                    v = self.eval_arg(a1)
                    self.store_arg(a2, v)

                elif instr.data == 'addq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, add64(v1, v2))

                elif instr.data == 'subq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, sub64(v2, v1))

                elif instr.data == 'imulq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, mul64(v1, v2))

                elif instr.data == 'xorq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, xor64(v1, v2))

                elif instr.data == 'andq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, and64(v1, v2))

                elif instr.data == 'orq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, or64(v1, v2))

                elif instr.data == 'sarq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, shiftra64(v2, v1))

                elif instr.data == 'salq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)
                    self.store_arg(a2, shiftl64(v2, v1))

                elif instr.data == 'negq':
                    a1 = instr.children[0]
                    v1 = self.eval_arg(a1)
                    self.store_arg(a1, neg64(v1))

                elif instr.data in ['jmp', 'je', 'jne', 'jl', 'jle', 'jg', 'jge']:
                    target = str(instr.children[0])
                    perform_jump = False

                    if instr.data == 'jmp':
                        perform_jump = True
                    elif instr.data == 'je' and self.registers['EFLAGS'] == 'e':
                        perform_jump = True
                    elif instr.data == 'jne' \
                         and self.registers['EFLAGS'] in ['g','l']:
                        perform_jump = True
                    elif instr.data == 'jl' and self.registers['EFLAGS'] == 'l':
                        perform_jump = True
                    elif instr.data == 'jle' \
                         and self.registers['EFLAGS'] in ['l', 'e']:
                        perform_jump = True
                    elif instr.data == 'jg' and self.registers['EFLAGS'] == 'g':
                        perform_jump = True
                    elif instr.data == 'jge' \
                         and self.registers['EFLAGS'] in ['g', 'e']:
                        perform_jump = True

                    if perform_jump:
                        if target in blocks.keys():
                            instrs = blocks[target]
                            break
                        elif target.endswith('conclusion'):  # before prelude_and_conclusion
                            return
                        else:
                            raise Exception('jump to invalid target ' + target)

                elif instr.data in ['sete', 'setne', 'setl', 'setle', 'setg', 'setge']:
                    a1 = instr.children[0]

                    if instr.data == 'sete' and self.registers['EFLAGS'] == 'e':
                        self.store_arg(a1, 1)
                    elif instr.data == 'setne' and self.registers['EFLAGS'] != 'e':
                        self.store_arg(a1, 1)
                    elif instr.data == 'setl' and self.registers['EFLAGS'] == 'l':
                        self.store_arg(a1, 1)
                    elif instr.data == 'setle' \
                         and self.registers['EFLAGS'] in ['l', 'e']:
                        self.store_arg(a1, 1)
                    elif instr.data == 'setg' and self.registers['EFLAGS'] == 'g':
                        self.store_arg(a1, 1)
                    elif instr.data == 'setge' \
                         and self.registers['EFLAGS'] in ['g', 'e']:
                        self.store_arg(a1, 1)
                    else:
                        self.store_arg(a1, 0)


                elif instr.data == 'callq':
                    target = str(instr.children[0])
                    if target == 'print_int':
                        self.log(f'CALL TO print_int: {self.registers["rdi"]}')
                        output.append(self.registers['rdi'])
                        if self.logging:
                            print(self.print_state())
                        self.trash_caller_saves()                        

                    elif target == 'read_int':
                        self.trash_caller_saves()
                        self.registers['rax'] = input_int()
                        self.log(f'CALL TO read_int: {self.registers["rax"]}')
                        if self.logging:
                            print(self.print_state())

                    elif target == 'initialize':
                        self.log(f'CALL TO initialize: {self.registers["rdi"]}, {self.registers["rsi"]}')
                        self.initialize(self.registers['rdi'], self.registers['rsi'])
                        if self.logging:
                            print(self.print_state())
                        self.trash_caller_saves()                        


                    elif target == 'get_vec_length':
                        length = self.vec_length(self.registers['rdi'])
                        self.trash_caller_saves()
                        self.registers['rax'] = length
                        self.log(f'CALL TO get_vec_length: {length}')

                    elif target == 'exit':
                        raise RuntimeError('the program called exit, as it does on a run-time error '
                                           '(such as an index out of bounds or a failed cast)')

                    elif target.startswith('proxy_'):
                        result = self.call_proxy_runtime(target, blocks, output)
                        self.trash_caller_saves()
                        self.registers['rax'] = result
                        self.log(f'CALL TO {target}: {result}')

                    elif target == 'collect':
                        self.log(f'CALL TO collect: need {self.registers["rsi"]} bytes')

                        needed = self.registers["rsi"]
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

                elif instr.data == 'retq':
                    return

                elif instr.data == 'cmpq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    v2 = self.eval_arg(a2)

                    if v1 == v2:
                        self.registers['EFLAGS'] = 'e'
                    elif type(v1) == int and type(v2) == int and v2 < v1:
                        self.registers['EFLAGS'] = 'l'
                    elif type(v1) == int and type(v2) == int and v2 > v1:
                        self.registers['EFLAGS'] = 'g'
                    else:
                        raise RuntimeError(f'failed comparison: {instr} {v1} {v2}')

                elif instr.data == 'leaq':
                    a1, a2 = instr.children
                    v1 = self.eval_arg(a1)
                    assert isinstance(v1, FunPointer)
                    self.store_arg(a2, v1)

                elif instr.data == 'indirect_callq':
                    v = self.eval_arg(instr.children[0])
                    assert isinstance(v, FunPointer)
                    self.call(v.fun_name, blocks, output)

                elif instr.data == 'tail_jmp':  # before prelude_and_conclusion
                    v = self.eval_arg(instr.children[0])
                    assert isinstance(v, FunPointer)
                    # emulated as a call followed by a return
                    self.call_function(v.fun_name, blocks, output)
                    return

                elif instr.data == 'indirect_jmp':
                    v = self.eval_arg(instr.children[0])
                    assert isinstance(v, FunPointer)
                    target = v.fun_name
                    instrs = blocks[target]
                    break

                else:
                    raise RuntimeError(f'Unknown instruction: {instr.data}')

                if self.logging:
                    print(self.print_state())
            else:
                return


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
