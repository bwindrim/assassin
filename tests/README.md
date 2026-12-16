# Assembler tests

Run `make test` from the repository root. This builds the C `as6809` executable
and runs Python standard-library `unittest` tests; no Python packages or sibling
checkout are required. Select another Python with `make test PYTHON=python3`.

Each assembly runs in its own temporary directory with a ten-second timeout.
Failures include source, captured output and payload byte differences by offset.
The runner uses short relative filenames because the current output-name routine
has a small buffer. It tests the C implementation, not `assembler.py`.

The suite checks EX9 framing (big-endian load address and payload length, payload,
then big-endian execution address), origins, explicit execution address, byte and
word data, zero-filled reserved space, representative instruction encodings,
short and long branches, and a complete boot program. Decoder tests also reject
truncated frames and inconsistent lengths.

Instruction expectations are literal 6809 encodings, with branch displacements
calculated from the address following each instruction. They are not generated
from the assembler's tables or captured automatically from its output. The boot
expectation checks its full payload and framing, including resolved label
addresses. This verifies assembly output, not execution on hardware.

`fixtures/boot.asm` is an unchanged byte-for-byte copy (including CRLF endings) of
`boot.a` from Brian Windrim's sibling `6809` repository at revision
`d1e28de32d6e80346ac597f8d0a3e31f7f459d77`, copied on 2026-12-16.
The `.asm` extension avoids this repository's `*.[oa]` ignore rule. It is a
self-contained serial download boot program with no include dependencies.

Future milestones cover exhaustive addressing and opcode boundaries, scoped
symbols, macros, includes, expressions, diagnostics and command-line behavior.
Updating expected bytes should require an explanation of the intended encoding;
a passing run alone is not a reason to regenerate expectations.
