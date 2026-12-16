"""Command-line contract and filesystem failures, isolated from the checkout."""
from pathlib import Path
import subprocess
import resource
import signal
import tempfile
import unittest

from test_assembler import ROOT, decode_ex9


class CommandLineTests(unittest.TestCase):
    def run_assembler(self, args, files=None, stdin='', file_limit=None, directories=()):
        with tempfile.TemporaryDirectory(prefix='assassin-cli-') as directory:
            work = Path(directory)
            for name in directories:
                (work / name).mkdir(parents=True)
            for name, data in (files or {}).items():
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(data)
            def limit_output():
                signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
                resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit))

            result = subprocess.run([str(ROOT / 'as6809'), *args], cwd=work,
                                    input=stdin, text=True, capture_output=True, timeout=10,
                                    preexec_fn=limit_output if file_limit is not None else None)
            self.assertEqual(list(work.rglob('*.tmp.*')), [], result.stderr)
            outputs = {str(p.relative_to(work)): p.read_bytes()
                       for p in work.rglob('*.ex9') if p.is_file()}
            return result, outputs

    def success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')

    def failure(self, result, message):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(message, result.stderr)

    def test_default_and_explicit_output_names(self):
        for args, output in [(['in.asm'], 'in.ex9'),
                             (['-o', 'out', 'in.asm'], 'out.ex9'),
                             (['in.asm', '-o', 'out.ex9'], 'out.ex9')]:
            with self.subTest(args=args):
                result, files = self.run_assembler(args, {'in.asm': '\torg $1234\n\tnop\n'})
                self.success(result)
                self.assertEqual(set(files), {output})
                self.assertEqual(decode_ex9(files[output]), (0x1234, b'\x12', 0x1234))
                self.assertIn('no errors', result.stdout)

    def test_multiple_files_share_symbols_and_preserve_order(self):
        result, files = self.run_assembler(['a.asm', 'b.asm'], {
            'a.asm': '\torg $1000\n\tdw target\n',
            'b.asm': 'target:\trts\n'})
        self.success(result)
        self.assertEqual(decode_ex9(files['a.ex9']), (0x1000, bytes.fromhex('100239'), 0x1000))

    def test_no_generation_creates_no_output(self):
        result, files = self.run_assembler(['-n', '-o', 'out', 'in.asm'],
                                           {'in.asm': '\tnop\n'})
        self.success(result)
        self.assertEqual(files, {})

    def test_no_generation_still_reports_errors(self):
        result, files = self.run_assembler(['-n', 'in.asm'], {'in.asm': '\tlda #256\n'})
        self.failure(result, 'Value out of byte range')
        self.assertEqual(files, {})

    def test_listing_verbose_debug_and_macro_expansion(self):
        source = 'emit\tmacro\n\tlda #$42\n\tendm\n\torg $1000\n\temit\n'
        results = {}
        for options in [[], ['-l'], ['-l', '-x'], ['-v'], ['-d']]:
            with self.subTest(options=options):
                result, files = self.run_assembler([*options, 'in.asm'], {'in.asm': source})
                self.success(result)
                self.assertEqual(decode_ex9(files['in.ex9']), (0x1000, bytes.fromhex('8642'), 0x1000))
                results[tuple(options)] = result.stdout
        self.assertNotIn('1000:', results[()])
        self.assertIn('1000:', results[('-l',)])
        self.assertIn('8642', results[('-l', '-x')].replace(' ', ''))
        self.assertGreater(results[('-l', '-x')].count('lda #$42'),
                           results[('-l',)].count('lda #$42'))
        self.assertIn('Pass 1', results[('-v',)])
        self.assertIn('Pass 2', results[('-v',)])

    def test_end_of_options_allows_dash_filename(self):
        result, files = self.run_assembler(['--', '-v'], {'-v': '\tnop\n'})
        self.success(result)
        self.assertIn('-v.ex9', files)
        self.assertNotIn('Pass 1', result.stdout)

    def test_bad_options_fail_before_assembly(self):
        for args in [['-o'], ['in.asm', '-o'], ['-unknown', 'in.asm']]:
            with self.subTest(args=args):
                result, files = self.run_assembler(args, {'in.asm': '\tnop\n'})
                self.failure(result, 'bad options')
                self.assertEqual(files, {})

    def test_stdin_listing_and_error_status(self):
        result, files = self.run_assembler([], stdin='\tlda #$42\n')
        self.success(result)
        self.assertIn('8642', result.stdout.replace(' ', ''))
        self.assertEqual(files, {})
        result, files = self.run_assembler([], stdin='\tlda #256\n')
        self.failure(result, 'Value out of byte range')
        self.assertIn('STDIN', result.stderr)
        self.assertEqual(files, {})

    def test_missing_input_and_include(self):
        for args, inputs, name in [(['gone.asm'], {}, 'gone.asm'),
                                  (['in.asm'], {'in.asm': '\tinclude "gone.i"\n'}, 'gone.i')]:
            with self.subTest(name=name):
                result, files = self.run_assembler(args, inputs)
                self.failure(result, f"Can't open {name} for reading")
                self.assertEqual(files, {})

    def test_unopenable_output(self):
        # Deterministic even as root: the parent directory does not exist.
        result, files = self.run_assembler(['-o', 'gone/out', 'in.asm'], {'in.asm': '\tnop\n'})
        self.failure(result, "Can't open gone/out.ex9 for writing")
        self.assertEqual(files, {})

    def test_long_input_and_output_paths(self):
        directory = 'directory.with.dots/' + 'nested_' * 12
        name = 'assembly_program_' * 9
        source = directory + '/' + name + '.asm'
        for args, output in [([source], directory + '/' + name + '.ex9'),
                             (['-o', directory + '/result_' + name + '.bin', source],
                              directory + '/result_' + name + '.ex9')]:
            with self.subTest(args=args):
                result, files = self.run_assembler(args, {source: '\torg $1000\n\tnop\n'})
                self.success(result)
                self.assertEqual(set(files), {output})
                self.assertEqual(decode_ex9(files[output]), (0x1000, b'\x12', 0x1000))

    def test_long_basename_and_multiple_dots(self):
        name = 'long_program_' * 14
        for source, output in [(name + '.asm', name + '.ex9'),
                               ('program.part.asm', 'program.part.ex9')]:
            with self.subTest(source=source):
                result, files = self.run_assembler([source], {source: '\tnop\n'})
                self.success(result)
                self.assertEqual(set(files), {output})
                self.assertEqual(decode_ex9(files[output]), (0, b'\x12', 0))

    def test_output_write_failures(self):
        # POSIX file-size limits fail actual writes even on macOS and as root.
        # Small output fails at buffered close; large code and DS output also
        # force writes while assembling. Ignore SIGXFSZ so stdio returns errors.
        for source, limit in [('\tnop\n', 0), ('\tnop\n', 5),
                              ('\tdb 1\n' * 20000, 1024),
                              ('\tds 20000\n', 1024)]:
            with self.subTest(limit=limit, source_length=len(source)):
                result, files = self.run_assembler(['in.asm'], {'in.asm': source}, file_limit=limit)
                self.failure(result, 'Write failure on output file')
                self.assertNotIn('no errors', result.stdout)
                self.assertEqual(files, {})

    def test_ex9_payload_size_validation(self):
        result, files = self.run_assembler(['in.asm'], {'in.asm': '\torg 0\n\tds 65535\n'})
        self.success(result)
        self.assertEqual(decode_ex9(files['in.ex9']), (0, bytes(65535), 0))
        for source in ('\tds 65536\n', '\tds 65535\n\tdb 1\n',
                       '\tds 32768\n\tds 32768\n'):
            with self.subTest(source=source):
                result, files = self.run_assembler(['in.asm'], {'in.asm': source})
                self.failure(result, 'Output exceeds EX9 limits')
                self.assertEqual(files, {})

    def test_ex9_address_fields_are_validated(self):
        for source in ('\torg 65536\n\tnop\n', '\torg -1\n\tnop\n',
                       '\texec 65536\n\tnop\n'):
            with self.subTest(source=source):
                result, _ = self.run_assembler(['in.asm'], {'in.asm': source})
                self.failure(result, 'Output exceeds EX9 limits')

    def test_output_size_validation_without_generation(self):
        for size, valid in [(65535, True), (65536, False)]:
            with self.subTest(size=size):
                result, files = self.run_assembler(['-n', 'in.asm'],
                                                   {'in.asm': f'\tds {size}\n'})
                if valid:
                    self.success(result)
                else:
                    self.failure(result, 'Output exceeds EX9 limits')
                self.assertEqual(files, {})

    def test_word_and_location_errors_without_generation(self):
        for source, message in [
            ('\tdw 65536\n', 'Value out of word range'),
            ('\torg $1000\n\tdb 1\n\torg $1000\n', 'ORG cannot move backwards'),
            ('\torg $ffff\n\tnop\n\tnop\n', 'Address exceeds 16-bit address space'),
            ('\torg $ffff\n\tds 2\n', 'Address exceeds 16-bit address space'),
        ]:
            with self.subTest(source=source):
                result, files = self.run_assembler(['-n', 'in.asm'], {'in.asm': source})
                self.failure(result, message)
                self.assertIn('in.asm', result.stderr)
                self.assertEqual(files, {})

    def test_oversized_stdin_line(self):
        result, files = self.run_assembler([], stdin=';' + 'x'*255 + '\n\tnop\n')
        self.failure(result, 'Source line too long')
        self.assertIn('"STDIN", line 1,', result.stderr)
        self.assertEqual(files, {})

    def test_failed_assembly_preserves_previous_output(self):
        for source, message in [
            ('\tnop\n\tdb 256\n\trts\n', 'Value out of byte range'),
            ('\tldx #missing\n', 'Undefined Symbol'),
            ('m\tmacro\n\tnop\n', 'Missing ENDM'),
            ('\tdb 256\n\tdw missing\n', 'Undefined Symbol'),
        ]:
            for previous in (False, True):
                with self.subTest(source=source, previous=previous):
                    inputs = {'in.asm': source}
                    if previous: inputs['in.ex9'] = 'PREVIOUS OUTPUT'
                    result, files = self.run_assembler(['in.asm'], inputs)
                    self.failure(result, message)
                    self.assertNotIn('Output exceeds EX9 limits', result.stderr)
                    self.assertEqual(files, {'in.ex9': b'PREVIOUS OUTPUT'} if previous else {})

    def test_success_replaces_previous_output(self):
        result, files = self.run_assembler(['in.asm'],
                                           {'in.asm': '\tnop\n', 'in.ex9': 'PREVIOUS'})
        self.success(result)
        self.assertEqual(decode_ex9(files['in.ex9']), (0, b'\x12', 0))

    def test_write_failure_preserves_previous_output(self):
        for limit in (0, 5):
            with self.subTest(limit=limit):
                result, files = self.run_assembler(['in.asm'],
                    {'in.asm': '\tnop\n', 'in.ex9': 'PREVIOUS'}, file_limit=limit)
                self.failure(result, 'Write failure on output file')
                self.assertEqual(files, {'in.ex9': b'PREVIOUS'})

    def test_publish_failure_removes_temporary_output(self):
        result, files = self.run_assembler(['in.asm'], {'in.asm': '\tnop\n'},
                                           directories=('in.ex9',))
        self.failure(result, "Can't publish output file")
        self.assertEqual(files, {})

    def test_multiple_source_errors_keep_summary(self):
        result, files = self.run_assembler(['in.asm'],
            {'in.asm': '\tdb 256\n\tdw missing\n'})
        self.failure(result, 'Undefined Symbol')
        self.assertIn('Value out of byte range', result.stderr)
        self.assertIn('2 errors', result.stdout)
        self.assertNotIn('Output exceeds EX9 limits', result.stderr)
        self.assertEqual(files, {})
