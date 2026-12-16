"""Black-box tests of the C assembler; expected instruction bytes are literal."""
from pathlib import Path
import struct
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def decode_ex9(data):
    """Return (load address, payload, execution address), rejecting bad framing."""
    if len(data) < 6:
        raise ValueError("EX9 needs a four-byte header and two-byte trailer")
    load, size = struct.unpack(">HH", data[:4])
    if len(data) != size + 6:
        raise ValueError("EX9 payload length does not match header")
    return load, data[4:-2], struct.unpack(">H", data[-2:])[0]


class Ex9DecoderTests(unittest.TestCase):
    def test_valid_frame(self):
        self.assertEqual(decode_ex9(bytes.fromhex("1234 0002 aabb 5678")),
                         (0x1234, bytes.fromhex("aabb"), 0x5678))

    def test_rejects_invalid_frames(self):
        for raw in (b"", bytes(5), bytes.fromhex("1234 0002 aa 5678"),
                    bytes.fromhex("1234 0000 aa 5678")):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode_ex9(raw)


class AssemblerHarness(unittest.TestCase):
    def assemble(self, source, expected=None, load=0x1000, execution=None,
                 files=None, diagnostic=None, diagnostic_file="input.asm"):
        # Relative fixture paths keep each assembly isolated and diagnostics short.
        with tempfile.TemporaryDirectory(prefix="assassin-test-") as directory:
            work = Path(directory)
            (work / "input.asm").write_bytes(source)
            for name, contents in (files or {}).items():
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(contents)
            result = subprocess.run(
                [str(ROOT / "as6809"), "-o", "out", "input.asm"],
                cwd=work, capture_output=True, text=True, timeout=10)
            inputs = {"input.asm": source, **(files or {})}
            context = ("\n".join(f"Source {name}:\n{contents.decode()}"
                                 for name, contents in inputs.items()) + "\n"
                       f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
            if diagnostic is not None:
                # A signal/crash is never an acceptable diagnostic failure.
                self.assertEqual(result.returncode, 1, context)
                self.assertIn(diagnostic, result.stderr, context)
                self.assertIn(diagnostic_file, result.stderr, context)
                self.assertRegex(result.stderr,
                                 '"' + re.escape(diagnostic_file) + r'", line \d+,', context)
                return
            self.assertEqual(result.returncode, 0, context)
            output = work / "out.ex9"
            self.assertTrue(output.is_file(), context)
            try:
                actual_load, payload, actual_execution = decode_ex9(output.read_bytes())
            except ValueError as error:
                self.fail(f"{error}\n{context}")
            self.assertEqual(actual_load, load, context)
            self.assertEqual(actual_execution, load if execution is None else execution,
                             context)
            expected = bytes.fromhex(expected)
            if payload != expected:
                differences = [
                    f"+{i:04x}: expected {expected[i:i+1].hex() or '<end>'}, "
                    f"got {payload[i:i+1].hex() or '<end>'}"
                    for i in range(max(len(payload), len(expected)))
                    if payload[i:i+1] != expected[i:i+1]]
                self.fail("Payload differences:\n" + "\n".join(differences) + "\n" + context)


class AssemblerTests(AssemblerHarness):
    def test_default_origin(self):
        self.assemble(b"\tnop\n", "12", load=0)

    def test_expression_literals_and_example_idioms(self):
        # test1.a uses @binary and #('A' - $A); blink8.a combines flag bits.
        self.assemble(b"\torg $1000\nflag\tequ @10000000\n"
                      b"\tdb 42, $aF, @10101010, 'A', ('A' - $A)\n"
                      b"\tdb flag | 3, (flag | 3) & $0f\n"
                      b"\tdw ., .+2\n", "2a af aa 41 37 83 03 10 07 10 09")

    def test_expression_operators_and_precedence(self):
        cases = [
            ("2+3*4", 14), ("(2+3)*4", 20), ("20/4", 5),
            ("20%6", 2), ("1+2&7", 3), ("1|2&4", 1),
            ("$aa^$ff", 0x55), ("1<<4", 16), ("$80>>3", 16),
            ("+7", 7), ("-7", -7), ("!$f0&$ff", 15),
            ("'AB'", 0x4142), (r"'\n'", 10),
        ]
        for expression, value in cases:
            with self.subTest(expression=expression):
                self.assemble(f"\torg $1000\n\tdw {expression}\n".encode(),
                              (value & 0xffff).to_bytes(2, "big").hex())

    def test_indexed_offset_boundaries(self):
        cases = [(-129, "89 ff 7f"), (-128, "88 80"),
                 (-17, "88 ef"), (-16, "10"), (0, "84"),
                 (15, "0f"), (16, "88 10"), (127, "88 7f"),
                 (128, "89 00 80")]
        for offset, suffix in cases:
            with self.subTest(offset=offset):
                self.assemble(f"\torg $1000\n\tlda {offset},x\n".encode(),
                              "a6 " + suffix)

    def test_indirect_offsets_do_not_use_five_bit_form(self):
        for offset, suffix in [(-129, "99 ff 7f"), (-128, "98 80"),
                               (-16, "98 f0"), (0, "94"), (15, "98 0f"),
                               (127, "98 7f"), (128, "99 00 80")]:
            with self.subTest(offset=offset):
                self.assemble(f"\torg $1000\n\tlda [{offset},x]\n".encode(),
                              "a6 " + suffix)

    def test_pc_offset_boundaries(self):
        # PC takes a literal displacement, unlike PCR's target address.
        for offset, suffix in [(-129, "8d ff 7f"), (-128, "8c 80"),
                               (127, "8c 7f"), (128, "8d 00 80")]:
            with self.subTest(offset=offset):
                self.assemble(f"\torg $1000\n\tlda {offset},pc\n".encode(),
                              "a6 " + suffix)

    def test_byte_operand_boundaries(self):
        for value, byte in [(-128, "80"), (0, "00"), (255, "ff")]:
            with self.subTest(value=value):
                self.assemble(f"\torg $1000\n\tlda #{value}\n"
                              f"\tsta <{value}\n".encode(), "86 " + byte + " 97 " + byte)
        self.assemble(b"\torg $1000\n\tlda >$00ff\n\tlda >$0100\n",
                      "b6 00 ff b6 01 00")

    def test_pcr_target_boundaries(self):
        # PCR subtracts the end of the instruction. A long suffix adds a
        # byte, so its displacement is one less than the short candidate.
        for target, suffix in [(0x0f82, "8d ff 7e"), (0x0f83, "8c 80"),
                               (0x1082, "8c 7f"), (0x1083, "8d 00 7f")]:
            with self.subTest(target=target):
                self.assemble(f"\torg $1000\n\tlda ${target:x},pcr\n".encode(),
                              "a6 " + suffix)

    def test_short_branch_displacement_boundaries(self):
        for target, byte in [(0x0f82, "80"), (0x1081, "7f")]:
            with self.subTest(target=target):
                self.assemble(f"\torg $1000\n\tsbra ${target:x}\n".encode(),
                              "20 " + byte)

    def test_forward_symbol_short_branch_limit(self):
        self.assemble(b"\torg $1000\n\tsbra target\n\tds 127\n"
                      b"target:\tnop\n", "20 7f " + "00 " * 127 + "12")
        self.assemble(b"\torg $1000\n\tsbra target\n\tds 128\n"
                      b"target:\tnop\n", diagnostic="Value out of byte range")

    def test_expression_diagnostics(self):
        for expression, message in [
                ("missing", "Undefined Symbol"),
                ("12q", "Invalid decimal digit"),
                ("$fg", "Invalid hexadecimal digit"),
                ("@102", "Invalid binary digit"),
                ("'ABC'", "Bad character constant"),
                ("1+", "Bad expression")]:
            with self.subTest(expression=expression):
                self.assemble(f"\torg $1000\n\tdb {expression}\n".encode(),
                              diagnostic=message)

    def test_addressing_diagnostics(self):
        cases = [
            ("lda #256", "Value out of byte range"),
            ("lda #-129", "Value out of byte range"),
            ("sta <256", "Value out of byte range"),
            ("sbra $1082", "Value out of byte range"),
            ("sbra $0f81", "Value out of byte range"),
            ("sta #1", "Invalid addressing mode"),
            ("lda [1,x", "No closing indirection bracket"),
            ("lda 1,q", "Bad base register name"),
            ("lda 1,x+", "Can't use offset with auto inc/dec mode"),
            ("lda [,x+]", "Can't indirect off bytesize inc/dec"),
            ("tfr a,x", "Register size missmatch"),
            ("tfr a,q", "Bad register name"),
            ("lda", "Missing addressing mode"),
            ("nonsense", "Unknown instruction"),
        ]
        for instruction, message in cases:
            with self.subTest(instruction=instruction):
                self.assemble(f"\torg $1000\n\t{instruction}\n".encode(),
                              diagnostic=message)

    def test_symbol_and_block_diagnostics(self):
        for source, message in [
            (b"\tentry\n", "ENTRY is invalid at outer level"),
            (b"\tend\n", "Unexpected END"),
            (b"value\tequ 1\nvalue\tequ 2\n", "Symbol already defined"),
            (b"\tequ 1\n", "Missing label"),
        ]:
            with self.subTest(source=source):
                self.assemble(b"\torg $1000\n" + source, diagnostic=message)

    def test_origin_data_reservation_and_execution(self):
        self.assemble(b'\torg $2345\n\tdb "Hi", 0, -1\n\tdw $1234\n'
                      b'\tds 3\nstart:\trts\n\texec start\n',
                      "48 69 00 ff 12 34 00 00 00 39", load=0x2345,
                      execution=0x234E)

    def test_representative_instruction_encodings(self):
        cases = [
            ("nop", "12"), ("rts", "39"), ("rti", "3b"),
            ("lda #$42", "86 42"), ("ldx #$1234", "8e 12 34"),
            ("ldy #$1234", "10 8e 12 34"),
            ("sta <$03", "97 03"), ("lda >$1234", "b6 12 34"),
            ("lda ,x", "a6 84"), ("lda ,x+", "a6 80"),
            ("lda [,x]", "a6 94"), ("lda a,x", "a6 86"),
            ("leax -1,x", "30 1f"), ("lda 15,x", "a6 0f"),
            ("lda 16,x", "a6 88 10"), ("lda 128,x", "a6 89 00 80"),
            ("exg a,dp", "1e 8b"), ("tfr x,d", "1f 10"),
            ("pshs a,b,x", "34 16"), ("puls d,pc", "35 86"),
        ]
        for instruction, expected in cases:
            with self.subTest(instruction=instruction):
                self.assemble(f"\torg $1000\n\t{instruction}\n".encode(), expected)

    def test_forward_and_backward_branches(self):
        # Plain BRA selects short for a nearby backward target; SBRA forces short.
        self.assemble(b"\torg $1000\nstart:\tsbra next\n\tnop\n"
                      b"next:\tsbne start\n\tbra start\n",
                      "20 01 12 26 fb 20 f9")

    def test_explicit_long_branches(self):
        self.assemble(b"\torg $1000\nstart:\tlbra next\n\tnop\n"
                      b"next:\tlbne start\n", "16 00 01 12 10 26 ff f8")

    def test_complete_boot_program(self):
        # Independently transcribed encodings. Labels resolve to loop3=F032,
        # loop4=F04B, exit=F058, getword=F060, getbyte=F06A; length=118.
        self.assemble((ROOT / "tests/fixtures/boot.asm").read_bytes(),
                      "8e 0e 00 a6 89 ef ff a7 89 ef ff 30 1f 26 f4 "
                      "8e 01 00 a6 89 fe ff a7 89 fe ff 30 1f 26 f4 "
                      "86 fe 1e 8b 86 00 97 03 86 ff 97 02 86 01 97 0b "
                      "86 aa 97 0c ce f0 6a 1e 35 c1 aa 26 f7 "
                      "ce f0 60 1e 35 1e 01 ce f0 60 1e 35 1e 02 31 21 "
                      "31 3f 27 09 ce f0 6a 1e 35 e7 80 20 f3 "
                      "ce f0 60 1e 35 1e 05 3b "
                      "96 0d 84 02 27 fa 96 01 97 00 "
                      "d6 0d c4 02 27 fa d6 01 d7 00 1e 35", load=0xF000)

    def test_sibling_blocks_reuse_local_labels(self):
        # test1.a repeatedly uses loop/exit in independent BEGIN blocks.
        self.assemble(b"\torg $1000\nleft\tbegin\nloop:\tdb 1\n"
                      b"\tdw .loop\n\tend\nright\tbegin\nloop:\tdb 2\n"
                      b"\tdw .loop\n\tend\n\tdw left.loop, right.loop\n",
                      "01 10 00 02 10 03 10 00 10 03")

    def test_nested_scope_shadowing_and_parent_lookup(self):
        self.assemble(b"\torg $1000\nvalue\tequ $11\nouter\tequ $33\n"
                      b"\tbegin\nvalue\tequ $22\n\tdb value, outer\n"
                      b"\tbegin\n\tdb value, outer\n\tend\n"
                      b"\tdb value\n\tend\n\tdb value\n",
                      "22 33 22 33 22 11")

    def test_entry_exports_from_anonymous_block(self):
        # test.a exports startup; test1.a exports outstring this way.
        self.assemble(b"\torg $1000\n\tjsr startup\n\tbegin\n"
                      b"message:\tdb $48\nstartup\tentry\n"
                      b"\tldx #message\n\trts\n\tend\n\tdw startup\n",
                      "bd 10 04 48 8e 10 03 39 10 04")

    def test_forward_qualified_symbol(self):
        # pt.a calls task.run; old/object.a uses qualified member names.
        self.assemble(b"\torg $1000\n\tdw task.run\ntask\tbegin\n"
                      b"run:\tnop\n\tend\n\tdw task.run\n",
                      "10 02 12 10 02")

    def test_macro_parameters_and_repeated_invocations(self):
        # ?name substitution follows the PT_INIT/PT_BEGIN syntax in pt.i.
        self.assemble(b"put\tmacro value, target\n\tlda #?value\n"
                      b"\tsta ?target\n\tendm\n\torg $1000\n"
                      b"\tput $12, <$03\n\tput $34, >$fe00\n",
                      "86 12 97 03 86 34 b7 fe 00")

    def test_macro_local_blocks_do_not_collide(self):
        # Like PT_YIELD, each expansion introduces an anonymous local block.
        self.assemble(b"again\tmacro\n\tbegin\nloop:\tnop\n"
                      b"\tsbra .loop\n\tend\n\tendm\n\torg $1000\n"
                      b"\tagain\n\tagain\n", "12 20 fd 12 20 fd")

    def test_hardware_definition_include(self):
        self.assemble(b'\tinclude "via6522.i"\n\torg $1000\n'
                      b'\tlda #CA1_POSITIVE\n\tsta pcr\n\tldx #portb\n',
                      "86 01 b7 fe 0c 8e fe 00",
                      files={"via6522.i": (ROOT / "tests/fixtures/via6522.i").read_bytes()})

    def test_nested_includes_share_scope_and_resume_input(self):
        self.assemble(b'\torg $1000\nbox\tbegin\n\tinclude "outer.i"\n'
                      b'\tdb value\n\tend\n\tdw box.item\n',
                      "11 22 33 44 10 01", files={
                          "outer.i": b'\tdb $11\n\tinclude "inner.i"\n\tdb $33\n',
                          "inner.i": b'value\tequ $44\nitem:\tdb $22\n',
                      })

    def test_complete_protothread_program(self):
        # pt.i opens task in PT_BEGIN and closes it in PT_END. PT_YIELD
        # nests a block and forward-references .continue. PT_INIT uses
        # ?name.start, and pt.a calls task.run from another named block.
        # Independent layout: task.run=0, task.start=4, continue=15,
        # task1=27, task2=29, main=31, main.loop=49; total length=61.
        # STY has a two-byte opcode, including in indexed mode.
        self.assemble((ROOT / "tests/fixtures/pt.asm").read_bytes(),
                      "34 20 6e 94 10 8e 00 0f 10 af 84 86 01 35 a0 20 f3 "
                      "31 8c f0 10 af 84 86 03 35 a0 00 00 00 00 "
                      "30 8c f9 31 8c df 10 af 84 30 8c f2 31 8c d6 10 af 84 "
                      "30 8c e7 8d ca 30 8c e4 8d c5 20 f4", load=0,
                      execution=31,
                      files={"pt.i": (ROOT / "tests/fixtures/pt.i").read_bytes()})


if __name__ == "__main__":
    unittest.main()
