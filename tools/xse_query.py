#!/usr/bin/env python3
"""Read and query WOTCStrategyExport exports from Launch.log.

Requires Python 3.9+ and uses only the standard library.
For commands and output format, see FORMAT.md ("读取导出" and "查询工具") or run `python xse_query.py -h`.
"""
from __future__ import annotations

import argparse
import codecs
import difflib
import json
import mmap
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

SPEC_PATH = Path(__file__).with_name("XseExportSpec.json")
LOG_SUBDIR = Path("my games") / "XCOM2 War of the Chosen" / "XComGame" / "Logs"
OMIT_FIELDS = ("summary", "desc")   # Omitted unless full is set, along with R_DONE and INV infinite=1.
VISIBILITY = ("player", "all", "spoiler")


class XseError(Exception):
    """Raised for user-facing errors such as a missing log, no export, or bad argument."""


_ESC = re.compile(r"\\(?:u([0-9A-Fa-f]{4})|n|\\)")
_UNSAFE = re.compile(r"[\\|\x00-\x1f]")


def decode(s: str) -> str:
    """Decode exporter escapes (\\uXXXX, \\n, \\\\) and join UTF-16 surrogates."""
    s = _ESC.sub(lambda m: chr(int(m[1], 16)) if m[1] else "\n" if m[0] == "\\n" else "\\", s)
    return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _pv(v):
    """Re-escape \\, |, newlines, and control characters in a decoded value for get output."""
    return _UNSAFE.sub(lambda m: {"\\": "\\\\", "\n": "\\n"}.get(m[0], "\\u%04X" % ord(m[0])), v)


def query_value(raw: str) -> str:
    """Decode raw for get and soldier output, keeping \\, |, newlines, and control characters escaped."""
    return _pv(decode(raw))


def resolve_log_path(log_path: str | None) -> Path:
    if log_path:
        p = Path(log_path)
        return p / "Launch.log" if p.is_dir() else p
    if os.environ.get("XSE_LOG_DIR"):
        return Path(os.environ["XSE_LOG_DIR"]) / "Launch.log"
    if os.name == "nt":  # Ask Windows for the real Documents folder, even when redirected such as to OneDrive.
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            found = ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0  # CSIDL_PERSONAL
        except (ImportError, AttributeError, OSError):  # No ctypes or call blocked; fall through to the hint error.
            found = False
        if found:
            return Path(buf.value) / LOG_SUBDIR / "Launch.log"
    raise XseError("No log path: pass --log-path, or set XSE_LOG_DIR to the game's Logs folder: "
                   "Documents/my games/XCOM2 War of the Chosen/XComGame/Logs.")


@dataclass
class LatestExport:
    """The latest complete export in a log, and what the log says after it."""
    path: Path
    block: list | None = None                   # line bodies from BEGIN to END; never None once located
    exported: datetime | None = None            # local time of the export, or None when the log does not tell
    after: list = field(default_factory=list)   # SKIP and PHASE lines after the export
    open_block: bool = False                    # True when a BEGIN after the export has no matching END
    backup: bool = False                        # True for Launch-backup-*.log from an earlier game process
    note: str | None = None                     # the "# ..." warning line when a backup is read in place of Launch.log


@dataclass
class ExportHistory:
    """Every complete export in a log. latest comes from the same read, so the two always agree."""
    latest: LatestExport
    blocks: list = field(default_factory=list)       # complete BEGIN..END blocks as line bodies, oldest first
    phase_after: list = field(default_factory=list)  # per block: True when a PHASE line comes before the next block


def _log_opened(text):
    m = re.match(r"Log: Log file open, (\d\d/\d\d/\d\d \d\d:\d\d:\d\d)", text)
    try:
        return datetime.strptime(m[1], "%m/%d/%y %H:%M:%S") if m else None
    except ValueError:
        return None


_BACKUP_NAME = re.compile(r"launch-backup-.*\.log", re.I)
# Matches "[0035.89] XSE: XSE|RECORD|key=value|...". The engine can omit the timestamp.
# Lines that only contain "XSE|" elsewhere, such as a script quoting an export line, do not match.
_XSE_LINE = re.compile(r"^(?:\[(?:(\d+\.\d+)|[^\]\r\n]*)\] )?XSE: XSE\|([^\r\n]*)", re.M)
_UTF16_BOMS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)


def _decode_utf8(data, at_start=True):
    """Decode UTF-8 log bytes. Only the start of the file can have a BOM."""
    return data.decode("utf-8-sig" if at_start else "utf-8", "replace")


def _read_lines(path, text, opened) -> ExportHistory:
    """Collect the exports in text. opened is the time its "[0728.81]" timestamps count from, or None."""
    latest = LatestExport(path, backup=bool(_BACKUP_NAME.fullmatch(path.name)))
    log = ExportHistory(latest)
    cur, secs, latest_secs = None, None, None
    for m in _XSE_LINE.finditer(text):
        body = m[2]
        if body.startswith("BEGIN|"):
            cur = []
            secs = float(m[1]) if m[1] else None
        if body.startswith(("SKIP|", "PHASE|")):  # SKIP and PHASE sit outside blocks; keep them even after an unfinished BEGIN.
            latest.after.append(body)
            if body.startswith("PHASE|") and log.blocks:
                log.phase_after[-1] = True
        if cur is not None:
            cur.append(body)
            if body.startswith("END|"):
                log.blocks.append(cur)
                log.phase_after.append(False)
                latest.block, latest_secs = cur, secs
                latest.after, cur = [], None
    latest.open_block = cur is not None
    if opened and latest_secs is not None:
        latest.exported = opened + timedelta(seconds=latest_secs)
    return log


def _scan_all(path: Path) -> ExportHistory:
    """Read the whole log. A missing file gives an empty result."""
    if not path.is_file():
        return _read_lines(path, "", None)
    data = path.read_bytes()  # Python uses shared access on Windows, so the running game is not disturbed.
    text = data.decode("utf-16", "replace") if data[:2] in _UTF16_BOMS else _decode_utf8(data)
    return _read_lines(path, text, _log_opened(text))


def _rfind_line(data, kind, stop):
    """Return where the last BEGIN or END line (kind) in data[:stop] starts, or -1."""
    marker = b"XSE: XSE|" + kind + b"|"
    hit = data.rfind(marker, 0, stop)
    while hit >= 0:
        # The marker can also be quoted in another line or in a value, so check the line as _read_lines does.
        line = data.rfind(b"\n", 0, hit) + 1
        m = _XSE_LINE.match(_decode_utf8(data[line:hit + len(marker)], line == 0))
        if m and m[2] == kind.decode() + "|":
            return line
        hit = data.rfind(marker, 0, hit)
    return -1


def _latest_start(data):
    """Return where the BEGIN line of the last complete export starts in UTF-8 log bytes, or -1."""
    # The last BEGIN with an END somewhere after it starts the last complete export. If several ENDs follow,
    # the first one closes the export; _read_lines ignores the others.
    end = _rfind_line(data, b"END", len(data))
    return _rfind_line(data, b"BEGIN", end) if end >= 0 else -1


def _cut_latest(data):
    """Return (first line, bytes from the last complete export on, whether those start the file), or None.

    data is the whole log as any bytes-like object with rfind. None means that only a full scan can tell:
    there is no complete export, or the log is UTF-16.
    """
    if data[:2] in _UTF16_BOMS:
        return None
    start = _latest_start(data)
    if start < 0:
        return None
    return data[:data.find(b"\n")], data[start:], start == 0


def _scan_latest(path: Path) -> ExportHistory:
    """Read only the latest complete export and what follows it; without one, fall back to _scan_all."""
    cut = None
    if path.is_file():
        with path.open("rb") as f:
            try:
                data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            except (ValueError, OSError):   # An empty file, or one that Windows cannot map right now.
                data = None
            if data is not None:
                # Copy and unmap before parsing: on Windows the game cannot empty or recreate a mapped log.
                with data:
                    cut = _cut_latest(data)
    if cut is None:
        return _scan_all(path)
    first, tail, at_start = cut
    return _read_lines(path, _decode_utf8(tail, at_start), _log_opened(_decode_utf8(first)))


def _locate(log_path, scan) -> ExportHistory:
    """Return scan(path) for the log with the latest complete export, falling back to Launch-backup-*.log files."""
    path = resolve_log_path(log_path)
    log = scan(path)
    if log.latest.block:
        return log
    is_launch_log = path.name.lower() == "launch.log"
    if is_launch_log:
        for b in sorted(path.parent.glob("Launch-backup-*.log"), key=lambda b: b.name, reverse=True):
            backup = scan(b)
            if backup.latest.block:  # Current Launch.log was written after the backup.
                backup.latest.after += log.latest.after
                backup.latest.open_block |= log.latest.open_block
                backup.latest.note = (
                    "# Launch.log has no complete export. Reading an earlier game process's log: "
                    f"{b.name} (last written {datetime.fromtimestamp(b.stat().st_mtime):%Y-%m-%d %H:%M})")
                return backup
    where = log_path if log_path and not Path(log_path).is_dir() else str(path)
    if is_launch_log:
        where += " or the Launch-backup-*.log files next to it"
    raise XseError(f"No complete XSE export found in {where}" + ("" if path.exists() else " (the file does not exist)"))


def latest_export(log_path: str | None = None) -> LatestExport:
    """Return the latest complete export. Fast on any log size: it reads the log from the end."""
    return _locate(log_path, _scan_latest).latest


def export_history(log_path: str | None = None) -> ExportHistory:
    """Return every complete export in the log. Reads the whole log, so use it only when older exports matter."""
    return _locate(log_path, _scan_all)


@dataclass
class Record:
    type: str
    fields: list                   # (key, raw value), or (key, None) for a part without "="
    rendered: str | None = None    # pre-rendered line for S_ABILS, which the query layer builds itself

    def get(self, key):
        return next((v for k, v in self.fields if k == key), None)

    def value(self, key):
        return decode(self.get(key) or "")

    def render(self, drop=()):
        return self.rendered or "|".join(
            [self.type] + [k if v is None else f"{k}={query_value(v)}" for k, v in self.fields if k not in drop])


def parse_record(body: str) -> Record:
    rtype, *parts = body.split("|")
    return Record(rtype, [(k, v if sep else None) for k, sep, v in (p.partition("=") for p in parts)])


def load_spec():
    """Load XseExportSpec.json for the single format version ("version") these tools support."""
    try:
        spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
        int(spec["version"])
        return spec
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise XseError(f"Cannot read {SPEC_PATH.name}: {e}")


def check_version(begin, spec):
    """Raise XseError if begin's format version differs from spec["version"]; these tools read only one version."""
    v, want = begin.value("v"), str(spec["version"])
    if v == want:
        return
    newer = v.isdigit() and int(v) > int(want)
    raise XseError(
        f"This export (seq={begin.value('seq')}) is format v{v or '?'}, but these tools read only format "
        f"v{want}: the mod in the game and the tools do not match. " +
        ("Update the tools to the repository version the mod was built from." if newer else
         "Deploy the newest mod (build.cmd), restart the game and export again."))


@dataclass
class Export:
    begin: Record
    head: list        # records before the first SECTION: BEGIN, CAMPAIGN, ENCTEST
    sections: dict    # section name -> (SECTION record, [records])
    spec: dict


def parse_export(block) -> Export:
    records = [parse_record(b) for b in block if not b.startswith("END|")]
    spec = load_spec()
    check_version(records[0], spec)
    ex = Export(records[0], [], {}, spec)
    cur = ex.head
    for r in records:
        if r.type == "SECTION":
            cur = []
            ex.sections[r.value("name")] = (r, cur)
        else:
            cur.append(r)
    return ex


def _sub_rules(spec):
    """Return a map from sub-record type to (sub_field, parent_type, parent_field).

    When a sub-record has two single-target refs to counted types, the ref marked "parent": true
    names its parent, such as S_COHESION.id rather than mate_id.
    """
    counted = {t for types in spec["sections"].values() for t in types}
    rules = {}
    for ref in spec["refs"]:
        src, src_f = ref["from"].split(".", 1)
        if not ref.get("list") and len(ref["to"]) == 1 and src not in counted:
            dst, dst_f = ref["to"][0].split(".", 1)
            if dst in counted and (ref.get("parent") or src not in rules):
                rules[src] = (src_f, dst, dst_f)
    return rules


def group_section(recs, spec):
    """Return each main record with its sub-records, keeping the original order.

    A sub-record is a record filed under a main record. A record type is a sub-record
    when both apply:
    - no section counts it;
    - its single-target ref points to a counted type, such as S_ITEM.id -> SOLDIER.id.

    If a sub-record's parent is not in the section, it stays in place.
    """
    rules = _sub_rules(spec)
    parent = {}
    for r in recs:
        for _, dst, dst_f in rules.values():
            if r.type == dst:
                parent.setdefault((dst, dst_f, r.get(dst_f)), r)
    kids, mains = {}, []
    for r in recs:
        rule = rules.get(r.type)
        p = rule and parent.get((rule[1], rule[2], r.get(rule[0])))
        if p:
            kids.setdefault(id(p), []).append(r)
        else:
            mains.append(r)
    return [(r, kids.get(id(r), [])) for r in mains]


def linked_records(recs, spec, main):
    """Return sub-records filed under another main record whose second ref points to main.

    For example, a pair of soldiers shares one S_COHESION under the id soldier, while mate_id
    names the other soldier.
    """
    rules = _sub_rules(spec)
    links = []
    for ref in spec["refs"]:
        src, src_f = ref["from"].split(".", 1)
        rule = rules.get(src)
        if (rule and rule[1] == main.type and src_f != rule[0] and not ref.get("list")
                and ref["to"] == [f"{rule[1]}.{rule[2]}"]):
            links.append((src, src_f, rule[2]))
    return [r for r in recs for src, f, dst_f in links if r.type == src and r.get(f) == main.get(dst_f)]


def visible_drop(spec, r, visibility):
    """Return field names to drop from r for visibility, or None to drop the whole record.

    Spoilers are marked per field ("spoiler") or per record type ("spoilerRecord").
    With visibility="spoiler", keep only spoiler fields plus ref key fields and *_t template fields
    that identify what they belong to.
    """
    rule = spec["records"].get(r.type, {})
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
    keys = {e.split(".", 1)[1] for ref in spec["refs"] for e in [ref["from"], *ref["to"]]
            if e.split(".", 1)[0] == r.type}
    return tuple(k for k, _ in r.fields if k not in spoiler | keys and not k.endswith("_t"))


def _show(ex, r, visibility, out, marks, omitted=None):
    """Append r to out without the fields visibility drops, or skip it if visibility hides the whole record.

    Record any shown spoilers or uiHidden fields in marks.
    """
    drop = visible_drop(ex.spec, r, visibility)
    if drop is None:
        return False
    if omitted is not None:
        omitted.update(f for f in OMIT_FIELDS if r.get(f) is not None and f not in drop)
        drop += OMIT_FIELDS
    out.append(r.render(drop))
    rule = ex.spec["records"].get(r.type, {})
    if rule.get("spoilerRecord"):
        marks[0][r.type] = None
        return True
    for k, _ in r.fields:
        kind = 0 if k in rule.get("spoiler", ()) else 1 if k in rule.get("uiHidden", ()) else None
        if kind is not None and k not in drop:
            marks[kind][f"{r.type}.{k}"] = None
    return True


def _footer(marks, hidden=True):
    """Return the spoiler note, and with hidden the note on fields the game UI does not show."""
    spoilers, ui_hidden = marks
    return ((["# spoilers (the player cannot know these in the game): " + ", ".join(spoilers)] if spoilers else [])
            + (["# not shown in the game UI (may differ from the screen; see FORMAT.md): " + ", ".join(ui_hidden)]
               if hidden and ui_hidden else []))


def _latest(log_path, keys=("v", "seq", "load", "date", "screen", "trigger", "selected_mission")):
    """Return (log, export, header_lines) for the latest export to start get and soldier output."""
    log = latest_export(log_path)
    ex = parse_export(log.block)
    line = "# export " + " ".join(f"{k}={ex.begin.value(k)}" for k in keys if ex.begin.get(k) is not None)
    return log, ex, [x for x in (log.note, line) if x]


def read_text(all_exports=False, raw=False, log_path=None, visibility="player") -> str:
    """Return the latest complete export, or all complete exports, decoded as text.

    With visibility="all", nothing is omitted. Otherwise, records and fields are filtered as in get.
    """
    if all_exports:
        history = export_history(log_path)
        note, blocks = history.latest.note, history.blocks
    else:
        latest = latest_export(log_path)
        note, blocks = latest.note, [latest.block]
    out = [note, ""] if note else []
    spec = load_spec()
    for block in blocks:   # Check every block first so nothing prints if any block has the wrong format version.
        check_version(parse_record(block[0]), spec)
    for block in blocks:
        for line in block:
            r = parse_record(line)
            drop = () if r.type in ("BEGIN", "SECTION", "END") else visible_drop(spec, r, visibility)
            if drop:
                line = "|".join([r.type] + [k if v is None else f"{k}={v}" for k, v in r.fields if k not in drop])
            if drop is not None:
                out.append(line if raw else decode(line))
        out.append("")
    return "\n".join(out) + "\n"


_AFTER_HINTS = {
    "unchanged": "the game state's history had not changed at that moment",
    "not_on_trigger_screen": "the player was on a screen that does not export; things may have changed since",
    "not_in_strategy": "the game was not in the strategy layer",
    "in_flight": "the Avenger or the Skyranger was flying; an export follows after landing, unless a mission starts",
}


def _ago(t, now):
    """Return how long before now t was, such as "14 min ago" or "2 h 5 min ago" from two hours on; never negative."""
    mins = max(0, int((now - t).total_seconds() // 60))
    return f"{mins} min ago" if mins < 120 else f"{mins // 60} h {mins % 60} min ago"


def _real_time_line(log):
    """Return the real_time line with local export time, log write time, and how long ago each was."""
    now = datetime.now()

    def at(t):
        return f"{t:%Y-%m-%d %H:%M:%S} ({_ago(t, now)})"
    parts = []
    if log.exported:
        parts.append("exported=" + at(log.exported))
    parts.append("log_written=" + at(datetime.fromtimestamp(log.path.stat().st_mtime)))
    return "real_time: " + " ".join(parts) + f" now={now:%Y-%m-%d %H:%M}"


def _selected_mission_line(ex):
    """Return the MISSION that BEGIN's selected_mission names, as a one-line list, or [] if none is set."""
    mid = ex.begin.value("selected_mission")
    if not mid:
        return []
    m = next((r for r in ex.sections.get("missions", (None, []))[1]
              if r.type == "MISSION" and r.value("id") == mid), None)
    if m is None:
        return [f"selected_mission: id={mid} (no MISSION with this id in the export)"]
    return ["selected_mission: " + " ".join(f"{k}={query_value(m.get(k))}" for k in
                                            ("id", "mission", "op", "source_t", "region", "difficulty")
                                            if m.get(k) is not None)]


def status_text(log_path=None) -> str:
    log, ex, _ = _latest(log_path)
    out = [log.note] if log.note else []
    out.append(f"source={log.path.name} old_process={int(log.backup)}")
    keys = ("v", "seq", "load", "load_kind", "date", "screen", "trigger", "rewind", "history",
            "selected_mission")
    out.append("export: " + " ".join(f"{k}={ex.begin.value(k)}" for k in keys if ex.begin.get(k) is not None))
    out += _selected_mission_line(ex)
    out.append(_real_time_line(log))
    campaign = next((r for r in ex.head if r.type == "CAMPAIGN"), None)
    if campaign:
        out.append(f"campaign={query_value(campaign.get('campaign') or '')}")
    if log.after:
        last = parse_record(log.after[-1])
        out.append("after_export: " + last.render())
        hint = ("the game entered the tactical layer after this export: the export is out of date"
                if last.type == "PHASE" else _AFTER_HINTS.get(last.value("reason")))
        out += [f"# {hint}"] if hint else []
    else:
        out += ["after_export: none",
                "# nothing was logged after this export; this does not mean the game state is unchanged"]
    if log.open_block:
        out.append("# an export has started but not finished; ask again in a moment")
    return "\n".join(out) + "\n"


def merge_abilities(main, kids):
    """Return a soldier's sub-records with every S_ABIL record merged into one S_ABILS record, placed first."""
    abils = [k for k in kids if k.type == "S_ABIL"]
    rest = [k for k in kids if k.type != "S_ABIL"]
    if not abils:
        return rest
    # Lists are comma-separated; escape commas inside values so both lists stay aligned.
    names, temps = (",".join(v.replace(",", "\\u002C") for v in vals) for vals in (
        [query_value(a.get("abil") or "") for a in abils], [a.value("abil_t") for a in abils]))
    line = f"S_ABILS|id={main.value('id')}|abil={names}|abil_t={temps}"
    return [Record("S_ABILS", [("id", main.get("id")), ("abil", None), ("abil_t", None)], line)] + rest


def _shown(spec, group, visibility):
    """Return True if visibility shows the main record or any sub-record in group."""
    main, kids = group
    return any(visible_drop(spec, r, visibility) is not None for r in [main] + kids)


def _matches(group, ids, spec, visibility):
    """Return True if this record group matches any value in ids under visibility.

    A group matches when any of these holds on a field shown by visibility:
    - the main record's id field matches: id or *_id;
    - the main record's template name matches: *_t;
    - a sub-record matches on its template name (*_t) or on the field naming its parent (the main record's id).

    Other sub-record id fields are ignored because they name another record, like S_BOND.mate_id.
    Fields hidden by visibility cannot match. With visibility="spoiler", a soldier whose only
    spoilers are sub-records still matches by the parent id those sub-records print.
    """
    main, kids = group
    parent_field = {t: rule[0] for t, rule in _sub_rules(spec).items()}   # e.g. S_TRAIT -> id
    def has(r, is_key):
        drop = visible_drop(spec, r, visibility)
        return drop is not None and any(v is not None and k not in drop and is_key(k) and decode(v) in ids
                                        for k, v in r.fields)
    return (has(main, lambda k: k == "id" or k.endswith(("_id", "_t")))
            or any(has(r, lambda k: k.endswith("_t") or k == parent_field.get(r.type)) for r in kids))


def _parse_ids(ids, sections):
    """Split ids into global ids and per-section ids, such as "build_items:X" -> {"build_items": {"X"}}."""
    every, scoped = set(), {}
    for raw in ids or []:
        i = str(raw).strip()
        sec, sep, rest = i.partition(":")
        if sep and sec in sections and rest.strip():
            scoped.setdefault(sec, set()).add(rest.strip())
        elif i:
            every.add(i)
    return every, scoped


def get_text(sections, full=False, log_path=None, full_hint="--full", visibility="player", ids=None) -> str:
    _, ex, out = _latest(log_path)
    known = list(ex.spec["sections"])
    wanted = list(dict.fromkeys(n for s in sections for n in (known if s == "all" else [s])))
    if not wanted:
        return "\n".join(out + ["# no section asked for; sections: " + ", ".join(known)]) + "\n"
    every, scoped = _parse_ids(ids, known)
    any_ids = bool(every or scoped)
    full = full or visibility == "spoiler" or any_ids   # Show spoilers and id-picked records in full since there are few of them.
    omitted, marks, no_match, found = Counter(), ({}, {}), [], False
    for name in wanted:
        ids = every | scoped.get(name, set())   # If no id applies to this section, return the whole section.
        if name not in known and name not in ex.sections:
            out.append(f"# unknown section '{name}'; sections: " + ", ".join(known))
            continue
        if name not in ex.sections:
            out.append(f"# section '{name}' is not in this export")
            continue
        header, recs = ex.sections[name]
        every_group = group_section(recs, ex.spec)
        groups = [g for g in every_group if _shown(ex.spec, g, visibility)]
        total = len(groups)
        selected = ([f"# selected_mission={ex.begin.value('selected_mission')}: the mission the player is "
                     "looking at (BEGIN, FORMAT.md selected_mission)"]
                    if name == "missions" and ex.begin.get("selected_mission") is not None else [])
        if ids:
            groups = [g for g in groups if _matches(g, ids, ex.spec, visibility)]
            # In spoiler view, note when the id exists only in hidden fields. Player view never hints at this.
            elsewhere = visibility == "spoiler" and not groups and [
                g for g in every_group if _matches(g, ids, ex.spec, "all")]
            if elsewhere:
                found = True
                out += [header.render()] + selected + [
                        f"# section '{name}': the id is only in fields the spoiler view leaves out "
                        "(visibility all shows them)" if any(_shown(ex.spec, g, visibility) for g in elsewhere)
                        else f"# no spoilers in section '{name}'"]
                continue
            if not groups:   # Skip unmatched sections silently when they came from "all".
                no_match += [name] if name in sections else []
                continue
            found = True
        out.append(header.render())
        if ids:   # SECTION's count= still reflects the whole section.
            out.append(f"# picked by id: {len(groups)} of the {total} record{'s' if total != 1 else ''} "
                       "in this section")
        out += selected
        n = 0
        for main, kids in groups:
            if not full and (main.type == "R_DONE" or main.type == "INV" and main.get("infinite") == "1"):
                omitted["R_DONE" if main.type == "R_DONE" else "INV infinite=1"] += 1 + len(kids)
                continue
            for r in [main] + (merge_abilities(main, kids) if main.type == "SOLDIER" else kids):
                n += _show(ex, r, visibility, out, marks, None if full else omitted)
        if not recs:
            status = header.value("status")
            out.append(f"# section '{name}' is empty" + (f" (status={status})" if status else ""))
        elif n == 0:
            out.append(f"# no spoilers in section '{name}'" if visibility == "spoiler"
                       else f"# every record of section '{name}' was omitted")
    if any_ids and (no_match or not found):
        where = f"section {', '.join(no_match)}" if no_match else "any section asked for"
        asked = sorted(every | {f"{s}:{i}" for s, v in scoped.items() for i in v})
        out.append(f"# no record in {where} has the id or template name {', '.join(asked)}. "
                   "A main record matches by id or *_id, such as MISSION id or ROOM room_id, "
                   "or by a template name (*_t). A sub-record matches by a template name, "
                   "such as M_CHOSEN chosen_t. A sub-record also matches by the field that names its "
                   "main record, such as M_ENEMIES id. Other sub-record id fields do not count, "
                   "such as S_BOND mate_id. Only fields that this visibility shows can match. "
                   "Matching groups are returned whole.")
    if omitted:
        out.append(f"# omitted: {', '.join(f'{k}×{v}' for k, v in omitted.items())} ({full_hint} to include)")
    return "\n".join(out + _footer(marks)) + "\n"


def _find_soldiers(groups, key, out):
    """Find matching soldiers in order: exact id, exact name or nickname, substring (case-insensitive), then closest spelling."""
    def names(m):
        return [n for n in (m.value("name"), m.value("nick")) if n]
    def found(how, chosen):
        n = len(chosen)
        out.append(f"# matched '{key}' {how}: {n} soldier{'s' if n > 1 else ''}")
        return chosen
    k = key.casefold()
    for how, match in (("by id", lambda m: m.get("id") == key),
                       ("by whole name or nickname", lambda m: key in names(m)),
                       ("by part of a name or nickname (case ignored)",
                        lambda m: any(k in n.casefold() for n in names(m)))):
        chosen = [g for g in groups if key and match(g[0])]  # An empty key would match every soldier.
        if chosen:
            return found(how, chosen)
    words = {}  # Map each name, nickname, and word to the soldiers that have it.
    for g in groups:
        for n in names(g[0]):
            for w in {n, *n.split()}:
                words.setdefault(w.casefold(), []).append(g)
    close = difflib.get_close_matches(k, words, n=3, cutoff=0.6) if key else []
    chosen = list({id(g[0]): g for w in close for g in words[w]}.values())
    out.append(f"# no soldier with id or name '{key}'")
    return found("by the closest spelling of a name or nickname, a guess", chosen) if chosen else chosen


_LIST_FIELDS = ("id", "name", "nick", "rank", "class", "status")
QUERY_ALIASES = {"S_ABILS": "S_ABIL"}   # Query-tool synthetic record -> exported record it merges.
FORMAT_PATH = SPEC_PATH.parent.parent / "FORMAT.md"


def _format_doc():
    """Parse FORMAT.md into (record_rows, sections).

    record_rows maps a record type to its table rows. Each section is [heading_line, *body_lines].
    """
    try:
        lines = FORMAT_PATH.read_text(encoding="utf-8").splitlines()
    except OSError as e:
        raise XseError(f"Cannot read {FORMAT_PATH.name}: {e}")
    rows, sections, code = {}, [], False
    for line in lines:
        code ^= line.startswith("```")
        if line.startswith("#") and not code:
            sections.append([line])
        elif sections:
            sections[-1].append(line)
        m = re.match(r"\| `([A-Z][A-Z0-9_]*)` \|", line)
        if m:
            rows.setdefault(m[1], []).append(line)
    return rows, sections


def _split_outside_parens(text, seps):
    """Split text after each separator in seps that is not inside （） or ()."""
    parts, cur, depth = [], "", 0
    for ch in text:
        depth = depth + (ch in "（(") - (ch in "）)" and depth > 0)
        cur += ch
        if depth == 0 and ch in seps:
            parts, cur = parts + [cur], ""
    return parts + [cur] if cur.strip() else parts


def _end_sentence(clause):
    """Return clause with a trailing "；" replaced by "。", so a clause cut from a longer sentence reads as one."""
    return clause[:-1] + "。" if clause.endswith("；") else clause


def _field_clauses(text, word):
    """Return sentences in a table cell that name the field; for long lists, return only the matching item.

    A sentence that ends in "；" is returned ending in "。".
    """
    out = []
    for s in _split_outside_parens(text, "。；"):
        if not word.search(s):
            continue
        if len(s) < 200:
            out.append(s)
            continue
        items = _split_outside_parens(s, "、")
        for i, item in enumerate(items):
            if word.search(item):   # For "a、b（about both）", include items through the closing explanation.
                end = next((j for j in range(i, len(items)) if "（" in items[j]), i)
                out.append("".join(items[i:end + 1]).rstrip("、"))
    return [_end_sentence(c.strip(" |")) for c in out]


def _section_text(sections, i):
    """Return section i and all of its subsections as one string."""
    level = len(sections[i][0]) - len(sections[i][0].lstrip("#"))
    end = next((j for j in range(i + 1, len(sections))
                if len(sections[j][0]) - len(sections[j][0].lstrip("#")) <= level), len(sections))
    return "\n".join(line for s in sections[i:end] for line in s).strip()


def explain_text(names) -> str:
    """Return FORMAT.md text for records (SOLDIER), fields (M_ENEMIES.cached_fl or bare field), or sections.

    A section is found by its whole heading or part of one.
    Returns table rows for records, matching sentences for fields, full sections for headings,
    plus pointers to other sections that mention the term.
    """
    rows, sections = _format_doc()
    headings = [s[0].lstrip("#").strip() for s in sections]
    out = []
    for name in (n.strip() for n in names):
        if not name:
            continue
        rec, dot, rest = name.partition(".")
        if rec.upper() in QUERY_ALIASES:   # Record synthesized by the query tools from an exported record.
            real = QUERY_ALIASES[rec.upper()]
            out.append(f"# {rec.upper()} is built by the query tools from {real} (FORMAT.md, get 和 soldier 的输出); "
                       f"what FORMAT.md says about {real}:")
            name = real + dot + rest
        exact =[i for i, h in enumerate(headings) if h.casefold() == name.casefold()]
        if exact:
            out += [_section_text(sections, i) for i in exact]
            continue
        rtype, _, fld = name.partition(".") if name.split(".")[0].upper() in rows else ("", "", name)
        rtype = rtype.upper()
        word = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(fld or rtype)}(?![A-Za-z0-9_])")
        hits = []
        for t, lines in rows.items():
            if rtype and t != rtype:
                continue
            for line in lines:
                if not fld:
                    hits.append(line)
                else:   # Keep only the sentences that name the field, prefixed with the record type.
                    hits += [f"{t}: {c}" for c in _field_clauses(line.split("|", 2)[2], word)]
        if not hits and rtype:   # Fall back to the full row when the row text does not name this field.
            hits = rows[rtype]
        if not hits:
            part = [i for i, h in enumerate(headings) if name.casefold() in h.casefold()]
            if part:
                out += [_section_text(sections, i) for i in part[:2]]
                continue
            # Not in any record row: return the lines of other sections that name it, such as the shared report keys.
            lines = [f"{h}: {line.lstrip('- ')}" for s, h in zip(sections, headings) for line in s[1:]
                     if not line.startswith("|") and word.search(line)]
            if lines:
                out += lines
                continue
            out.append(f"# nothing in FORMAT.md for '{name}'. Records: {', '.join(rows)}. "
                       f"Sections: {', '.join(headings)}")
            continue
        out += hits
        see = [h for s, h in zip(sections, headings)
               if any(word.search(line) for line in s[1:] if not line.startswith("| `"))]
        if see:
            out.append(f"# more in FORMAT.md sections (explain the heading to read one): {', '.join(see)}")
    return "\n".join(out) + "\n"


def soldier_text(who, log_path=None, visibility="player") -> str:
    _, ex, out = _latest(log_path)
    if "soldiers" not in ex.sections:
        return "\n".join(out + ["# section 'soldiers' is not in this export"]) + "\n"
    recs = ex.sections["soldiers"][1]
    groups = [g for g in group_section(recs, ex.spec) if g[0].type == "SOLDIER"]
    key = who.strip()
    if key.lower() == "squad":
        chosen = [(m, k) for m, k in groups if m.get("in_squad") == "1"]
        if ex.begin.value("screen") != "UISquadSelect":
            out.append("# not on the squad select screen: here in_squad=1 means soldiers from the last squad "
                       "who can still go on missions. See FORMAT.md, SOLDIER in_squad.")
        if not chosen:
            out.append("# no soldier has in_squad=1")
    else:
        chosen = _find_soldiers(groups, key, out)
        if len(chosen) > 1:   # Return a short list so the caller can ask again by id.
            out += [m.render([k for k, _ in m.fields if k not in _LIST_FIELDS]) for m, _ in chosen]
            out.append("# several soldiers match: ask again with one of these ids")
            return "\n".join(out) + "\n"
    marks = ({}, {})
    # Show a pair record shared by two chosen soldiers, such as in squad mode, once under the first.
    rows = [r for m, k in chosen for r in [m] + merge_abilities(m, k) + linked_records(recs, ex.spec, m)]
    rows = list({id(r): r for r in rows}.values())
    shown = [_show(ex, r, visibility, out, marks) for r in rows]
    if chosen and not any(shown):
        out.append("# no spoilers for this soldier")
    return "\n".join(out + _footer(marks)) + "\n"


class Visible:
    """Provide visibility-filtered field values and track which spoiler or uiHidden fields get used.

    Derived tools (roster and the report tools) read records only through this wrapper.
    That guarantees visibility="player" can never see a spoiler value.
    """

    def __init__(self, ex, visibility):
        self.ex, self.visibility, self.marks = ex, visibility, ({}, {})
        self.spoiler_uses = 0   # count of spoiler values read; a line built while this rises adds spoiler=1

    def fields(self, r):
        """Return a _VisibleFields dict of decoded values allowed by visibility, or None if r is hidden."""
        drop = visible_drop(self.ex.spec, r, "all" if self.visibility == "all" else "player")
        if drop is None:
            return None
        return _VisibleFields(self, r, {k: decode(v) for k, v in r.fields if v is not None and k not in drop})

    def note(self, rtype, key):
        rule = self.ex.spec["records"].get(rtype, {})
        if rule.get("spoilerRecord") or key in rule.get("spoiler", ()):
            self.marks[0][rtype if rule.get("spoilerRecord") else f"{rtype}.{key}"] = None
            self.spoiler_uses += 1
        elif key in rule.get("uiHidden", ()):
            self.marks[1][f"{rtype}.{key}"] = None


class _VisibleFields(dict):
    def __init__(self, vis, r, values):
        super().__init__(values)
        self.vis, self.type = vis, r.type

    def use(self, key, default=""):
        """Return the field value for key, recording footer marks if it is a spoiler or uiHidden."""
        if key in self:
            self.vis.note(self.type, key)
            return self[key]
        return default


def _int(s, default=0):
    try:
        return int(str(s).split("/")[0])
    except ValueError:
        return default


def soldier_groups(ex):
    """Return (SOLDIER, sub-records) pairs from the soldiers section, or [] if the section is missing."""
    if "soldiers" not in ex.sections:
        return []
    return [g for g in group_section(ex.sections["soldiers"][1], ex.spec) if g[0].type == "SOLDIER"]


def roster_order(groups, vis):
    """Return barracks soldiers sorted by rank_n (highest first), then id (FORMAT.md, 主力名单).

    Captured soldiers are excluded, matching the barracks screen, so SOLDIER.captured is not marked.
    The first N entries form the main force.
    """
    here = [g for g in groups if vis.fields(g[0]).get("captured") != "1"]
    return sorted(here, key=lambda g: (-_int(g[0].value("rank_n")), _int(g[0].value("id"))))


def _field(out_fields, key, value):
    if value is not None and value != "":
        out_fields.append(f"{key}={value}")


def roster_lines(ex, vis, top):
    """Build ROSTER_MAIN lines for the first top soldiers in roster order and ROSTER_REST for the rest."""
    lines = []
    for n, (main, kids) in enumerate(roster_order(soldier_groups(ex), vis)):
        s = vis.fields(main)
        if s is None:
            continue
        f = []
        for k in ("id", "name", "nick", "rank", "rank_n", "class", "class_t"):
            _field(f, k, _pv(s.use(k)) if k in s else None)
        if n < top:
            _field(f, "status", _pv(s.use("status")))
            _field(f, "status_n", _pv(s.use("status_n")))
            _field(f, "status_unit", _pv(s.use("status_unit")))
            _field(f, "can_deploy", s.use("can_deploy"))
            _field(f, "mental", _pv(s.use("mental")))
            _field(f, "will", s.use("will"))
            _field(f, "comint", _pv(s.use("comint")))
            _field(f, "ap", s.use("ap"))
            _field(f, "ap_hidden", s.use("ap_hidden"))
            for k in ("kills", "rank_kills", "rank_kills_next"):
                _field(f, k, s.use(k) if k in s else None)
            items = [k for k in (vis.fields(r) for r in kids if r.type == "S_ITEM") if k is not None]
            by_slot = {}
            for it in items:
                by_slot.setdefault(it.get("slot"), []).append(it)
            _field(f, "pcs_slots", s.use("pcs_slots"))
            pcs = by_slot.get("eInvSlot_CombatSim", [])
            _field(f, "pcs", ",".join(_pv(p.use("item")) for p in pcs))
            _field(f, "pcs_t", ",".join(p.use("item_t") for p in pcs))
            for slot, key in (("eInvSlot_PrimaryWeapon", "weapon"), ("eInvSlot_Armor", "armor_item")):
                it = (by_slot.get(slot) or [None])[0]
                if it is None:
                    continue
                _field(f, key, _pv(it.use("item")))
                _field(f, key + "_t", it.use("item_t"))
                if slot == "eInvSlot_PrimaryWeapon" and "upg_slots" in it:
                    _field(f, "upg", f"{it.use('upg_used', '0')}/{it.use('upg_slots')}")
            bond = next((b for b in (vis.fields(r) for r in kids if r.type == "S_BOND") if b is not None), None)
            if bond:
                _field(f, "bond_id", bond.use("mate_id"))
                _field(f, "bond", _pv(bond.use("mate")))
                _field(f, "bond_level", bond.use("level"))
            lines.append("|".join(["ROSTER_MAIN"] + f))
        else:
            _field(f, "comint", _pv(s.use("comint")))
            _field(f, "will", s.use("will"))
            _field(f, "status", _pv(s.use("status")))
            _field(f, "status_n", _pv(s.use("status_n")))
            _field(f, "status_unit", _pv(s.use("status_unit")))
            _field(f, "can_deploy", s.use("can_deploy"))
            _field(f, "mental", _pv(s.use("mental")))
            for k in ("kills", "rank_kills", "rank_kills_next"):
                _field(f, k, s.use(k) if k in s else None)
            lines.append("|".join(["ROSTER_REST"] + f))
    return lines


def roster_text(top=20, log_path=None, visibility="player") -> str:
    _, ex, out = _latest(log_path)
    if visibility not in ("player", "all"):
        raise XseError(f"roster: visibility must be player or all, not '{visibility}'")
    groups = soldier_groups(ex)
    if "soldiers" not in ex.sections:
        return "\n".join(out + ["# section 'soldiers' is not in this export"]) + "\n"
    top = max(0, int(top))
    vis = Visible(ex, visibility)
    here = roster_order(groups, vis)
    captured = []
    for main, _ in groups:
        s = vis.fields(main)
        if s.get("captured") == "1":
            s.use("captured")   # Record SOLDIER.captured in footer marks since their ids appear in output.
            captured.append(s.use("id"))
    out.append(f"# roster: {len(here)} soldiers by rank (highest first), then id; the first "
               f"{min(top, len(here))} are ROSTER_MAIN (top={top}), the rest ROSTER_REST")
    if captured:
        out.append(f"# captured soldiers are not in the roster: {', '.join(captured)} (soldier <id> shows one)")
    out += roster_lines(ex, vis, top)
    return "\n".join(out + _footer(vis.marks)) + "\n"


# ---------------------------------------------------------------------------------------------
# Rules and helpers shared by the report tools (xse_report.py and xse_<tool>.py)
# ---------------------------------------------------------------------------------------------

CHOSEN_LEVELS = ((24, "开始"), (49, "破坏者"), (74, "哨兵"), (99, "收藏家"), (100, "突袭者"))
# Timed monthly actions that the rival faction's "counter Chosen activity" covert action can cancel
# if started before they fire. X2StrategyElement_DefaultCovertActions.OnCancelChosenActivityStarted
# cancels only actions with bActionUsesTimer.
CHOSEN_COUNTERABLE = {"ChosenAction_Retribution", "ChosenAction_Sabotage", "ChosenAction_AvengerAssault"}
CHOSEN_NOT_COUNTERABLE = {"ChosenAction_Training", "ChosenAction_DarkEvent"}
HUNT_STEPS = {"CovertAction_RevealChosenMovements", "CovertAction_RevealChosenStrengths",
              "CovertAction_RevealChosenStronghold"}


class _BLine:
    """Build one report record in field order, skipping empty values and adding spoiler=1 if a spoiler was read."""

    def __init__(self, vis, rtype):
        self.vis, self.parts, self.start = vis, [rtype], vis.spoiler_uses

    def add(self, key, value):
        if value is None or value == "" or value == []:
            return self
        if isinstance(value, (list, tuple)):
            value = ",".join(str(v) for v in value)
        self.parts.append(f"{key}={_pv(str(value))}")
        return self

    def text(self):
        if self.vis.spoiler_uses > self.start:
            self.parts.append("spoiler=1")
        return "|".join(self.parts)


def contact_plan(regions, free_contact=False):
    """Return (unit_price, path_fn) for region contact costs (XComGameState_WorldRegion.GetContactCostAmount).

    - regions: dict mapping region_id to REGION fields.
    - unit_price: estimated intel cost per link, or None if no offered contact reveals it.
    - path_fn(region_id): returns the cheapest chain of contacts to reach that region.

    With free_contact (Signal Flare), every offer quotes 0 and the first contact clears the flag.
    So a quote only prices a path's first step and says nothing about unit_price.
    """
    links = {rid: [x for x in r.get("linked", "").split(",") if x in regions] for rid, r in regions.items()}
    outposts = [rid for rid, r in regions.items() if r.get("level") == "outpost" or r.get("res_hq") == "1"]
    dist = {rid: 0 for rid in outposts}
    queue = list(outposts)
    while queue:
        cur = queue.pop(0)
        for n in links[cur]:
            if n not in dist:
                dist[n] = dist[cur] + 1
                queue.append(n)
    units = []
    for rid, r in regions.items():
        if not free_contact and r.get("next") == "contact" and dist.get(rid):
            m = re.search(r"Intel:(\d+)", r.get("cost_t", ""))
            if m:
                units.append(int(m[1]) / dist[rid])
    unit = Counter(units).most_common(1)[0][0] if units else None

    def contacted(rid):
        """Return True if rid is already contacted or being scanned for contact, so it is not a path step."""
        r = regions[rid]
        return r.get("level") in ("contact", "outpost") or r.get("scan") == "contact"

    def cost(rid, first):
        """Return (intel, exact) for contacting rid, where first is True if no earlier contact is made on the path."""
        r = regions[rid]
        if contacted(rid):
            return 0, True
        quoted = r.get("next") == "contact" and (first or not free_contact)
        m = re.search(r"Intel:(\d+)", r.get("cost_t", "")) if quoted else None
        if m:
            return int(m[1]), True
        if unit is None:
            return None, False
        return round(unit * dist.get(rid, 5)), False   # No route to an outpost uses LinkCostMax = 5.

    def path(target):
        """Return [(region_id, intel, exact)] for the cheapest chain of regions still to contact.

        Returns None when no route through regions with known costs reaches target.
        """
        start = [rid for rid, r in regions.items() if r.get("level") in ("contact", "outpost")]
        if not start or target not in regions:
            return None
        best = {rid: (0, []) for rid in start}
        frontier = list(start)
        while frontier:   # Small graph: relax edges until no cheaper path exists.
            frontier.sort(key=lambda x: best[x][0])
            cur = frontier.pop(0)
            for n in links[cur]:
                c, exact = cost(n, not best[cur][1])
                if c is None:   # Skip regions whose contact cost cannot be estimated.
                    continue
                total = best[cur][0] + c
                if n not in best or total < best[n][0]:
                    best[n] = (total, best[cur][1] + ([] if contacted(n) else [(n, c, exact)]))
                    frontier.append(n)
        return best.get(target, (None, None))[1]
    return unit, path


REPORTS = ("sortie", "timeline", "covert", "guerrilla", "planning", "changes")


def _report(name, log_path=None, visibility="player", **params) -> str:
    """Run report tool `name` from tools/xse_<name>.py; each module imports this one, so import it late."""
    import importlib
    mod = importlib.import_module(f"xse_{name}")
    return getattr(mod, f"{name}_text")(log_path=log_path, visibility=visibility, **params)


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--log-path", help="Path to Launch.log, a Launch-backup-*.log file, or the Logs folder.")
    vis = argparse.ArgumentParser(add_help=False, parents=[common])
    vis.add_argument("--visibility", choices=VISIBILITY, default="player",
                     help="player (default): only what the player can know; "
                          "all: include what the player cannot know; "
                          "spoiler: only what the player cannot know.")
    p = argparse.ArgumentParser(description="Read WOTCStrategyExport exports from Launch.log.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read", parents=[vis], help="Print the latest complete export, decoded.")
    r.add_argument("--all", action="store_true", help="Print every complete export in the log.")
    r.add_argument("--raw", action="store_true", help="Keep \\uXXXX escapes undecoded.")
    sub.add_parser("status", parents=[common], help="Show which export is latest and what was logged after it.")
    g = sub.add_parser("get", parents=[vis], help="Print selected sections from the latest export.")
    g.add_argument("sections", nargs="+", help="Section names to print, or 'all'.")
    g.add_argument("--full", action="store_true",
                   help="Include what is omitted by default: summary and desc fields, infinite inventory "
                        "items, and completed research.")
    g.add_argument("--id", action="append", dest="ids", metavar="ID",
                   help="Filter to main records matching this id (id or *_id) or template name (*_t), "
                        "or having a sub-record with this template name. A sub-record's field that names "
                        "its main record also counts, such as M_ENEMIES id. Other sub-record id fields do "
                        "not count, such as S_BOND mate_id. Only fields that --visibility shows can match. "
                        "A matching main record comes back with all of its sub-records, as with --full; "
                        "--visibility still applies. Repeat --id for more values. "
                        "Use SECTION:ID to filter only that section; sections with no id applied are returned whole.")
    ro = sub.add_parser("roster", parents=[common],
                        help="List soldiers one per line by rank: main force and the rest.")
    ro.add_argument("--top", type=int, default=20,
                    help="Number of soldiers in the main force. Default: 20.")
    ro.add_argument("--visibility", choices=("player", "all"), default="player")
    s = sub.add_parser("soldier", parents=[vis], help="Show one soldier or 'squad'.")
    s.add_argument("who", help="Soldier id, name, nickname, part of a name or nickname, or 'squad'.")
    rep = argparse.ArgumentParser(add_help=False, parents=[common])
    rep.add_argument("--visibility", choices=("player", "all"), default="player")
    so = sub.add_parser("sortie", parents=[rep], help="Report for the selected mission: whom to bring and with what.")
    so.add_argument("--mission", help="Mission id. Default: the export's selected_mission.")
    so.add_argument("--who", action="append", help="Soldier id or name for the full tier; repeat. "
                                                   "Default: soldiers in the squad.")
    tl = sub.add_parser("timeline", parents=[rep], help="Report: idle capacity and events until month end, "
                                                        "Avatar Project, and the Chosen.")
    tl.add_argument("--facility", help="Mission id of an alien facility: add what destroying it changes.")
    sub.add_parser("covert", parents=[rep], help="Report: covert actions until the month-end refresh.")
    gu = sub.add_parser("guerrilla", parents=[rep], help="Report: the guerrilla ops to pick from.")
    gu.add_argument("--top", type=int, default=20, help="Main force size, as in roster. Default: 20.")
    pl = sub.add_parser("planning", parents=[rep], help="Report: remaining one-time project needs vs stock.")
    pl.add_argument("--kind", choices=("lab", "shadow", "pg", "schematic", "facility", "upgrade", "gts", "repeat",
                                       "sell"),
                    help="List every remaining project of this kind (sell: every item the black market buys).")
    ch = sub.add_parser("changes", parents=[common],
                        help="Report: what changed from an earlier export to the latest one.")
    ch.add_argument("--base", metavar="SEQ@DATE",
                    help="Export to compare from, such as 415@2035-11-17T19:41 (seq and date from the first line "
                         "of any report). Default: the last export before the last tactical mission.")
    e = sub.add_parser("explain", help="Show FORMAT.md notes for records, fields, or sections.")
    e.add_argument("names", nargs="+",
                   help="Names to explain: a record (SOLDIER), a field (M_ENEMIES.cached_fl or bare name), "
                        "or a section heading.")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        text = {"read": lambda: read_text(a.all, a.raw, a.log_path, a.visibility),
                "status": lambda: status_text(a.log_path),
                "get": lambda: get_text(a.sections, a.full, a.log_path, visibility=a.visibility, ids=a.ids),
                "soldier": lambda: soldier_text(a.who, a.log_path, a.visibility),
                "roster": lambda: roster_text(a.top, a.log_path, a.visibility),
                "sortie": lambda: _report("sortie", a.log_path, a.visibility, mission=a.mission, who=a.who),
                "timeline": lambda: _report("timeline", a.log_path, a.visibility, facility=a.facility),
                "covert": lambda: _report("covert", a.log_path, a.visibility),
                "guerrilla": lambda: _report("guerrilla", a.log_path, a.visibility, top=a.top),
                "planning": lambda: _report("planning", a.log_path, a.visibility, kind=a.kind),
                "changes": lambda: _report("changes", a.log_path, base=a.base),
                "explain": lambda: explain_text(a.names)}[a.cmd]()
    except XseError as e:
        print(e)
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    # Report modules import xse_query; make that the running module so XseError is one class.
    sys.modules.setdefault("xse_query", sys.modules[__name__])
    sys.exit(main())
