"""Tests for tools/xse_format.py, using only the standard library.

Run with:
    python -m unittest discover -s tools/tests -p "test_*.py"

Each check-*.txt sample in this folder ends with its expectations:
    # expect-exit <code>
    # expect-error <line> <text>    an ERROR on that line whose message contains <text>
    # expect-note <line> <text>     a NOTE on that line whose message contains <text>

Every ERROR and NOTE printed by the checker must match an expectation.
Each sample runs twice, from two copies: one with LF endings, one with mixed CRLF and LF endings.
A Windows checkout may already have CRLF endings.
"""
import contextlib
import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path.insert(0, str(TOOLS))

import xse_format as xf  # noqa: E402

SAMPLES = sorted(HERE.glob("check-*.txt"))
EXPECT_EXIT = re.compile(r"# expect-exit (\d+)")
EXPECT_ITEM = re.compile(r"# expect-(error|note) (\d+) (.+)")
REPORTED = re.compile(r"\s*(ERROR|NOTE) line (\d+): (.*)")


def read_expectations(path):
    exit_code = None
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = EXPECT_EXIT.fullmatch(line)
        if m:
            exit_code = int(m[1])
            continue
        m = EXPECT_ITEM.fullmatch(line)
        if m:
            items.append((m[1].upper(), int(m[2]), m[3]))
    return exit_code, items


def compare_output(expected_exit, expected_items, output, exit_code):
    """Return a list of mismatches, or an empty list when checker output matches expectations."""
    problems = []
    if expected_exit is None:
        problems.append('sample has no "# expect-exit" line')
    elif exit_code != expected_exit:
        problems.append(f"exit code {exit_code}, expected {expected_exit}")

    actual = []
    for line in output.splitlines():
        m = REPORTED.fullmatch(line)
        if m:
            actual.append((m[1], int(m[2]), m[3]))

    for kind, line, text in expected_items:
        hit = next((a for a in actual if a[0] == kind and a[1] == line and text in a[2]), None)
        if hit is None:
            problems.append(f"missing {kind} line {line}: {text}")
            continue
        actual.remove(hit)
    problems += [f"unexpected {kind} line {line}: {text}" for kind, line, text in actual]
    return problems


def mixed_line_endings(data: bytes) -> bytes:
    """Return data with CRLF on alternating lines and LF on the rest, byte for byte otherwise.

    Splits on either LF or CRLF because a Windows checkout with core.autocrlf may already use CRLF.
    """
    lines = re.split(rb"\r?\n", data)
    out = bytearray()
    for i, line in enumerate(lines):
        out += line
        if i < len(lines) - 1:
            out += b"\r\n" if i % 2 == 0 else b"\n"
    return bytes(out)


def run_checker(path):
    """Run xse_format.main on path and return (exit_code, stdout)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = xf.main(["--log-path", str(path)])
    return code, out.getvalue()


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, data: bytes):
        p = self.dir / name
        p.write_bytes(data)
        return p


class CheckSampleTests(TempDirTest):
    def test_samples_found(self):
        self.assertTrue(SAMPLES, "no check-*.txt samples next to this test")

    def test_samples(self):
        for sample in SAMPLES:
            expected_exit, items = read_expectations(sample)
            data = sample.read_bytes()
            runs = (("LF", self.write("lf-" + sample.name, data.replace(b"\r\n", b"\n"))),
                    ("mixed", self.write("mixed-" + sample.name, mixed_line_endings(data))))
            for run, path in runs:
                with self.subTest(sample=sample.name, endings=run):
                    code, output = run_checker(path)
                    self.assertEqual(compare_output(expected_exit, items, output, code), [], output)


class HarnessTests(unittest.TestCase):
    def test_mixed_line_endings(self):
        self.assertEqual(mixed_line_endings(b"a\nb\r\nc\nd"), b"a\r\nb\nc\r\nd")

    def test_compare_reports_missing_and_unexpected(self):
        output = "  ERROR line 3: X: unknown field 'a'\n  NOTE line 4: hello\n"
        self.assertEqual(compare_output(1, [("ERROR", 3, "unknown field"), ("NOTE", 4, "hello")], output, 1), [])
        self.assertEqual(compare_output(0, [("ERROR", 5, "gone")], output, 1), [
            "exit code 1, expected 0",
            "missing ERROR line 5: gone",
            "unexpected ERROR line 3: X: unknown field 'a'",
            "unexpected NOTE line 4: hello",
        ])


class ParserTests(unittest.TestCase):
    def test_read_record_strict(self):
        rec = xf.read_record("INV|item=a|tier=1|tier=2|oops|=x|qty=a=b|")
        self.assertEqual(rec.record, "INV")
        self.assertEqual(rec.fields, {"item": "a", "tier": "1", "qty": "a=b"})
        self.assertEqual(rec.problems, ["duplicate field 'tier'", "malformed field 'oops' (expected key=value)",
                                        "malformed field '=x' (expected key=value)",
                                        "malformed field '' (expected key=value)"])

    def test_escape_problem(self):
        cases = {
            "caf\\u00E9 \\n \\\\ ok": None,
            "a\\u12G4": "invalid escape '\\u12G4'",
            "x\\": "invalid escape '\\'",
            "a=b": "unescaped '='",
            "caf\xe9": "raw non-ASCII or control character 0xE9",
            "\x7f": "raw non-ASCII or control character 0x7F",
        }
        for value, problem in cases.items():
            with self.subTest(value=value):
                self.assertEqual(xf.escape_problem(value), problem)

    def test_lone_cr_is_not_a_line_break(self):
        spec = xf.load_spec(xf.SPEC_PATH)
        out, total = xf.Checker(spec).run("XSE: XSE|NOPE\rXSE: XSE|NOPE\nXSE: XSE|NOPE\r\n")
        self.assertEqual(total, 3)
        self.assertIn("  ERROR line 1: unknown record type 'NOPE\rXSE: XSE'", out)
        self.assertIn("  ERROR line 2: unknown record type 'NOPE'", out)


class DocumentsFolderTests(unittest.TestCase):
    """Without --log-path, Windows asks the shell for the Documents folder."""

    def assert_hint(self):
        with mock.patch.object(xf.os, "name", "nt"):
            with self.assertRaisesRegex(xf.CheckError, "pass --log-path"):
                xf.default_log_path()

    def test_no_ctypes(self):
        with mock.patch.dict(sys.modules, {"ctypes": None}):   # import ctypes raises ImportError
            self.assert_hint()

    def test_shell_call_fails(self):
        broken = mock.MagicMock()
        broken.windll.shell32.SHGetFolderPathW.side_effect = OSError("blocked")
        with mock.patch.dict(sys.modules, {"ctypes": broken}):
            self.assert_hint()


class CommandLineTests(TempDirTest):
    def test_valid_log_exits_0(self):
        code, output = run_checker(HERE / "check-valid.txt")
        self.assertEqual(code, 0)
        self.assertTrue(output.splitlines()[-1].endswith(", 0 error(s)"), output)

    def test_skip_in_flight(self):
        valid = (HERE / "check-valid.txt").read_bytes()
        log = valid.replace(b"reason=not_in_strategy", b"reason=in_flight")
        self.assertNotEqual(log, valid)
        self.assertEqual(run_checker(self.write("Launch.log", log))[0], 0)

    def test_errors_exit_1(self):
        code, output = run_checker(HERE / "check-fields.txt")
        self.assertEqual(code, 1)
        self.assertTrue(output.splitlines()[-1].startswith("Summary: 1 export(s) checked"))

    def test_no_export(self):
        code, output = run_checker(self.write("Launch.log", b"Log: nothing here\n"))
        self.assertEqual(code, 0)
        self.assertIn("No XSE export found.", output)

    def test_bytes_read_as_latin1(self):
        # Both UTF-8 bytes and non-UTF-8 bytes decode as one character per byte.
        version = xf.load_spec(xf.SPEC_PATH).version.encode()
        log = (b"XSE: XSE|SKIP|trigger=console|reason=not_in_strategy|\xff\n"
               b"XSE: XSE|BEGIN|v=" + version + b"|seq=1|bad\xc3\xa9\n")
        code, output = run_checker(self.write("Launch.log", log))
        self.assertEqual(code, 1)
        self.assertIn("  ERROR line 1: SKIP: malformed field '\xff' (expected key=value)", output)
        self.assertIn("  ERROR line 2: BEGIN: malformed field 'bad\xc3\xa9' (expected key=value)", output)

    def test_missing_log_exits_1(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, output = run_checker(self.dir / "missing.log")
        self.assertEqual(code, 1)
        self.assertIn("Cannot read", err.getvalue())

    def test_long_numbers(self):
        # Test counts longer than int()'s default 4300-digit limit.
        # Leading zeros are allowed, a huge count is reported as a normal mismatch,
        # and blocks after it are still checked.
        valid = (HERE / "check-valid.txt").read_bytes()
        zeros = b"0" * 4301
        cases = {
            "padded": (b"count=" + zeros + b"2", b"lines=" + zeros + b"104", 0, []),
            "padded mismatch": (b"count=" + zeros + b"5", b"lines=104", 1,
                                ["  ERROR line 31: SECTION staff: count=5 but 2 counted record(s)"]),
            "huge": (b"count=2", b"lines=" + b"9" * 4301, 1,
                     ["  ERROR line 109: END lines=" + "9" * 4301 + " but the block has 104 XSE lines"]),
        }
        for name, (count, lines, expected_exit, errors) in cases.items():
            with self.subTest(name):
                data = valid.replace(b"name=staff|count=2", b"name=staff|" + count)
                data = data.replace(b"seq=1|lines=104", b"seq=1|" + lines)
                code, output = run_checker(self.write("Launch.log", data))
                self.assertEqual(code, expected_exit, output)
                self.assertIn(f"Block at line 112 (v{xf.load_spec(xf.SPEC_PATH).version}, seq=4, trigger=console): OK", output)
                self.assertIn(f"Summary: 2 export(s) checked, 0 of another format version (not checked), "
                              f"{len(errors)} error(s)", output)
                for error in errors:
                    self.assertTrue(any(line.startswith(error) for line in output.splitlines()), output)

    def test_script_entry_point(self):
        for sample, expected in (("check-valid.txt", 0), ("check-records.txt", 1)):
            with self.subTest(sample=sample):
                p = subprocess.run([sys.executable, str(TOOLS / "xse_format.py"), "--log-path", str(HERE / sample)],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(p.returncode, expected, p.stdout + p.stderr)
                self.assertTrue(p.stdout.startswith("Checking "), p.stdout)


if __name__ == "__main__":
    unittest.main()
