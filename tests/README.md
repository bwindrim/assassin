# Assembler tests

Run `make test` from the repository root. This builds the C `as6809` executable
and runs Python standard-library `unittest` tests; no Python packages or sibling
checkout are required. Select another Python with `make test PYTHON=python3`.

Each assembly runs in its own temporary directory with a ten-second timeout.
Failures include source, captured output and payload byte differences by offset.
The runner uses relative filenames within each temporary directory. It tests the
C implementation, not `assembler.py`.

The suite checks EX9 framing (big-endian load address and payload length, payload,
then big-endian execution address), origins, explicit execution address, byte and
word data, zero-filled reserved space, representative instruction encodings,
short and long branches, and a complete boot program. Decoder tests also reject
truncated frames and inconsistent lengths.

Scope tests follow `test.a`/`test1.a` (local labels and `entry`), `pt.a`/`pt.i`
(qualified names and macro-local blocks), and `old/object.a` (qualified member
names). They check sibling label reuse, nested shadowing and parent lookup,
forward qualified references, and exports from anonymous blocks. Macro tests
cover multiple parameters, repeated expansion and local label isolation.
Include tests stage real hardware definitions and synthetic nested includes,
checking shared scope and return to the including source.

The complete `pt.a` program is also checked byte for byte, using its original
`pt.i` include. It exercises parameter substitution into block names and qualified
paths, blocks spanning separate macro calls, forward local references, and PCR
addressing. Its independently calculated layout is recorded beside the expected
bytes in the test. This regression exposed overlapping `strcpy` calls in macro
parameter rewriting; those in-place shifts now use `memmove`.

Expression tests cover decimal/hex/binary literals, one- and two-character
constants, escapes, unary signs/complement, arithmetic, shifts, bit operations,
precedence, parentheses, symbols and the current-address `.` expression. The
examples include the character arithmetic in `test1.a` and hardware flag masks.
Boundary tests check signed 5/8/16-bit indexed offsets, indirect offsets, PC
displacements versus PCR targets, explicit direct/extended operands, byte limits
and signed short-branch limits, including a forward symbol resolved on pass two.

Negative cases require exit status 1 (never a crash), diagnostic text on stderr,
and a source filename/line location. They cover malformed literals/expressions,
undefined/duplicate symbols, byte and branch overflow, invalid addressing and
register combinations, and block/label errors. Short branches now explicitly
reject displacements above +127; the general byte writer previously accepted
them through +255. Error tests do not assume partially generated output is valid.

`test_opcodes.py` enumerates all supported 6809 instruction families, including
ASL/LSL and branch aliases. It checks immediate (where legal), direct, indexed
and extended opcode forms, page-2/page-3 prefixes, accumulator unary operations,
every short/long/automatic branch condition, stack instructions, register
transfers, LEA, software interrupts and condition-code pseudo-instructions.
Expected opcodes are specified in Python independently of the C implementation;
only the regular architectural mode progression is shared between test cases.
This is exhaustive mnemonic/opcode-mode coverage, not every possible operand or
indexed postbyte combination. Earlier tests cover representative indexed forms
and offset boundaries. SWI2/SWI3 tests caught incorrectly encoded mnemonic
constants, now corrected.

`test_cli.py` checks default and explicit output filenames, option placement,
multiple input files and shared symbols, `--`, `-l`, `-x`, `-v`, `-d`, `-n`, stdin,
missing option arguments, unknown options, missing input/include files and an
output path with a nonexistent parent. The CLI now stops on bad options, reports
stdin assembly errors with failure status, and creates no output with `-n` while
still validating input. Listing tests compare meaningful fragments and macro
expansion visibility rather than snapshotting formatting. The output-open failure
uses a missing directory rather than permission bits so it also works as root.

`test_indexed.py` checks every canonical indexed postbyte across X, Y, U and S:
all nonzero five-bit offsets, zero offset, A/B/D offsets, auto increment/decrement,
byte/word displacement and each legal indirect variant. It also checks PC byte
and word displacement and extended indirect addressing. Each of these 201
postbytes is assembled after page-1, page-2 and page-3 opcodes (603 byte-checked
cases). An inventory assertion partitions all 256 raw values into 201 emitted
postbytes, 19 aliases and 36 reserved encodings. Four aliases are compact zero
offsets, canonicalized to `,R`; fifteen use noncanonical ignored register bits
in PC-relative or extended-indirect encodings. The source dialect cannot select
these aliases or inject a reserved indexed postbyte as an addressing mode.

Additional indexed tests cover signed boundaries and forward symbol offsets on
every base register, zero canonicalization, PCR targets after one- and two-byte
opcodes (both direct and indirect), and rejection of indirect single-byte auto
updates and offsets combined with auto updates on every base. Expected mode
bytes are literal architectural values; no C opcode tables are read by the tests.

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

`fixtures/pt.asm`, `fixtures/pt.i`, and `fixtures/via6522.i` are also unchanged
byte-for-byte copies of `pt.a`, `pt.i`, and `via6522.i` from that same revision,
copied on 2026-12-16. Synthetic tests cite the examples they adapt in their source
comments; these smaller cases isolate behavior rather than copy whole programs.

`test_edges.py` adds left-associative subtraction/division, separate and nested
parenthesized groups, operator characters inside constants, division/remainder
by zero, quoted macro arguments containing commas/semicolons, nested macro calls,
shared-prefix parameter names, missing/unknown parameters, and the `?sym`/`??`
special substitutions. Regression fixes make equal-precedence operators associate
left, preserve grouping and quoted constants, reject zero divisors, and select
the longest declared macro parameter name without reading past the name array.

Long-path tests cover long basenames, directories containing dots, nested paths,
multiple basename dots and explicit output names. Output names now replace the
last basename extension, preserving parent directories, and use allocated storage
instead of a 20-byte buffer. Existing short-path fixtures remain useful for
readable failure reports rather than as a workaround for that old buffer.

Write-failure tests use POSIX `RLIMIT_FSIZE` in the child process with `SIGXFSZ`
ignored. They fail real writes after a successful open, including buffered close,
large emitted code and reserved-space filling, without requiring `/dev/full`,
permission tricks or an actually full disk. Limits never affect the parent.
The generator now checks short `fwrite`, failed `putc`, and failed `fclose`, exits
with status 1 and reports a write error. Failed output is discarded; an existing destination is preserved.

The [CI workflow](../.github/workflows/ci.yml) builds from a fresh checkout and
runs the entire suite on `ubuntu-latest` with GCC (macOS CI is temporarily disabled),
using Python 3.13. Builds explicitly select C11 so newer compiler defaults do
not change the language dialect. It runs on pushes, pull requests and manual
dispatch. Tests need no pip
dependencies, sibling checkout or secrets. POSIX file-size-limit tests run on
Linux, including output write failures; the suite can still run locally on macOS.

To reproduce the CI commands locally, run `make CC=clang CFLAGS='-std=c11 -g -Wall'`
followed by `make test CC=clang CFLAGS='-std=c11 -g -Wall' PYTHON=python3` (use
`CC=gcc` on Linux). Use `make -B` for the build when changing compiler or flags
in an existing checkout.

Future milestones can cover additional expression and macro edge cases.
The file-size-limit tests require POSIX resource limits.
Updating expected bytes should require an explanation of the intended encoding;
a passing run alone is not a reason to regenerate expectations.

Macro safety regressions test expansion immediately below and above the text
buffer limit, repeated arguments, missing ENDM, exact directive matching,
case-insensitive terminators, labeled terminators (with and without a colon),
nested definitions and duplicate names. Argument storage and expansion copies
are bounded; malformed definitions now fail immediately with a source diagnostic
instead of swallowing input or emitting a malformed object.

EX9 size regressions accept a 65,535-byte payload and reject larger payloads,
including overflow accumulated across directives. They also reject invalid load
and execution addresses and check size validation with `-n`. The generator checks
the actual payload length against the declared length before completing output.
These checks validate the EX9 fields; address-space validation is described below.

Unary-expression regressions cover signs and complement after binary operators,
chained signs and whitespace. Expression values use checked signed `int`
arithmetic (32 bits on the supported macOS/Linux toolchains). Decimal, hex and
binary literals are checked before accumulation, and negated literals may
represent INT_MIN. Arithmetic outside the signed range reports `Expression
overflow`; division/remainder by zero still report `Bad expression`. Left shift
is checked multiplication by a power of two; right shift is explicitly arithmetic
(rounding negative values toward minus infinity). Shift counts retain the
existing `& 15` mask. Tests of larger expression values explicitly mask them
to a word before emission.

PC/PCR regressions reject all predecrement and postincrement spellings, including
indirect variants. Valid PC displacements and PCR target encodings remain covered
by the full indexed-postbyte suite. Sanitizer validation also exercises short
macro names: opcode decoding now reads only characters present in the mnemonic.

Condition-code tests exercise every nonempty flag mask for both set and clear
pseudo-instructions. CI runs the full suite with both `-fsigned-char` and
`-funsigned-char` to catch host-dependent plain-char assumptions, including the
Raspberry Pi failure where complementing an unsigned-char mask produced -256
instead of the intended byte 0. The encoder uses an unsigned mask and XOR with
0xFF so its result is always a byte, independent of the default char signedness.


`test_ranges.py` defines the word and location rules. Words (data and instruction
operands) must be in -32768..65535; values outside that range report `Value out of
word range`. Use an explicit `& $ffff` when truncation is intended. This changes
previous silent word truncation while retaining signed constants and full
unsigned 16-bit addresses.

ORG may set the initial load address or move forward; after data begins, forward
gaps are zero-filled in the contiguous EX9 image. Repeating the current location
is allowed, but moving backwards reports `ORG cannot move backwards`, even before
emission begins. Emitted bytes and reserved space may end exactly at $10000
(the position after the final valid byte at $FFFF), but no subsequent byte can be
emitted and no instruction, string, word or reservation may cross that boundary.
Negative DS/DEFS reservations are rejected. These errors include source locations
and also apply with `-n`. Generation errors are preserved through instruction
selection so that opcode handlers cannot silently clear a boundary violation.

Nesting is limited to 32 active source files (including the top-level file, but
not stdin) and 32 active macro expansions. The compile-time limits are
`MAX_INCLUDE_DEPTH` and `MAX_MACRO_DEPTH` in `const.h`. Exceeding either limit
terminates assembly with a filename/line diagnostic before recursing further.
Counters unwind normally, so sequential includes and macro calls do not consume
the nesting budget, and both assembly passes start with the full budget.

`test_depth.py` checks nesting just below, exactly at and above each limit,
sequential reuse, direct and indirect cycles, and mixed include/macro recursion.
Separate cycle detection is not required for bounded execution: cycles stop at
the applicable limit. It could provide earlier, more specific diagnostics later;
a global visited-file set would incorrectly reject repeated sequential includes.

Physical source lines must fit in 255 bytes, including LF or CRLF when present.
A final line without a newline may occupy all 255 bytes. Oversized lines in
files, includes, stdin and macro definitions terminate assembly with `Source line
too long` and the source filename/line, before any fragment is parsed. Tests cover
boundary lines, final lines without newlines and oversized comments as well as
macro definitions and included sources. The limit counts bytes, not characters.

Parser text and temporary label names now belong to each parsing invocation's
stack frame; nested parsing restores the parent parser pointers. Symbol and block
names are copied when inserted. Persistent objects, names and macro lines are
tracked by a separate assembly allocation list and released by an atexit cleanup,
including on fatal exit paths. Cleanup never traverses the shared symbol links.
The output filename buffer is freed on both successful and failed file opens.

`test_ownership.py` exercises thousands of persistent names across both passes,
macro-generated named blocks, and fatal failure after allocating symbols and macro
bodies. Run sanitizer builds with:

```
make -B CC=clang CFLAGS='-std=c11 -g -Wall -Werror -fsanitize=address,undefined' LDFLAGS='-g -fsanitize=address,undefined'
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 make test
```

On this Mac, Apple AddressSanitizer rejects `detect_leaks=1` as unsupported.
The full 98-test suite passes with `detect_leaks=0`; separate macOS `leaks --atExit`
checks report zero leaked bytes for 2,000 symbols, the complete protothread example
and fatal malformed-macro cleanup. Full-suite LeakSanitizer validation needs a
supported runtime, such as Linux. Leak detection must not be claimed from the
AddressSanitizer-only run.


Output is assembled into a uniquely named temporary file beside the destination.
Source errors discard that file before output-consistency checks. Only a successful
assembly, payload validation and checked close permit renaming it over the final
EX9. An atexit handler closes and removes pending output on fatal exits. Tests
cover existing-file preservation, no new output on source failures, multiple-error
summaries, successful replacement, write/close failures and rename failures; CLI
tests also check for leftover temporary files. Abrupt process termination (for
example SIGKILL) can leave a temporary file, but does not publish it as the final
EX9. This provides atomic publication, not power-loss durability guarantees.
