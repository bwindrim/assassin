"""Persistent names outlive parser frames; shared symbol tails are freed once."""
from test_assembler import AssemblerHarness


class OwnershipTests(AssemblerHarness):
    def test_many_persistent_names_across_both_passes(self):
        lines = ['\torg $1000\n']
        expected = bytearray()
        for i in range(2000):
            lines.append(f'name{i}:\tdw name{i}\n')
            expected.extend((0x1000 + 2*i).to_bytes(2, 'big'))
        self.assemble(''.join(lines).encode(), expected.hex())

    def test_macro_generated_blocks_keep_owned_names(self):
        source = (b'emit\tmacro name, value\n?name\tbegin\n'
                  b'local:\tdb ?value\n\tdw .local\n\tend\n\tendm\n\torg $1000\n')
        expected = bytearray()
        for i in range(50):
            source += f'\temit block{i}, {i}\n'.encode()
            expected.append(i)
            expected.extend((0x1000 + 3*i).to_bytes(2, 'big'))
        self.assemble(source, expected.hex())

    def test_fatal_error_after_persistent_allocations(self):
        self.assemble(b'\torg $1000\nvalue\tequ 1\n'
                      b'good\tmacro\n\tnop\n\tendm\n'
                      b'\tgood\nbad\tmacro\n\tnop\n', diagnostic='Missing ENDM')
