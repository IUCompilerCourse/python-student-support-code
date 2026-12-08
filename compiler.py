import ast
from ast import *
from utils import *
from x86_ast import *
import os
from typing import List, Tuple, Set, Dict

# The architecture that this compiler generates code for. The test harness
# reads this variable to choose how to print, assemble and run the code;
# without it, the harness uses x86. 'riscv' and 'arm' are also accepted.
arch = 'x86'

Binding = Tuple[Name, expr]
Temporaries = List[Binding]


class Compiler:

    ############################################################################
    # Remove Complex Operands
    ############################################################################

    def rco_exp(self, e: expr, need_atomic : bool) -> Tuple[expr, Temporaries]:
        # YOUR CODE HERE
        pass        

    def rco_stmt(self, s: stmt) -> List[stmt]:
        # YOUR CODE HERE
        pass        

    def remove_complex_operands(self, p: Module) -> Module:
        # YOUR CODE HERE
        pass                

    ############################################################################
    # Allocate Registers
    ############################################################################

    # Give each variable a home, a location on the stack, and record it so
    # that select_instructions can use it.
    def allocate_registers(self, p: Module) -> Module:
        # YOUR CODE HERE
        pass

    ############################################################################
    # Select Instructions
    ############################################################################

    # The expression e passed to select_arg should furthermore be an atom.
    # (But there is no type for atoms, so the type of e is given as expr.)
    # A variable becomes its home.
    def select_arg(self, e: expr) -> arg:
        # YOUR CODE HERE
        pass

    # The instructions must follow the rules of x86: at most one operand
    # of an instruction may be in memory, and an immediate must fit in 32
    # bits, except in a movq to a register.
    def select_stmt(self, s: stmt) -> List[instr]:
        # YOUR CODE HERE
        pass

    def select_instructions(self, p: Module) -> AsmProgram:
        # YOUR CODE HERE
        pass

    ############################################################################
    # Prelude & Conclusion
    ############################################################################

    def prelude_and_conclusion(self, p: AsmProgram) -> AsmProgram:
        # YOUR CODE HERE
        pass        

