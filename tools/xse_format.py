#!/usr/bin/env python3
"""Check WOTCStrategyExport lines in Launch.log against the field spec in XseExportSpec.json.

Requires Python 3.9+ and uses only the standard library. What it checks:
  - BEGIN / END pairing by the spec's pairing field, and END line counts;
  - record types, field names, and required fields;
  - escaping: only \\uXXXX, \\n, and \\\\ are allowed, with no raw non-ASCII or '=' outside ENCTEST raw;
  - SECTION counts;
  - references between records, such as ids and room ids.

Lines from other mods are ignored.
The spec targets one format version, set in "version".
An export with a different version or no v field is an error, and its lines are not checked.

Usage:
  python xse_format.py                      # the game's Launch.log (Windows)
  python xse_format.py --log-path <file>    # any log, e.g. a Launch-backup-*.log
Exit code: 0 for no errors; 1 when errors are found, or when the log or spec cannot be read.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SPEC_PATH = Path(__file__).with_name("XseExportSpec.json")
LOG_SUBDIR = Path("my games") / "XCOM2 War of the Chosen" / "XComGame" / "Logs"

# Matches "[0035.89] XSE: XSE|RECORD|key=value|...". The engine can omit the timestamp.
XSE_LINE = re.compile(r"(?:\[[^\]]*\] )?XSE: XSE\|(.*)")
LINE_BREAK = re.compile(r"\r?\n")
HEX_ESCAPE = re.compile(r"\\u[0-9A-Fa-f]{4}")
NUMBER = re.compile(r"[0-9]+")
PRINTABLE = range(0x20, 0x7F)


class CheckError(Exception):
    """Raised when the check cannot run: no log path, or an unreadable log or spec."""


@dataclass
class FieldSet:
    required: list
    allowed: set


@dataclass
class Variants:
    """Field sets that depend on one selector field's value, such as SKIP by reason.

    Each case adds its fields to the record's base fields.
    The "" case applies when the selector field is absent.
    """
    field: str
    cases: dict      # selector value -> FieldSet
    allowed: set     # fields from all cases, used when a value has no case


@dataclass
class RecordDef:
    scope: str
    fields: FieldSet
    raw: set
    variants: Variants | None


@dataclass
class Ref:
    key: str         # "S_ITEM.id"
    record: str
    field: str
    targets: list    # [(record, field, key)]
    is_list: bool
    allow: set


@dataclass
class Spec:
    version: str
    pair_field: str
    records: dict
    sections: dict
    refs: list


def _split_target(target):
    record, field_name = target.split(".")[:2]
    return record, field_name, target


def _variants(raw, base_required, base_fields):
    if raw is None:
        return None
    cases = {}
    all_fields = list(base_fields)
    for value, c in raw["cases"].items():
        case_fields = c.get("required", []) + c.get("optional", [])
        cases[value] = FieldSet(base_required + c.get("required", []), set(base_fields + case_fields))
        all_fields += case_fields
    return Variants(raw["field"], cases, set(all_fields))


def load_spec(path: Path) -> Spec:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise CheckError(f"Cannot read {path}: {e}")

    records = {}
    for name, r in raw["records"].items():
        required = list(r.get("required", []))
        fields = required + r.get("optional", [])
        records[name] = RecordDef(r["scope"], FieldSet(required, set(fields)), set(r.get("raw", [])),
                                  _variants(r.get("variants"), required, fields))

    refs = []
    for ref in raw["refs"]:
        record, field_name, key = _split_target(ref["from"])
        refs.append(Ref(key, record, field_name, [_split_target(t) for t in ref["to"]],
                        bool(ref.get("list")), {str(a) for a in ref.get("allow", [])}))

    return Spec(str(raw["version"]), raw["pairField"], records, dict(raw["sections"]), refs)


@dataclass
class XseRecord:
    record: str
    fields: dict
    problems: list


def read_record(payload: str) -> XseRecord:
    """Parse a record payload strictly into an XseRecord.

    Each part after the record name must be key=value with a non-empty, unique key.
    Malformed parts and duplicate keys are stored in problems.
    """
    record, *parts = payload.split("|")
    fields = {}
    problems = []
    for part in parts:
        eq = part.find("=")
        if eq <= 0:
            problems.append(f"malformed field '{part}' (expected key=value)")
            continue
        key = part[:eq]
        if key in fields:
            problems.append(f"duplicate field '{key}'")
            continue
        fields[key] = part[eq + 1:]
    return XseRecord(record, fields, problems)


def escape_problem(value: str) -> str | None:
    """Return None if value is escaped correctly, or a short description of the first error."""
    i = 0
    while i < len(value):
        c = value[i]
        if c == "\\":
            rest = value[i:]
            if HEX_ESCAPE.match(rest):
                i += 6
                continue
            if rest.startswith("\\n") or rest.startswith("\\\\"):
                i += 2
                continue
            return f"invalid escape '{rest[:6]}'"
        if ord(c) not in PRINTABLE:
            return f"raw non-ASCII or control character 0x{ord(c):02X}"
        if c == "=":
            return "unescaped '='"
        i += 1
    return None


@dataclass
class Entry:
    line: int
    rec: XseRecord


@dataclass
class Block:
    line: int
    version: str | None
    trigger: str | None
    pair_value: str | None
    other_version: bool = False
    xse_lines: int = 1
    records: list = field(default_factory=list)   # [Entry]
    errors: list = field(default_factory=list)    # [(line, message)]


class Checker:
    def __init__(self, spec: Spec):
        self.spec = spec

    def check_record(self, rec, scope, line, errors):
        name = rec.record
        for problem in rec.problems:
            errors.append((line, f"{name}: {problem}"))

        d = self.spec.records.get(name)
        if d is None:
            errors.append((line, f"unknown record type '{name}'"))
            return
        if d.scope != scope:
            where = "inside" if scope == "block" else "outside"
            errors.append((line, f"{name} is not allowed {where} an export block"))

        allowed, required = d.fields.allowed, d.fields.required
        if d.variants is not None:
            selector = rec.fields.get(d.variants.field)
            case = d.variants.cases.get("" if selector is None else selector)
            if case is not None:
                allowed, required = case.allowed, case.required
            else:
                if selector is not None:
                    errors.append((line, f"{name}: unknown {d.variants.field} '{selector}'"))
                allowed = d.variants.allowed

        for key, value in rec.fields.items():
            if key not in allowed:
                errors.append((line, f"{name}: unknown field '{key}'"))
                continue
            if key in d.raw:
                continue
            problem = escape_problem(value)
            if problem:
                errors.append((line, f"{name}: field '{key}': {problem}"))

        missing = [k for k in required if k not in rec.fields]
        if missing:
            errors.append((line, f"{name}: missing required field(s): {', '.join(missing)}"))

    def check_section_counts(self, block):
        current = None
        for entry in block.records:
            name = entry.rec.record
            if name in ("SECTION", "END"):
                if current is not None and str(current["tally"]) != current["count"]:
                    block.errors.append((current["line"], "SECTION {}: count={} but {} counted record(s) ({})".format(
                        current["name"], current["count"], current["tally"], ", ".join(current["counted"]))))
                current = None
                if name == "END":
                    break
                current = self.open_section(block, entry)
                continue
            if current is not None and name in current["counted"]:
                current["tally"] += 1

    def open_section(self, block, entry):
        """Return a count-tracking dict for one SECTION line, or None if its count cannot be checked."""
        section = entry.rec.fields.get("name")
        count = entry.rec.fields.get("count")
        if section is None or count is None:
            return None
        if section not in self.spec.sections:
            block.errors.append((entry.line, f"SECTION: unknown section '{section}'"))
            return None
        if not NUMBER.fullmatch(count):
            block.errors.append((entry.line, f"SECTION {section}: count '{count}' is not a number"))
            return None
        return {"name": section, "line": entry.line, "count": strip_zeros(count), "tally": 0,
                "counted": self.spec.sections[section]}

    def check_references(self, block):
        index = {}
        for ref in self.spec.refs:
            for target in ref.targets:
                index.setdefault(target[2], (target, set()))
        for entry in block.records:
            for (record, field_name, _), values in index.values():
                if entry.rec.record != record:
                    continue
                value = entry.rec.fields.get(field_name)
                if value is not None:
                    values.add(value)

        for ref in self.spec.refs:
            target_text = " or ".join(t[2] for t in ref.targets)
            for entry in block.records:
                if entry.rec.record != ref.record:
                    continue
                value = entry.rec.fields.get(ref.field)
                if value is None:
                    continue
                values = [v for v in value.split(",") if v != ""] if ref.is_list else [value]
                for v in values:
                    if v in ref.allow:
                        continue
                    if not any(v in index[t[2]][1] for t in ref.targets):
                        block.errors.append((entry.line, f"{ref.key}={v} matches no {target_text}"))

    def check_block(self, block, end_rec, end_line):
        """Run whole-block checks: END fields, SECTION counts, and record references."""
        pair = self.spec.pair_field
        end_value = end_rec.fields.get(pair)
        if end_value is not None and block.pair_value is not None and end_value != block.pair_value:
            block.errors.append((end_line, f"END {pair}={end_value} does not match BEGIN {pair}={block.pair_value}"))

        lines = end_rec.fields.get("lines")
        if lines is not None:
            if not NUMBER.fullmatch(lines):
                block.errors.append((end_line, f"END lines '{lines}' is not a number"))
            elif strip_zeros(lines) != str(block.xse_lines):
                block.errors.append((end_line, f"END lines={lines} but the block has {block.xse_lines} XSE lines"))

        self.check_section_counts(block)
        self.check_references(block)

    def new_block(self, begin, line):
        f = begin.fields
        block = Block(line, f.get("v"), f.get("trigger"), f.get(self.spec.pair_field))
        if block.version != self.spec.version:
            block.other_version = True
            label = "export without v" if block.version is None else f"v{block.version} export"
            block.errors.append((line, f"{label}: this checker reads only format v{self.spec.version} "
                                       "(the mod in the game and the tools do not match); the export is not checked"))
        return block

    def block_report(self, block):
        def s(v):
            return "" if v is None else v
        desc = f"v{s(block.version)}, {self.spec.pair_field}={s(block.pair_value)}, trigger={s(block.trigger)}"
        if not block.errors:
            return [f"Block at line {block.line} ({desc}): OK"]
        return ([f"Block at line {block.line} ({desc}): {len(block.errors)} error(s)"]
                + error_lines(block.errors))

    def run(self, text):
        """Check all XSE lines in text and return (report_lines, error_count)."""
        xse = []
        for i, line in enumerate(LINE_BREAK.split(text)):
            m = XSE_LINE.fullmatch(line)
            if m:
                xse.append(Entry(i + 1, read_record(m[1])))

        out = []
        outside_errors = []
        total = checked = other = 0
        cur = None

        def report(block):
            nonlocal total
            out.extend(self.block_report(block))
            total += len(block.errors)

        for x in xse:
            rec, line = x.rec, x.line

            if rec.record == "BEGIN":
                if cur is not None and not cur.other_version:
                    cur.errors.append((cur.line, f"BEGIN without END (next BEGIN at line {line})"))
                    report(cur)

                cur = self.new_block(rec, line)
                if cur.other_version:
                    report(cur)
                    other += 1
                    continue
                checked += 1
                self.check_record(rec, "block", line, cur.errors)
                cur.records.append(x)
                continue

            if cur is None:
                if rec.record == "END":
                    outside_errors.append((line, "END without BEGIN"))
                    continue
                self.check_record(rec, "outside", line, outside_errors)
                continue

            if cur.other_version:
                if rec.record == "END":
                    cur = None
                continue

            cur.xse_lines += 1
            self.check_record(rec, "block", line, cur.errors)
            cur.records.append(x)
            if rec.record == "END":
                self.check_block(cur, rec, line)
                report(cur)
                cur = None

        if cur is not None and not cur.other_version:
            cur.errors.append((cur.line, "BEGIN without END (end of file)"))
            report(cur)

        if outside_errors:
            out.append(f"Outside export blocks: {len(outside_errors)} error(s)")
            out.extend(error_lines(outside_errors))
            total += len(outside_errors)

        if checked == 0 and other == 0:
            out.append("No XSE export found.")
        out.append(f"Summary: {checked} export(s) checked, {other} of another format version (not checked), "
                   f"{total} error(s)")
        return out, total


def strip_zeros(digits):
    """Return digits without leading zeros so counts can be compared as text.

    Avoids int(), which rejects strings longer than 4300 digits by default.
    """
    return digits.lstrip("0") or "0"


def error_lines(errors):
    return [f"  ERROR line {line}: {message}" for line, message in sorted(errors, key=lambda e: e[0])]


def default_log_path() -> Path:
    # The game writes under the user's Documents folder, even when redirected such as to OneDrive.
    if os.name == "nt":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            found = ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0  # CSIDL_PERSONAL
        except (ImportError, AttributeError, OSError):  # no ctypes or blocked call; fall through to the hint error
            found = False
        if found:
            return Path(buf.value) / LOG_SUBDIR / "Launch.log"
    raise CheckError("No default Launch.log location on this system: pass --log-path.")


def read_log(path: Path) -> str:
    # Decode as Latin-1 so every byte maps 1:1 to a character.
    # That way any byte above 0x7E shows up as non-ASCII, regardless of the log's encoding.
    # On Windows, Python opens files with shared access, so a Launch.log the game keeps open can still be read.
    try:
        return path.read_bytes().decode("latin-1")
    except OSError as e:
        raise CheckError(f"Cannot read {path}: {e}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Check the WOTCStrategyExport lines of a Launch.log "
                                            "against XseExportSpec.json.")
    p.add_argument("--log-path", help="Path to Launch.log or Launch-backup-*.log. Defaults to the game's Launch.log.")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        log_path = (Path(a.log_path) if a.log_path else default_log_path()).resolve()
        text = read_log(log_path)
        spec = load_spec(SPEC_PATH)
    except CheckError as e:
        print(e, file=sys.stderr)
        return 1

    print(f"Checking {log_path}")
    print(f"Spec: {SPEC_PATH} (format v{spec.version})")
    out, total = Checker(spec).run(text)
    print("\n".join(out))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
