from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Iterable

import sys
from x86_printer import X86Printer
from riscv_printer import RiscVPrinter
from arm_printer import ArmPrinter

# The assembly syntax tree shared by all architectures. x86_ast.py adds the
# x86-only nodes. Instr's operands are in the order of the architecture's
# assembly syntax: source first on x86, destination first on RISC-V and ARM
# (except in stores: sd source, memory and str source, memory).
#
# The nodes don't print themselves. str(node) calls the method of `printer`
# named after the node's class (or the nearest base class that has one).
# The test harness in utils.py sets `printer` to the printer of the
# compiler's architecture, so the same tree prints as x86 (the default) or
# as another architecture's assembly.

printers = {'x86': X86Printer(), 'riscv': RiscVPrinter(),
            'arm': ArmPrinter(apple=sys.platform == 'darwin')}
printer = printers['x86']

class asm_node:
    def __str__(self):
        for c in type(self).__mro__:
            show = getattr(printer, c.__name__, None)
            if show:
                return show(self)
        return repr(self)

@dataclass
class X86Program(asm_node):
    body: dict[str, list[instr]] | list[instr]

@dataclass
class X86ProgramDefs:
    defs: list[ast.FunctionDef]

    def __str__(self):
        return "\n".join([str(d) for d in self.defs])

class instr(asm_node): ...
class arg(asm_node): ...
class location(arg): ...

@dataclass(frozen=True, eq=False)
class Instr(instr):
    instr: str
    args: tuple[arg, ...]

    def __init__(self, name: str, args: Iterable[arg]):
        # https://docs.python.org/3/library/dataclasses.html#frozen-instances
        object.__setattr__(self, 'instr', name)
        object.__setattr__(self, 'args', tuple(args))

    # in x86's operand order
    def source(self):
        return self.args[0]
    def target(self):
        return self.args[-1]

@dataclass(frozen=True, eq=False)
class Callq(instr):
    func: str
    num_args: int

@dataclass(frozen=True, eq=False)
class IndirectCallq(instr):
    func: arg
    num_args: int

@dataclass(frozen=True, eq=False)
class JumpIf(instr):
    cc: str
    label: str

# RISC-V's compare and branch: if left cc right then jump to label, where
# cc is eq, ne, lt or ge (beq, bne, blt, bge).
@dataclass(frozen=True, eq=False)
class Branch(instr):
    cc: str
    left: arg
    right: arg
    label: str

@dataclass(frozen=True, eq=False)
class Jump(instr):
    label: str

@dataclass(frozen=True, eq=False)
class IndirectJump(instr):
    target: location

@dataclass(frozen=True, eq=False)
class TailJump(instr):
    func: arg
    arity: int

@dataclass(frozen=True)
class Variable(location):
    id: str

@dataclass(frozen=True)
class Immediate(arg):
    value: int

@dataclass(frozen=True)
class Reg(location):
    id: str

@dataclass(frozen=True)
class Deref(arg):
    reg: str
    offset: int

@dataclass(frozen=True)
class Global(arg):
    name: str

# ARM's memory operands that also add offset to the register: before the
# access (pre-index, [sp, #-16]!) or after it (post-index, [sp], #16).
@dataclass(frozen=True)
class PreIndex(arg):
    reg: str
    offset: int

@dataclass(frozen=True)
class PostIndex(arg):
    reg: str
    offset: int
