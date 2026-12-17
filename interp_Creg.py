from ast import *
from utils import *

# An interpreter for C in which some names are registers: the output of
# lower_calls, where calls pass their arguments and results in registers,
#
#   %rdi = a            and, in the callee,     a = %rdi
#   %rax = f(%rdi)
#   x = %rax
#
# and the output of assign_homes or allocate_registers, where each variable
# is renamed to its home (%rcx, -16(%rbp), ...).
#
# In C, a register's name is % followed by the register (%rdi on x86, %a0 on
# RISC-V), so that it differs from every variable.
#
# Registers are global, shared by caller and callee; every other name is
# local to a call. A call preserves the callee-saved registers and destroys
# the caller-saved ones except the one it writes, so that reading a value
# that was kept in a caller-saved register across a call is an error.
#
# interp_class is the interpreter of the C language without registers.
# arch gives the register tables: arg_registers, caller_save, callee_save.
# A statement is a call if it calls a function, or a builtin function that
# is not in inline (the ones that instruction selection expands inline),
# or if it is collect.
def interp_Creg(interp_class, arch, inline=frozenset()):
  name = lambda r: '%' + r
  arg_registers = [name(r) for r in arch.arg_registers]
  caller_saved = {name(r) for r in arch.caller_save}
  registers = caller_saved | {name(r) for r in arch.callee_save}

  def is_call(s):
    match s:
      case Collect(_):
        return True
      case Assign(_, Call(Name(f), _)) | Expr(Call(Name(f), _)) \
           if f in builtin_functions:
        return f not in inline
      case Assign(_, Call()) | Expr(Call()):
        return True
      case _:
        return False

  class InterpCreg(interp_class):

    def interp(self, p):
      self.regs = {}
      return super().interp(p)

    def interp_exp(self, e, env):
      match e:
        case Name(r) if r in registers:
          if r not in self.regs:
            raise Exception('interp_Creg: ' + r + ' is read before it is'
                            + ' written, or after a call destroyed it')
          return self.regs[r]
        case _:
          return super().interp_exp(e, env)

    def interp_stmt(self, s, env):
      saved = self.regs.copy()
      match s:
        case Assign([Name(r)], value) if r in registers:
          self.regs[r] = self.interp_exp(value, env)
        case _:
          super().interp_stmt(s, env)
      if is_call(s):
        result = self.regs
        self.regs = {r: v for (r, v) in saved.items() if r not in caller_saved}
        match s:
          case Assign([Name(r)], _) if r in registers:
            self.regs[r] = result[r]

    # A function finds its arguments in the argument registers. The program
    # puts them there before a call; when the interpreter itself calls a
    # function (a proxy's read or write function), with no call
    # expression e, the interpreter puts them there.
    def apply_fun(self, fun, args, e):
      if e is None:
        self.regs.update(zip(arg_registers, args))
      return super().apply_fun(fun, args, e)

  return InterpCreg().interp
