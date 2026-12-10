from utils import AllocateClosure, Uninitialized, UncheckedCast, TupleType, \
  FunctionType, Bottom
from type_check_Cfun import TypeCheckCfun

class TypeCheckClambda(TypeCheckCfun):

  # As in TypeCheckLlambda: a closure for its function's first parameter.
  def check_type_equal(self, t1, t2, e):
    match (t1, t2):
      case (TupleType([FunctionType()]), TupleType([Bottom(), *_])) \
         | (TupleType([Bottom(), *_]), TupleType([FunctionType()])):
        pass
      case _:
        super().check_type_equal(t1, t2, e)

  def type_check_exp(self, e, env):
    match e:
      case Uninitialized(ty):
        return ty
      case AllocateClosure(length, typ, arity):
        return typ
      case UncheckedCast(exp, ty):
        self.type_check_exp(exp, env)
        return ty
      case _:
        return super().type_check_exp(e, env)
   
