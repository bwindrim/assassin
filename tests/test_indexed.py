"""All canonical indexed postbytes expressible in Assassin's source dialect.

The ISA assigns bits 5/6 to X/Y/U/S and bit 4 to indirection when bit 7
is set. The literal mode table below is independent of addr.c.
"""
from test_assembler import AssemblerHarness


REGISTERS = [('x', 0x00), ('y', 0x20), ('u', 0x40), ('s', 0x60)]
# Operand template, postbyte before register bits, and displacement bytes.
MODES = [
    (',{r}+', 0x80, ''), (',{r}++', 0x81, ''),
    (',-{r}', 0x82, ''), (',--{r}', 0x83, ''),
    (',{r}', 0x84, ''), ('b,{r}', 0x85, ''),
    ('a,{r}', 0x86, ''), ('16,{r}', 0x88, '10'),
    ('128,{r}', 0x89, '0080'), ('d,{r}', 0x8b, ''),
    ('[,{r}++]', 0x91, ''), ('[,--{r}]', 0x93, ''),
    ('[,{r}]', 0x94, ''), ('[b,{r}]', 0x95, ''),
    ('[a,{r}]', 0x96, ''), ('[16,{r}]', 0x98, '10'),
    ('[128,{r}]', 0x99, '0080'), ('[d,{r}]', 0x9b, ''),
]


def canonical_cases():
    cases = []
    for register, bits in REGISTERS:
        for offset in range(-16, 16):
            if offset:  # zero is canonicalized to ,R (postbyte 84 | bits)
                cases.append((f'{offset},{register}', bits | (offset & 31), ''))
        for template, postbyte, tail in MODES:
            cases.append((template.format(r=register), postbyte | bits, tail))
    cases += [('1,pc', 0x8c, '01'), ('128,pc', 0x8d, '0080'),
              ('[1,pc]', 0x9c, '01'), ('[128,pc]', 0x9d, '0080'),
              ('[$1234]', 0x9f, '1234')]
    return cases


class IndexedTests(AssemblerHarness):
    def test_postbyte_inventory(self):
        # Explicit architectural inventory guards against accidentally omitting
        # a table row or register. Reserved/ignored-bit aliases are not emitted.
        expected = set(range(128)) - {0x00, 0x20, 0x40, 0x60}
        for bits in (0, 32, 64, 96):
            expected.update(bits | mode for mode in
                            (0x80, 0x81, 0x82, 0x83, 0x84, 0x85, 0x86,
                             0x88, 0x89, 0x8b, 0x91, 0x93, 0x94, 0x95,
                             0x96, 0x98, 0x99, 0x9b))
        expected.update((0x8c, 0x8d, 0x9c, 0x9d, 0x9f))
        cases = canonical_cases()
        self.assertEqual(len(cases), 201)
        self.assertEqual({postbyte for _, postbyte, _ in cases}, expected)
        # Account for all raw byte values, including encodings for which this
        # dialect deliberately has no distinct source spelling.
        aliases = {0x00, 0x20, 0x40, 0x60}  # compact zero -> ,R
        aliases.update(mode | bits for mode in (0x8c, 0x8d, 0x9c, 0x9d, 0x9f)
                       for bits in (0x20, 0x40, 0x60))  # ignored RR bits
        reserved = {mode | bits for mode in
                    (0x87, 0x8a, 0x8e, 0x8f, 0x90, 0x92, 0x97, 0x9a, 0x9e)
                    for bits in (0, 0x20, 0x40, 0x60)}
        self.assertEqual(len(aliases), 19)
        self.assertEqual(len(reserved), 36)
        self.assertFalse(expected & aliases or expected & reserved or aliases & reserved)
        self.assertEqual(expected | aliases | reserved, set(range(256)))

    def test_every_canonical_postbyte_on_all_opcode_pages(self):
        for operand, postbyte, tail in canonical_cases():
            # Exercise the shared indexed decoder after one- and two-byte
            # opcodes, including both prefixed instruction pages.
            for mnemonic, opcode in [('lda', 'a6'), ('ldy', '10ae'), ('cmpu', '11a3')]:
                with self.subTest(operand=operand, mnemonic=mnemonic, postbyte=postbyte):
                    self.assemble(f'\torg $1000\n\t{mnemonic} {operand}\n'.encode(),
                                  opcode + f'{postbyte:02x}' + tail)

    def test_zero_offset_canonicalization_on_every_base(self):
        for register, bits in REGISTERS:
            for indirect in (False, True):
                operand = f'0,{register}'
                if indirect:
                    operand = '[' + operand + ']'
                with self.subTest(operand=operand):
                    self.assemble(f'\torg $1000\n\tlda {operand}\n'.encode(),
                                  f'a6{0x84 | bits | (0x10 if indirect else 0):02x}')

    def test_signed_offset_boundaries_on_every_base(self):
        for register, bits in REGISTERS:
            for indirect in (False, True):
                for offset, mode, tail in [(-32768, 0x89, '8000'),
                                           (-129, 0x89, 'ff7f'), (-128, 0x88, '80'),
                                           (-17, 0x88, 'ef'), (127, 0x88, '7f'),
                                           (128, 0x89, '0080'), (32767, 0x89, '7fff')]:
                    operand = f'{offset},{register}'
                    if indirect:
                        operand = '[' + operand + ']'
                    with self.subTest(operand=operand):
                        self.assemble(f'\torg $1000\n\tlda {operand}\n'.encode(),
                                      f'a6{mode | bits | (0x10 if indirect else 0):02x}' + tail)

    def test_forward_indexed_symbols_on_every_base(self):
        # Forward offsets reserve a word on pass one. On pass two the label
        # must still point past the complete four-byte instruction.
        for register, bits in REGISTERS:
            for indirect in (False, True):
                operand = f'target,{register}'
                if indirect:
                    operand = '[' + operand + ']'
                with self.subTest(operand=operand):
                    self.assemble(f'\torg $1000\n\tlda {operand}\ntarget:\tnop\n'.encode(),
                                  f'a6{0x89 | bits | (0x10 if indirect else 0):02x}100412')

    def test_pcr_targets_account_for_opcode_page_length(self):
        for mnemonic, opcode in [('lda', 'a6'), ('ldy', '10ae'), ('cmpu', '11a3')]:
            for indirect in (False, True):
                for displacement, mode, tail in [(-129, 0x8d, 'ff7e'),
                                                  (-128, 0x8c, '80'),
                                                  (127, 0x8c, '7f'), (128, 0x8d, '007f')]:
                    target = 0x1000 + len(bytes.fromhex(opcode)) + 2 + displacement
                    operand = f'${target:x},pcr'
                    if indirect:
                        operand = '[' + operand + ']'
                    with self.subTest(operand=operand, mnemonic=mnemonic):
                        self.assemble(f'\torg $1000\n\t{mnemonic} {operand}\n'.encode(),
                                      opcode + f'{mode | (0x10 if indirect else 0):02x}' + tail)

    def test_illegal_auto_update_combinations_on_every_base(self):
        for register, _ in REGISTERS:
            for operand, message in [
                (f'[,{register}+]', "Can't indirect off bytesize inc/dec"),
                (f'[,-{register}]', "Can't indirect off bytesize inc/dec"),
                *[(f'1,{update}', "Can't use offset with auto inc/dec mode")
                  for update in (register + '+', register + '++', '-' + register, '--' + register)],
            ]:
                with self.subTest(operand=operand):
                    self.assemble(f'\torg $1000\n\tlda {operand}\n'.encode(), diagnostic=message)

    def test_pc_and_pcr_reject_auto_updates(self):
        for register in ('pc', 'pcr'):
            for update in ('-' + register, '--' + register, register + '+', register + '++'):
                for indirect in (False, True):
                    operand = ',' + update
                    if indirect:
                        operand = '[' + operand + ']'
                    with self.subTest(operand=operand):
                        self.assemble(f'\torg $1000\n\tlda {operand}\n'.encode(),
                                      diagnostic='Invalid addressing mode')
