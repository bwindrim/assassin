"""Black-box tests of the C assembler; expected instruction bytes are literal."""
from pathlib import Path
import struct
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


class AssemblerTests(unittest.TestCase):
    def assemble(self, source, expected, load=0x1000, execution=None):
        # gen_open uses a small filename buffer and replaces the extension.
        # Keep all paths passed to the assembler short and relative.
        with tempfile.TemporaryDirectory(prefix="assassin-test-") as directory:
            work = Path(directory)
            (work / "input.asm").write_bytes(source)
            result = subprocess.run(
                [str(ROOT / "as6809"), "-o", "out", "input.asm"],
                cwd=work, capture_output=True, text=True, timeout=10)
            context = (f"Source:\n{source.decode()}\n"
                       f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}")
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

    def test_default_origin(self):
        self.assemble(b"\tnop\n", "12", load=0)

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


if __name__ == "__main__":
    unittest.main()
