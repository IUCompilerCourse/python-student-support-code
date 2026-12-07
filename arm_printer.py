from utils import dedent, indent, indent_stmt

# Prints the assembly syntax tree (asm_ast.py) as ARM (AArch64) assembly, in
# one of two flavors: for Linux (ELF) or for Apple's macOS (Mach-O). Each
# method prints the node class it is named after; see asm_node. The
# flavors differ in symbols, which get a '_' prefix on Apple, and in the
# address of a global. A load or store of a global goes through x16, which
# is reserved for this:
#
#   ldr x0, free_ptr   prints as   adrp x16, free_ptr                 (Linux)
#                                  ldr x0, [x16, :lo12:free_ptr]
#                              or  adrp x16, _free_ptr@PAGE           (Apple)
#                                  ldr x0, [x16, _free_ptr@PAGEOFF]
#
# asm_ast.printers['arm'] has the flavor of the host; setting its apple
# attribute changes it (to print Apple's flavor on Linux, for example).

class ArmPrinter:

    def __init__(self, apple: bool):
        self.apple = apple

    def symbol(self, name):
        return '_' + name if self.apple else name

    def AsmProgram(self, p):
        blocks = p.body if isinstance(p.body, dict) else {'main': p.body}
        result = ''
        for (l, ss) in blocks.items():
            if l == 'main':
                result += indent_stmt() + '.globl ' + self.symbol('main') + '\n'
            result += indent_stmt() + '.align 2\n' + self.symbol(l) + ':\n'
            indent()
            result += ''.join(str(s) + '\n' for s in ss) + '\n'
            dedent()
        return result

    def Instr(self, i):
        (op, args) = (i.instr, i.args)
        if op in ('ldr', 'str') and type(args[1]).__name__ == 'Global':
            name = args[1].name
            (page, offset) = (self.symbol(name) + '@PAGE',
                              self.symbol(name) + '@PAGEOFF') if self.apple \
                else (name, ':lo12:' + name)
            return indent_stmt() + 'adrp x16, ' + page + '\n' + indent_stmt() \
                + op + ' ' + str(args[0]) + ', [x16, ' + offset + ']'
        if op in ('movz', 'movk', 'movn'):  # a 16-bit immediate, shifted left
            return indent_stmt() + op + ' ' + str(args[0]) + ', ' \
                + str(args[1]) + ', lsl #' + str(args[2].value)
        return indent_stmt() + op + ' ' + ', '.join(str(a) for a in args)

    def DirectCall(self, i):
        return indent_stmt() + 'bl ' + self.symbol(i.func)

    def IndirectCall(self, i):
        return indent_stmt() + 'blr ' + str(i.func)

    def JumpIf(self, i):
        return indent_stmt() + 'b.' + i.cc + ' ' + self.symbol(i.label)

    def Jump(self, i):
        return indent_stmt() + 'b ' + self.symbol(i.label)

    def IndirectJump(self, i):
        return indent_stmt() + 'br ' + str(i.target)

    def TailJump(self, i):
        return indent_stmt() + 'tailjmp ' + str(i.func)

    def Variable(self, a):
        return a.id

    def Immediate(self, a):
        return '#' + str(a.value)

    def Reg(self, a):
        return a.id

    def Deref(self, a):
        return '[' + a.reg + (', #' + str(a.offset) if a.offset else '') + ']'

    def PreIndex(self, a):
        return '[' + a.reg + ', #' + str(a.offset) + ']!'

    def PostIndex(self, a):
        return '[' + a.reg + '], #' + str(a.offset)

    # a function's address: adr x0, f
    def Global(self, a):
        return self.symbol(a.name)
