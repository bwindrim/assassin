"""Physical source lines must fit the 255-byte input buffer (including EOL)."""
from test_assembler import AssemblerHarness


class LineTests(AssemblerHarness):
    def test_boundary_lines(self):
        for ending in (b'\n', b'\r\n', b''):
            line = b';' + b'x' * (254 - len(ending)) + ending
            with self.subTest(ending=ending):
                self.assemble(b'\torg $1000\n\tnop\n' + line, '12')

    def test_oversized_lines(self):
        for ending in (b'\n', b'\r\n', b''):
            with self.subTest(ending=ending):
                self.assemble(b';' + b'x' * 255 + ending + b'\n\tnop\n',
                              diagnostic='Source line too long')

    def test_long_line_in_include(self):
        self.assemble(b'\tinclude "long.i"\n',
                      files={'long.i': b';' + b'x'*300 + b'\n'},
                      diagnostic='Source line too long', diagnostic_file='long.i')

    def test_macro_body_line_limit(self):
        self.assemble(b'm\tmacro\n;' + b'x'*253 + b'\n\tnop\n\tendm\n'
                      b'\torg $1000\n\tm\n', '12')
        self.assemble(b'm\tmacro\n;' + b'x'*255 + b'\n\tendm\n',
                      diagnostic='Source line too long')

    def test_exact_final_line_without_newline(self):
        self.assemble(b'\torg $1000\n\tnop\n;' + b'x'*254, '12')
