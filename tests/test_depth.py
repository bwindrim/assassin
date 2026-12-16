"""Nesting limits bound recursion without rejecting repeated sequential use."""
from test_assembler import AssemblerHarness


LIMIT = 32


def include_chain(active_files):
    # input.asm is already one active file. Each include adds one more.
    files = {}
    for i in range(active_files - 1):
        files[f'f{i:02}.i'] = (f'\tinclude "f{i+1:02}.i"\n'.encode()
                               if i < active_files - 2 else b'\tdb $aa\n')
    return files


def macro_chain(depth):
    result = []
    for i in range(depth):
        body = f'\tm{i+1:02}\n' if i < depth - 1 else '\tdb $aa\n'
        result.append(f'm{i:02}\tmacro\n{body}\tendm\n')
    return ''.join(result).encode()


class DepthTests(AssemblerHarness):
    def test_include_limit_and_sequential_reuse(self):
        for active_files in (LIMIT - 1, LIMIT):
            with self.subTest(active_files=active_files):
                self.assemble(b'\torg $1000\n' + b'\tinclude "f00.i"\n' * 3,
                              'aa aa aa', files=include_chain(active_files))

    def test_include_above_limit_has_source_diagnostic(self):
        self.assemble(b'\tinclude "f00.i"\n', files=include_chain(LIMIT + 1),
                      diagnostic='Include nesting limit exceeded',
                      diagnostic_file='f30.i')

    def test_self_include_is_bounded(self):
        self.assemble(b'\tinclude "input.asm"\n',
                      diagnostic='Include nesting limit exceeded')

    def test_indirect_include_cycle_is_bounded(self):
        self.assemble(b'\tinclude "a.i"\n', files={
            'a.i': b'\tinclude "b.i"\n', 'b.i': b'\tinclude "a.i"\n'},
            diagnostic='Include nesting limit exceeded', diagnostic_file='a.i')

    def test_macro_limit_and_sequential_reuse(self):
        for depth in (LIMIT - 1, LIMIT):
            with self.subTest(depth=depth):
                self.assemble(macro_chain(depth) + b'\torg $1000\n' + b'\tm00\n' * 3,
                              'aa aa aa')

    def test_macro_above_limit_has_source_diagnostic(self):
        self.assemble(macro_chain(LIMIT + 1) + b'\tm00\n',
                      diagnostic='Macro expansion nesting limit exceeded')

    def test_self_recursive_macro_is_bounded(self):
        self.assemble(b'm\tmacro\n\tm\n\tendm\n\tm\n',
                      diagnostic='Macro expansion nesting limit exceeded')

    def test_indirect_macro_cycle_is_bounded(self):
        self.assemble(b'a\tmacro\n\tb\n\tendm\nb\tmacro\n\ta\n\tendm\n\ta\n',
                      diagnostic='Macro expansion nesting limit exceeded')

    def test_mixed_include_macro_cycle_is_bounded(self):
        self.assemble(b'm\tmacro\n\tinclude "a.i"\n\tendm\n\tm\n',
                      files={'a.i': b'\tm\n'},
                      diagnostic='Include nesting limit exceeded',
                      diagnostic_file='a.i')
