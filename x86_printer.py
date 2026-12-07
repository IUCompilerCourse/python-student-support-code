from utils import dedent, indent, indent_stmt, label_name

# Prints the assembly syntax tree (asm_ast.py) as x86-64 in AT&T syntax.
# Each method prints the node class it is named after; see asm_node.

class X86Printer:

    def AsmProgram(self, p):
        result = ''
        if isinstance(p.body, dict):
            for (l,ss) in p.body.items():
                if l == 'main':
                    result += '.globl ' + label_name('main') + '\n'
                result += '.align 16\n'
                result += label_name(l) + ':\n'
                indent()
                result += '\n'.join([str(s) for s in ss]) + '\n'
                result += '\n'
                dedent()
        else:
            result += '.globl ' + label_name('main') + '\n' + \
                      label_name('main') + ':\n'
            indent()
            result += '\n'.join([str(s) for s in p.body])
            result += '\n'
            dedent()
        result += '\n'
        return result

    def Instr(self, i):
        return indent_stmt() + i.instr + ' ' + ', '.join(str(a) for a in i.args)

    def DirectCall(self, i):
        return indent_stmt() + 'callq' + ' ' + label_name(i.func)

    def IndirectCall(self, i):
        return indent_stmt() + 'callq' + ' *' + str(i.func)

    def JumpIf(self, i):
        return indent_stmt() + 'j' + i.cc + ' ' + label_name(i.label)

    def Jump(self, i):
        return indent_stmt() + 'jmp ' + label_name(i.label)

    def IndirectJump(self, i):
        return indent_stmt() + 'jmp *' + str(i.target)

    def TailJump(self, i):
        return indent_stmt() + 'tailjmp ' + str(i.func)

    def Variable(self, a):
        return a.id

    def Immediate(self, a):
        return '$' +  str(a.value)

    def Reg(self, a):  # also prints ByteReg
        return '%' + a.id

    def Deref(self, a):
        return str(a.offset) + '(%' + a.reg + ')'

    def Global(self, a):
        return label_name(a.name) + "(%rip)"
