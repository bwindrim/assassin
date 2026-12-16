"""6809 architectural encodings, independently specified from the C tables.

Every documented instruction mnemonic, branch alias and legal opcode mode is
covered. Indexed postbyte boundaries have separate tests in test_assembler.
"""
from test_assembler import AssemblerHarness


class OpcodeTests(AssemblerHarness):
    def check_instruction(self, instruction, expected):
        self.assemble(f'\torg $1000\n\t{instruction}\n'.encode(), expected)

    def test_every_condition_flag_mask(self):
        # Clearing bit E must work whether plain char is signed or unsigned.
        for mask in range(1, 256):
            flags = ''.join(flag for flag, bit in zip('efhinzvc',
                            (128, 64, 32, 16, 8, 4, 2, 1)) if mask & bit)
            with self.subTest(mask=mask, flags=flags):
                self.assemble(f'\torg $1000\n\tse{flags}\n\tcl{flags}\n'.encode(),
                              f'1a{mask:02x}1c{mask ^ 255:02x}')

    def test_arithmetic_logic_load_and_compare_modes(self):
        # Immediate opcode, followed by operand width. Memory forms use the
        # architectural +10/+20/+30 opcode progression, preserving page prefix.
        rows = {
            'suba': (0x80, 1), 'cmpa': (0x81, 1), 'sbca': (0x82, 1),
            'subd': (0x83, 2), 'anda': (0x84, 1), 'bita': (0x85, 1),
            'lda': (0x86, 1), 'eora': (0x88, 1), 'adca': (0x89, 1),
            'ora': (0x8a, 1), 'adda': (0x8b, 1), 'cmpx': (0x8c, 2),
            'ldx': (0x8e, 2), 'subb': (0xc0, 1), 'cmpb': (0xc1, 1),
            'sbcb': (0xc2, 1), 'addd': (0xc3, 2), 'andb': (0xc4, 1),
            'bitb': (0xc5, 1), 'ldb': (0xc6, 1), 'eorb': (0xc8, 1),
            'adcb': (0xc9, 1), 'orb': (0xca, 1), 'addb': (0xcb, 1),
            'ldd': (0xcc, 2), 'ldu': (0xce, 2), 'cmpd': (0x1083, 2),
            'cmpy': (0x108c, 2), 'ldy': (0x108e, 2), 'lds': (0x10ce, 2),
            'cmpu': (0x1183, 2), 'cmps': (0x118c, 2),
        }
        for name, (opcode, width) in rows.items():
            for operand, adjustment, suffix in [
                ('#$12' if width == 1 else '#$1234', 0,
                 '12' if width == 1 else '1234'),
                ('<$34', 0x10, '34'), (',x', 0x20, '84'),
                ('>$1234', 0x30, '1234'),
            ]:
                with self.subTest(name=name, operand=operand):
                    code = opcode + adjustment
                    self.check_instruction(name + ' ' + operand,
                                           code.to_bytes(2 if code > 255 else 1, 'big').hex() + suffix)

    def test_store_and_subroutine_modes(self):
        for name, direct in [('sta', 0x97), ('stb', 0xd7), ('std', 0xdd),
                             ('stx', 0x9f), ('sty', 0x109f), ('stu', 0xdf),
                             ('sts', 0x10df), ('jsr', 0x9d)]:
            for operand, delta, suffix in [('<$34', 0, '34'), (',x', 16, '84'),
                                           ('>$1234', 32, '1234')]:
                with self.subTest(name=name, operand=operand):
                    code = direct + delta
                    self.check_instruction(name + ' ' + operand,
                                           code.to_bytes(2 if code > 255 else 1, 'big').hex() + suffix)

    def test_unary_memory_and_accumulator_modes(self):
        for name, direct in [('neg', 0), ('com', 3), ('lsr', 4), ('ror', 6),
                             ('asr', 7), ('asl', 8), ('lsl', 8), ('rol', 9),
                             ('dec', 10), ('inc', 12), ('tst', 13), ('clr', 15),
                             ('jmp', 14)]:
            forms = [('<$34', direct, '34'), (',x', direct + 0x60, '84'),
                     ('>$1234', direct + 0x70, '1234')]
            for operand, opcode, suffix in forms:
                with self.subTest(name=name, operand=operand):
                    self.check_instruction(name + ' ' + operand, f'{opcode:02x}' + suffix)
            if name != 'jmp':
                for register, delta in [('a', 0x40), ('b', 0x50)]:
                    with self.subTest(name=name, register=register):
                        self.check_instruction(name + register, f'{direct + delta:02x}')

    def test_all_branch_conditions_and_aliases(self):
        conditions = ['ra', 'rn', 'hi', 'ls', 'cc', 'cs', 'ne', 'eq',
                      'vc', 'vs', 'pl', 'mi', 'ge', 'lt', 'gt', 'le']
        rows = [(condition, 0x20 + i) for i, condition in enumerate(conditions)]
        rows += [('hs', 0x24), ('lo', 0x25), ('sr', 0x8d)]
        for condition, short in rows:
            long = '16' if condition == 'ra' else '17' if condition == 'sr' else f'10{short:02x}'
            for prefix, target, expected in [
                ('sb', '$1000', f'{short:02x}fe'),
                ('lb', '$1000', long + ('fffd' if len(long) == 2 else 'fffc')),
                ('b', '$1000', f'{short:02x}fe'),
                ('b', 'next', long + '0000'),
            ]:
                with self.subTest(condition=condition, prefix=prefix, target=target):
                    self.assemble(f'\torg $1000\n\t{prefix}{condition} {target}\nnext:\n'.encode(), expected)

    def test_miscellaneous_instructions(self):
        cases = {
            'abx': '3a', 'daa': '19', 'mul': '3d', 'nop': '12',
            'rti': '3b', 'rts': '39', 'sex': '1d', 'sync': '13',
            'swi': '3f', 'swi2': '103f', 'swi3': '113f',
            'andcc #$12': '1c12', 'orcc #$12': '1a12', 'cwai #$12': '3c12',
            'exg d,x': '1e01', 'tfr a,b': '1f89',
            'leax ,x': '3084', 'leay ,x': '3184',
            'leas ,x': '3284', 'leau ,x': '3384',
            'pshs cc,a,b,dp,x,y,u,pc': '34ff',
            'puls cc,a,b,dp,x,y,u,pc': '35ff',
            'pshu cc,a,b,dp,x,y,s,pc': '36ff',
            'pulu cc,a,b,dp,x,y,s,pc': '37ff',
            'sei': '1a10', 'cli': '1cef', 'sec': '1a01', 'clc': '1cfe',
            'seefhinzvc': '1aff', 'clefhinzvc': '1c00',
        }
        for instruction, expected in cases.items():
            with self.subTest(instruction=instruction):
                self.check_instruction(instruction, expected)
