#!/usr/bin/env python3
"""Read and query WOTCStrategyExport exports in Launch.log. Python 3.9+, standard library only.

Commands and their output: FORMAT.md, "读取导出" and "查询工具"; `python xse_query.py -h`.
"""
from __future__ import annotations

import argparse
import codecs
import difflib
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

SPEC_PATH = Path(__file__).with_name("XseExportSpec.json")
LOG_SUBDIR = Path("my games") / "XCOM2 War of the Chosen" / "XComGame" / "Logs"
OMIT_FIELDS = ("summary", "desc")   # omitted unless full, with R_DONE and INV infinite=1
VISIBILITY = ("player", "all", "spoiler")


class XseError(Exception):
    """A problem to report to the caller as text (missing log, no export, bad argument)."""


_ESC = re.compile(r"\\(?:u([0-9A-Fa-f]{4})|n|\\)")
_UNSAFE = re.compile(r"[\\|\x00-\x1f]")


def decode(s: str) -> str:
    """Undo the exporter's escapes (\\uXXXX, \\n, \\\\) like Read-XseExport.ps1; join UTF-16 surrogates."""
    s = _ESC.sub(lambda m: chr(int(m[1], 16)) if m[1] else "\n" if m[0] == "\\n" else "\\", s)
    return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def query_value(raw: str) -> str:
    """A field value as get / soldier print it: decoded, except \\, |, newline and control characters."""
    return _UNSAFE.sub(lambda m: {"\\": "\\\\", "\n": "\\n"}.get(m[0], "\\u%04X" % ord(m[0])), decode(raw))


def resolve_log_path(log_path: str | None) -> Path:
    if log_path:
        p = Path(log_path)
        return p / "Launch.log" if p.is_dir() else p
    if os.environ.get("XSE_LOG_DIR"):
        return Path(os.environ["XSE_LOG_DIR"]) / "Launch.log"
    if os.name == "nt":  # the real Documents folder, also when it is redirected (OneDrive)
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
            return Path(buf.value) / LOG_SUBDIR / "Launch.log"
    raise XseError("No log path: pass --log-path, or set XSE_LOG_DIR to the game's Logs folder "
                   "(Documents/my games/XCOM2 War of the Chosen/XComGame/Logs).")


@dataclass
class Log:
    path: Path
    blocks: list = field(default_factory=list)  # complete BEGIN..END blocks, line bodies
    after: list = field(default_factory=list)   # SKIP / PHASE lines after the last complete block
    open_block: bool = False                    # a BEGIN without END after the last block
    note: str | None = None                     # the "# ..." line when a backup is read
    opened: datetime | None = None              # "Log file open, 12/16/26 18:36:56" (local time)
    begin_secs: list = field(default_factory=list)  # each block's "[0728.81]": seconds after opened


def _log_opened(text):
    m = re.match(r"Log: Log file open, (\d\d/\d\d/\d\d \d\d:\d\d:\d\d)", text)
    try:
        return datetime.strptime(m[1], "%m/%d/%y %H:%M:%S") if m else None
    except ValueError:
        return None


def scan_log(path: Path) -> Log:
    log = Log(path)
    if not path.is_file():
        return log
    data = path.read_bytes()  # shared access on Windows: the running game is not disturbed
    utf16 = data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
    text = data.decode("utf-16" if utf16 else "utf-8-sig", "replace")
    log.opened = _log_opened(text)
    cur, secs = None, None
    # Everything after the first "XSE|" of a line, like Read-XseExport.ps1
    for m in re.finditer(r"XSE\|([^\r\n]*)", text):
        body = m[1]
        if body.startswith("BEGIN|"):
            cur = []
            stamp = re.match(r"\[(\d+\.\d+)\]", text[text.rfind("\n", 0, m.start()) + 1:m.start()])
            secs = float(stamp[1]) if stamp else None
        if body.startswith(("SKIP|", "PHASE|")):  # outside blocks; kept even after an unfinished BEGIN
            log.after.append(body)
        if cur is not None:
            cur.append(body)
            if body.startswith("END|"):
                log.blocks.append(cur)
                log.begin_secs.append(secs)
                log.after, cur = [], None
    log.open_block = cur is not None
    return log


def locate(log_path: str | None = None) -> Log:
    """The log with the latest complete export, falling back to backups like Read-XseExport.ps1."""
    path = resolve_log_path(log_path)
    log = scan_log(path)
    if log.blocks:
        return log
    is_launch_log = path.name.lower() == "launch.log"
    if is_launch_log:
        for b in sorted(path.parent.glob("Launch-backup-*.log"), key=lambda b: b.name, reverse=True):
            backup = scan_log(b)
            if backup.blocks:  # the current Launch.log was written after the backup
                backup.after += log.after
                backup.open_block |= log.open_block
                backup.note = ("# Launch.log has no complete export. Reading an earlier game process's log: "
                               f"{b.name} (last written {datetime.fromtimestamp(b.stat().st_mtime):%Y-%m-%d %H:%M})")
                return backup
    where = log_path if log_path and not Path(log_path).is_dir() else str(path)
    if is_launch_log:
        where += " or the Launch-backup-*.log files next to it"
    raise XseError(f"No complete XSE export found in {where}" + ("" if path.exists() else " (the file does not exist)"))


@dataclass
class Record:
    type: str
    fields: list                   # (key, raw value or None for a part without "=")
    rendered: str | None = None    # set for S_ABILS, which the query layer builds itself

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


def _spec_versions():
    try:
        return json.loads(SPEC_PATH.read_text(encoding="utf-8"))["versions"]
    except (OSError, ValueError, KeyError) as e:
        raise XseError(f"Cannot read {SPEC_PATH.name}: {e}")


def load_spec(version):
    """The spec for this format version; the newest one (with a note) when there is none."""
    versions = _spec_versions()
    if version in versions:
        return versions[version], None
    newest = max(versions, key=int)
    return versions[newest], f"# note: no rules for format v={version}; using the v={newest} rules"


def _rule_fields(rule):
    fields = rule.get("required", []) + rule.get("optional", [])
    for case in rule.get("variants", {}).get("cases", {}).values():
        fields += case.get("required", []) + case.get("optional", [])
    return list(dict.fromkeys(fields))


def version_gap(ex, types=None):
    """(export version, newest version, what the newest format adds to these record types, or to
    all when types is None). The list is empty when the export is not older than the newest rules."""
    versions, v = _spec_versions(), ex.begin.value("v")
    newest = max(versions, key=int)
    if not v.isdigit() or int(v) >= int(newest) or v not in versions:
        return v, newest, []
    old, new = versions[v]["records"], versions[newest]["records"]
    gap = []
    for t, rule in new.items():
        if types is None or t in types:
            added = [f for f in _rule_fields(rule) if t in old and f not in _rule_fields(old[t])]
            gap += ([f"{t} records"] if t not in old
                    else [f"{t} fields {', '.join(_short_fields(added))}"] if added else [])
    return v, newest, gap


def _short_fields(fields):
    """will_abil, aim_abil, hp_abil -> {will,aim,hp}_abil when three or more share a suffix."""
    by_suffix = {}
    for f in fields:
        if "_" in f:
            by_suffix.setdefault(f.rsplit("_", 1)[1], []).append(f)
    out = []
    for f in fields:
        group = by_suffix.get(f.rsplit("_", 1)[1], []) if "_" in f else []
        if len(group) < 3:
            out.append(f)
        elif f == group[0]:
            out.append("{" + ",".join(g.rsplit("_", 1)[0] for g in group) + "}_" + f.rsplit("_", 1)[1])
    return out


def _gap_note(ex, types=None, where=""):
    v, newest, gap = version_gap(ex, types)
    return ([f"# this export is format v{v}; v{newest} adds{where}: {'; '.join(gap)}. "
             "Deploy the newest mod and export again to get them"] if gap else [])


@dataclass
class Export:
    begin: Record
    head: list        # records before the first SECTION (BEGIN, CAMPAIGN, ENCTEST)
    sections: dict    # name -> (SECTION record, [records])
    spec: dict
    spec_note: str | None


def parse_export(block) -> Export:
    records = [parse_record(b) for b in block if not b.startswith("END|")]
    ex = Export(records[0], [], {}, *load_spec(records[0].value("v")))
    cur = ex.head
    for r in records:
        if r.type == "SECTION":
            cur = []
            ex.sections[r.value("name")] = (r, cur)
        else:
            cur.append(r)
    return ex


def _sub_rules(spec):
    """Sub-record type -> (its field, parent type, parent field), from the first such ref."""
    counted = {t for types in spec["sections"].values() for t in types}
    rules = {}
    for ref in spec["refs"]:
        src, src_f = ref["from"].split(".", 1)
        if not ref.get("list") and len(ref["to"]) == 1 and src not in counted:
            dst, dst_f = ref["to"][0].split(".", 1)
            if dst in counted:
                rules.setdefault(src, (src_f, dst, dst_f))
    return rules


def group_section(recs, spec):
    """Records in their original order, each main record followed by its sub-records.

    A sub-record is a record type not counted in any section whose single-target ref points to a
    counted type (S_ITEM.id -> SOLDIER.id, ...). One whose parent is not in the section stays put.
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
    """Sub-records filed under another main record whose second ref to the same type points at main.

    A pair of soldiers has one S_COHESION, under one of the two (id); mate_id names the other.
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
    """The fields of r to leave out for this visibility, or None to leave the whole record out.

    Spoilers are marked per field ("spoiler") or per record type ("spoilerRecord"). "spoiler" keeps
    only spoilers plus the ref key fields and template (*_t) fields that say what they belong to.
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
    """Append r as visibility allows; note its spoilers and uiHidden fields in marks."""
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


def _footer(marks):
    spoilers, hidden = marks
    return ((["# spoilers (the player cannot know these in the game): " + ", ".join(spoilers)] if spoilers else [])
            + (["# not shown in the game UI (may differ from the screen; see FORMAT.md): " + ", ".join(hidden)]
               if hidden else []))


def _latest(log_path, keys=("v", "seq", "export", "load", "date", "screen", "trigger", "selected_mission")):
    """The latest export and the lines that start get / soldier output."""
    log = locate(log_path)
    ex = parse_export(log.blocks[-1])
    line = "# export " + " ".join(f"{k}={ex.begin.value(k)}" for k in keys if ex.begin.get(k) is not None)
    return log, ex, [x for x in (log.note, line, ex.spec_note) if x]


def read_text(all_exports=False, raw=False, log_path=None, visibility="player") -> str:
    """The latest (or every) complete export, decoded. With visibility "all" this is the output
    of Read-XseExport.ps1; otherwise records and fields are left out as in get."""
    log = locate(log_path)
    out = [log.note, ""] if log.note else []
    for block in log.blocks if all_exports else log.blocks[-1:]:
        spec = load_spec(parse_record(block[0]).value("v"))[0]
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
}


def _real_time_line(log):
    """When the export was written and the log last written, in local time, and how long ago."""
    now = datetime.now()

    def at(t):
        mins = max(0, int((now - t).total_seconds() // 60))
        ago = f"{mins} min" if mins < 120 else f"{mins // 60} h {mins % 60} min"
        return f"{t:%Y-%m-%d %H:%M:%S} ({ago} ago)"
    parts = []
    if log.opened and log.begin_secs and log.begin_secs[-1] is not None:
        parts.append("exported=" + at(log.opened + timedelta(seconds=log.begin_secs[-1])))
    parts.append("log_written=" + at(datetime.fromtimestamp(log.path.stat().st_mtime)))
    return "real_time: " + " ".join(parts) + f" now={now:%Y-%m-%d %H:%M}"


def _selected_mission_line(ex):
    """The MISSION that BEGIN's selected_mission names, as one line (none when there is none)."""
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
    out.append(f"source={log.path.name} old_process={int(bool(log.note))}")
    keys = ("v", "seq", "export", "load", "load_kind", "date", "screen", "trigger", "rewind", "history",
            "selected_mission")
    out.append("export: " + " ".join(f"{k}={ex.begin.value(k)}" for k in keys if ex.begin.get(k) is not None))
    out += _selected_mission_line(ex)
    out.append(_real_time_line(log))
    out += _gap_note(ex)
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
    """A soldier's sub-records with every S_ABIL merged into one S_ABILS, placed first."""
    abils = [k for k in kids if k.type == "S_ABIL"]
    rest = [k for k in kids if k.type != "S_ABIL"]
    if not abils:
        return rest
    # Lists are comma separated; a comma inside a name is escaped so the two lists stay aligned.
    names, temps = (",".join(v.replace(",", "\\u002C") for v in vals) for vals in (
        [query_value(a.get("abil") or "") for a in abils], [a.value("abil_t") for a in abils]))
    line = f"S_ABILS|id={main.value('id')}|abil={names}|abil_t={temps}"
    return [Record("S_ABILS", [("id", main.get("id")), ("abil", None), ("abil_t", None)], line)] + rest


def section_types(spec, name):
    """The record types of a section: the counted ones and their sub-records."""
    counted = spec["sections"].get(name, [])
    return set(counted) | {t for t, (_, dst, _) in _sub_rules(spec).items() if dst in counted}


def _matches(group, ids):
    """The main record has one of ids as an id field (id, *_id) or template name (*_t), or a
    sub-record has one as a template name. A sub-record's id fields name its parent or another
    record (S_BOND.mate_id), so they do not count."""
    main, kids = group
    def has(r, is_key):
        return any(v is not None and is_key(k) and decode(v) in ids for k, v in r.fields)
    return (has(main, lambda k: k == "id" or k.endswith(("_id", "_t")))
            or any(has(r, lambda k: k.endswith("_t")) for r in kids))


def _parse_ids(ids, sections):
    """ids for every section, and ids for one section ("build_items:X" -> {"build_items": {"X"}})."""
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
    v, newest, _ = version_gap(ex)
    newest_spec = load_spec(newest)[0]
    known = list(dict.fromkeys([*ex.spec["sections"], *newest_spec["sections"]]))
    wanted = list(dict.fromkeys(n for s in sections for n in (known if s == "all" else [s])))
    if not wanted:
        return "\n".join(out + ["# no section asked for; sections: " + ", ".join(known)]) + "\n"
    every, scoped = _parse_ids(ids, known)
    any_ids = bool(every or scoped)
    full = full or visibility == "spoiler" or any_ids   # spoilers and picked records are few: show them whole
    omitted, marks, no_match, found = Counter(), ({}, {}), [], False
    for name in wanted:
        ids = every | scoped.get(name, set())   # no id for this section: the whole section
        if name not in known and name not in ex.sections:
            out.append(f"# unknown section '{name}'; sections: " + ", ".join(known))
            continue
        if name not in ex.sections:
            out.append(f"# section '{name}' is not in this export" + (
                f": it is new in a format after v{v} (the newest is v{newest}); deploy the newest mod "
                "and export again" if name not in ex.spec["sections"] else ""))
            continue
        header, recs = ex.sections[name]
        groups = group_section(recs, ex.spec)
        total = len(groups)
        if ids:
            groups = [g for g in groups if _matches(g, ids)]
            if not groups:   # a section named only through "all" is left out silently
                no_match += [name] if name in sections else []
                continue
            found = True
        out.append(header.render())
        if ids:   # count= on the SECTION line is still the whole section's
            out.append(f"# picked by id: {len(groups)} of the {total} record{'s' if total != 1 else ''} "
                       "in this section")
        if name == "missions" and ex.begin.get("selected_mission") is not None:
            out.append(f"# selected_mission={ex.begin.value('selected_mission')}: the mission the player is "
                       "looking at (BEGIN, FORMAT.md selected_mission)")
        out += _gap_note(ex, section_types(newest_spec, name), " to this section")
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
        out.append(f"# no record in {where} has the id or template name {', '.join(asked)} "
                   "(a main record matches by an id field, id or *_id, e.g. MISSION id, ROOM room_id, "
                   "or by a template name, *_t; a sub-record only by a template name, e.g. M_CHOSEN "
                   "chosen_t; the whole group is returned)")
    if omitted:
        out.append(f"# omitted: {', '.join(f'{k}×{v}' for k, v in omitted.items())} ({full_hint} to include)")
    return "\n".join(out + _footer(marks)) + "\n"


def _find_soldiers(groups, key, out):
    """By id, then whole name or nickname, then part of one (any case), then the closest spellings."""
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
        chosen = [g for g in groups if key and match(g[0])]  # an empty key would match everyone
        if chosen:
            return found(how, chosen)
    words = {}  # each name, nickname and word of one -> the soldiers who have it
    for g in groups:
        for n in names(g[0]):
            for w in {n, *n.split()}:
                words.setdefault(w.casefold(), []).append(g)
    close = difflib.get_close_matches(k, words, n=3, cutoff=0.6) if key else []
    chosen = list({id(g[0]): g for w in close for g in words[w]}.values())
    out.append(f"# no soldier with id or name '{key}'")
    return found("by the closest spelling of a name or nickname, a guess", chosen) if chosen else chosen


_LIST_FIELDS = ("id", "name", "nick", "rank", "class", "status")
QUERY_ALIASES = {"S_ABILS": "S_ABIL"}   # query-tool record -> the exported record it merges
FORMAT_PATH = SPEC_PATH.parent.parent / "FORMAT.md"


def _format_doc():
    """FORMAT.md as record rows (type -> table rows) and sections ([heading line, body lines])."""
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
    """Split after each of seps that is not inside （） or ()."""
    parts, cur, depth = [], "", 0
    for ch in text:
        depth = depth + (ch in "（(") - (ch in "）)" and depth > 0)
        cur += ch
        if depth == 0 and ch in seps:
            parts, cur = parts + [cur], ""
    return parts + [cur] if cur.strip() else parts


def _field_clauses(text, word):
    """The sentences of a table cell that name the field; long lists only by the item that names it."""
    out = []
    for s in _split_outside_parens(text, "。；"):
        if not word.search(s):
            continue
        if len(s) < 200:
            out.append(s)
            continue
        items = _split_outside_parens(s, "、")
        for i, item in enumerate(items):
            if word.search(item):   # "a、b（about both）": take the items up to the explanation
                end = next((j for j in range(i, len(items)) if "（" in items[j]), i)
                out.append("".join(items[i:end + 1]).rstrip("、"))
    return [c.strip(" |") for c in out]


def _in_history(sections):
    """For each section: it is a "vN → vM 变更" section or inside one."""
    flags, top = [], None   # top: level of the history section we are in
    for s in sections:
        level = len(s[0]) - len(s[0].lstrip("#"))
        if top is not None and level <= top:
            top = None
        if top is None and re.match(r"#+\s*v\d+ → v\d+", s[0]):
            top = level
        flags.append(top is not None)
    return flags


def _section_text(sections, i):
    """Section i with its subsections."""
    level = len(sections[i][0]) - len(sections[i][0].lstrip("#"))
    end = next((j for j in range(i + 1, len(sections))
                if len(sections[j][0]) - len(sections[j][0].lstrip("#")) <= level), len(sections))
    return "\n".join(line for s in sections[i:end] for line in s).strip()


def explain_text(names) -> str:
    """FORMAT.md on records (SOLDIER), fields (M_ENEMIES.cached_fl, or a bare field name) and sections
    (a heading or part of one): table rows, the sentences that name the field, and pointers to sections."""
    rows, sections = _format_doc()
    headings = [s[0].lstrip("#").strip() for s in sections]
    history = _in_history(sections)
    out = []
    for name in (n.strip() for n in names):
        if not name:
            continue
        rec, dot, rest = name.partition(".")
        if rec.upper() in QUERY_ALIASES:   # a record the query tools build from an exported one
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
                else:   # only the sentences that name the field, with the record's name
                    hits += [f"{t}: {c}" for c in _field_clauses(line.split("|", 2)[2], word)]
        if not hits and rtype:   # the record's row does not name this field
            hits = rows[rtype]
        if not hits:
            part = [i for i, h in enumerate(headings) if name.casefold() in h.casefold()]
            if part:
                out += [_section_text(sections, i) for i in part[:2]]
                continue
            out.append(f"# nothing in FORMAT.md for '{name}'. Records: {', '.join(rows)}. "
                       f"Sections: {', '.join(h for h, old in zip(headings, history) if not old)}")
            continue
        out += hits
        see = [h for s, h, old in zip(sections, headings, history) if not old
               and any(word.search(line) for line in s[1:] if not line.startswith("| `"))]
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
            out.append("# not on the squad select screen: in_squad=1 means the soldiers of the last squad "
                       "who can still go on missions (FORMAT.md, SOLDIER in_squad)")
        if not chosen:
            out.append("# no soldier has in_squad=1")
    else:
        chosen = _find_soldiers(groups, key, out)
        if len(chosen) > 1:   # a short list; the caller asks again by id
            out += [m.render([k for k, _ in m.fields if k not in _LIST_FIELDS]) for m, _ in chosen]
            out.append("# several soldiers match: ask again with one of these ids")
            return "\n".join(out) + "\n"
    out += _gap_note(ex, section_types(load_spec(version_gap(ex)[1])[0], "soldiers"), " to soldiers") if chosen else []
    marks = ({}, {})
    # A pair record of two chosen soldiers (squad) is shown once, under the first.
    rows = [r for m, k in chosen for r in [m] + merge_abilities(m, k) + linked_records(recs, ex.spec, m)]
    rows = list({id(r): r for r in rows}.values())
    shown = [_show(ex, r, visibility, out, marks) for r in rows]
    if chosen and not any(shown):
        out.append("# no spoilers for this soldier")
    return "\n".join(out + _footer(marks)) + "\n"


class Visible:
    """Field values of records after the visibility filter, noting the spoiler and uiHidden fields
    that are actually used (for the footer). Derived tools (roster, briefing) read records only
    through this, so with visibility=player they cannot see a spoiler at all."""

    def __init__(self, ex, visibility):
        self.ex, self.visibility, self.marks = ex, visibility, ({}, {})

    def fields(self, r):
        """{field: decoded value} of r as visibility allows, or None when r is left out."""
        drop = visible_drop(self.ex.spec, r, "all" if self.visibility == "all" else "player")
        if drop is None:
            return None
        return _VisibleFields(self, r, {k: decode(v) for k, v in r.fields if v is not None and k not in drop})

    def note(self, rtype, key):
        rule = self.ex.spec["records"].get(rtype, {})
        if rule.get("spoilerRecord") or key in rule.get("spoiler", ()):
            self.marks[0][rtype if rule.get("spoilerRecord") else f"{rtype}.{key}"] = None
        elif key in rule.get("uiHidden", ()):
            self.marks[1][f"{rtype}.{key}"] = None


class _VisibleFields(dict):
    def __init__(self, vis, r, values):
        super().__init__(values)
        self.vis, self.type = vis, r.type

    def use(self, key, default=""):
        """The value, noting it in the footer marks when it is a spoiler or not shown in the UI."""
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
    """(SOLDIER, sub-records) of the soldiers section; [] when the export has none."""
    if "soldiers" not in ex.sections:
        return []
    return [g for g in group_section(ex.sections["soldiers"][1], ex.spec) if g[0].type == "SOLDIER"]


def roster_order(groups):
    """Soldiers in the barracks (captured soldiers left out) by rank (highest first), then id: the
    order of the roster, whose first N are the main force. FORMAT.md, 主力名单."""
    here = [g for g in groups if g[0].get("captured") != "1"]
    return sorted(here, key=lambda g: (-_int(g[0].value("rank_n")), _int(g[0].value("id"))))


def _field(out_fields, key, value):
    if value is not None and value != "":
        out_fields.append(f"{key}={value}")


def _pv(v):
    """A value as get prints it, for a value that is already decoded."""
    return _UNSAFE.sub(lambda m: {"\\": "\\\\", "\n": "\\n"}.get(m[0], "\\u%04X" % ord(m[0])), v)


def roster_lines(ex, vis, top):
    """ROSTER_MAIN for the first top soldiers in roster order, ROSTER_REST for the others."""
    lines = []
    for n, (main, kids) in enumerate(roster_order(soldier_groups(ex))):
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
            _field(f, "mental", _pv(s.use("mental")))
            _field(f, "will", s.use("will"))
            _field(f, "comint", _pv(s.use("comint")))
            _field(f, "ap", s.use("ap"))
            _field(f, "ap_hidden", s.use("ap_hidden"))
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
            _field(f, "mental", _pv(s.use("mental")))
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
    here = roster_order(groups)
    captured = [g[0].value("id") for g in groups if g[0].get("captured") == "1"]
    out.append(f"# roster: {len(here)} soldiers by rank (highest first), then id; the first "
               f"{min(top, len(here))} are ROSTER_MAIN (top={top}), the rest ROSTER_REST")
    if captured:
        out.append(f"# captured soldiers are not in the roster: {', '.join(captured)} (soldier <id> shows one)")
    vis = Visible(ex, visibility)
    out += roster_lines(ex, vis, top)
    return "\n".join(out + _footer(vis.marks)) + "\n"


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--log-path", help="a Launch.log, a Launch-backup-*.log, or the Logs folder")
    vis = argparse.ArgumentParser(add_help=False, parents=[common])
    vis.add_argument("--visibility", choices=VISIBILITY, default="player",
                     help="player (default): what the player can know; all; spoiler: only what the player cannot know")
    p = argparse.ArgumentParser(description="Read WOTCStrategyExport exports from Launch.log.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read", parents=[vis], help="latest complete export, decoded")
    r.add_argument("--all", action="store_true", help="every export in the log")
    r.add_argument("--raw", action="store_true", help="do not decode \\uXXXX escapes")
    sub.add_parser("status", parents=[common], help="which export is latest and what came after it")
    g = sub.add_parser("get", parents=[vis], help="sections of the latest export")
    g.add_argument("sections", nargs="+", help="section names, or 'all'")
    g.add_argument("--full", action="store_true", help="do not omit long text, base items, completed research")
    g.add_argument("--id", action="append", dest="ids", metavar="ID",
                   help="only the main records with this id (id, *_id) or template name (*_t), or with a "
                        "sub-record that has it as a template name (sub-record id fields do not count), "
                        "each with all its sub-records; repeat for more. SECTION:ID picks only in that "
                        "section; a section no id applies to is returned whole")
    ro = sub.add_parser("roster", parents=[common], help="soldiers by rank, one line each: main force and the rest")
    ro.add_argument("--top", type=int, default=20, help="how many soldiers are the main force (default 20)")
    ro.add_argument("--visibility", choices=("player", "all"), default="player")
    s = sub.add_parser("soldier", parents=[vis], help="one soldier, or 'squad'")
    s.add_argument("who", help="soldier id, name or nickname (or part of one), or 'squad'")
    e = sub.add_parser("explain", help="what FORMAT.md says about records, fields or sections")
    e.add_argument("names", nargs="+", help="SOLDIER, M_ENEMIES.cached_fl, a field name, or a section heading")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        text = {"read": lambda: read_text(a.all, a.raw, a.log_path, a.visibility),
                "status": lambda: status_text(a.log_path),
                "get": lambda: get_text(a.sections, a.full, a.log_path, visibility=a.visibility, ids=a.ids),
                "soldier": lambda: soldier_text(a.who, a.log_path, a.visibility),
                "roster": lambda: roster_text(a.top, a.log_path, a.visibility),
                "explain": lambda: explain_text(a.names)}[a.cmd]()
    except XseError as e:
        print(e)
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
