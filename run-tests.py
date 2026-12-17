import os
import sys

sys.path.append('../python-student-support-code')
sys.path.append('../python-student-support-code/interp_x86')

import compiler
import interp_Lvar
import type_check_Lvar
from utils import run_tests, run_one_test, enable_tracing
from interp_x86.eval_x86 import interp_x86
from interp_Creg import interp_Creg

enable_tracing()

compiler = compiler.Compiler()

typecheck_Lvar = type_check_Lvar.TypeCheckLvar().type_check

typecheck_dict = {
    'source': typecheck_Lvar,
    'remove_complex_operands': typecheck_Lvar,
}

# The x86 registers that lower_calls and allocate_registers may name.
class X86Registers:
    arg_registers = ['rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9']
    caller_save = ['rax', 'rcx', 'rdx', 'rsi', 'rdi', 'r8', 'r9']
    callee_save = ['rbx', 'r12', 'r13', 'r14']

interpLvar = interp_Lvar.InterpLvar().interp
interpLvar_reg = interp_Creg(interp_Lvar.InterpLvar, X86Registers)
interp_dict = {
    'remove_complex_operands': interpLvar,
    'assign_homes': interpLvar,
    'lower_calls': interpLvar_reg,
    'allocate_registers': interpLvar_reg,
    'select_instructions': interp_x86,
}

if True:
    run_tests('var', compiler, 'var',
              typecheck_dict,
              interp_dict)
else:
    run_one_test(os.getcwd() + '/tests/var/zero.py',
                 'var',
                 compiler,
                 'var',
                 typecheck_dict,
                 interp_dict)

