"""Word and address-space validation, including exact 6809 boundaries."""
from test_assembler import AssemblerHarness


class RangeTests(AssemblerHarness):
    def test_word_boundaries(self):
        self.assemble(b'\torg $1000\n\tdw -32768, -1, 0, 32767, 65535\n',
                      '8000 ffff 0000 7fff ffff')
        self.assemble(b'\torg $1000\n\tldx #65535\n\tldx #-32768\n',
                      '8e ffff 8e 8000')

    def test_word_overflow_diagnostics(self):
        for directive in ('dw', 'defw', 'ldx #', 'lda >', 'lda '):
            for value in (-32769, 65536):
                operand = f'{directive} {value}'
                if directive == 'lda ':
                    operand += ',x'
                with self.subTest(operand=operand):
                    self.assemble(f'\torg $1000\n\t{operand}\n'.encode(),
                                  diagnostic='Value out of word range')

    def test_forward_org_zero_fills_gap(self):
        self.assemble(b'\torg $1000\n\tdb $aa\n\torg $1004\n'
                      b'target:\tdw target\n', 'aa 00 00 00 10 04')
        self.assemble(b'\torg $1000\n\tdb 1\n\torg $1001\n\tdb 2\n', '01 02')

    def test_backward_org_is_rejected(self):
        for source in (b'\torg $1000\n\tdb 1\n\torg $1000\n',
                       b'\torg $1000\n\tdb 1\n\torg $0fff\n',
                       b'\torg $1000\n\torg $0fff\n'):
            with self.subTest(source=source):
                self.assemble(source, diagnostic='ORG cannot move backwards')

    def test_last_address_can_be_used(self):
        self.assemble(b'\torg $ffff\n\tdb $aa\n', 'aa', load=0xffff)
        self.assemble(b'\torg $fffe\n\tdw $1234\n', '1234', load=0xfffe)
        self.assemble(b'\torg $fffe\n\tlda #1\n', '8601', load=0xfffe)
        self.assemble(b'\torg $ffff\n\tds 1\n\tds 0\n', '00', load=0xffff)
        self.assemble(b'\torg $fffd\n\tdb 1\n\torg $ffff\n\tdb 2\n',
                      '01 00 02', load=0xfffd)

    def test_emission_cannot_cross_end_of_memory(self):
        for body in (b'\tdw 1\n', b'\tlda #1\n', b'\tdb "AB"\n',
                     b'\tdb 1,2\n', b'\tdb 1\n\tdb 2\n', b'\tds 2\n'):
            with self.subTest(body=body):
                self.assemble(b'\torg $ffff\n' + body,
                              diagnostic='Address exceeds 16-bit address space')

    def test_negative_reservation_is_rejected(self):
        for directive in ('ds', 'defs'):
            with self.subTest(directive=directive):
                self.assemble(f'\torg $1000\n\t{directive} -1\n'.encode(),
                              diagnostic='Negative storage reservation')

    def test_inherent_instructions_cannot_emit_after_last_address(self):
        for instruction in ('nop', 'rts', 'swi', 'swi2', 'clra', 'clr >$1234'):
            with self.subTest(instruction=instruction):
                self.assemble(b'\torg $ffff\n\tdb 1\n' +
                              f'\t{instruction}\n'.encode(),
                              diagnostic='Address exceeds 16-bit address space')
