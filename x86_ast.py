from asm_ast import *
# Compilers that import * from this module have also used these names.
from utils import dedent, indent, indent_stmt, label_name

# The x86-only nodes of the assembly syntax tree.

@dataclass(frozen=True)
class ByteReg(Reg):
    pass
