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

    def test_macro_expansion_length_limit(self):
        prefix = b'm\tmacro p\n\tdb ?p,?p,?p\n\tendm\n\torg $1000\n'
        self.assemble(prefix + b'\tm "' + b'A' * 100 + b'"\n',
                      diagnostic='Macro text too long')
        # Repetition that fits is still expanded normally.
        self.assemble(prefix + b'\tm "' + b'A' * 80 + b'"\n', '41' * 240)
        self.assemble(prefix + b'\tm "' + b'A' * 81 + b'"\n',
                      diagnostic='Macro text too long')

    def test_case_insensitive_macro_terminator(self):
        for endm in (b'ENDM', b'EnDm'):
            with self.subTest(endm=endm):
                self.assemble(b'm\tMACRO\n\tnop\n\t' + endm +
                              b' ; terminator\n\torg $1000\n\tm\n\trts\n', '12 39')

    def test_malformed_macro_definitions(self):
        cases = [
            (b'm\tmacro\n\tnop\n', 'Missing ENDM'),
            (b'm\tmacro\n\tnop\n\tendmore\n', 'Missing ENDM'),
            (b'm\tmacro\nn\tMACRO\n\tendm\n\tendm\n', "Can't nest macro definitions"),
            (b'm\tmacro\nlabel\tendm\n', "Can't label ENDM"),
            (b'm\tmacro\nlabel:\tENDM\n', "Can't label ENDM"),
            (b'm\tmacro\n\tnop\n\tendm\nm\tmacro\n\trts\n\tendm\n\tm\n',
             'Symbol already defined'),
            (b'M\tequ 1\nm\tmacro\n\tnop\n\tendm\n', 'Symbol already defined'),
        ]
        for source, message in cases:
            with self.subTest(source=source):
                self.assemble(b'\torg $1000\n' + source, diagnostic=message)

    def test_unary_operators_after_binary_operators(self):
        for expression, value in [('2*-3', -6), ('1--2', 3), ('1+-2', -1),
                                  ('2 * - 3', -6), ('2*+3', 6), ('--3', 3),
                                  ('8/-2', -4), ('7%-3', 1), ('1<<+2', 4),
                                  ('8>>-1', 0), ('2*!0', -2), ('-(2+3)*2', -10),
                                  ('1- - -2', -1), ('! -1', 0)]:
            with self.subTest(expression=expression):
                self.assemble(f'\torg $1000\n\tdw {expression}\n'.encode(),
                              (value & 0xffff).to_bytes(2, 'big').hex())

    def test_defined_signed_arithmetic_and_literal_boundaries(self):
        # Mask explicitly when testing arithmetic beyond the word range.
        # Expression arithmetic is checked signed 32-bit. Signed shifts are arithmetic and counts retain &15 masking.
        for expression, value in [('(-1)<<1', -2), ('(-3)>>1', -2),
                                  ('(-3)>>15', -1), ('1<<16', 1),
                                  ('2147483647', 0xffff), ('$7fffffff', 0xffff),
                                  ('@' + '1'*31, 0xffff), ('-2147483648', 0),
                                  ('-$80000000', 0), ('-@1' + '0'*31, 0),
                                  ('(-2147483647-1)>>15', 0),
                                  ('2147483647-2147483646', 1)]:
            with self.subTest(expression=expression):
                self.assemble(f'\torg $1000\n\tdw ({expression})&$ffff\n'.encode(),
                              (value & 0xffff).to_bytes(2, 'big').hex())

    def test_arithmetic_overflow_diagnostics(self):
        for expression in ('2147483648', '$80000000', '@1' + '0'*31,
                           '99999999999999999999', '$ffffffffffffffff',
                           '2147483647+1', '-2147483648-1', '65536*65536',
                           '-(-2147483648)', '(-2147483648)/-1',
                           '(-2147483648)%-1', '2147483647<<1',
                           '-2147483649', '-$80000001', '-@1' + '0'*30 + '1'):
            with self.subTest(expression=expression):
                self.assemble(f'\torg $1000\n\tdw {expression}\n'.encode(),
                              diagnostic='Expression overflow')
