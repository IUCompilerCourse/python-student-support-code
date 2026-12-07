from ast import *
from interp_Ctup import InterpCtup
from utils import *

class InterpCarray(InterpCtup):

  def interp_exp(self, e, env):
    match e:
      case ast.List(es, Load()):
        return Array(self.interp_exp(e, env) for e in es)
      case BinOp(left, Mult(), right):
          l = self.interp_exp(left, env)
          r = self.interp_exp(right, env)
          return l * r
      case BinOp(left, FloorDiv(), right):
          l = self.interp_exp(left, env)
          r = self.interp_exp(right, env)
          return floordiv64(l, r)
      case BinOp(left, Mod(), right):
          l = self.interp_exp(left, env)
          r = self.interp_exp(right, env)
          return mod64(l, r)
      case Call(Name('exit'), []):
        raise TrappedError('exit')
      case AllocateArray(length, typ):
        array = Array([None] * length)
        return array
      case Call(Name('array_len'), [tup]):
        t = self.interp_exp(tup, env)
        return len(t)
      case Call(Name('array_load'), [tup, index]):
        t = self.interp_exp(tup, env)
        n = self.interp_exp(index, env)
        if 0 <= n < len(t):
          return t[n]
        else:
          raise TrappedError('array index out of bounds')
      case Call(Name('array_store'), [tup, index, value]):
        tup = self.interp_exp(tup, env)
        index = self.interp_exp(index, env)
        if 0 <= index < len(tup):
          tup[index] = self.interp_exp(value, env)
        else:
          raise TrappedError('array index out of bounds')
        return None
      case _:
        return super().interp_exp(e, env)
