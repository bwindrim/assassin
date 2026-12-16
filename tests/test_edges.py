"""Expression and macro cases beyond the real-program fixtures."""
from test_assembler import AssemblerHarness


class EdgeTests(AssemblerHarness):
    def test_expression_associativity_and_grouping(self):
        for expression, expected in [('10-3-2', '0005'), ('24/4/2', '0003'),
                                      ('(1)+(2)', '0003'), ('((2+3)*4)', '0014'),
                                      ("'|'", '007c'), ("'+'", '002b')]:
            with self.subTest(expression=expression):
                self.assemble(f'\torg $1000\n\tdw {expression}\n'.encode(), expected)

    def test_division_and_remainder_by_zero_are_diagnostics(self):
        for expression in ('1/0', '1%0', '1/(2-2)'):
            with self.subTest(expression=expression):
                self.assemble(f'\torg $1000\n\tdw {expression}\n'.encode(),
                              diagnostic='Bad expression')

    def test_macro_argument_quotes_expressions_and_nested_calls(self):
        self.assemble(b'emit\tmacro value\n\tdb ?value\n\tendm\n'
                      b'pair\tmacro first, second\n\temit ?first\n\temit ?second\n\tendm\n'
                      b'\torg $1000\n\tpair (2+3), "a,b; c"\n\temit $ff\n',
                      '05 61 2c 62 3b 20 63 ff')

    def test_macro_parameter_names_with_shared_prefix(self):
        self.assemble(b'emit\tmacro a, address\n\tdb ?a\n\tdw ?address\n\tendm\n'
                      b'\torg $1000\n\temit $12, $3456\n', '12 34 56')

    def test_macro_special_parameters(self):
        # ?sym is the number of explicit arguments, ?? escapes a question mark.
        self.assemble(b'emit\tmacro value\n\tdb ?sym, "??", ?value\n\tendm\n'
                      b'\torg $1000\n\temit 7\n', '01 3f 07')

    def test_macro_missing_and_unknown_parameters(self):
        for source, message in [
            (b'emit\tmacro value\n\tdb ?value\n\tendm\n\temit\n', 'Missing parameter'),
            (b'emit\tmacro value\n\tdb ?unknown\n\tendm\n', 'Bad parameter name'),
        ]:
            with self.subTest(source=source):
                self.assemble(b'\torg $1000\n' + source, diagnostic=message)
