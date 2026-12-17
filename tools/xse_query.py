#!/usr/bin/env python3
"""Read and query WOTCStrategyExport exports in Launch.log. Python 3.9+, standard library only.

Usage:
  python xse_query.py read [--all] [--raw]   latest complete export, decoded (with --visibility all:
                                             the same as Read-XseExport.ps1)
  python xse_query.py status                 which export is latest, and what the log says after it
  python xse_query.py get SECTION... [--full]
                                             sections of the latest export ("all" = every section)
  python xse_query.py soldier ID|NAME|squad  one soldier (or the squad) with sub-records merged

read, get and soldier take --visibility: player (default: only what the player can know in the
game), all, or spoiler (only what the player cannot know, with the id fields that place it).
Every command takes --log-path PATH (a Launch.log, a Launch-backup-*.log, or the Logs folder).
Without it: $XSE_LOG_DIR/Launch.log, else (Windows) <Documents>/my games/XCOM2 War of the
Chosen/XComGame/Logs/Launch.log. When a Launch.log has no complete export (the game was
restarted), the newest Launch-backup-*.log next to it that has one is read instead, after a
"# ..." line naming it. The output of get / soldier is described in FORMAT.md, "查询工具".
"""
from __future__ import annotations

import argparse
import codecs
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

SPEC_PATH = Path(__file__).with_name("XseExportSpec.json")
LOG_SUBDIR = Path("my games") / "XCOM2 War of the Chosen" / "XComGame" / "Logs"

# Omitted unless full: long text fields, infinite (base) inventory items, completed research.
OMIT_FIELDS = ("summary", "desc")
OMIT_RECORDS = ("R_DONE",)
VISIBILITY = ("player", "all", "spoiler")


class XseError(Exception):
    """A problem to report to the caller as text (missing log, no export, bad argument)."""


# ---------------------------------------------------------------------------- decoding

def decode(s: str) -> str:
    """Undo the exporter's escapes: \\uXXXX, \\n and \\\\. Same rules as Read-XseExport.ps1."""
    if "\\" not in s:
        return s
    out: List[str] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            nx = s[i + 1]
            if nx == "u" and i + 5 < n:
                try:
                    out.append(chr(int(s[i + 2:i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
            elif nx == "n":
                out.append("\n")
                i += 2
                continue
            elif nx == "\\":
                out.append("\\")
                i += 2
                continue
        out.append(c)
        i += 1
    text = "".join(out)
    # UnrealScript strings are UTF-16: join surrogate pairs that were escaped separately.
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return text


def _escape_for_line(s: str) -> str:
    """Keep a decoded value on one line and inside its field: re-escape \\, | and control characters."""
    if not any(ch in s for ch in "\\|") and all(ord(ch) >= 32 for ch in s):
        return s
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "|" or ord(ch) < 32:
            out.append("\\u%04X" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)


def query_value(raw: str) -> str:
    """A field value as get / soldier print it: decoded, except \\, |, newline and control characters."""
    return _escape_for_line(decode(raw))


# ---------------------------------------------------------------------------- log files

def _documents_dir() -> Optional[Path]:
    if os.name != "nt":
        return None
    try:  # the real Documents folder, also when it is redirected (OneDrive)
        import ctypes
        import uuid

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                        ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

        u = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")  # FOLDERID_Documents
        g = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        p = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
            try:
                return Path(p.value)
            finally:
                ctypes.windll.ole32.CoTaskMemFree(p)
    except Exception:
        pass
    profile = os.environ.get("USERPROFILE")
    return Path(profile) / "Documents" if profile else None


def default_log_path() -> Path:
    env = os.environ.get("XSE_LOG_DIR")
    if env:
        return Path(env) / "Launch.log"
    docs = _documents_dir()
    if docs is None:
        raise XseError("No log path: pass --log-path, or set XSE_LOG_DIR to the game's Logs folder "
                       "(Documents/my games/XCOM2 War of the Chosen/XComGame/Logs).")
    return docs / LOG_SUBDIR / "Launch.log"


def resolve_log_path(log_path: Optional[str]) -> Path:
    if not log_path:
        return default_log_path()
    p = Path(log_path)
    return p / "Launch.log" if p.is_dir() else p


def _read_text(path: Path) -> str:
    # Python opens files with shared read/write access on Windows, so the running game is not disturbed.
    data = path.read_bytes()
    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8", "replace")
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8", "replace")


@dataclass
class LogScan:
    """The XSE lines of one log file."""
    path: Path
    blocks: List[List[str]] = field(default_factory=list)  # complete BEGIN..END blocks, line bodies
    after: List[str] = field(default_factory=list)          # SKIP / PHASE lines after the last complete block
    open_block: bool = False                                # a BEGIN without END after the last block


def scan_log(path: Path) -> LogScan:
    scan = LogScan(path)
    if not path.is_file():
        return scan
    cur: Optional[List[str]] = None
    for line in re.split(r"\r?\n", _read_text(path)):
        idx = line.find("XSE|")
        if idx < 0:
            continue
        body = line[idx + 4:]
        if body.startswith("BEGIN|"):
            cur = []
        # SKIP and PHASE are always written outside blocks. Keep them even after a BEGIN whose
        # END never came (an export aborted halfway), so status still sees them.
        if body.startswith(("SKIP|", "PHASE|")):
            scan.after.append(body)
        if cur is not None:
            cur.append(body)
            if body.startswith("END|"):
                scan.blocks.append(cur)
                scan.after = []
                cur = None
    scan.open_block = cur is not None
    return scan


@dataclass
class Source:
    """Where the latest export was found."""
    requested: Path
    scan: LogScan
    note: Optional[str] = None              # the "# ..." line when a backup is read
    current_scan: Optional[LogScan] = None  # the Launch.log that had no export, when a backup is read

    @property
    def from_backup(self) -> bool:
        return self.note is not None


def locate(log_path: Optional[str] = None) -> Source:
    """Find the log with the latest complete export, falling back to backups like Read-XseExport.ps1."""
    path = resolve_log_path(log_path)
    scan = scan_log(path)
    if scan.blocks:
        return Source(path, scan)
    is_launch_log = path.name.lower() == "launch.log"
    if is_launch_log:
        backups = sorted(path.parent.glob("Launch-backup-*.log"), key=lambda b: b.name, reverse=True)
        for b in backups:
            bscan = scan_log(b)
            if bscan.blocks:
                when = datetime.fromtimestamp(b.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                note = ("# Launch.log has no complete export. Reading an earlier game process's log: "
                        f"{b.name} (last written {when})")
                return Source(path, bscan, note, scan)
    shown = log_path if log_path and not Path(log_path).is_dir() else str(path)  # as the caller wrote it
    where = f"{shown} or the Launch-backup-*.log files next to it" if is_launch_log else shown
    if not path.exists():
        where += " (the file does not exist)"
    raise XseError(f"No complete XSE export found in {where}")


# ---------------------------------------------------------------------------- records

@dataclass
class Record:
    type: str
    fields: List[Tuple[str, Optional[str]]]  # raw (escaped) values; None for a part without "="
    body: str
    rendered: Optional[str] = None           # set for records the query layer builds itself

    def get(self, key: str) -> Optional[str]:
        for k, v in self.fields:
            if k == key:
                return v
        return None

    def value(self, key: str) -> str:
        v = self.get(key)
        return "" if v is None else decode(v)

    def render(self, drop: Sequence[str] = ()) -> str:
        if self.rendered is not None:
            return self.rendered
        parts = [self.type]
        for k, v in self.fields:
            if k in drop:
                continue
            parts.append(k if v is None else f"{k}={query_value(v)}")
        return "|".join(parts)


def parse_record(body: str) -> Record:
    parts = body.split("|")
    fields: List[Tuple[str, Optional[str]]] = []
    for p in parts[1:]:
        k, sep, v = p.partition("=")
        fields.append((k, v if sep else None))
    return Record(parts[0], fields, body)


def load_spec(version: Optional[str]) -> Tuple[dict, Optional[str]]:
    """The spec for this format version; the newest one (with a note) when there is none."""
    try:
        versions = json.loads(SPEC_PATH.read_text(encoding="utf-8"))["versions"]
    except (OSError, ValueError, KeyError) as e:
        raise XseError(f"Cannot read {SPEC_PATH.name}: {e}")
    if version in versions:
        return versions[version], None
    newest = max(versions, key=int)
    return versions[newest], f"# note: no rules for format v={version}; using the v={newest} rules"


@dataclass
class Section:
    name: str
    header: Record              # the SECTION record
    records: List[Record]


@dataclass
class Export:
    begin: Record
    head: List[Record]          # records before the first SECTION (BEGIN, CAMPAIGN, ENCTEST)
    sections: Dict[str, Section]
    end: Optional[Record]
    spec: dict
    spec_note: Optional[str]

    @property
    def version(self) -> str:
        return self.begin.value("v")


def parse_export(lines: List[str]) -> Export:
    records = [parse_record(b) for b in lines]
    begin = records[0]
    spec, note = load_spec(begin.value("v"))
    head: List[Record] = []
    sections: Dict[str, Section] = {}
    cur: Optional[Section] = None
    end = None
    for r in records:
        if r.type == "SECTION":
            cur = Section(r.value("name"), r, [])
            sections[cur.name] = cur
        elif r.type == "END":
            end = r
        elif cur is None:
            head.append(r)
        else:
            cur.records.append(r)
    return Export(begin, head, sections, end, spec, note)


def _child_rules(spec: dict) -> Dict[str, Tuple[str, str, str]]:
    """Sub-record type -> (its key field, parent type, parent key field), from the spec's refs.

    A sub-record is a record not counted in any section whose ref points to exactly one counted
    record type (S_ITEM.id -> SOLDIER.id, R_STAFF.room_id -> ROOM.room_id, ...). At run time the
    parent must also be in the same section.
    """
    counted = {t for recs in spec.get("sections", {}).values() for t in recs}
    rules: Dict[str, Tuple[str, str, str]] = {}
    for ref in spec.get("refs", []):
        src_type, src_field = ref["from"].split(".", 1)
        targets = ref["to"]
        if ref.get("list") or len(targets) != 1 or src_type in counted or src_type in rules:
            continue
        dst_type, dst_field = targets[0].split(".", 1)
        if dst_type in counted:
            rules[src_type] = (src_field, dst_type, dst_field)
    return rules


def group_section(section: Section, rules: Dict[str, Tuple[str, str, str]]) -> List[Tuple[Record, List[Record]]]:
    """Records in their original order, each main record followed by its sub-records.

    A sub-record whose parent is not in the section stays where it is.
    """
    recs = section.records
    parent_keys = {(dst_type, dst_field) for (_, dst_type, dst_field) in rules.values()}
    parent_at: Dict[Tuple[str, str, Optional[str]], int] = {}
    for i, r in enumerate(recs):
        for dst_type, dst_field in parent_keys:
            if r.type == dst_type:
                parent_at.setdefault((dst_type, dst_field, r.get(dst_field)), i)
    children: Dict[int, List[Record]] = {}
    is_child = set()
    for i, r in enumerate(recs):
        rule = rules.get(r.type)
        if rule is None:
            continue
        src_field, dst_type, dst_field = rule
        j = parent_at.get((dst_type, dst_field, r.get(src_field)))
        if j is not None:
            children.setdefault(j, []).append(r)
            is_child.add(i)
    return [(r, children.get(i, [])) for i, r in enumerate(recs) if i not in is_child]


def _key_fields(spec: dict, rtype: str) -> set:
    """Fields of this record type that refs use to link records (id, room_id, ...)."""
    ends = [e for ref in spec.get("refs", []) for e in [ref["from"], *ref["to"]]]
    return {e.split(".", 1)[1] for e in ends if e.split(".", 1)[0] == rtype}


def visible_drop(spec: dict, r: Record, visibility: str) -> Optional[Tuple[str, ...]]:
    """The fields of r to leave out for this visibility, or None to leave the whole record out.

    The spec marks spoilers (what the player cannot know in the game) per field ("spoiler") or
    per record type ("spoilerRecord"). "spoiler" keeps only spoilers plus the key and template
    (*_t) fields that say what they belong to.
    """
    rule = spec.get("records", {}).get(r.type, {})
    if visibility == "all":
        return ()
    if rule.get("spoilerRecord"):
        return None if visibility == "player" else ()
    spoiler = set(rule.get("spoiler", ()))
    present = tuple(k for k, _ in r.fields if k in spoiler)
    if visibility == "player":
        return present
    if not present:
        return None
    keep = spoiler | _key_fields(spec, r.type)
    return tuple(k for k, _ in r.fields if k not in keep and not k.endswith("_t"))


# ---------------------------------------------------------------------------- shared output parts

def _source_lines(src: Source) -> List[str]:
    return [src.note] if src.note else []


def _export_line(ex: Export) -> str:
    keys = ("v", "seq", "export", "load", "date", "screen", "trigger")
    parts = [f"{k}={ex.begin.value(k)}" for k in keys if ex.begin.get(k) is not None]
    return "# export " + " ".join(parts)


class _Omitted:
    def __init__(self) -> None:
        self.counts: Dict[str, int] = {}

    def add(self, what: str, n: int = 1) -> None:
        self.counts[what] = self.counts.get(what, 0) + n

    def line(self, how: str) -> Optional[str]:
        if not self.counts:
            return None
        parts = ", ".join(f"{k}×{v}" for k, v in self.counts.items())
        return f"# omitted: {parts} ({how} to include)"


def _marked_lines(ex: Export, shown: List[Tuple[Record, Sequence[str]]]) -> List[str]:
    """Footers naming the spoilers and the other uiHidden fields that appear in this output."""
    recs = ex.spec.get("records", {})
    spoilers: List[str] = []
    hidden: List[str] = []
    for r, drop in shown:
        rule = recs.get(r.type, {})
        if rule.get("spoilerRecord"):
            if r.type not in spoilers:
                spoilers.append(r.type)
            continue
        for k, _ in r.fields:
            dest = spoilers if k in rule.get("spoiler", ()) else hidden if k in rule.get("uiHidden", ()) else None
            name = f"{r.type}.{k}"
            if dest is not None and k not in drop and name not in dest:
                dest.append(name)
    out = []
    if spoilers:
        out.append("# spoilers (the player cannot know these in the game): " + ", ".join(spoilers))
    if hidden:
        out.append("# not shown in the game UI (may differ from the screen; see FORMAT.md): " + ", ".join(hidden))
    return out


# ---------------------------------------------------------------------------- commands

def read_text(all_exports: bool = False, raw: bool = False, log_path: Optional[str] = None,
              visibility: str = "player") -> str:
    """The latest (or every) complete export, decoded. With visibility "all" this is the output
    of Read-XseExport.ps1; otherwise records and fields are left out as in get."""
    src = locate(log_path)
    out: List[str] = []
    if src.note:
        out += [src.note, ""]
    blocks = src.scan.blocks if all_exports else src.scan.blocks[-1:]
    for block in blocks:
        spec = load_spec(parse_record(block[0]).value("v"))[0]
        for line in block:
            r = parse_record(line)
            drop = () if r.type in ("BEGIN", "SECTION", "END") else visible_drop(spec, r, visibility)
            if drop is None:
                continue
            if drop:
                line = "|".join([r.type] + [k if v is None else f"{k}={v}" for k, v in r.fields if k not in drop])
            out.append(line if raw else decode(line))
        out.append("")
    return "\n".join(out) + "\n"


_AFTER_HINTS = {
    "unchanged": "the game state's history had not changed at that moment",
    "not_on_trigger_screen": "the player was on a screen that does not export; things may have changed since",
    "not_in_strategy": "the game was not in the strategy layer",
}


def status_text(log_path: Optional[str] = None) -> str:
    src = locate(log_path)
    ex = parse_export(src.scan.blocks[-1])
    b = ex.begin
    out = _source_lines(src)
    out.append(f"source={src.scan.path.name} old_process={1 if src.from_backup else 0}")
    keys = ("v", "seq", "export", "load", "load_kind", "date", "screen", "trigger", "rewind", "history")
    out.append("export: " + " ".join(f"{k}={b.value(k)}" for k in keys if b.get(k) is not None))
    campaign = next((r for r in ex.head if r.type == "CAMPAIGN"), None)
    if campaign is not None:
        out.append(f"campaign={query_value(campaign.get('campaign') or '')}")
    # Lines logged after the export: the current Launch.log comes after a backup's export.
    after = list(src.scan.after)
    if src.current_scan is not None:
        after += src.current_scan.after
    if after:
        last = parse_record(after[-1])
        out.append("after_export: " + last.render())
        if last.type == "PHASE":
            out.append("# the game entered the tactical layer after this export: the export is out of date")
        else:
            hint = _AFTER_HINTS.get(last.value("reason"))
            if hint:
                out.append(f"# {hint}")
    else:
        out.append("after_export: none")
        out.append("# nothing was logged after this export; this does not mean the game state is unchanged")
    if src.scan.open_block or (src.current_scan is not None and src.current_scan.open_block):
        out.append("# an export has started but not finished; ask again in a moment")
    return "\n".join(out) + "\n"


def get_text(sections: Sequence[str], full: bool = False, log_path: Optional[str] = None,
             full_hint: str = "--full", visibility: str = "player") -> str:
    src = locate(log_path)
    ex = parse_export(src.scan.blocks[-1])
    known = list(ex.spec.get("sections", {}))
    wanted: List[str] = []
    for s in sections:
        for name in (known if s == "all" else [s]):
            if name not in wanted:
                wanted.append(name)
    out = _source_lines(src) + [_export_line(ex)]
    if ex.spec_note:
        out.append(ex.spec_note)
    if not wanted:
        out.append("# no section asked for; sections: " + ", ".join(known))
        return "\n".join(out) + "\n"
    rules = _child_rules(ex.spec)
    omitted = _Omitted()
    shown: List[Tuple[Record, Sequence[str]]] = []
    full = full or visibility == "spoiler"   # spoilers are few: show them whole

    def emit(r: Record) -> bool:
        drop = visible_drop(ex.spec, r, visibility)
        if drop is None:
            return False
        if not full:
            for f in OMIT_FIELDS:
                if r.get(f) is not None and f not in drop:
                    omitted.add(f)
            drop += OMIT_FIELDS
        out.append(r.render(drop))
        shown.append((r, drop))
        return True

    for name in wanted:
        if name not in known and name not in ex.sections:
            out.append(f"# unknown section '{name}'; sections: " + ", ".join(known))
            continue
        sec = ex.sections.get(name)
        if sec is None:
            out.append(f"# section '{name}' is not in this export")
            continue
        out.append(sec.header.render())
        n = 0
        for main, kids in group_section(sec, rules):
            if not full and main.type in OMIT_RECORDS:
                omitted.add(main.type, 1 + len(kids))
                continue
            if not full and main.type == "INV" and main.get("infinite") == "1":
                omitted.add("INV infinite=1")
                continue
            n += emit(main)
            for k in (merge_abilities(main, kids) if main.type == "SOLDIER" else kids):
                n += emit(k)
        if not sec.records:
            status = sec.header.value("status")
            out.append(f"# section '{name}' is empty" + (f" (status={status})" if status else ""))
        elif n == 0:
            out.append(f"# no spoilers in section '{name}'" if visibility == "spoiler"
                       else f"# every record of section '{name}' was omitted")
    line = omitted.line(full_hint)
    out += ([line] if line else []) + _marked_lines(ex, shown)
    return "\n".join(out) + "\n"


def _list_value(values: List[str]) -> str:
    # Lists are comma separated; a comma inside a name is escaped so the two lists stay aligned.
    return ",".join(v.replace(",", "\\u002C") for v in values)


def merge_abilities(main: Record, kids: List[Record]) -> List[Record]:
    """A soldier's sub-records with every S_ABIL merged into one S_ABILS, placed first."""
    abils = [k for k in kids if k.type == "S_ABIL"]
    rest = [k for k in kids if k.type != "S_ABIL"]
    if not abils:
        return rest
    names = _list_value([query_value(a.get("abil") or "") for a in abils])
    temps = _list_value([a.value("abil_t") for a in abils])
    line = f"S_ABILS|id={main.value('id')}|abil={names}|abil_t={temps}"
    # The values are already in output form, so the line is kept as it is.
    merged = Record("S_ABILS", [("id", main.get("id")), ("abil", None), ("abil_t", None)], line, line)
    return [merged] + rest


def soldier_text(who: str, log_path: Optional[str] = None, visibility: str = "player") -> str:
    src = locate(log_path)
    ex = parse_export(src.scan.blocks[-1])
    out = _source_lines(src) + [_export_line(ex)]
    if ex.spec_note:
        out.append(ex.spec_note)
    sec = ex.sections.get("soldiers")
    if sec is None:
        out.append("# section 'soldiers' is not in this export")
        return "\n".join(out) + "\n"
    groups = [(m, k) for m, k in group_section(sec, _child_rules(ex.spec)) if m.type == "SOLDIER"]
    key = who.strip()
    if key.lower() == "squad":
        chosen = [(m, k) for m, k in groups if m.get("in_squad") == "1"]
        if ex.begin.value("screen") != "UISquadSelect":
            out.append("# not on the squad select screen: in_squad=1 means the soldiers of the last squad "
                       "who can still go on missions (FORMAT.md, SOLDIER in_squad)")
        if not chosen:
            out.append("# no soldier has in_squad=1")
    else:
        chosen = [(m, k) for m, k in groups if key and m.get("id") == key]
        if not chosen and key:  # an empty key would match every soldier without a nickname
            chosen = [(m, k) for m, k in groups if key in (m.value("name"), m.value("nick"))]
        if not chosen:
            out.append(f"# no soldier with id or name '{key}'")
    shown: List[Tuple[Record, Sequence[str]]] = []
    for main, kids in chosen:
        for r in [main] + merge_abilities(main, kids):
            drop = visible_drop(ex.spec, r, visibility)
            if drop is not None:
                out.append(r.render(drop))
                shown.append((r, drop))
    if chosen and not shown:
        out.append("# no spoilers for this soldier")
    out += _marked_lines(ex, shown)
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------- command line

def main(argv: Optional[Sequence[str]] = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--log-path", help="a Launch.log, a Launch-backup-*.log, or the Logs folder")
    vis = argparse.ArgumentParser(add_help=False)
    vis.add_argument("--visibility", choices=VISIBILITY, default="player",
                     help="player (default): what the player can know; all; spoiler: only what the player cannot know")
    p = argparse.ArgumentParser(description="Read WOTCStrategyExport exports from Launch.log.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read", parents=[common, vis], help="latest complete export, decoded")
    r.add_argument("--all", action="store_true", help="every export in the log")
    r.add_argument("--raw", action="store_true", help="do not decode \\uXXXX escapes")
    sub.add_parser("status", parents=[common], help="which export is latest and what came after it")
    g = sub.add_parser("get", parents=[common, vis], help="sections of the latest export")
    g.add_argument("sections", nargs="+", help="section names, or 'all'")
    g.add_argument("--full", action="store_true", help="do not omit long text, base items, completed research")
    s = sub.add_parser("soldier", parents=[common, vis], help="one soldier, or 'squad'")
    s.add_argument("who", help="soldier id, name or nickname, or 'squad'")
    args = p.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.cmd == "read":
            text = read_text(args.all, args.raw, args.log_path, args.visibility)
        elif args.cmd == "status":
            text = status_text(args.log_path)
        elif args.cmd == "get":
            text = get_text(args.sections, args.full, args.log_path, visibility=args.visibility)
        else:
            text = soldier_text(args.who, args.log_path, args.visibility)
    except XseError as e:
        print(str(e))
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
