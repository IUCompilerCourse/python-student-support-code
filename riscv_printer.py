from utils import dedent, indent, indent_stmt

# Prints the assembly syntax tree (asm_ast.py) as RISC-V (RV64) assembly for
# the GNU assembler. Each method prints the node class it is named after;
# see asm_node. Labels have no '_' prefix: RISC-V programs are always
# built for Linux.

class RiscVPrinter:

    def AsmProgram(self, p):
        blocks = p.body if isinstance(p.body, dict) else {'main': p.body}
        result = ''
        for (l, ss) in blocks.items():
            if l == 'main':
                result += indent_stmt() + '.globl main\n'
            result += indent_stmt() + '.align 2\n' + l + ':\n'
            indent()
            result += ''.join(str(s) + '\n' for s in ss) + '\n'
            dedent()
        return result

    def Instr(self, i):
        return indent_stmt() + i.instr + ' ' + ', '.join(str(a) for a in i.args)

    def DirectCall(self, i):
        return indent_stmt() + 'call ' + i.func

    def IndirectCall(self, i):
        return indent_stmt() + 'jalr ' + str(i.func)

    def Branch(self, i):
        return indent_stmt() + 'b' + i.cc + ' ' + str(i.left) + ', ' \
            + str(i.right) + ', ' + i.label

    def Jump(self, i):
        return indent_stmt() + 'j ' + i.label

    def IndirectJump(self, i):
        return indent_stmt() + 'jr ' + str(i.target)

    def TailJump(self, i):
        return indent_stmt() + 'tailjmp ' + str(i.func)

    def Variable(self, a):
        return a.id

    def Immediate(self, a):
        return str(a.value)

    def Reg(self, a):
        return a.id

    def Deref(self, a):
        return str(a.offset) + '(' + a.reg + ')'

    def Global(self, a):
        return a.name
