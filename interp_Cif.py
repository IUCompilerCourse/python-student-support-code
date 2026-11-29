from ast import *
from interp_Lif import InterpLif
from utils import *

class InterpCif(InterpLif):

  def interp(self, p):
    match p:
      case CProgram(blocks):
        env = {}
        self.blocks = blocks
        self.interp_stmts(blocks['start'], env)

  # Run a block, then the blocks it jumps to, until a tail that is not a jump.
  def interp_stmts(self, ss, env):
    while True:
      for s in ss[:-1]:
        self.interp_stmt(s, env)
      match ss[-1]:
        case Goto(label):
          ss = self.blocks[label]
        case If(test, [Goto(thn)], [Goto(els)]):
          match self.interp_exp(test, env):
            case True:
              ss = self.blocks[thn]
            case False:
              ss = self.blocks[els]
        case t:
          return self.interp_tail(t, env)

  def interp_tail(self, s, env):
    match s:
      case Return(value):
        return self.interp_exp(value, env)
      case _:
        raise Exception('interp_tail: unexpected ' + repr(s))
