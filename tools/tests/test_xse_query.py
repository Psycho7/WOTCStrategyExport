"""Tests for tools/xse_query.py, using only the standard library.

Run with:
    python -m unittest discover -s tools/tests -p "test_*.py"

Test logs are written to a temporary folder.
"""
import codecs
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import xse_query as xq  # noqa: E402
import xse_report as xr  # noqa: E402

V = xq.load_spec()["version"]   # Single format version supported by these tools.
BEGIN = (f"BEGIN|v={V}|seq={{seq}}|trigger=avenger_open|date=2035-03-01T07:00|history=100|realtime=3|load=1"
         "|load_kind=save|rewind=0|campaign_changed=0|screen={screen}")
CAMPAIGN = "CAMPAIGN|campaign=2026.12.08-19.26.09|difficulty=\\u8001\\u5175"


def export(seq=1, screen="UIFacilityGrid"):
    body = [
        BEGIN.format(seq=seq, screen=screen),
        CAMPAIGN,
        "ENCTEST|raw=x|esc=x",
        "SECTION|name=resources|count=1",
        "RESOURCES|supplies=100|intel=5",
        "SECTION|name=inventory|count=2",
        "INV|item=\\u5251|item_t=Sword_CV|qty=inf|infinite=1",
        "INV|item=\\u624B\\u96F7|item_t=FragGrenade|qty=3",
        "SECTION|name=soldiers|count=2",
        "S_ITEM|id=2|slot=eInvSlot_Armor|item=a|item_t=KevlarArmor",  # before its soldier
        "SOLDIER|id=1|name=Ann|nick=\\u4E00|in_squad=1",
        "S_ABIL|id=1|abil=Foo, Bar|abil_t=FooBar",
        "S_ITEM|id=1|slot=eInvSlot_Utility|item=b|item_t=Medikit",
        "S_ABIL|id=1|abil=\\u65A9\\u6740|abil_t=SwordSlice",
        "SOLDIER|id=2|name=Bob|nick=|in_squad=0",
        "S_BOND|id=2|mate_id=1|mate=Ann|level=1",
        "SECTION|name=research|count=2",
        "RESEARCH|science=10|shadow_chamber=0",
        "R_AVAIL|list=labs|tech=T|tech_t=T1|summary=long \\u007C text\\nline2",
        "R_DONE|tech=D|tech_t=D1",
        "SECTION|name=proving_ground|count=0|status=no_facility",
        "PG|rate=1|discount_pct=0",
    ]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def cohesion_export(seq=1):
    """Build an export where soldiers 1 and 2 share one S_COHESION under soldier 1, soldier 3 has none, and threats has a ruler."""
    body = [
        BEGIN.format(seq=seq, screen="UISquadSelect"),
        "SECTION|name=soldiers|count=3",
        "SOLDIER|id=1|name=Ann|nick=|in_squad=1",
        "S_COHESION|id=1|mate_id=2|mate=Bob|level=0|cohesion=12|threshold=30|compat=1.2000"
        "|compat_label=High (6.0)",
        "SOLDIER|id=2|name=Bob|nick=|in_squad=1",
        "SOLDIER|id=3|name=Cid|nick=|in_squad=0",
        "SECTION|name=threats|count=1",
        "RULER|ruler=Viper King|ruler_t=ViperKing|seen=1|defeated=1",
    ]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def body(text):
    """Return the record lines of text, skipping "#" comment lines."""
    return [l for l in text.splitlines() if not l.startswith("#")]


def log_text(*bodies):
    lines = ["Log: Log file open, 12/17/26 11:00:00", "Init: synthetic"]
    lines += [f"[0006.{i:02d}] XSE: XSE|{b}" for i, b in enumerate(bodies)]
    return "\r\n".join(lines) + "\r\n"


def frozen_now(now):
    """Patch xse_query.datetime so datetime.now() returns the naive local time now."""
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return now
    return mock.patch.object(xq, "datetime", Frozen)


class TempLogs(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xse_query_test_"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, name, *bodies, mtime=None):
        p = self.dir / name
        p.write_bytes(log_text(*bodies).encode("utf-8"))
        if mtime is not None:
            os.utime(p, (mtime, mtime))
        return p

    def launch(self, *bodies):
        return str(self.write("Launch.log", *bodies))


class DecodeTest(unittest.TestCase):
    def test_escapes(self):
        self.assertEqual(xq.decode("a\\u4E00b"), "a一b")
        self.assertEqual(xq.decode("x\\ny"), "x\ny")
        self.assertEqual(xq.decode("x\\\\u4E00"), "x\\u4E00")
        self.assertEqual(xq.decode("\\u007C\\u003D"), "|=")
        self.assertEqual(xq.decode("\\uZZZZ"), "\\uZZZZ")
        self.assertEqual(xq.decode("end\\u12"), "end\\u12")

    def test_surrogate_pair(self):
        self.assertEqual(xq.decode("\\uD83D\\uDE00"), "\U0001F600")

    def test_query_value_stays_on_one_line(self):
        self.assertEqual(xq.query_value("a\\u007Cb\\nc\\\\d\\u4E00"), "a\\u007Cb\\nc\\\\d一")


def escape_export(seq=1):
    """Build a soldier export containing every escape type.

    Includes pipe, backslash, newline, tab, "=", a surrogate pair, and a literal "\\u4E00"
    that must stay intact (decoding it twice would turn it into 一).
    """
    body = [
        BEGIN.format(seq=seq, screen="UISquadSelect"),
        "SECTION|name=soldiers|count=1",
        "SOLDIER|id=1|name=Pipe\\u007Cname|nick=back\\\\slash|rank=R|rank_n=1|class=\\\\u4E00 \\u4E00 \\uD83D\\uDE00 x\\u003Dy"
        "|status=a\\nb\\u0009c|in_squad=1",
        "S_ABIL|id=1|abil=\\\\u4E00, x|abil_t=A",
        "S_ITEM|id=1|slot=eInvSlot_Utility|item=Med\\u007Ckit|item_t=Medikit",
    ]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


class EscapeTest(unittest.TestCase):
    """Verify escape handling end to end in get, soldier, and roster, not only in decode."""

    SOLDIER = ("SOLDIER|id=1|name=Pipe\\u007Cname|nick=back\\\\slash|rank=R|rank_n=1"
               "|class=\\\\u4E00 一 \U0001F600 x=y|status=a\\nb\\u0009c|in_squad=1")
    REST = ["S_ABILS|id=1|abil=\\\\u4E00\\u002C x|abil_t=A",
            "S_ITEM|id=1|slot=eInvSlot_Utility|item=Med\\u007Ckit|item_t=Medikit"]

    def setUp(self):
        tmp = Path(tempfile.mkdtemp(prefix="xse_query_test_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        self.path = tmp / "Launch.log"
        self.path.write_bytes(log_text(*escape_export()).encode("utf-8"))

    def test_get_and_soldier(self):
        get = body(xq.get_text(["soldiers"], log_path=str(self.path)))
        self.assertEqual(get, ["SECTION|name=soldiers|count=1", self.SOLDIER] + self.REST)
        for who in ("1", "squad"):
            with self.subTest(who=who):
                self.assertEqual(body(xq.soldier_text(who, log_path=str(self.path))), [self.SOLDIER] + self.REST)

    def test_roster(self):
        self.assertEqual(body(xq.roster_text(top=0, log_path=str(self.path))), [
            "ROSTER_REST|id=1|name=Pipe\\u007Cname|nick=back\\\\slash|rank=R|rank_n=1"
            "|class=\\\\u4E00 一 \U0001F600 x=y|status=a\\nb\\u0009c"])

    def test_read_decodes_everything(self):
        out = xq.read_text(log_path=str(self.path))
        self.assertIn("SOLDIER|id=1|name=Pipe|name|nick=back\\slash|rank=R|rank_n=1"
                      "|class=\\u4E00 一 \U0001F600 x=y|status=a\nb\tc|in_squad=1\n", out)


class ReadTest(TempLogs):
    def test_latest_and_all(self):
        path = self.launch(*export(1), *export(2))
        latest = xq.read_text(log_path=path).splitlines()
        self.assertTrue(latest[0].startswith(f"BEGIN|v={V}|seq=2"))
        self.assertEqual(latest[1], "CAMPAIGN|campaign=2026.12.08-19.26.09|difficulty=老兵")
        self.assertEqual(latest[-1], "")
        everything = xq.read_text(all_exports=True, log_path=path).splitlines()
        self.assertEqual(sum(1 for l in everything if l.startswith("BEGIN|")), 2)

    def test_raw(self):
        out = xq.read_text(raw=True, log_path=self.launch(*export()))
        self.assertIn("difficulty=\\u8001\\u5175", out)

    def test_incomplete_block_is_ignored(self):
        path = self.launch(*export(1), *export(2)[:5])
        self.assertTrue(xq.read_text(log_path=path).startswith(f"BEGIN|v={V}|seq=1"))

    def test_log_folder_as_path(self):
        self.launch(*export(3))
        self.assertTrue(xq.read_text(log_path=str(self.dir)).startswith(f"BEGIN|v={V}|seq=3"))

    def test_backup_fallback(self):
        now = time.time()
        self.write("Launch-backup-2026.12.15-10.00.00.log", *export(1), mtime=now - 100)
        self.write("Launch-backup-2026.12.16-10.00.00.log", *export(7), mtime=now - 50)
        self.write("Launch-backup-2026.12.17-10.00.00.log", "SKIP|trigger=x|reason=not_in_strategy")
        path = self.launch("PHASE|phase=tactical|seq=1|campaign=c|date=d")
        lines = xq.read_text(log_path=path).splitlines()
        self.assertTrue(lines[0].startswith("# Launch.log has no complete export. Reading an earlier "
                                            "game process's log: Launch-backup-2026.12.16-10.00.00.log"))
        self.assertEqual(lines[1], "")
        self.assertTrue(lines[2].startswith(f"BEGIN|v={V}|seq=7"))

    def test_no_backup_fallback_for_other_files(self):
        self.write("Launch-backup-2026.12.16-10.00.00.log", *export(7))
        other = self.write("other.log", "SKIP|trigger=x|reason=not_in_strategy")
        with self.assertRaises(xq.XseError):
            xq.read_text(log_path=str(other))

    def test_missing(self):
        with self.assertRaisesRegex(xq.XseError, "does not exist"):
            xq.read_text(log_path=str(self.dir / "Launch.log"))


class DocumentsFolderTest(unittest.TestCase):
    """Without --log-path or XSE_LOG_DIR, Windows asks the shell for the Documents folder."""

    def assert_hint(self):
        env = {k: v for k, v in os.environ.items() if k != "XSE_LOG_DIR"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(xq.os, "name", "nt"):
            with self.assertRaisesRegex(xq.XseError, "pass --log-path, or set XSE_LOG_DIR"):
                xq.resolve_log_path(None)

    def test_no_ctypes(self):
        with mock.patch.dict(sys.modules, {"ctypes": None}):   # import ctypes raises ImportError
            self.assert_hint()

    def test_shell_call_fails(self):
        broken = mock.MagicMock()
        broken.windll.shell32.SHGetFolderPathW.side_effect = OSError("blocked")
        with mock.patch.dict(sys.modules, {"ctypes": broken}):
            self.assert_hint()


class StatusTest(TempLogs):
    def test_nothing_after(self):
        out = xq.status_text(self.launch(*export(4)))
        self.assertIn("source=Launch.log old_process=0", out)
        self.assertIn(f"export: v={V} seq=4 load=1 load_kind=save", out)
        self.assertIn("campaign=2026.12.08-19.26.09", out)
        self.assertIn("after_export: none", out)
        self.assertIn("does not mean the game state is unchanged", out)

    def test_last_line_after_export(self):
        path = self.launch("SKIP|trigger=a|reason=unchanged|load=1|history=1", *export(4),
                           "SKIP|trigger=avenger_focus|reason=unchanged|load=1|history=100",
                           "SKIP|trigger=geoscape_focus|reason=not_on_trigger_screen|screen=UIAlert")
        out = xq.status_text(path)
        self.assertIn("after_export: SKIP|trigger=geoscape_focus|reason=not_on_trigger_screen|screen=UIAlert", out)
        self.assertIn("things may have changed", out)

    def test_after_export_in_flight(self):
        line = "SKIP|trigger=geoscape_focus|reason=in_flight"
        out = xq.status_text(self.launch(*export(4), line))
        self.assertIn("after_export: " + line, out)
        self.assertIn("was flying", out)

    def test_phase(self):
        out = xq.status_text(self.launch(*export(4), "PHASE|phase=tactical|seq=5|campaign=c|date=d"))
        self.assertIn("after_export: PHASE|phase=tactical", out)
        self.assertIn("out of date", out)

    def test_backup_uses_current_log_lines(self):
        self.write("Launch-backup-2026.12.16-10.00.00.log", *export(7), "SKIP|trigger=a|reason=unchanged")
        out = xq.status_text(self.launch("PHASE|phase=tactical|seq=1|campaign=c|date=d"))
        self.assertTrue(out.startswith("# Launch.log has no complete export"))
        self.assertIn("old_process=1", out)
        self.assertIn("after_export: PHASE|phase=tactical", out)

    def test_backup_passed_directly(self):
        # Even when opened directly, a backup is still an earlier process's log; only fallback adds the note.
        path = self.write("Launch-backup-2026.12.16-10.00.00.log", *export(7))
        out = xq.status_text(str(path))
        self.assertTrue(out.startswith("source=Launch-backup-2026.12.16-10.00.00.log old_process=1\n"))

    def test_open_block(self):
        out = xq.status_text(self.launch(*export(1), *export(2)[:4]))
        self.assertIn("seq=1", out)
        self.assertIn("started but not finished", out)

    def test_only_xse_log_lines(self):
        # A line that merely quotes "XSE|BEGIN" is not an export line, so it leaves no open block.
        out = xq.status_text(str(TOOLS / "tests" / "check-valid.txt"))
        self.assertIn("seq=4", out)
        self.assertNotIn("started but not finished", out)

    def test_lines_without_timestamp(self):
        text = "Log: Log file open, 12/17/26 11:00:00\r\n" + "".join(f"XSE: XSE|{b}\r\n" for b in export(5))
        (self.dir / "Launch.log").write_bytes(text.encode("utf-8"))
        log = xq.latest_export(str(self.dir / "Launch.log"))
        self.assertIsNone(log.exported)
        self.assertEqual(log.block, export(5))   # no trailing "\r"
        self.assertIn("seq=5", xq.status_text(str(self.dir / "Launch.log")))

    def test_phase_after_aborted_export(self):
        # An unfinished export without END must not hide lines logged after it.
        path = self.launch(*export(1), *export(2)[:4], "PHASE|phase=tactical|seq=3|campaign=c|date=d")
        out = xq.status_text(path)
        self.assertIn("seq=1", out)
        self.assertIn("after_export: PHASE|phase=tactical|seq=3", out)
        self.assertEqual(xq.read_text(log_path=path).splitlines()[0].split("|")[2], "seq=1")


def marks(latest):
    """Return everything the log-reading code tells about the latest export, for comparing two reads."""
    return (latest.path, latest.block, latest.exported, latest.after, latest.open_block, latest.backup, latest.note)


class LatestExportTest(TempLogs):
    """latest_export reads the log from its end; it must agree with the full read of export_history."""

    PHASE = "PHASE|phase=tactical|seq=9|campaign=c|date=d"
    SKIP = "SKIP|trigger=a|reason=unchanged"
    BACKUP = "Launch-backup-2026.12.16-10.00.00.log"

    def check(self, path=None):
        """Return the latest export after checking that both entry points agree on it."""
        path = str(path or self.dir / "Launch.log")
        latest, history = xq.latest_export(path), xq.export_history(path)
        self.assertEqual(marks(latest), marks(history.latest))
        self.assertEqual(latest.block, history.blocks[-1])
        self.assertEqual(len(history.blocks), len(history.phase_after))
        return latest

    def fast(self):
        """Fail when the latest export is found by a full scan instead of from the end of the log."""
        return mock.patch.object(xq, "_scan_all", side_effect=AssertionError("full scan"))

    def raw(self, data, name="Launch.log"):
        p = self.dir / name
        p.write_bytes(data)
        return p

    def test_reads_from_the_end(self):
        path = self.launch(*export(1), *export(2), self.SKIP)
        with self.fast():
            latest = xq.latest_export(path)
        self.assertEqual((latest.block, latest.after, latest.open_block), (export(2), [self.SKIP], False))
        # BEGIN of export 2 is line len(export(1)), written at 6.<line> seconds after the log was opened.
        self.assertEqual(latest.exported, datetime(2026, 12, 17, 11, 0, 6, len(export(1)) * 10000))
        self.check()

    def test_unfinished_after_latest(self):
        self.launch(*export(1), self.SKIP, *export(2)[:4], self.PHASE, self.SKIP)
        latest = self.check()
        self.assertEqual((latest.block, latest.after, latest.open_block),
                         (export(1), [self.SKIP, self.PHASE, self.SKIP], True))

    def test_end_without_begin(self):
        end = "END|seq=8|lines=3"
        for name, bodies in {"before": [end, *export(1)], "after": [*export(1), end], "both": [end, *export(1), end, end],
                             "after with lines": [*export(1), self.SKIP, end, self.PHASE]}.items():
            with self.subTest(name):
                path = self.launch(*bodies)
                with self.fast():
                    self.assertEqual(xq.latest_export(path).block, export(1))
                self.check()
        self.assertEqual(self.check().after, [self.SKIP, self.PHASE])
        with self.assertRaisesRegex(xq.XseError, "No complete XSE export"):
            xq.latest_export(self.launch(end, self.SKIP, end))

    def test_interrupted_block(self):
        self.launch(*export(1), *export(2)[:5], *export(3))
        latest = self.check()
        self.assertEqual((latest.block, latest.open_block), (export(3), False))
        self.assertEqual(xq.export_history(str(self.dir / "Launch.log")).blocks, [export(1), export(3)])

    def test_quoted_markers(self):
        quotes = ("Log: quoted [0001.00] XSE: XSE|END|seq=7|lines=2", "ScriptLog: XSE: XSE|BEGIN|v=1|seq=7",
                  "[0001.00] XSE: XSE|NOTE|text=[0001.00] XSE: XSE|END|seq=7", "[0001.00] XSE: XSE|NOTE|text=XSE: XSE|BEGIN|v=1",
                  "[0001.00] XSE: XSE|NOTE|text=XSE: XSE|END|a=XSE: XSE|BEGIN|b=XSE: XSE|END|")
        lines = log_text(*export(1), *export(2)).split("\r\n")
        inside = lines.index(next(l for l in lines if "|seq=2|" in l)) + 3
        after = len(lines) - 1
        for at in (inside, after):
            for quote in (*quotes, "\r\n".join(quotes)):
                with self.subTest(at=at, quote=quote):
                    text = "\r\n".join([*lines[:at], quote, *lines[at:]])
                    path = self.raw(text.encode("utf-8"))
                    with self.fast():
                        latest = xq.latest_export(str(path))
                    self.assertEqual([b for b in latest.block if not b.startswith("NOTE|")], export(2))
                    self.assertFalse(latest.open_block)
                    self.check()

    def test_no_complete_export(self):
        logs = {"unfinished": log_text(self.SKIP, *export(3)[:4], self.PHASE).encode(), "no xse": b"Log: hi\r\n",
                "empty": b"", "missing": None}
        for name, data in logs.items():
            with self.subTest(name):
                for p in self.dir.iterdir():
                    p.unlink()
                path = str(self.dir / "Launch.log") if data is None else str(self.raw(data))
                for load in (xq.latest_export, xq.export_history):
                    with self.assertRaises(xq.XseError) as e:
                        load(path)
                    self.assertEqual("does not exist" in str(e.exception), data is None)
                self.write(self.BACKUP, *export(7), self.SKIP)
                self.raw(b"", "Launch-backup-2026.12.17-10.00.00.log")   # Newer, but has no export.
                latest = self.check()
                self.assertEqual((latest.path.name, latest.block, latest.backup), (self.BACKUP, export(7), True))
                self.assertTrue(latest.note.startswith("# Launch.log has no complete export"))
                self.assertIn(self.BACKUP, latest.note)
                unfinished = name == "unfinished"
                self.assertEqual(latest.after, [self.SKIP, self.SKIP, self.PHASE] if unfinished else [self.SKIP])
                self.assertEqual(latest.open_block, unfinished)

    def test_encodings(self):
        text = log_text(*export(1), *export(2), self.SKIP).replace("name=Ann", "name=\u5b89")
        first_line = "".join(f"[0001.00] XSE: XSE|{b}\r\n" for b in export(2))
        for codec in ("utf-8", "utf-8-sig", "utf-16"):   # utf-16 writes a BOM.
            for name, t, opened in (("whole", text, True), ("export on the first line", first_line, False)):
                with self.subTest(codec=codec, log=name):
                    self.raw(t.encode(codec))
                    latest = self.check()
                    self.assertEqual(latest.block[0], export(2)[0])
                    self.assertEqual(latest.exported is not None, opened)
        self.raw(codecs.BOM_UTF16_BE + text.encode("utf-16-be"))
        self.assertIn("name=\u5b89", "\n".join(self.check().block))
        self.raw(text.encode("utf-8").replace(b"name=Bob", b"name=\xff\xe5"))   # invalid UTF-8
        self.assertIn("name=\ufffd\ufffd", "\n".join(self.check().block))

    def test_history_sees_older_exports(self):
        path = self.launch(*export(1), self.PHASE, *export(2), *export(3))
        history = xq.export_history(path)
        self.assertEqual((history.blocks, history.phase_after), ([export(1), export(2), export(3)], [True, False, False]))
        self.assertEqual(xq.read_text(all_exports=True, log_path=path).count("BEGIN|"), 3)
        self.assertEqual(xq.read_text(log_path=path).count("BEGIN|"), 1)

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to empty a mapped file")
    def test_log_is_unmapped(self):
        path = Path(self.launch(*export(1)))
        latest = xq.latest_export(str(path))
        # Not os.truncate: on a mapped file it does nothing and raises no error.
        with open(path, "wb"):
            pass
        self.assertEqual(path.stat().st_size, 0)
        self.assertEqual(latest.block, export(1))

    def test_log_cannot_be_mapped(self):
        path = self.launch(*export(1), *export(2), self.SKIP)
        with mock.patch.object(xq.mmap, "mmap", side_effect=OSError(22, "cannot map")):
            self.assertEqual(self.check().block, export(2))
            self.assertIn("seq=2", xq.status_text(path))

    def test_latest_start_takes_bytes(self):
        data = log_text(*export(1), *export(2)).encode("utf-8")
        start = xq._latest_start(data)
        self.assertTrue(data[start:].startswith(b"[0006."))
        self.assertEqual(data[start:].count(b"XSE|BEGIN|"), 1)
        self.assertIn(b"|seq=2|", data[start:].split(b"\n")[0])

    def test_random_logs_cut_anywhere(self):
        rng = random.Random(1228)
        pool = [*["BEGIN|v=1|seq=1", "END|seq=1|lines=2"] * 3, "SKIP|reason=unchanged", self.PHASE, "INV|item=\u5251",
                "NOTE|text=XSE: XSE|END|x", "NOTE|text=[0001.00] XSE: XSE|BEGIN|x"]
        plain = ["Log: other", "Log: XSE: XSE|END|x", "", "\r[0001.00] XSE: XSE|END|x"]
        name = self.dir / "Launch.log"
        found = 0
        for _ in range(60):
            lines = ["Log: Log file open, 12/17/26 11:00:00"] if rng.random() < 0.8 else []
            for i in range(rng.randrange(1, 30)):
                stamp = rng.choice((f"[{i:04d}.50] ", "", "[x] "))
                lines.append(rng.choice(plain) if rng.random() < 0.2 else f"{stamp}XSE: XSE|{rng.choice(pool)}")
            text = rng.choice(("\r\n", "\n")).join(lines) + "\n"
            data = text.encode(rng.choice(("utf-8", "utf-8-sig")))
            for cut in {len(data), *(rng.randrange(len(data)) for _ in range(12))}:
                name.write_bytes(data[:cut])
                fast, full = xq._scan_latest(name).latest, xq._scan_all(name).latest
                self.assertEqual(marks(fast), marks(full), data[:cut])
                found += fast.block is not None
        self.assertGreater(found, 300)   # Enough logs had a complete export to compare.


class GetTest(TempLogs):
    def test_default_omits(self):
        lines = xq.get_text(["inventory", "research"], log_path=self.launch(*export())).splitlines()
        self.assertEqual(lines[0], f"# export v={V} seq=1 load=1 date=2035-03-01T07:00 screen=UIFacilityGrid "
                                   "trigger=avenger_open")
        self.assertNotIn("Sword_CV", "\n".join(lines))
        self.assertIn("INV|item=手雷|item_t=FragGrenade|qty=3", lines)
        self.assertIn("RESEARCH|science=10|shadow_chamber=0", lines)
        self.assertIn("R_AVAIL|list=labs|tech=T|tech_t=T1", lines)
        self.assertFalse(any(l.startswith("R_DONE") for l in lines))
        self.assertEqual(lines[-2:], ["# omitted: INV infinite=1×1, summary×1, R_DONE×1 (--full to include)",
                                      "# not shown in the game UI (may differ from the screen; see FORMAT.md): "
                                      "RESEARCH.science"])

    def test_full(self):
        out = xq.get_text(["research"], full=True, log_path=self.launch(*export()))
        self.assertIn("R_AVAIL|list=labs|tech=T|tech_t=T1|summary=long \\u007C text\\nline2", out)
        self.assertIn("R_DONE|tech=D|tech_t=D1", out)
        self.assertNotIn("# omitted", out)

    def test_sub_records_follow_their_record(self):
        lines = body(xq.get_text(["soldiers"], log_path=self.launch(*export())))
        types = [l.split("|", 1)[0] for l in lines[1:]]
        self.assertEqual(types, ["SOLDIER", "S_ABILS", "S_ITEM", "SOLDIER", "S_ITEM", "S_BOND"])
        self.assertIn("S_ABILS|id=1|abil=Foo\\u002C Bar,斩杀|abil_t=FooBar,SwordSlice", lines)

    def test_unknown_empty_and_all(self):
        path = self.launch(*export())
        out = xq.get_text(["nope", "proving_ground", "missions"], log_path=path)
        self.assertIn("# unknown section 'nope'; sections: resources, inventory,", out)
        self.assertIn("SECTION|name=proving_ground|count=0|status=no_facility", out)
        self.assertIn("PG|rate=1|discount_pct=0", out)
        self.assertIn("# section 'missions' is not in this export", out)
        everything = xq.get_text(["all"], log_path=path)
        self.assertIn("SECTION|name=resources|count=1", everything)
        self.assertIn("SECTION|name=research|count=2", everything)

    def test_empty_section(self):
        body = export()
        body.insert(-1, "SECTION|name=missions|count=0")
        out = xq.get_text(["missions"], log_path=self.launch(*body))
        self.assertIn("# section 'missions' is empty", out)

    def test_ui_hidden_footer(self):  # INV.infinite is marked uiHidden in the spec.
        path = self.launch(*export())
        full = xq.get_text(["inventory"], full=True, log_path=path)
        short = xq.get_text(["inventory"], log_path=path)
        self.assertIn("# not shown in the game UI (may differ from the screen; see FORMAT.md): INV.infinite", full)
        self.assertNotIn("not shown in the game UI", short)

    def test_backup_note_comes_first(self):
        self.write("Launch-backup-2026.12.16-10.00.00.log", *export(7))
        out = xq.get_text(["resources"], log_path=self.launch()).splitlines()
        self.assertTrue(out[0].startswith("# Launch.log has no complete export"))
        self.assertTrue(out[1].startswith(f"# export v={V} seq=7"))


class SoldierTest(TempLogs):
    def test_by_id_and_name(self):
        path = self.launch(*export())
        by_id = xq.soldier_text("2", log_path=path)
        self.assertIn("# matched '2' by id: 1 soldier\n", by_id)
        self.assertEqual([l.split("|", 1)[0] for l in body(by_id)], ["SOLDIER", "S_ITEM", "S_BOND"])
        by_nick = xq.soldier_text("一", log_path=path)
        self.assertIn("# matched '一' by whole name or nickname: 1 soldier\n", by_nick)
        self.assertEqual(body(by_nick), body(xq.soldier_text("1", log_path=path)))
        self.assertIn("# no soldier with id or name 'zed'\n", xq.soldier_text("zed", log_path=path))
        empty = xq.soldier_text(" ", log_path=path)
        self.assertIn("# no soldier with id or name ''", empty)
        self.assertNotIn("SOLDIER|", empty)

    def test_pair_record_under_both_soldiers(self):  # One S_COHESION per pair is stored under the lower soldier id.
        path = self.launch(*cohesion_export())
        cohesion = "S_COHESION|id=1|mate_id=2|mate=Bob|level=0|cohesion=12|threshold=30|compat=1.2000"
        for who in ("1", "2"):
            with self.subTest(who=who):
                text = xq.soldier_text(who, log_path=path)
                out = body(text)
                self.assertEqual([l.split("|", 1)[0] for l in out], ["SOLDIER", "S_COHESION"])
                self.assertTrue(out[1].startswith(cohesion))
                self.assertIn("S_COHESION.cohesion", text.splitlines()[-1])
        squad = xq.soldier_text("squad", log_path=path)
        self.assertEqual(squad.count("S_COHESION|"), 1)
        self.assertNotIn("S_COHESION", xq.soldier_text("3", log_path=path))
        self.assertIn("RULER|ruler=Viper King|ruler_t=ViperKing|seen=1|defeated=1",
                      xq.get_text(["threats"], log_path=path))

    def test_part_of_name_and_close_spelling(self):
        path = self.launch(*export())
        part = xq.soldier_text("aN", log_path=path)
        self.assertIn("# matched 'aN' by part of a name or nickname (case ignored): 1 soldier\n", part)
        self.assertEqual(body(part), body(xq.soldier_text("1", log_path=path)))
        close = xq.soldier_text("Bobb", log_path=path)
        self.assertIn("# no soldier with id or name 'Bobb'\n# matched 'Bobb' by the closest spelling", close)
        self.assertTrue(body(close)[0].startswith("SOLDIER|id=2|"))
        self.assertNotIn("SOLDIER|id=1|", close)

    def test_several_matches_are_listed(self):
        bodies = [l.replace("name=Bob", "name=Bobann") for l in export()]
        out = xq.soldier_text("an", log_path=self.launch(*bodies))
        self.assertIn("# matched 'an' by part of a name or nickname (case ignored): 2 soldiers\n", out)
        self.assertEqual(body(out), ["SOLDIER|id=1|name=Ann|nick=一", "SOLDIER|id=2|name=Bobann|nick="])
        self.assertTrue(out.endswith("# several soldiers match: ask again with one of these ids\n"))

    def test_squad(self):
        out = xq.soldier_text("squad", log_path=self.launch(*export()))
        self.assertIn("# not on the squad select screen", out)
        self.assertIn("SOLDIER|id=1|", out)
        self.assertNotIn("SOLDIER|id=2|", out)
        on_screen = xq.soldier_text("squad", log_path=self.launch(*export(screen="UISquadSelect")))
        self.assertNotIn("# not on the squad select screen", on_screen)


class CommandLineTest(TempLogs):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(TOOLS / "xse_query.py"), *args],
                              capture_output=True, encoding="utf-8")

    def test_get(self):
        r = self.run_cli("get", "resources", "--log-path", self.launch(*export()))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("RESOURCES|supplies=100|intel=5", r.stdout)

    def test_not_found(self):
        r = self.run_cli("read", "--log-path", self.launch("SKIP|trigger=x|reason=not_in_strategy"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("No complete XSE export found", r.stdout)


def spoiler_export(seq=1):
    """Build an export with a spoiler field on M_ENEMIES, a spoiler record, and a uiHidden-only field on a soldier (perfect_missions)."""
    body = [
        BEGIN.format(seq=seq, screen="UIMission_GOps"),
        "SECTION|name=soldiers|count=1",
        "SOLDIER|id=1|name=Ann|nick=|in_squad=1",
        "S_TRAIT|id=1|trait=Fear|trait_t=FearOfFire|perfect_missions=2|desc=d",
        "S_TRAIT_PENDING|id=1|trait=Cautious|trait_t=Trait_Cautious|desc=d",
        "SECTION|name=missions|count=1",
        "MISSION|id=4|source=GOPS|squad_max=5",
        "M_ENEMIES|id=4|status=ok|count=6|types=T|types_t=AdvTrooperM1|unknown_types=1|cached_fl=2"
        "|cached_al=1|shadow_count=6|shadow_crew=T, ?",
    ]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


class VisibilityTest(TempLogs):
    def setUp(self):
        super().setUp()
        self.path = self.launch(*spoiler_export())

    def test_player_by_default(self):
        out = xq.get_text(["soldiers", "missions"], full=True, log_path=self.path)
        self.assertIn("S_TRAIT|id=1|trait=Fear|trait_t=FearOfFire|perfect_missions=2|desc=d", out)
        self.assertIn("M_ENEMIES|id=4|status=ok|cached_fl=2|cached_al=1|shadow_count=6|shadow_crew=T, ?", out)
        self.assertNotIn("S_TRAIT_PENDING", out)
        self.assertNotIn("spoiler", out)  # Footers never hint at hidden spoilers.
        self.assertIn("# not shown in the game UI (may differ from the screen; see FORMAT.md): S_TRAIT.perfect_missions, "
                      "MISSION.squad_max, M_ENEMIES.cached_fl, M_ENEMIES.cached_al", out)
        self.assertNotIn("PENDING", xq.soldier_text("1", log_path=self.path))
        self.assertNotIn("types=", xq.read_text(log_path=self.path))

    def test_all(self):
        out = xq.get_text(["soldiers", "missions"], full=True, log_path=self.path, visibility="all")
        self.assertIn("S_TRAIT_PENDING|id=1|", out)
        self.assertIn("|perfect_missions=2|", out)
        self.assertIn("# spoilers (the player cannot know these in the game): "
                      "S_TRAIT_PENDING, M_ENEMIES.count, M_ENEMIES.types", out)
        self.assertEqual(xq.read_text(log_path=self.path, visibility="all"),
                         "\n".join(xq.decode(b) for b in spoiler_export()) + "\n\n")

    def test_spoiler_only(self):
        out = body(xq.get_text(["soldiers", "missions"], log_path=self.path, visibility="spoiler"))
        self.assertEqual(out[1:4], [
            "S_TRAIT_PENDING|id=1|trait=Cautious|trait_t=Trait_Cautious|desc=d",
            "SECTION|name=missions|count=1",
            "M_ENEMIES|id=4|count=6|types=T|types_t=AdvTrooperM1|unknown_types=1",
        ])
        self.assertNotIn("S_TRAIT|", "\n".join(out))   # perfect_missions is uiHidden, not a spoiler.
        self.assertNotIn("SOLDIER|", "\n".join(out))
        self.assertIn("# no spoilers for this soldier", xq.soldier_text("1", log_path=self.launch(*export())
                                                                         , visibility="spoiler"))

    def test_get_by_id_sees_only_what_visibility_shows(self):
        # In player view, a spoiler record (S_TRAIT_PENDING) or field (M_ENEMIES.types_t) neither matches nor counts.
        for section, spoiler in (("soldiers", "Trait_Cautious"), ("missions", "AdvTrooperM1")):
            with self.subTest(spoiler=spoiler):
                out = xq.get_text([section], log_path=self.path, ids=[spoiler])
                self.assertIn(f"# no record in section {section} has the id or template name {spoiler}", out)
                self.assertNotIn("SECTION|", out)
                self.assertIn("# picked by id: 1 of the 1 record",
                              xq.get_text([section], log_path=self.path, ids=[spoiler], visibility="all"))
        # In spoiler view, a soldier with only spoiler sub-records still matches by its id.
        out = xq.get_text(["soldiers"], log_path=self.path, ids=["1"], visibility="spoiler")
        self.assertIn("# picked by id: 1 of the 1 record in this section\n"
                      "S_TRAIT_PENDING|id=1|trait=Cautious|trait_t=Trait_Cautious|desc=d\n", out)

    def test_get_by_id_counts_only_visible_groups(self):
        # BLACK_MARKET plus two spoiler records: BM_BUY_HIDDEN and BM_SELL_HIDDEN.
        valid = str(TOOLS / "tests" / "check-valid.txt")
        self.assertIn("# picked by id: 1 of the 1 record in this section\nBLACK_MARKET|site_id=1003|state=hidden\n",
                      xq.get_text(["black_market"], log_path=valid, ids=["1003"]))
        self.assertIn("# no record in section black_market has the id or template name AimUpgrade_Adv",
                      xq.get_text(["black_market"], log_path=valid, ids=["AimUpgrade_Adv"]))
        self.assertIn("# picked by id: 1 of the 3 records in this section\n",
                      xq.get_text(["black_market"], log_path=valid, ids=["1003"], visibility="all"))
        self.assertIn("# picked by id: 1 of the 3 records in this section\nBM_BUY_HIDDEN|pos=1|",
                      xq.get_text(["black_market"], log_path=valid, ids=["AimUpgrade_Adv"], visibility="spoiler"))

    def test_spoiler_get_by_id_matches_only_printed_fields(self):
        # The id appears only in fields omitted by spoiler view: S_TRAIT, M_DARKEVENT, BLACK_MARKET.site_id.
        # The group is not returned even when another record or field in it is visible.
        valid = str(TOOLS / "tests" / "check-valid.txt")
        for section, i, path in (("soldiers", "FearOfFire", self.path),
                                 ("missions", "DarkEvent_X", str(self.write("briefing.log", *briefing_export()))),
                                 ("black_market", "1003", valid)):
            with self.subTest(i=i):
                out = xq.get_text([section], log_path=path, ids=[i], visibility="spoiler").splitlines()
                self.assertEqual(out[2:], [f"# section '{section}': the id is only in fields the spoiler view "
                                           "leaves out (visibility all shows them)"])
                self.assertTrue(out[1].startswith(f"SECTION|name={section}|"))

    def test_spoiler_get_by_id_note_keeps_selected_mission(self):
        ex = briefing_export()
        ex[0] += "|selected_mission=71"
        out = xq.get_text(["missions"], log_path=self.launch(*ex), ids=["DarkEvent_X"],
                          visibility="spoiler").splitlines()
        self.assertTrue(out[1].startswith("SECTION|name=missions|"))
        self.assertEqual(out[2:], ["# selected_mission=71: the mission the player is looking at "
                                   "(BEGIN, FORMAT.md selected_mission)",
                                   "# section 'missions': the id is only in fields the spoiler view "
                                   "leaves out (visibility all shows them)"])

    def test_spoiler_get_by_id_in_a_section_without_spoilers(self):
        for sections in (["inventory"], ["all"]):
            with self.subTest(sections=sections):
                out = xq.get_text(sections, log_path=self.launch(*briefing_export()), ids=["AimUpgrade_Bsc"],
                                  visibility="spoiler")
                self.assertIn("SECTION|name=inventory|count=2\n# no spoilers in section 'inventory'\n", out)
                self.assertNotIn("no record", out)
                self.assertNotIn("picked by id", out)

    def test_player_get_by_id_gives_no_hint_of_spoilers(self):
        # An id present only in a spoiler record or field gives the same output as an absent id.
        for section, spoiler in (("soldiers", "Trait_Cautious"), ("missions", "AdvTrooperM1"), ("all", "Trait_Cautious")):
            with self.subTest(spoiler=spoiler):
                self.assertEqual(xq.get_text([section], log_path=self.path, ids=[spoiler]),
                                 xq.get_text([section], log_path=self.path, ids=["Nowhere"]).replace("Nowhere", spoiler))


class UsabilityTest(TempLogs):
    """Tests for real_time, format version errors, get --id, and explain."""

    def test_status_real_time(self):
        out = xq.status_text(log_path=self.launch(*export()))
        self.assertIn("real_time: exported=2026-12-17 11:00:06 (", out)
        self.assertIn(" log_written=", out)

    def test_other_version_is_an_error(self):
        older = [l.replace(f"BEGIN|v={V}|", "BEGIN|v=7|") for l in export(5)]
        newer = [l.replace(f"BEGIN|v={V}|", f"BEGIN|v={V + 1}|") for l in export(5)]
        no_v = [l.replace(f"BEGIN|v={V}|", "BEGIN|") for l in export(5)]
        for lines, v, what in ((older, "7", "Deploy the newest mod"), (newer, str(V + 1), "Update the tools"),
                               (no_v, "?", "Deploy the newest mod")):
            path = self.launch(*lines)
            for name, call in (("status", lambda: xq.status_text(path)),
                               ("get", lambda: xq.get_text(["resources"], log_path=path)),
                               ("soldier", lambda: xq.soldier_text("1", log_path=path)),
                               ("roster", lambda: xq.roster_text(log_path=path)),
                               ("briefing", lambda: xq.briefing_text(log_path=path)),
                               ("read", lambda: xq.read_text(log_path=path))):
                with self.subTest(v=v, call=name):
                    with self.assertRaises(xq.XseError) as e:
                        call()
                    self.assertTrue(str(e.exception).startswith(
                        f"This export (seq=5) is format v{v}, but these tools read only format v{V}: "), e.exception)
                    self.assertIn(what, str(e.exception))
        # Under read --all, one wrong-version export among valid ones still raises an error and prints nothing.
        with self.assertRaises(xq.XseError):
            xq.read_text(all_exports=True, log_path=self.launch(*older, *export(6)))
        r = subprocess.run([sys.executable, str(TOOLS / "xse_query.py"), "status", "--log-path", self.launch(*older)],
                           capture_output=True, encoding="utf-8")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("This export (seq=5) is format v7"))

    def test_get_by_id(self):
        path = self.launch(*export())
        out = body(xq.get_text(["all"], log_path=path, ids=["2"]))
        self.assertEqual([l.split("|", 1)[0] for l in out], ["SECTION", "SOLDIER", "S_ITEM", "S_BOND"])
        by_template = body(xq.get_text(["inventory"], log_path=path, ids=["Sword_CV"]))
        self.assertEqual(by_template[1], "INV|item=剑|item_t=Sword_CV|qty=inf|infinite=1")  # not omitted
        # A sub-record's template name selects its whole group.
        text = xq.get_text(["soldiers"], log_path=path, ids=["Medikit"])
        self.assertEqual([l.split("|", 1)[0] for l in body(text)], ["SECTION", "SOLDIER", "S_ABILS", "S_ITEM"])
        self.assertIn("SOLDIER|id=1|", text)
        lines = text.splitlines()
        i = lines.index("SECTION|name=soldiers|count=2")   # SECTION's count= stays the whole section's count.
        self.assertEqual(lines[i + 1], "# picked by id: 1 of the 2 records in this section")
        # A sub-record's other id fields do not match: S_BOND|id=2|mate_id=1 leaves soldier 2 out.
        self.assertEqual([l.split("|", 2)[:2] for l in body(xq.get_text(["soldiers"], log_path=path, ids=["1"]))
                          if l.startswith("SOLDIER")], [["SOLDIER", "id=1"]])
        none = xq.get_text(["soldiers", "research"], log_path=path, ids=["9"])
        self.assertIn("# no record in section soldiers, research has the id or template name 9. "
                      "A main record matches by id or *_id, such as MISSION id or ROOM room_id, "
                      "or by a template name (*_t). A sub-record matches by a template name, "
                      "such as M_CHOSEN chosen_t. A sub-record also matches by the field that names its "
                      "main record, such as M_ENEMIES id. Other sub-record id fields do not count, "
                      "such as S_BOND mate_id. Only fields that this visibility shows can match. "
                      "Matching groups are returned whole.\n", none)
        self.assertNotIn("SECTION|", none)
        one = xq.get_text(["threats"], log_path=self.launch(*cohesion_export()), ids=["ViperKing"])
        self.assertIn("SECTION|name=threats|count=1\n# picked by id: 1 of the 1 record in this section\n", one)

    def test_explain(self):
        cached_fl = xq.explain_text(["M_ENEMIES.cached_fl"])
        self.assertIn("cached_fl 为", cached_fl)
        self.assertFalse([l for l in cached_fl.splitlines() if l.endswith("；")], cached_fl)
        self.assertTrue(xq.explain_text(["M_ENEMIES"]).startswith("| `M_ENEMIES` |"))
        self.assertTrue(xq.explain_text(["暗影舱数据"]).startswith("## 暗影舱数据"))
        nothing = xq.explain_text(["zzz"])
        self.assertIn("# nothing in FORMAT.md for 'zzz'", nothing)
        self.assertIn("visibility（剧透）", nothing)
        self.assertNotIn("变更", nothing)                  # FORMAT.md keeps no version history

    def test_field_clauses_end_as_sentences(self):
        # A clause cut at "；" ends in "。". "；" inside parentheses and ASCII ";" do not split.
        word = re.compile(r"(?<![A-Za-z0-9_])f(?![A-Za-z0-9_])")
        cell = " a；f 一（x；y）`p;q`；b。f 二。c；f 三 |"
        self.assertEqual(xq._field_clauses(cell, word), ["f 一（x；y）`p;q`。", "f 二。", "f 三"])
        # From a long list, only the matching item is kept. It also ends in "。" when cut at "；".
        long = "、".join(f"g{i}" for i in range(80)) + "、f（说明）；h"
        self.assertEqual(xq._field_clauses(long, word), ["f（说明）。"])

    def test_spec_is_documented(self):
        """Verify every spec record type has a FORMAT.md row and every section's counted types match "段和计数"."""
        rows, sections = xq._format_doc()
        spec = xq.load_spec()
        self.assertEqual([t for t in spec["records"] if t not in rows], [])
        table = next(s for s in sections if s[0].lstrip("#").strip() == "段和计数")
        counted = {}
        for line in table:
            cells = line.split("|")
            if len(cells) > 3 and not set(cells[1].strip()) <= set("-") and cells[1].strip() != "段":
                counted[cells[1].strip()] = re.findall(r"`([A-Z][A-Z0-9_]*)`", cells[2])
        self.assertEqual(counted, spec["sections"])

    # Field groups that FORMAT.md defines in "共用字段" and record rows name as one word.
    FIELD_GROUPS = {"时间字段": ("hours", "days", "time", "instant"),
                    "费用字段": ("cost", "cost_t", "afford"),
                    "科研标记": ("instant", "breakthrough", "inspired", "repeatable", "autopsy")}

    def _record_doc(self, rtype, rows, sections):
        """Return a record's FORMAT.md rows plus what they refer to: 字段同 `X` rows and 见上文/见下文"heading" sections."""
        text = "\n".join(rows[rtype])
        parts = [text] + [r for other in re.findall(r"字段同 `([A-Z_]+)`", text) for r in rows[other]]
        headings = [s[0].lstrip("#").strip() for s in sections]
        parts += [xq._section_text(sections, headings.index(h)) for h in re.findall(r'见[上下]文"([^"]+)"', text)]
        return "\n".join(parts)

    @staticmethod
    def _spec_fields(rule):
        cases = list(rule.get("variants", {}).get("cases", {}).values())
        return {f for part in [rule] + cases for f in part["required"] + part["optional"]}

    @staticmethod
    def _names(text, field):
        return re.search(rf"(?<![A-Za-z0-9_]){re.escape(field)}(?![A-Za-z0-9_])", text)

    def test_every_field_is_documented(self):
        """Verify every spec field is named in its record's row, or in the row, section, or field group it refers to."""
        rows, sections = xq._format_doc()
        shared = xq.explain_text(["共用字段"])
        for group, fields in self.FIELD_GROUPS.items():
            line = next(l for l in shared.splitlines() if l.startswith(f"- {group}："))
            self.assertEqual([f for f in fields if not self._names(line, f)], [], group)
        missing = []
        for rtype, rule in xq.load_spec()["records"].items():
            text = self._record_doc(rtype, rows, sections)
            named = {f for group, fields in self.FIELD_GROUPS.items() if group in text for f in fields}
            for field in self._spec_fields(rule) - named:
                base = re.match(r"(.+)(_abil|_gear)$", field)   # SOLDIER writes these as `<属性>_abil`.
                if not (self._names(text, field)
                        or base and f"<属性>{base[2]}" in text and self._names(text, base[1])):
                    missing.append(f"{rtype}.{field}")
        self.assertEqual(missing, [])

    def test_no_unknown_field_in_the_record_table(self):
        """Verify rows name no removed field: snake_case words, and x of `x=1`, must be spec fields."""
        rows, _ = xq._format_doc()
        records = xq.load_spec()["records"]
        known = {f for rule in records.values() for f in self._spec_fields(rule)}
        unknown = []
        for rtype in records:
            text = "\n".join(rows[rtype])
            words = re.findall(r"`([a-z][a-z0-9_]*)=", text)
            words += re.findall(r"(?<![A-Za-z0-9_])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?![A-Za-z0-9_])",
                                re.sub(r"`[^`]*`", " ", text))
            unknown += [f"{rtype}: {w}" for w in words if w not in known]
        self.assertEqual(unknown, [])

    def test_every_report_key_is_documented(self):
        """Verify the 报告工具 section names every short key and explain finds each one."""
        text = xq.explain_text(["报告工具"])
        self.assertEqual([k for k in xr.SHORT_KEYS if not self._names(text, k)], [])
        self.assertEqual([k for k in xr.SHORT_KEYS if "# nothing in FORMAT.md" in xq.explain_text([k])], [])

    def test_hidden_and_spoiler_fields_are_marked(self):
        """Verify the sentence naming a uiHidden field says 界面不显示 or 剧透, and a spoiler field's says 剧透."""
        rows, sections = xq._format_doc()
        unmarked = []
        for rtype, rule in xq.load_spec()["records"].items():
            row = "\n".join(rows[rtype])
            if rule.get("spoilerRecord"):
                if "整条是剧透" not in row:
                    unmarked.append(rtype)
                continue
            text = self._record_doc(rtype, rows, sections)
            spoiler = set(rule.get("spoiler", ()))
            for field in sorted(spoiler | set(rule.get("uiHidden", ()))):
                marks = ("剧透",) if field in spoiler else ("界面不显示", "剧透")
                if "整条界面不显示" in row and field not in spoiler:
                    continue
                # In a section's own field table the first cell names the field and the whole line is about it.
                sentences = [s for line in text.splitlines() if self._names(line, field)
                             for s in ([line] if self._names("|".join(line.split("|")[:2]), field)
                                       else re.split("[。；]", line)) if self._names(s, field)]
                if not any(m in s for s in sentences for m in marks):
                    unmarked.append(f"{rtype}.{field}")
        self.assertEqual(unmarked, [])

    def test_format_headings_unique(self):
        """Verify all FORMAT.md headings are unique because explain looks up sections by heading."""
        headings = [s[0].lstrip("#").strip() for s in xq._format_doc()[1]]
        self.assertEqual([h for h in dict.fromkeys(headings) if headings.count(h) > 1], [])


def roster_export(seq=1):
    """Build a squad-select export with a selected mission and soldiers for roster tests."""
    body = [
        BEGIN.format(seq=seq, screen="UISquadSelect") + "|selected_mission=67",
        "SECTION|name=resources|count=1",
        "RESOURCES|supplies=100|intel=5",
        "SECTION|name=soldiers|count=4",
        "SOLDIER|id=30|name=Cat|nick=|rank=R2|rank_n=2|class=C|class_t=Ranger|status=OK|status_n=|status_unit="
        "|mental=M|will=40/50|comint=G|ap_hidden=7|pcs_slots=1",
        "S_ITEM|id=30|slot=eInvSlot_PrimaryWeapon|item=Gun|item_t=AssaultRifle_MG|upg_slots=2|upg_used=1",
        "S_ITEM|id=30|slot=eInvSlot_CombatSim|item=Chip|item_t=CommonPCSSpeed",
        "S_ITEM|id=30|slot=eInvSlot_Armor|item=Vest|item_t=KevlarArmor",
        "SOLDIER|id=4|name=Dan|nick=D|rank=R4|rank_n=4|class=C|class_t=Sharpshooter|status=Hurt|status_n=3"
        "|status_unit=d|mental=M|will=20/40|comint=S|ap=9|pcs_slots=1",
        "S_BOND|id=4|mate_id=5|mate=Eve|level=2",
        "SOLDIER|id=5|name=Eve|nick=|rank=R2|rank_n=2|class=C|class_t=Grenadier|status=OK|status_n=|status_unit="
        "|mental=M|will=45/45|comint=S|ap=1|pcs_slots=1",
        "SOLDIER|id=6|name=Fay|nick=|rank=R0|rank_n=0|class=C|class_t=Rookie|status=OK|status_n=|status_unit="
        "|mental=M|will=33/33|comint=S|ap=0|pcs_slots=0",
        "SECTION|name=missions|count=2",
        "MISSION|id=67|source=S|source_t=MissionSource_SupplyRaid|mission=Raid|mission_t=M|op=Op Dust"
        "|region=East Asia|region_t=R|difficulty=Hard|reward=r|can_launch=1",
        "MISSION|id=68|source=S|source_t=MissionSource_GuerillaOp|mission=Ops|mission_t=M|op=Op Rain"
        "|region=West|region_t=R2|difficulty=Easy|reward=r|can_launch=1",
        "SECTION|name=build_items|count=2",
        "BUILD|tab=weapon|item=Gauss|item_t=SniperRifle_MG_Schematic|can_build=1",
        "BUILD|tab=misc|item=Medkit|item_t=Medikit|can_build=1",
    ]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


class IssuesTest(TempLogs):
    """Tests for reported usability issues: selected_mission, section-scoped ids, explain S_ABILS, and roster."""

    def setUp(self):
        super().setUp()
        self.path = self.launch(*roster_export())

    def test_selected_mission(self):
        status = xq.status_text(self.path)
        self.assertIn(" selected_mission=67\n", status)
        self.assertIn("selected_mission: id=67 mission=Raid op=Op Dust source_t=MissionSource_SupplyRaid "
                      "region=East Asia difficulty=Hard", status)
        out = xq.get_text(["missions"], log_path=self.path).splitlines()
        self.assertTrue(out[0].endswith("trigger=avenger_open selected_mission=67"))
        self.assertEqual(out[2], "# selected_mission=67: the mission the player is looking at "
                                 "(BEGIN, FORMAT.md selected_mission)")
        self.assertNotIn("selected_mission", xq.status_text(self.launch(*export())))

    def test_ids_per_section(self):
        out = xq.get_text(["resources", "build_items"], log_path=self.path,
                          ids=["build_items:SniperRifle_MG_Schematic"])
        self.assertIn("RESOURCES|supplies=100|intel=5", out)   # No id applies to resources, so it is returned whole.
        self.assertIn("SniperRifle_MG_Schematic", out)
        self.assertNotIn("Medikit", out)
        self.assertIn("# picked by id: 1 of the 2 records in this section", out)
        plain = xq.get_text(["resources", "build_items"], log_path=self.path, ids=["SniperRifle_MG_Schematic"])
        self.assertNotIn("RESOURCES|", plain)   # A plain id still applies to every requested section.
        none = xq.get_text(["build_items"], log_path=self.path, ids=["build_items:Nope"])
        self.assertIn("has the id or template name build_items:Nope", none)
        # A colon before a non-section word is treated as part of the id.
        self.assertIn("has the id or template name nope:X", xq.get_text(["build_items"], log_path=self.path,
                                                                         ids=["nope:X"]))

    def test_explain_s_abils(self):
        out = xq.explain_text(["S_ABILS"])
        self.assertTrue(out.startswith("# S_ABILS is built by the query tools from S_ABIL"))
        self.assertIn("| `S_ABIL` |", out)
        self.assertNotIn("nothing in FORMAT.md", xq.explain_text(["S_ABILS.abil_t"]))

    def test_roster(self):
        out = xq.roster_text(top=2, log_path=self.path)
        lines = body(out)
        self.assertEqual([l.split("|", 2)[:2] for l in lines], [
            ["ROSTER_MAIN", "id=4"], ["ROSTER_MAIN", "id=5"], ["ROSTER_REST", "id=30"], ["ROSTER_REST", "id=6"]])
        self.assertIn("|bond_id=5|bond=Eve|bond_level=2", lines[0])
        self.assertIn("|status=Hurt|status_n=3|status_unit=d|", lines[0])
        self.assertEqual(lines[2], "ROSTER_REST|id=30|name=Cat|rank=R2|rank_n=2|class=C|class_t=Ranger|comint=G"
                                   "|will=40/50|status=OK|mental=M")
        self.assertIn("# roster: 4 soldiers by rank (highest first), then id; the first 2 are ROSTER_MAIN", out)
        main = body(xq.roster_text(top=3, log_path=self.path, visibility="all"))[2]
        self.assertEqual(main, "ROSTER_MAIN|id=30|name=Cat|rank=R2|rank_n=2|class=C|class_t=Ranger|status=OK"
                               "|mental=M|will=40/50|comint=G|ap_hidden=7|pcs_slots=1|pcs=Chip|pcs_t=CommonPCSSpeed"
                               "|weapon=Gun|weapon_t=AssaultRifle_MG|upg=1/2|armor_item=Vest|armor_item_t=KevlarArmor")
        player = xq.roster_text(top=3, log_path=self.path)
        self.assertIn("|ap_hidden=7|", player)   # Not a spoiler; only uiHidden.
        self.assertNotIn("spoiler", player)
        self.assertIn("# not shown in the game UI (may differ from the screen; see FORMAT.md): SOLDIER.ap_hidden",
                      player)

    def test_roster_marks_captured_ids(self):
        out = xq.roster_text(log_path=str(self.write("captured.log", *briefing_export())))
        self.assertIn("# captured soldiers are not in the roster: 9 (soldier <id> shows one)", out)
        self.assertEqual(out.splitlines()[-1],
                         "# not shown in the game UI (may differ from the screen; see FORMAT.md): SOLDIER.captured")
        self.assertNotIn("SOLDIER.captured", xq.roster_text(log_path=self.path))   # No soldiers are captured in this export.


def briefing_export(seq=1, extra_threats=(), extra_soldiers=(), events=None):
    """Build an export for briefing tests.

    Includes regions A (outpost) - B (offered contact, 30 intel) - C (locked, with a doom facility),
    a Chosen at 48 knowledge, a captured soldier, and an in-progress covert action.
    """
    if events is None:
        events = ["EVENT|pos=1|text=Edu|kind=covert|hours=20|days=1|action_id=80",
                  "EVENT|pos=2|text=\\u7A7A\\u6295\\u8865\\u7ED9|kind=resistance|hours=100|days=5"]   # 空投补给
    body = [
        BEGIN.format(seq=seq, screen="UIFacilityGrid"),
        "SECTION|name=resources|count=1",
        "RESOURCES|supplies=100|intel=50|elerium_cores=2|contacts=1/2|reuse_pcs=0",
        "SECTION|name=inventory|count=2",
        "INV|item=Scope|item_t=AimUpgrade_Bsc|qty=2|cat=Upgrade|tier=0",
        "INV|item=Rifle|item_t=AssaultRifle_CV|qty=1|cat=Weapon|upg_slots=1|upg_used=0",
        "SECTION|name=soldiers|count=9",
        "SOLDIER|id=1|name=Ann|rank=R3|rank_n=3|class=C|class_t=Ranger|status=OK|hq_status=eStatus_Active|can_deploy=1"
        "|mental=Ready|mental_t=eMentalState_Ready|will=40/40|pcs_slots=1|can_rank_up=1",
        "S_ITEM|id=1|slot=eInvSlot_PrimaryWeapon|item=Gun|item_t=AssaultRifle_MG|upg_slots=2|upg_used=2",
        "S_COHESION|id=1|mate_id=2|mate=Bob|level=0|cohesion=30|threshold=30|ready=1",
        "SOLDIER|id=2|name=Bob|rank=R1|rank_n=1|class=G|class_t=Grenadier|status=Hurt|status_n=3|status_unit=d"
        "|hq_status=eStatus_Healing|can_deploy=0|mental=Tired|mental_t=eMentalState_Tired|will=20/40|pcs_slots=1",
        "S_ITEM|id=2|slot=eInvSlot_PrimaryWeapon|item=Gun|item_t=AssaultRifle_MG|upg_slots=2|upg_used=1",
        "S_ITEM|id=2|slot=eInvSlot_CombatSim|item=Chip|item_t=CommonPCSSpeed",
        "SOLDIER|id=3|name=Cid|rank=R0|rank_n=0|class=Rk|class_t=Rookie|status=OK|hq_status=eStatus_Active|can_deploy=0"
        "|mental=Shaken|mental_t=eMentalState_Shaken|will=5/30|pcs_slots=1",
        "SOLDIER|id=9|name=Zed|rank=R5|rank_n=5|class=C|class_t=Ranger|status=Gone|hq_status=eStatus_Active"
        "|mental_t=eMentalState_Ready|pcs_slots=2|captured=1|captor_t=Chosen_Assassin|captor_id=360",
        *extra_soldiers,
        "SECTION|name=staff|count=2",
        "STAFF|id=50|name=Eng|type=engineer|status=available|assignable=1|head=0",
        "STAFF|id=51|name=Shen|type=engineer|status=available|assignable=0|head=1",
        "SECTION|name=missions|count=3",
        "MISSION|id=70|source=S|source_t=MissionSource_AlienNetwork|mission=Fac|region=Gamma|region_t=R_C"
        "|difficulty=Hard|can_launch=0|locked=1|squad_max=5",
        "MISSION|id=71|source=S|source_t=MissionSource_GuerillaOp|mission=Ops|region=Alpha|region_t=R_A"
        "|difficulty=Easy|expires_h=30|can_launch=1|squad_max=4",
        "M_DARKEVENT|id=71|de=Bad|de_t=DarkEvent_X",
        "SECTION|name=research|count=2",
        "RESEARCH|science=10",
        "R_AVAIL|list=labs|tech=T|tech_t=T1|can_start=1",
        "SECTION|name=proving_ground|count=0|status=no_facility",
        "SECTION|name=build_items|count=1",
        "BUILD|tab=weapon|item=Gauss|item_t=SniperRifle_MG_Schematic|one_time=1|cost=100|afford=1|can_build=1",
        "SECTION|name=facilities|count=3",
        "ROOM|room_id=5|state=built|facility=OTS|facility_t=OfficerTrainingSchool",
        "R_STAFF|room_id=5|kind=facility|slot=0|type=soldier|slot_t=OTSStaffSlot|empty=1|candidates=1",
        "R_STAFF|room_id=5|kind=facility|slot=1|type=soldier|slot_t=OTSStaffSlot|empty=1|locked=1",
        "SECTION|name=gts|count=2",
        "GTS_UNLOCK|unlock=Squad I|unlock_t=SquadSizeIUnlock|purchased=1",
        "GTS_UNLOCK|unlock=Hunter|unlock_t=HuntersInstinctUnlock|cost=75|can_buy=0|classes_t=Ranger",
        "SECTION|name=resistance|count=4",
        "RES_NETWORK|contacts=1/2",
        "REGION|region_id=1|region=Alpha|region_t=R_A|level=outpost|res_hq=1|linked=2",
        "REGION|region_id=2|region=Beta|region_t=R_B|level=unlocked|linked=1,3|next=contact|cost=30 Intel"
        "|cost_t=Intel:30|afford=1|has_capacity=1|next_days=5-7",
        "REGION|region_id=3|region=Gamma|region_t=R_C|level=locked|linked=2",
        "SECTION|name=covert_actions|count=3",
        "COVERT|action_id=80|status=in_progress|faction_t=Faction_Reapers|action=Edu"
        "|action_t=CovertAction_ImproveComInt|hours=20|days=1",
        "COVERT|action_id=81|status=blocked|faction_t=Faction_Reapers|action=Hunt"
        "|action_t=CovertAction_RevealChosenMovements|hours=100|days=5|can_begin=0",
        "CA_STAFF|action_id=81|slot=0|required=1|type=soldier|min_rank=3",
        "SECTION|name=threats|count=4",
        "AVATAR|doom=3/12|new_facility_weeks=2|retaliation_weeks=4",
        "DOOM_SOURCE|mission_id=70|source_t=MissionSource_AlienNetwork|region=Gamma|doom=2",
        "CHOSEN|chosen_id=360|known=1|chosen=Ass|class=K|chosen_t=Chosen_Assassin|knowledge_pct=48|captured=1"
        "|action=Ret|hunt_stage=0|rival_faction_t=Faction_Reapers",
        "CHOSEN|chosen_id=361|known=0",
        "DARK_EVENT|de_id=90|list=pending|de=Secret|secret=1|cost=20 Intel",
        *extra_threats,
        "SECTION|name=events|count=2",
        *events,
    ]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def scan_export(at="supply_drop", market="hidden"):
    """Extend briefing_export with scan sites and Black Market state.

    - at: Avenger location: supply_drop (site 600), region (region 2 scanning contact),
      or black_market (site 610).
    - market: BLACK_MARKET state, or "missing". When needs_scan or open, it also appears as a SCAN_SITE, as in the game.
    - Mission 71 is about to expire (expiring=1); mission 72 expires later.
    """
    b = briefing_export()[:-1]
    j = b.index(next(x for x in b if x.startswith("MISSION|id=71|")))
    b[j] = b[j].replace("|expires_h=30|", "|expires_h=30|expiring=1|")
    b.insert(j + 2, "MISSION|id=72|source=S|source_t=MissionSource_Council|mission=Council|region=Beta"
                    "|region_t=R_B|difficulty=Easy|expires_h=200|can_launch=1|squad_max=4")
    b.insert(b.index("SECTION|name=facilities|count=3") + 1, "AVENGER|construction_rate=1|power=5/10"
             + {"supply_drop": "|at_id=600|at_kind=supply_drop", "region": "|at_id=2|at_kind=region",
                "black_market": "|at_id=610|at_kind=black_market", "faction_hq": "|at_id=603|at_kind=faction_hq"}[at])
    if at == "region":
        b = [x + "|scan=contact|scan_hours=50|scan_days=3" if x.startswith("REGION|region_id=2|") else x for x in b]
    b += ["SECTION|name=scan_sites|count=4",
          "SCAN_SITE|site_id=600|kind=supply_drop|name=Drop|continent=Asia|continent_id=501|supplies=150"
          "|next_supplies=50|scans_done=1|scans_total=4|scan_h=40|scan_days=9|pct=20",
          "SCAN_SITE|site_id=601|kind=poi|name=Rumor|continent=Asia|continent_id=501|poi_t=POI_Scientist"
          "|reward=Scientist|reward_t=Reward_Scientist|reward_amount=1 Scientist|despawn_h=120|scan_h=96"
          "|scan_days=4|pct=0",
          "SCAN_SITE|site_id=603|kind=faction_hq|name=Reaper HQ|continent=Europe|continent_id=502|faction_id=700"
          "|faction_t=Faction_Reapers|mode=Intel|mode_t=ResistanceMode_Intel|scan_h=10|scan_days=1|pct=50",
          "SCAN_SITE|site_id=604|kind=faction_hq|faction_id=701|known=0"]
    if market == "missing":
        b.append("SECTION|name=black_market|count=0|status=missing")
    elif market == "hidden":
        b += ["SECTION|name=black_market|count=0", "BLACK_MARKET|site_id=610|state=hidden|appear_h=300"]
    else:
        j = b.index("SECTION|name=scan_sites|count=4")
        b[j] = "SECTION|name=scan_sites|count=5"
        b.insert(j + 1, "SCAN_SITE|site_id=610|kind=black_market|name=Black Market|continent=Asia|continent_id=501"
                        "|scan_h=30|scan_days=2|pct=10")
        b += ["SECTION|name=black_market|count=0",
              f"BLACK_MARKET|site_id=610|state={market}|new_goods=1|buy_discount_pct=10"]
    b.append(f"END|seq=1|lines={len(b) + 1}")
    return b


class BriefingTest(TempLogs):
    def lines(self, out, rtype):
        return [l for l in body(out) if l.startswith(rtype + "|")]

    def test_facts(self):
        out = xq.briefing_text(log_path=self.launch(*briefing_export()))
        self.assertTrue(out.startswith(f"# briefing v={xq.BRIEFING_VERSION} | export seq=1 v={V} date=2035-03-01T07:00 screen=UIFacilityGrid"))
        self.assertIn("| after: none | top=20 visibility=player", out.splitlines()[0])
        self.assertEqual(self.lines(out, "B_CLOCK"), [
            "B_CLOCK|h=20|days=1|kind=covert|action_id=80|what=Edu",   # Ops has no expiring=1 and its expires_h is a spoiler.
            "B_CLOCK|h=100|days=5|kind=month_end|what=空投补给（月末）|rules=" + xq.MONTH_END_RULES + "|est=1",
            "B_CLOCK|weeks=2|kind=new_facility|what=新外星设施",
            "B_CLOCK|weeks=4|kind=retaliation|what=报复行动"])
        idle = self.lines(out, "B_IDLE")
        self.assertIn("B_IDLE|kind=research|can_start=1", idle)
        self.assertIn("B_IDLE|kind=engineer|unit_id=50|unit=Eng", idle)   # Excludes head engineer Shen.
        self.assertIn("B_IDLE|kind=slot|room_id=5|place=OTS|slot_t=OTSStaffSlot|type=soldier|empty=1"
                      "|effect=" + xq.SLOT_EFFECTS["OTSStaffSlot"] + "|candidates=1", idle)   # Locked slot is excluded.
        self.assertNotIn("kind=covert", " ".join(idle))
        self.assertIn("B_MISSION|mission_id=70|mission=Fac|source_t=MissionSource_AlienNetwork|region=Gamma"
                      "|difficulty=Hard|can_launch=0|locked=1|squad_max=5|doom=2", out)
        self.assertIn("|de=Bad|de_t=DarkEvent_X", out)
        self.assertIn("B_COVERT|kind=slot|busy_action_id=80|busy=Edu|h=20|month_end_h=100"
                      "|free_before_month_end_h=80|est=1", out)
        # Contact path: Beta (30, quoted on map) then Gamma (30 per link x 2 links to outpost).
        self.assertIn("B_DOOM_SRC|mission_id=70|source_t=MissionSource_AlienNetwork|region=Gamma|doom=2|can_launch=0"
                      "|locked=1|path=Beta 30→Gamma 60|intel=90|contacts_needed=2|contacts_free=1|est=1", out)
        self.assertIn("B_DOOM|doom=3/12|fortress=0|facilities=2|new_facility_weeks=2|retaliation_weeks=4", out)
        chosen = self.lines(out, "B_CHOSEN")
        self.assertEqual(chosen[0], "B_CHOSEN|chosen_id=360|chosen=Ass|class=K|chosen_t=Chosen_Assassin|knowledge=48"
                                    "|level=破坏者|next_level=哨兵@50|to_next=2"
                                    "|month_end=52 哨兵（" + xq.CHOSEN_LEVEL_EFFECTS["哨兵"] + "）|est=1|action=Ret"
                                    "|hunt_stage=0|hunt_actions=81:I:blocked:rank>=3:100h|captured=1|captured_ids=9")
        self.assertEqual(chosen[1], "B_CHOSEN|chosen_id=361|known=0")
        self.assertEqual(chosen[2], "B_CHOSEN|kind=rescue|captured_ids=9:Chosen_Assassin")
        self.assertIn("B_DARK|de_id=90|list=pending|de=Secret|secret=1|reveal_cost=20 Intel", out)
        self.assertIn("B_SCHEM|item=Gauss|item_t=SniperRifle_MG_Schematic|cost=100|afford=1|can_build=1", out)
        self.assertIn("B_GEAR|slot=primary|items=AssaultRifle_MG:1 2", out)   # Captured soldier is excluded.
        self.assertIn("B_GTS|unlock=Hunter|unlock_t=HuntersInstinctUnlock|cost=75|can_buy=0|classes_t=Ranger"
                      "|soldiers_of_class=1", out)
        self.assertIn("B_SQUAD|max=5|max_from=gts|soldiers=3|ready=1|shaken=1|injured=1", out)
        self.assertEqual([l.split("|")[1] for l in self.lines(out, "B_UNAVAIL")], ["id=2", "id=3"])
        self.assertIn("B_PROMO|id=1|name=Ann|rank=R3|class=C|can_rank_up=1", out)
        self.assertIn("B_BOND|id=1|name=Ann|mate_id=2|mate=Bob|next_level=1", out)
        self.assertIn("B_PSI|kind=lab|status=no_facility", out)
        # One line each: Bob's gun has an open slot; stored weapons cannot be upgraded and are not counted.
        self.assertEqual(self.lines(out, "B_UPGRADE"), ["B_UPGRADE|idle=2|open_slot=1"])
        self.assertEqual(self.lines(out, "B_PCS"), ["B_PCS|idle=0|open_slot=2|reuse_pcs=0"])   # Ann and Cid
        self.assertEqual([l.split("|")[1] for l in self.lines(out, "B_MISSING")],
                         ["item=scan_sites", "item=black_market"])
        self.assertNotIn("spoiler", out)

    def test_signal_flare_prices_only_the_first_contact(self):
        # Beta quotes 0 only because of free_contact. Gamma needs a later contact, so its price is unknown.
        ex = [l.replace("RES_NETWORK|contacts=1/2", "RES_NETWORK|contacts=1/2|free_contact=1")
               .replace("|cost=30 Intel|cost_t=Intel:30|", "|cost=0 Intel|cost_t=Intel:0|") for l in briefing_export()]
        out = xq.briefing_text(log_path=self.launch(*ex))
        self.assertIn("B_DOOM_SRC|mission_id=70|source_t=MissionSource_AlienNetwork|region=Gamma|doom=2|can_launch=0"
                      "|locked=1|path=unknown\n", out)

    def test_squad_follows_can_deploy(self):
        # A soldier in psi training can go on missions (the game's CanGoOnMission); the status does not decide.
        psi = ("SOLDIER|id=8|name=Ken|rank=R2|rank_n=2|class=C|class_t=Ranger|status=Psi|hq_status=eStatus_PsiTraining"
               "|can_deploy=1|mental_t=eMentalState_Ready|pcs_slots=0",)
        out = xq.briefing_text(log_path=self.launch(*briefing_export(extra_soldiers=psi)))
        self.assertIn("B_SQUAD|max=5|max_from=gts|soldiers=4|ready=2|shaken=1|injured=1", out)
        self.assertEqual([l.split("|")[1] for l in self.lines(out, "B_UNAVAIL")], ["id=2", "id=3"])

    def test_slot_without_candidates(self):
        ex = [l.replace("|empty=1|candidates=1", "|empty=1|candidates=") for l in briefing_export()]
        out = xq.briefing_text(log_path=self.launch(*ex))
        self.assertIn("|slot_t=OTSStaffSlot|type=soldier|empty=1|effect=" + xq.SLOT_EFFECTS["OTSStaffSlot"]
                      + "|candidates=none", out)

    def test_main_force_only_for_chips(self):
        out = xq.briefing_text(top=1, log_path=self.launch(*briefing_export()))
        self.assertEqual(self.lines(out, "B_PCS"), ["B_PCS|idle=0|open_slot=1|reuse_pcs=0"])   # Ann only

    def test_more_fields(self):
        threats = ("AVATAR|doom=3/12|new_facility_weeks=2|retaliation_weeks=4|accelerating=1|facility_doom_h=50"
                   "|fortress_doom_h=200",)
        ex = briefing_export(extra_threats=threats)
        ex = [l for l in ex if l != "AVATAR|doom=3/12|new_facility_weeks=2|retaliation_weeks=4"]
        ex = [l.replace("|action=Ret|", "|action=Ret|action_t=ChosenAction_Retribution|") for l in ex]
        ex = [l.replace("RES_NETWORK|contacts=1/2", "RES_NETWORK|contacts=1/2|month_end_h=99") for l in ex]
        ex.insert(ex.index("SECTION|name=soldiers|count=9") + 1,
                  "SOLDIER|id=7|name=Psy|rank=P1|rank_n=1|class=P|class_t=PsiOperative|status=OK"
                  "|hq_status=eStatus_Active|mental_t=eMentalState_Ready|pcs_slots=0")
        ex.insert(ex.index("SECTION|name=soldiers|count=9") + 2,
                  "S_PSI_NEXT|id=7|pos=1|abil=Stasis|abil_t=Stasis|rank_n=1|branch=0|days=8")
        ex.insert(ex.index("SECTION|name=facilities|count=3") + 1,
                  "ROOM|room_id=6|state=built|facility=Psi|facility_t=PsiChamber")
        ex.insert(ex.index("SECTION|name=facilities|count=3") + 2,
                  "R_STAFF|room_id=6|kind=facility|slot=0|type=soldier|slot_t=PsiChamberSoldierStaffSlot|empty=1")
        path = self.launch(*ex)
        out = xq.briefing_text(log_path=path)
        self.assertIn("B_CLOCK|h=99|days=5|kind=month_end|what=空投补给（月末）|rules=" + xq.MONTH_END_RULES + "\n", out)
        self.assertIn("|accelerating=1|", out)
        self.assertIn("|action=Ret|action_t=ChosenAction_Retribution|counter=可挡|counter_actions=none|", out)
        self.assertIn("B_PSI|kind=slot|room_id=6|slot=0|state=empty", out)
        self.assertIn("B_PSI|kind=psi_op|id=7|name=Psy|rank=P1|status=OK|next=Stasis(Stasis,rank1,8d)", out)
        self.assertIn("B_PSI|kind=rookie|id=3|", out)
        self.assertNotIn("doom_h", out)
        self.assertNotIn("spoiler", out)
        full = xq.briefing_text(log_path=path, visibility="all")
        self.assertIn("B_CLOCK|h=50|days=3|kind=facility_doom|what=外星设施的下一格化身进度（所有设施共用一个计时器）"
                      "|spoiler=1", full)
        self.assertIn("B_CLOCK|h=200|days=9|kind=fortress_doom|what=要塞的下一格化身进度|spoiler=1", full)
        self.assertIn("B_CLOCK|h=99|days=5|kind=month_end|", full)
        self.assertNotIn("kind=month_end|what=空投补给（月末）|rules=" + xq.MONTH_END_RULES + "|spoiler=1", full)
        self.assertIn("# spoilers (the player cannot know these in the game): MISSION.expires_h, "
                      "AVATAR.facility_doom_h, AVATAR.fortress_doom_h", full)
        self.assertIn("visibility=all", full.splitlines()[0])

    def test_without_month_end(self):
        out = xq.briefing_text(log_path=self.launch(*briefing_export(events=[])))
        self.assertNotIn("kind=month_end", out)
        self.assertIn("B_MISSING|item=month_end|", out)
        self.assertIn("B_COVERT|kind=slot|busy_action_id=80|busy=Edu|h=20\n", out)

    def test_spoiler_fields_are_not_used_by_player(self):
        # Under visibility="all", MISSION.expires_h is the only spoiler field briefing uses here.
        path = self.launch(*briefing_export())
        out = xq.briefing_text(log_path=path, visibility="all")
        self.assertEqual([l.split("|")[:3] for l in body(out) if "spoiler=1" in l],
                         [["B_CLOCK", "h=30", "days=2"], ["B_MISSION", "mission_id=71", "mission=Ops"]])
        self.assertIn("B_CLOCK|h=30|days=2|kind=mission_expires|mission_id=71|what=Ops|spoiler=1", out)
        self.assertNotIn("spoiler", xq.briefing_text(log_path=path))

    def test_scan_sites_and_black_market(self):
        out = xq.briefing_text(log_path=self.launch(*scan_export()))
        self.assertEqual(self.lines(out, "B_CLOCK"), [
            "B_CLOCK|h=20|days=1|kind=covert|action_id=80|what=Edu",
            "B_CLOCK|h=40|days=2|kind=scan|site_id=600|site_kind=supply_drop|what=扫描完成：Drop（这次扫描给 50 补给）"
            "|est=1",
            "B_CLOCK|h=100|days=5|kind=month_end|what=空投补给（月末）|rules=" + xq.MONTH_END_RULES + "|est=1",
            "B_CLOCK|weeks=2|kind=new_facility|what=新外星设施",
            "B_CLOCK|weeks=4|kind=retaliation|what=报复行动",
            "B_CLOCK|kind=mission_expires|mission_id=71|expiring=1|what=Ops"])   # No hours: sorted last.
        self.assertEqual(self.lines(out, "B_SCAN"), [
            "B_SCAN|site_id=600|kind=supply_drop|name=Drop|continent=Asia|supplies=150|next_supplies=50|scans_done=1"
            "|scans_total=4|scan_h=40|scan_days=9|pct=20|here=1",
            "B_SCAN|site_id=601|kind=poi|name=Rumor|continent=Asia|poi_t=POI_Scientist|reward=Scientist"
            "|reward_t=Reward_Scientist|scan_h=96|scan_days=4|pct=0",
            "B_SCAN|site_id=603|kind=faction_hq|name=Reaper HQ|continent=Europe|faction_id=700"
            "|faction_t=Faction_Reapers|mode=Intel|mode_t=ResistanceMode_Intel|scan_h=10|scan_days=1|pct=50",
            "B_SCAN|site_id=604|kind=faction_hq|faction_id=701|known=0"])
        self.assertEqual(self.lines(out, "B_BM"), ["B_BM|site_id=610|state=hidden"])
        self.assertIn("B_MISSION|mission_id=71|mission=Ops|source_t=MissionSource_GuerillaOp|region=Alpha"
                      "|difficulty=Easy|expiring=1|can_launch=1|", out)
        self.assertNotIn("B_MISSING", out)
        for spoiler in ("despawn", "appear", "reward_amount", "expires_h", "h=200", "spoiler"):
            self.assertNotIn(spoiler, out)
        self.assertNotIn("# not shown in the game UI", out)   # briefing names no uiHidden fields

    def test_scan_spoilers(self):
        out = xq.briefing_text(log_path=self.launch(*scan_export()), visibility="all")
        self.assertEqual(self.lines(out, "B_CLOCK"), [
            "B_CLOCK|h=20|days=1|kind=covert|action_id=80|what=Edu",
            "B_CLOCK|h=30|days=2|kind=mission_expires|mission_id=71|expiring=1|what=Ops|spoiler=1",
            "B_CLOCK|h=40|days=2|kind=scan|site_id=600|site_kind=supply_drop|what=扫描完成：Drop（这次扫描给 50 补给）"
            "|est=1",
            "B_CLOCK|h=100|days=5|kind=month_end|what=空投补给（月末）|rules=" + xq.MONTH_END_RULES + "|est=1",
            "B_CLOCK|h=120|days=5|kind=poi_despawn|site_id=601|what=传闻消失（复仇者号不去扫描的话）：Rumor|spoiler=1",
            "B_CLOCK|h=200|days=9|kind=mission_expires|mission_id=72|what=Council|spoiler=1",
            "B_CLOCK|h=300|days=13|kind=black_market_appears|site_id=610"
            "|what=黑市最早出现（这之后第一次刷出传闻时改为黑市）|spoiler=1",
            "B_CLOCK|weeks=2|kind=new_facility|what=新外星设施",
            "B_CLOCK|weeks=4|kind=retaliation|what=报复行动"])
        self.assertIn("B_SCAN|site_id=601|kind=poi|name=Rumor|continent=Asia|poi_t=POI_Scientist|reward=Scientist"
                      "|reward_t=Reward_Scientist|reward_amount=1 Scientist|scan_h=96|scan_days=4|pct=0|spoiler=1\n", out)
        self.assertEqual([l.split("|")[1] for l in self.lines(out, "B_SCAN") if "spoiler=1" in l], ["site_id=601"])
        self.assertEqual(self.lines(out, "B_BM"), ["B_BM|site_id=610|state=hidden"])   # appear_h is shown in B_CLOCK instead.
        self.assertIn("# spoilers (the player cannot know these in the game): MISSION.expires_h, SCAN_SITE.despawn_h, "
                      "BLACK_MARKET.appear_h, SCAN_SITE.reward_amount", out)

    def test_region_scan_and_market_states(self):
        out = xq.briefing_text(log_path=self.launch(*scan_export(at="region", market="needs_scan")))
        self.assertIn("B_CLOCK|h=50|days=3|kind=scan|region_id=2|site_kind=region|what=扫描完成：Beta（联络）|est=1\n", out)
        self.assertNotIn("site_kind=supply_drop", out)
        self.assertEqual(self.lines(out, "B_BM"), ["B_BM|site_id=610|state=needs_scan|new_goods=1|buy_discount_pct=10"])
        self.assertIn("B_SCAN|site_id=610|kind=black_market|name=Black Market|continent=Asia|scan_h=30|scan_days=2"
                      "|pct=10\n", out)
        out = xq.briefing_text(log_path=self.launch(*scan_export(at="black_market", market="needs_scan")))
        self.assertIn("B_CLOCK|h=30|days=2|kind=scan|site_id=610|site_kind=black_market"
                      "|what=扫描完成：Black Market|est=1\n", out)
        self.assertIn("B_SCAN|site_id=610|kind=black_market|name=Black Market|continent=Asia|scan_h=30|scan_days=2"
                      "|pct=10|here=1\n", out)
        # A faction HQ scan repeats, so B_CLOCK includes a line only in intel mode.
        out = xq.briefing_text(log_path=self.launch(*scan_export(at="faction_hq")))
        self.assertIn("B_CLOCK|h=10|days=1|kind=scan|site_id=603|site_kind=faction_hq|what=下一次扫描给情报：Reaper HQ"
                      "（每扫完一轮给一次情报，数量随机，然后重新开始）|est=1\n", out)
        build = [x.replace("mode=Intel|mode_t=ResistanceMode_Intel", "mode=Build|mode_t=ResistanceMode_Build")
                 for x in scan_export(at="faction_hq")]
        self.assertNotIn("kind=scan", xq.briefing_text(log_path=self.launch(*build)))
        out = xq.briefing_text(log_path=self.launch(*scan_export(market="missing")), visibility="all")
        self.assertNotIn("B_BM|", out)
        self.assertNotIn("black_market_appears", out)
        self.assertIn("B_MISSING|item=black_market|what=黑市状态（导出时取不到黑市状态）|need=导出里没有", out)
        out = xq.briefing_text(log_path=self.launch(*briefing_export()))   # Export without scan_sites or black_market sections.
        self.assertEqual(self.lines(out, "B_MISSING"), [
            "B_MISSING|item=scan_sites|what=扫描点：传闻、补给空投点、黑市、派系总部|need=导出里没有",
            "B_MISSING|item=black_market|what=黑市状态|need=导出里没有"])

    def test_cli_and_bad_visibility(self):
        path = self.launch(*briefing_export())
        r = subprocess.run([sys.executable, str(TOOLS / "xse_query.py"), "briefing", "--top", "1", "--log-path", path],
                           capture_output=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("top=1 visibility=player", r.stdout)
        with self.assertRaises(xq.XseError):
            xq.briefing_text(log_path=path, visibility="spoiler")

    def test_no_ui_hidden_footer(self):
        # uiHidden values are used, but briefing does not end with the "# not shown in the game UI" line.
        out = xq.briefing_text(log_path=self.launch(*briefing_export()))
        self.assertIn("B_CHOSEN|kind=rescue|captured_ids=9:Chosen_Assassin", out)   # SOLDIER.captured
        self.assertNotIn("# not shown in the game UI", out)
        # A region scanning while the Avenger is elsewhere uses REGION.scan_hours in B_NET scanning.
        scanning = [x + "|scan=contact|scan_hours=50|scan_days=3" if x.startswith("REGION|region_id=2|") else x
                    for x in scan_export()]
        out = xq.briefing_text(log_path=self.launch(*scanning))
        self.assertIn("|scanning=Beta contact 50h|", out)
        self.assertNotIn("# not shown in the game UI", out)

    def test_blocked_covert_actions_in_one_line(self):
        out = xq.briefing_text(log_path=self.launch(*briefing_export()))
        self.assertIn("B_COVERT|status=blocked|cnt=1|actions=Hunt#81", out)
        self.assertNotIn("B_COVERT|action_id=81", out)

    def test_every_record_is_explained(self):
        out = xq.briefing_text(log_path=self.launch(*briefing_export()), visibility="all")
        out += xq.briefing_text(log_path=self.launch(*scan_export()), visibility="all")
        for rtype in sorted({l.split("|")[0] for l in body(out)}):
            self.assertNotIn("nothing in FORMAT.md", xq.explain_text([rtype]), rtype)
        for rtype in ("B_ORDERS", "B_GTS", "B_PSI", "B_SCAN", "B_BM"):
            self.assertIn(f"| `{rtype}` |", xq.explain_text([rtype]))


class SubRecordParentTest(TempLogs):
    """Verify sub-record grouping comes from spec refs rather than ref order."""

    @staticmethod
    def candidates(spec):
        """Return a map from each sub-record type to its single-target refs pointing at a counted type."""
        counted = {t for types in spec["sections"].values() for t in types}
        out = {}
        for ref in spec["refs"]:
            src = ref["from"].split(".", 1)[0]
            if (not ref.get("list") and len(ref["to"]) == 1 and src not in counted
                    and ref["to"][0].split(".", 1)[0] in counted):
                out.setdefault(src, []).append(ref)
        return out

    def test_one_parent_per_sub_record(self):
        spec = xq.load_spec()
        candidates = self.candidates(spec)
        for src, refs in candidates.items():
            with self.subTest(src=src):
                marked = [r["from"] for r in refs if r.get("parent")]
                self.assertLessEqual(len(marked), 1)
                if len(refs) > 1:   # S_COHESION has both id and mate_id pointing to SOLDIER.id.
                    self.assertEqual(len(marked), 1)
                    self.assertEqual(xq._sub_rules(spec)[src][0], marked[0].split(".", 1)[1])
        stray = [r["from"] for r in spec["refs"] if r.get("parent") and r not in candidates.get(
            r["from"].split(".", 1)[0], [])]
        self.assertEqual(stray, [])

    def test_ref_order_does_not_change_grouping(self):
        spec = xq.load_spec()
        refs = list(spec["refs"])
        i, j = [n for n, r in enumerate(refs) if r["from"].startswith("S_COHESION.")]
        refs[i], refs[j] = refs[j], refs[i]
        swapped = dict(spec, refs=refs)
        cohesion = str(self.write("cohesion.log", *cohesion_export()))
        brief = str(self.write("briefing.log", *briefing_export()))

        def outputs():
            with frozen_now(datetime(2026, 12, 17, 11, 30)):
                return [xq.get_text(["soldiers"], log_path=cohesion), xq.soldier_text("1", log_path=cohesion),
                        xq.soldier_text("2", log_path=cohesion), xq.soldier_text("squad", log_path=cohesion),
                        xq.briefing_text(log_path=brief)]
        before = outputs()
        with mock.patch.object(xq, "load_spec", return_value=swapped):
            self.assertEqual(outputs(), before)


def strip_spoilers(bodies):
    """Return bodies with all spec-marked spoiler records and spoiler fields removed.

    Rewrites each END's lines= field to count the kept records. SECTION counts stay unchanged because they never
    include spoiler records.
    """
    records = xq.load_spec()["records"]
    out, begin = [], None
    for b in bodies:
        rtype, *fields = b.split("|")
        rule = records.get(rtype, {})
        if rule.get("spoilerRecord"):
            continue
        fields = [f for f in fields if f.partition("=")[0] not in rule.get("spoiler", ())]
        if rtype == "BEGIN":
            begin = len(out)
        elif rtype == "END":
            fields = [f"lines={len(out) - begin + 1}" if f.startswith("lines=") else f for f in fields]
        out.append("|".join([rtype] + fields))
    return out


class SpoilerDiffTest(TempLogs):
    """Verify visibility="player" produces identical output with or without spoilers in the export.

    Any difference means a spoiler leaked into output, either directly or through a computed value.
    """

    EXPORTS = {"export": export(), "spoiler": spoiler_export(), "cohesion": cohesion_export(),
               "roster": roster_export(), "briefing": briefing_export(), "scan": scan_export(),
               "scan_region": scan_export(at="region", market="needs_scan"),
               "scan_market": scan_export(at="black_market", market="open"),
               "scan_hq": scan_export(at="faction_hq", market="missing")}

    @staticmethod
    def outputs(path, visibility):
        calls = {"get all": lambda: xq.get_text(["all"], log_path=path, visibility=visibility),
                 # Mix ids of spoiler records/fields (S_TRAIT_PENDING, M_ENEMIES) with non-spoiler ids.
                 "get all --id": lambda: xq.get_text(["all"], log_path=path, visibility=visibility,
                                                     ids=["Trait_Cautious", "AdvTrooperM1", "1", "71", "610"]),
                 "soldier squad": lambda: xq.soldier_text("squad", log_path=path, visibility=visibility),
                 "roster": lambda: xq.roster_text(top=2, log_path=path, visibility=visibility),
                 "briefing": lambda: xq.briefing_text(log_path=path, visibility=visibility)}
        with frozen_now(datetime(2026, 12, 17, 11, 30)):
            return {name: call() for name, call in calls.items()}

    def test_player_output_is_the_same_without_spoilers(self):
        differs_in_all = []
        for name, bodies in self.EXPORTS.items():
            stripped = strip_spoilers(bodies)
            orig_path = str(self.write(f"{name}.log", *bodies))
            stripped_path = str(self.write(f"{name}-stripped.log", *stripped))
            with self.subTest(export=name):
                self.assertEqual(self.outputs(orig_path, "player"), self.outputs(stripped_path, "player"))
            if self.outputs(orig_path, "all") != self.outputs(stripped_path, "all"):
                differs_in_all.append(name)
        # Sanity check: under visibility="all", exports with spoilers must differ.
        self.assertEqual(differs_in_all, ["spoiler", "briefing", "scan", "scan_region", "scan_market", "scan_hq"])


def regions(*rows):
    """Build a {region_id: fields} map, shaped as briefing reads REGION, from (region_id, linked, extra_fields) rows."""
    return {rid: {"region_id": rid, "region": f"R{rid}", "linked": linked, **more} for rid, linked, more in rows}


OUTPOST = {"level": "outpost"}
CONTACT = {"level": "contact"}
LOCKED = {"level": "locked"}


def offer(intel):
    """Return fields for an unlocked region offered for contact at this intel cost."""
    return {"level": "unlocked", "next": "contact", "cost_t": f"Intel:{intel}"}


class ContactPlanTest(unittest.TestCase):
    """Tests for the cheapest contact chain to a region (B_DOOM_SRC path)."""

    CASES = [
        # name, regions, target, unit intel price per link, path [(region_id, intel, exact)]
        ("a chain: the offered cost, then unit x links to the outpost",
         regions(("1", "2", OUTPOST), ("2", "1,3", offer(30)), ("3", "2", LOCKED)),
         "3", 30, [("2", 30, True), ("3", 60, False)]),
        ("an offered region next to a contact",
         regions(("1", "2", OUTPOST), ("2", "1,3", offer(30)), ("3", "2", LOCKED)),
         "2", 30, [("2", 30, True)]),
        ("the target is already contacted",
         regions(("1", "2", OUTPOST), ("2", "1", CONTACT)), "2", None, []),
        ("the unit price is the most common one",
         regions(("1", "2,3,4", OUTPOST), ("2", "1", offer(30)), ("3", "1", offer(30)), ("4", "1,5", offer(20)),
                 ("5", "4", LOCKED)),
         "5", 30, [("4", 20, True), ("5", 60, False)]),
        ("a region scanning for contact counts as contacted and costs nothing",
         regions(("1", "2,4", OUTPOST), ("2", "1,3", {"level": "unlocked", "scan": "contact"}),
                 ("3", "2", LOCKED), ("4", "1", offer(30))),
         "3", 30, [("3", 60, False)]),
        ("no route to an outpost: 5 links",
         regions(("1", "2", OUTPOST), ("2", "1", offer(30)), ("6", "7", CONTACT), ("7", "6", LOCKED)),
         "7", 30, [("7", 150, False)]),
        ("nothing contacted yet", regions(("1", "2", LOCKED), ("2", "1", offer(30))), "2", None, None),
        ("an unknown region id", regions(("1", "2", OUTPOST), ("2", "1", offer(30))), "9", 30, None),
        ("no link to the target", regions(("1", "", OUTPOST), ("2", "", LOCKED)), "2", None, None),
        ("a neighbour with an unknown cost (no unit price) does not hide the known route",
         regions(("1", "2,3", CONTACT), ("2", "1", offer(40)), ("3", "1", LOCKED)), "2", None, [("2", 40, True)]),
        ("the target's cost is unknown",
         regions(("1", "2,3", CONTACT), ("2", "1", offer(40)), ("3", "1", LOCKED)), "3", None, None),
        ("a new contact that costs 0 is still a step: it takes a contact",
         regions(("1", "2,4,5", OUTPOST), ("2", "1,3", offer(0)), ("3", "2", LOCKED), ("4", "1", offer(30)),
                 ("5", "1", offer(30))),
         "3", 30, [("2", 0, True), ("3", 60, False)]),
    ]

    def test_cases(self):
        for name, rs, target, unit, path in self.CASES:
            with self.subTest(name):
                got_unit, find = xq.contact_plan(rs)
                self.assertEqual((got_unit, find(target)), (unit, path))

    # Signal Flare (free_contact=1): every offer quotes 0 until the first contact is made.
    FLARE = regions(("1", "2", OUTPOST), ("2", "1,3", offer(0)), ("3", "2", LOCKED))
    FREE_CASES = [
        # name, target, free_contact, unit, path
        ("the free contact is one step", "2", True, None, [("2", 0, True)]),
        ("a step beyond the free contact has no price", "3", True, None, None),
        ("without the flag a 0 quote is a price", "2", False, 0, [("2", 0, True)]),
        ("without the flag a 0 quote prices later steps", "3", False, 0, [("2", 0, True), ("3", 0, False)]),
    ]

    def test_free_contact(self):
        for name, target, free, unit, path in self.FREE_CASES:
            with self.subTest(name):
                got_unit, find = xq.contact_plan(self.FLARE, free)
                self.assertEqual((got_unit, find(target)), (unit, path))


class ClockTest(TempLogs):
    """Tests for elapsed-time formatting of export and log timestamps.

    Test logs open at 11:00:00 with BEGIN at [0006.00] (written at 11:00:06); file mtime is 11:10.
    """

    WRITTEN = datetime(2026, 12, 17, 11, 10).timestamp()

    def test_status(self):
        path = str(self.write("Launch.log", *export(), mtime=self.WRITTEN))
        for now, line in (
                (datetime(2026, 12, 17, 11, 15, 30),
                 "real_time: exported=2026-12-17 11:00:06 (15 min ago) "
                 "log_written=2026-12-17 11:10:00 (5 min ago) now=2026-12-17 11:15"),
                (datetime(2026, 12, 17, 13, 30, 6),   # Two hours or more: show hours and minutes.
                 "real_time: exported=2026-12-17 11:00:06 (2 h 30 min ago) "
                 "log_written=2026-12-17 11:10:00 (2 h 20 min ago) now=2026-12-17 13:30"),
                (datetime(2026, 12, 17, 11, 0),       # System clock behind the log: clamp to 0, never negative.
                 "real_time: exported=2026-12-17 11:00:06 (0 min ago) "
                 "log_written=2026-12-17 11:10:00 (0 min ago) now=2026-12-17 11:00")):
            with self.subTest(now=now), frozen_now(now):
                self.assertIn(line + "\n", xq.status_text(path))

    def test_briefing_header(self):
        path = str(self.write("Launch.log", *briefing_export(), mtime=self.WRITTEN))
        head = (f"# briefing v={xq.BRIEFING_VERSION} | export seq=1 v={V} date=2035-03-01T07:00 "
                "screen=UIFacilityGrid | exported 2026-12-17 11:00 ({}) | after: none | top=20 visibility=player")
        for now, ago in ((datetime(2026, 12, 17, 11, 15, 30), "15 min ago"),
                         (datetime(2026, 12, 17, 13, 30, 6), "2 h 30 min ago"),
                         (datetime(2026, 12, 17, 11, 0), "0 min ago")):
            with self.subTest(now=now), frozen_now(now):
                self.assertEqual(xq.briefing_text(log_path=path).splitlines()[0], head.format(ago))


if __name__ == "__main__":
    unittest.main()
