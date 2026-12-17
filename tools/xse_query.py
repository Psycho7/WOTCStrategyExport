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
from datetime import datetime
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


def scan_log(path: Path) -> Log:
    log = Log(path)
    if not path.is_file():
        return log
    data = path.read_bytes()  # shared access on Windows: the running game is not disturbed
    utf16 = data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
    cur = None
    # Everything after the first "XSE|" of a line, like Read-XseExport.ps1
    for body in re.findall(r"XSE\|([^\r\n]*)", data.decode("utf-16" if utf16 else "utf-8-sig", "replace")):
        if body.startswith("BEGIN|"):
            cur = []
        if body.startswith(("SKIP|", "PHASE|")):  # outside blocks; kept even after an unfinished BEGIN
            log.after.append(body)
        if cur is not None:
            cur.append(body)
            if body.startswith("END|"):
                log.blocks.append(cur)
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


def load_spec(version):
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


def _latest(log_path, keys=("v", "seq", "export", "load", "date", "screen", "trigger")):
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


def status_text(log_path=None) -> str:
    log, ex, _ = _latest(log_path)
    out = [log.note] if log.note else []
    out.append(f"source={log.path.name} old_process={int(bool(log.note))}")
    keys = ("v", "seq", "export", "load", "load_kind", "date", "screen", "trigger", "rewind", "history")
    out.append("export: " + " ".join(f"{k}={ex.begin.value(k)}" for k in keys if ex.begin.get(k) is not None))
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


def get_text(sections, full=False, log_path=None, full_hint="--full", visibility="player") -> str:
    _, ex, out = _latest(log_path)
    known = list(ex.spec["sections"])
    wanted = list(dict.fromkeys(n for s in sections for n in (known if s == "all" else [s])))
    if not wanted:
        return "\n".join(out + ["# no section asked for; sections: " + ", ".join(known)]) + "\n"
    full = full or visibility == "spoiler"   # spoilers are few: show them whole
    omitted, marks = Counter(), ({}, {})
    for name in wanted:
        if name not in known and name not in ex.sections:
            out.append(f"# unknown section '{name}'; sections: " + ", ".join(known))
            continue
        if name not in ex.sections:
            out.append(f"# section '{name}' is not in this export")
            continue
        header, recs = ex.sections[name]
        out.append(header.render())
        n = 0
        for main, kids in group_section(recs, ex.spec):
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
    if omitted:
        out.append(f"# omitted: {', '.join(f'{k}×{v}' for k, v in omitted.items())} ({full_hint} to include)")
    return "\n".join(out + _footer(marks)) + "\n"


def _find_soldiers(groups, key, out):
    """By id, then whole name or nickname, then part of one (any case), then the closest spellings."""
    def names(m):
        return [n for n in (m.value("name"), m.value("nick")) if n]
    k = key.casefold()
    for match in (lambda m: m.get("id") == key,
                  lambda m: key in names(m),
                  lambda m: any(k in n.casefold() for n in names(m))):
        chosen = [g for g in groups if key and match(g[0])]  # an empty key would match everyone
        if chosen:
            return chosen
    words = {}  # each name, nickname and word of one -> the soldiers who have it
    for g in groups:
        for n in names(g[0]):
            for w in {n, *n.split()}:
                words.setdefault(w.casefold(), []).append(g)
    close = difflib.get_close_matches(k, words, n=3, cutoff=0.6) if key else []
    chosen = list({id(g[0]): g for w in close for g in words[w]}.values())
    out.append(f"# no soldier with id or name '{key}'" + ("; the closest names:" if chosen else ""))
    return chosen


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
    marks = ({}, {})
    # A pair record of two chosen soldiers (squad) is shown once, under the first.
    rows = [r for m, k in chosen for r in [m] + merge_abilities(m, k) + linked_records(recs, ex.spec, m)]
    rows = list({id(r): r for r in rows}.values())
    shown = [_show(ex, r, visibility, out, marks) for r in rows]
    if chosen and not any(shown):
        out.append("# no spoilers for this soldier")
    return "\n".join(out + _footer(marks)) + "\n"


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
    s = sub.add_parser("soldier", parents=[vis], help="one soldier, or 'squad'")
    s.add_argument("who", help="soldier id, name or nickname (or part of one), or 'squad'")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        text = {"read": lambda: read_text(a.all, a.raw, a.log_path, a.visibility),
                "status": lambda: status_text(a.log_path),
                "get": lambda: get_text(a.sections, a.full, a.log_path, visibility=a.visibility),
                "soldier": lambda: soldier_text(a.who, a.log_path, a.visibility)}[a.cmd]()
    except XseError as e:
        print(e)
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
