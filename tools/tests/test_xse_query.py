"""Tests for tools/xse_query.py. Standard library only:

    python -m unittest discover -s tools/tests -p "test_*.py"

Logs are written to a temporary folder. The consistency test also runs Read-XseExport.ps1 and is
skipped when pwsh is not installed.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import xse_query as xq  # noqa: E402

BEGIN = ("BEGIN|v=7|seq={seq}|trigger=avenger_open|date=2035-03-01T07:00|history=100|realtime=3|load=1"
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
    """A v9 export: soldiers 1 and 2 share one S_COHESION (under 1), soldier 3 has none; rulers in threats."""
    body = [
        BEGIN.format(seq=seq, screen="UISquadSelect").replace("v=7", "v=9"),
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
    """The record lines of a result, without the "#" notes."""
    return [l for l in text.splitlines() if not l.startswith("#")]


def log_text(*bodies):
    lines = ["Log: Log file open, 12/17/26 11:00:00", "Init: synthetic"]
    lines += [f"[0006.{i:02d}] XSE: XSE|{b}" for i, b in enumerate(bodies)]
    return "\r\n".join(lines) + "\r\n"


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


class ReadTest(TempLogs):
    def test_latest_and_all(self):
        path = self.launch(*export(1), *export(2))
        latest = xq.read_text(log_path=path).splitlines()
        self.assertTrue(latest[0].startswith("BEGIN|v=7|seq=2"))
        self.assertEqual(latest[1], "CAMPAIGN|campaign=2026.12.08-19.26.09|difficulty=老兵")
        self.assertEqual(latest[-1], "")
        everything = xq.read_text(all_exports=True, log_path=path).splitlines()
        self.assertEqual(sum(1 for l in everything if l.startswith("BEGIN|")), 2)

    def test_raw(self):
        out = xq.read_text(raw=True, log_path=self.launch(*export()))
        self.assertIn("difficulty=\\u8001\\u5175", out)

    def test_incomplete_block_is_ignored(self):
        path = self.launch(*export(1), *export(2)[:5])
        self.assertTrue(xq.read_text(log_path=path).startswith("BEGIN|v=7|seq=1"))

    def test_log_folder_as_path(self):
        self.launch(*export(3))
        self.assertTrue(xq.read_text(log_path=str(self.dir)).startswith("BEGIN|v=7|seq=3"))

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
        self.assertTrue(lines[2].startswith("BEGIN|v=7|seq=7"))

    def test_no_backup_fallback_for_other_files(self):
        self.write("Launch-backup-2026.12.16-10.00.00.log", *export(7))
        other = self.write("other.log", "SKIP|trigger=x|reason=not_in_strategy")
        with self.assertRaises(xq.XseError):
            xq.read_text(log_path=str(other))

    def test_missing(self):
        with self.assertRaisesRegex(xq.XseError, "does not exist"):
            xq.read_text(log_path=str(self.dir / "Launch.log"))


class StatusTest(TempLogs):
    def test_nothing_after(self):
        out = xq.status_text(self.launch(*export(4)))
        self.assertIn("source=Launch.log old_process=0", out)
        self.assertIn("export: v=7 seq=4 load=1 load_kind=save", out)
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

    def test_open_block(self):
        out = xq.status_text(self.launch(*export(1), *export(2)[:4]))
        self.assertIn("seq=1", out)
        self.assertIn("started but not finished", out)

    def test_phase_after_aborted_export(self):
        # An export that never wrote END must not hide the lines logged after it.
        path = self.launch(*export(1), *export(2)[:4], "PHASE|phase=tactical|seq=3|campaign=c|date=d")
        out = xq.status_text(path)
        self.assertIn("seq=1", out)
        self.assertIn("after_export: PHASE|phase=tactical|seq=3", out)
        self.assertEqual(xq.read_text(log_path=path).splitlines()[0].split("|")[2], "seq=1")


class GetTest(TempLogs):
    def test_default_omits(self):
        lines = xq.get_text(["inventory", "research"], log_path=self.launch(*export())).splitlines()
        self.assertEqual(lines[0], "# export v=7 seq=1 load=1 date=2035-03-01T07:00 screen=UIFacilityGrid "
                                   "trigger=avenger_open")
        self.assertNotIn("Sword_CV", "\n".join(lines))
        self.assertIn("INV|item=手雷|item_t=FragGrenade|qty=3", lines)
        self.assertIn("RESEARCH|science=10|shadow_chamber=0", lines)
        self.assertIn("R_AVAIL|list=labs|tech=T|tech_t=T1", lines)
        self.assertFalse(any(l.startswith("R_DONE") for l in lines))
        self.assertEqual(lines[-1], "# omitted: INV infinite=1×1, summary×1, R_DONE×1 (--full to include)")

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

    def test_ui_hidden_footer(self):  # the v7 spec marks INV.infinite as uiHidden
        path = self.launch(*export())
        full = xq.get_text(["inventory"], full=True, log_path=path)
        short = xq.get_text(["inventory"], log_path=path)
        self.assertIn("# not shown in the game UI (may differ from the screen; see FORMAT.md): INV.infinite", full)
        self.assertNotIn("not shown in the game UI", short)

    def test_backup_note_comes_first(self):
        self.write("Launch-backup-2026.12.16-10.00.00.log", *export(7))
        out = xq.get_text(["resources"], log_path=self.launch()).splitlines()
        self.assertTrue(out[0].startswith("# Launch.log has no complete export"))
        self.assertTrue(out[1].startswith("# export v=7 seq=7"))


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

    def test_pair_record_under_both_soldiers(self):  # v9: one S_COHESION per pair, under the lower id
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
    """A v8 export with a spoiler field (M_ENEMIES), a spoiler record and a spoiler field on a soldier."""
    body = [
        BEGIN.format(seq=seq, screen="UIMission_GOps").replace("v=7", "v=8"),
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
        self.assertIn("S_TRAIT|id=1|trait=Fear|trait_t=FearOfFire|desc=d", out)
        self.assertIn("M_ENEMIES|id=4|status=ok|shadow_count=6|shadow_crew=T, ?", out)
        self.assertNotIn("S_TRAIT_PENDING", out)
        self.assertNotIn("spoiler", out)  # the footers never hint at what was left out
        self.assertIn("# not shown in the game UI (may differ from the screen; see FORMAT.md): MISSION.squad_max", out)
        self.assertNotIn("PENDING", xq.soldier_text("1", log_path=self.path))
        self.assertNotIn("types=", xq.read_text(log_path=self.path))

    def test_all(self):
        out = xq.get_text(["soldiers", "missions"], full=True, log_path=self.path, visibility="all")
        self.assertIn("S_TRAIT_PENDING|id=1|", out)
        self.assertIn("|perfect_missions=2|", out)
        self.assertIn("# spoilers (the player cannot know these in the game): S_TRAIT.perfect_missions, "
                      "S_TRAIT_PENDING, M_ENEMIES.count, M_ENEMIES.types", out)
        self.assertEqual(xq.read_text(log_path=self.path, visibility="all"),
                         "\n".join(xq.decode(b) for b in spoiler_export()) + "\n\n")

    def test_spoiler_only(self):
        out = body(xq.get_text(["soldiers", "missions"], log_path=self.path, visibility="spoiler"))
        self.assertEqual(out[1:5], [
            "S_TRAIT|id=1|trait_t=FearOfFire|perfect_missions=2",
            "S_TRAIT_PENDING|id=1|trait=Cautious|trait_t=Trait_Cautious|desc=d",
            "SECTION|name=missions|count=1",
            "M_ENEMIES|id=4|count=6|types=T|types_t=AdvTrooperM1|unknown_types=1|cached_fl=2|cached_al=1",
        ])
        self.assertNotIn("SOLDIER|", "\n".join(out))
        self.assertIn("# no spoilers for this soldier", xq.soldier_text("1", log_path=self.launch(*export())
                                                                         , visibility="spoiler"))


@unittest.skipUnless(shutil.which("pwsh"), "pwsh not installed")
class SameAsPowerShellTest(unittest.TestCase):
    """read gives the same text as Read-XseExport.ps1 for every synthetic log in tools/tests."""

    def pwsh(self, log, all_exports):
        script = TOOLS / "Read-XseExport.ps1"
        cmd = ("[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
               f"& '{script}' -LogPath '{log}'" + (" -All" if all_exports else ""))
        r = subprocess.run(["pwsh", "-NoProfile", "-Command", cmd], capture_output=True)
        return r.stdout.decode("utf-8").replace("\r\n", "\n").rstrip("\n")

    def test_samples(self):
        samples = sorted((TOOLS / "tests").glob("watch-*.txt"))
        self.assertTrue(samples)
        for log in samples:
            for all_exports in (False, True):
                with self.subTest(log=log.name, all=all_exports):
                    try:
                        mine = xq.read_text(all_exports, log_path=str(log), visibility="all").rstrip("\n")
                    except xq.XseError as e:
                        mine = str(e)
                    self.assertEqual(mine, self.pwsh(log, all_exports))


class UsabilityTest(TempLogs):
    """Real time, version notes, get --id and explain."""

    def test_status_real_time_and_version(self):
        old = xq.status_text(log_path=self.launch(*export()))   # v7: older than the newest spec
        self.assertIn("real_time: exported=2026-12-17 11:00:06 (", old)
        self.assertIn(" log_written=", old)
        self.assertRegex(old, r"# this export is format v7; v\d+ adds: .*S_COHESION records")
        newest = max(xq._spec_versions(), key=int)
        current = [l.replace("v=9", f"v={newest}") for l in cohesion_export()]
        self.assertNotIn("# this export is format", xq.status_text(log_path=self.launch(*current)))

    def test_get_explains_what_an_old_format_lacks(self):
        out = xq.get_text(["gts", "soldiers"], log_path=self.launch(*export()))
        self.assertIn("# section 'gts' is not in this export: it is new in a format after v7", out)
        self.assertRegex(out, r"SECTION\|name=soldiers\|count=2\n# this export is format v7; v\d+ adds to "
                              r"this section: .*S_COHESION records")
        self.assertNotIn("RULER", out)   # threats were not asked for

    def test_get_by_id(self):
        path = self.launch(*export())
        out = body(xq.get_text(["all"], log_path=path, ids=["2"]))
        self.assertEqual([l.split("|", 1)[0] for l in out], ["SECTION", "SOLDIER", "S_ITEM", "S_BOND"])
        by_template = body(xq.get_text(["inventory"], log_path=path, ids=["Sword_CV"]))
        self.assertEqual(by_template[1], "INV|item=剑|item_t=Sword_CV|qty=inf|infinite=1")  # not omitted
        # a sub-record's template name picks its whole group
        text = xq.get_text(["soldiers"], log_path=path, ids=["Medikit"])
        self.assertEqual([l.split("|", 1)[0] for l in body(text)], ["SECTION", "SOLDIER", "S_ABILS", "S_ITEM"])
        self.assertIn("SOLDIER|id=1|", text)
        lines = text.splitlines()
        i = lines.index("SECTION|name=soldiers|count=2")   # count= stays the whole section's
        self.assertEqual(lines[i + 1], "# picked by id: 1 of the 2 records in this section")
        # a sub-record's id fields do not: S_BOND|id=2|mate_id=1 leaves soldier 2 out
        self.assertEqual([l.split("|", 2)[:2] for l in body(xq.get_text(["soldiers"], log_path=path, ids=["1"]))
                          if l.startswith("SOLDIER")], [["SOLDIER", "id=1"]])
        none = xq.get_text(["soldiers", "research"], log_path=path, ids=["9"])
        self.assertIn("# no record in section soldiers, research has the id or template name 9", none)
        self.assertNotIn("SECTION|", none)
        one = xq.get_text(["threats"], log_path=self.launch(*cohesion_export()), ids=["ViperKing"])
        self.assertIn("SECTION|name=threats|count=1\n# picked by id: 1 of the 1 record in this section\n", one)

    def test_explain(self):
        self.assertIn("M_ENEMIES: cached_fl（", xq.explain_text(["M_ENEMIES.cached_fl"]))
        self.assertTrue(xq.explain_text(["M_ENEMIES"]).startswith("| `M_ENEMIES` |"))
        self.assertTrue(xq.explain_text(["影子室数据"]).startswith("## 影子室数据"))
        nothing = xq.explain_text(["zzz"])
        self.assertIn("# nothing in FORMAT.md for 'zzz'", nothing)
        self.assertIn("visibility（剧透）", nothing)        # starts with v, but is not version history
        self.assertNotIn("变更", nothing)
        self.assertNotIn("战役和时间线的改动", nothing)     # inside the version history

    def test_format_headings_unique(self):
        """explain finds a section by its heading, so two sections must not share one."""
        headings = [s[0].lstrip("#").strip() for s in xq._format_doc()[1]]
        self.assertEqual([h for h in dict.fromkeys(headings) if headings.count(h) > 1], [])


def roster_export(seq=1):
    """A v9 export on the squad select screen: a selected mission and soldiers for the roster."""
    body = [
        BEGIN.format(seq=seq, screen="UISquadSelect").replace("v=7", "v=9") + "|selected_mission=67",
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
    """xse-issues.md: selected_mission, ids per section, explain S_ABILS, the roster."""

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
        self.assertIn("RESOURCES|supplies=100|intel=5", out)   # no id applies: the whole section
        self.assertIn("SniperRifle_MG_Schematic", out)
        self.assertNotIn("Medikit", out)
        self.assertIn("# picked by id: 1 of the 2 records in this section", out)
        plain = xq.get_text(["resources", "build_items"], log_path=self.path, ids=["SniperRifle_MG_Schematic"])
        self.assertNotIn("RESOURCES|", plain)   # a plain id still applies to every section
        none = xq.get_text(["build_items"], log_path=self.path, ids=["build_items:Nope"])
        self.assertIn("has the id or template name build_items:Nope", none)
        # a colon in front of a word that is not a section is part of the id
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
        self.assertNotIn("ap_hidden", player)
        self.assertNotIn("spoiler", player)
        self.assertIn("# spoilers (the player cannot know these in the game): SOLDIER.ap_hidden",
                      xq.roster_text(top=3, log_path=self.path, visibility="all"))


if __name__ == "__main__":
    unittest.main()
