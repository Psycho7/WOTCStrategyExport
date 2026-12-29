"""Tests for tools/xse_mock.py, using only the standard library.

Run with:
    python -m unittest discover -s tools/tests -p "test_*.py"

Every scenario must pass the format checker, the query tools must read it without errors, and the
player view of each query must not change when the spoilers are stripped from the log.
"""
import contextlib
import copy
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import xse_covert as xcv  # noqa: E402
import xse_format as xf  # noqa: E402
import xse_guerrilla as xg  # noqa: E402
import xse_mock as xm  # noqa: E402
import xse_planning as xpl  # noqa: E402
import xse_query as xq  # noqa: E402
import xse_sortie as xs  # noqa: E402
import xse_timeline as tl  # noqa: E402

TEXTS = {}


def scenario_text(name):
    """Return the scenario's log text, built once per test run."""
    if name not in TEXTS:
        TEXTS[name] = xm.scenario(name)
    return TEXTS[name]


def facility_id(path):
    """The id of the first alien facility mission in the log's latest export, or None."""
    ex = xq.parse_export(xq.latest_export(path).block)
    return next((r.value("id") for _, recs in ex.sections.values() for r in recs
                 if r.type == "MISSION" and r.value("source_t") == "MissionSource_AlienNetwork"), None)


# Player-view queries compared on the original and the stripped log. Each takes a log path and returns text.
# Add new report tools here to cover them with the spoiler check.
PLAYER_VIEWS = {
    "briefing": lambda p: xq.briefing_text(log_path=p),
    "roster": lambda p: xq.roster_text(log_path=p),
    "get all": lambda p: xq.get_text(["all"], log_path=p),
    "get all --full": lambda p: xq.get_text(["all"], full=True, log_path=p),
    "soldier squad": lambda p: xq.soldier_text("squad", log_path=p),
    "sortie": lambda p: xs.sortie_text(log_path=p),
    "sortie who": lambda p: xs.sortie_text(log_path=p, who=["1001,1002,1003,1004,1005,1006,1007,1008"]),
    "covert": lambda p: xcv.covert_text(log_path=p),
    "guerrilla": lambda p: xg.guerrilla_text(log_path=p),
    "planning": lambda p: xpl.planning_text(log_path=p),
    **{f"planning {k}": (lambda k: lambda p: xpl.planning_text(log_path=p, kind=k))(k) for k in xpl.KINDS},
    "timeline": lambda p: tl.timeline_text(log_path=p),
    "timeline facility": lambda p: tl.timeline_text(log_path=p, facility=facility_id(p)),
}
# read is left out: it prints raw records, and END lines counts the spoiler records the player view drops.

# Header lines that carry real time ("14 min ago", exported=...) and so may differ between two runs.
_TIME_LINE = re.compile(r"min ago|^real_time:")


def without_time(text):
    return "\n".join(line for line in text.splitlines() if not _TIME_LINE.search(line))


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write_log(self, text, sub="orig"):
        d = self.dir / sub
        d.mkdir(exist_ok=True)
        p = d / "Launch.log"
        p.write_bytes(text.encode("utf-8"))
        return str(p)


class ScenarioFormatTests(TempDirTest):
    def test_scenarios_pass_checker(self):
        for name in xm.SCENARIOS:
            with self.subTest(scenario=name):
                report, errors = xm.check(scenario_text(name))
                self.assertEqual(errors, 0, "\n".join(report))

    def test_scenarios_pass_checker_cli(self):
        """Run xse_format.main on the written file, as a user would."""
        for name in xm.SCENARIOS:
            with self.subTest(scenario=name):
                path = self.write_log(scenario_text(name), name)
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = xf.main(["--log-path", path])
                self.assertEqual(code, 0, out.getvalue())
                self.assertIn(", 0 error(s)", out.getvalue())

    def test_begin_version_is_spec_version(self):
        v = xm.load_spec()["version"]
        for name in xm.SCENARIOS:
            with self.subTest(scenario=name):
                begins = re.findall(r"XSE\|BEGIN\|v=(\d+)\|", scenario_text(name))
                self.assertTrue(begins)
                self.assertEqual(set(begins), {str(v)})

    def test_every_scenario_has_spoilers(self):
        """The spoiler check is only meaningful if each scenario writes spoilers."""
        spec = xm.load_spec()
        for name in xm.SCENARIOS:
            with self.subTest(scenario=name):
                text = scenario_text(name)
                self.assertNotEqual(text, xm.strip_spoilers(text, spec))


class QueryToolTests(TempDirTest):
    def test_tools_run_on_every_scenario(self):
        for name in xm.SCENARIOS:
            path = self.write_log(scenario_text(name), name)
            calls = dict(PLAYER_VIEWS)
            calls.update({
                "status": lambda p: xq.status_text(log_path=p),
                "briefing all": lambda p: xq.briefing_text(log_path=p, visibility="all"),
                "roster all": lambda p: xq.roster_text(log_path=p, visibility="all"),
                "get all spoiler": lambda p: xq.get_text(["all"], log_path=p, visibility="spoiler"),
                "read": lambda p: xq.read_text(log_path=p),
                "read --all": lambda p: xq.read_text(all_exports=True, log_path=p, visibility="all"),
                "sortie all": lambda p: xs.sortie_text(log_path=p, visibility="all"),
                "covert all": lambda p: xcv.covert_text(log_path=p, visibility="all"),
                "guerrilla all": lambda p: xg.guerrilla_text(log_path=p, visibility="all"),
                "planning all": lambda p: xpl.planning_text(log_path=p, visibility="all"),
                "timeline all": lambda p: tl.timeline_text(log_path=p, visibility="all"),
                "timeline all facility": lambda p: tl.timeline_text(log_path=p, visibility="all",
                                                                    facility=facility_id(p)),
            })
            for label, fn in calls.items():
                with self.subTest(scenario=name, call=label):
                    out = fn(path)
                    self.assertTrue(out.strip())

    def briefing(self, name, visibility="player"):
        return xq.briefing_text(log_path=self.write_log(scenario_text(name), name), visibility=visibility)

    def test_squad_select(self):
        path = self.write_log(scenario_text("squad_select"))
        out = xq.briefing_text(log_path=path)
        self.assertRegex(out, r"B_MISSION\|[^\n]*Retaliation[^\n]*selected=1")
        self.assertIn("B_SQUAD|max=6|max_from=gts|soldiers=20|ready=14|shaken=2|injured=2|covert=2", out)
        self.assertEqual(len(re.findall(r"^B_UNAVAIL\|", out, re.M)), 6)
        self.assertRegex(out, r"B_BOND\|")
        squad = xq.soldier_text("squad", log_path=path)
        self.assertEqual(len(re.findall(r"^SOLDIER\|[^\n]*\|in_squad=1", squad, re.M)), 6)
        self.assertIn("nick='双\\u007C刃=剑'", squad)  # the query keeps | escaped
        self.assertIn("selected_mission: ", xq.status_text(log_path=path))

    def test_guerrilla_pick(self):
        out = self.briefing("guerrilla_pick")
        ops = re.findall(r"^B_MISSION\|[^\n]*GuerillaOp[^\n]*$", out, re.M)
        self.assertEqual(len(ops), 3)
        self.assertTrue(all("de_t=" in o for o in ops))
        self.assertEqual(sum("chosen_t=" in o for o in ops), 2)
        self.assertNotIn("expires_h", out)
        self.assertEqual(len(re.findall(r"kind=mission_expires", self.briefing("guerrilla_pick", "all"))), 3)

    def test_doom(self):
        out = self.briefing("doom_pressure")
        self.assertIn("B_DOOM|doom=9/12|fortress=2|facilities=6", out)
        self.assertRegex(out, r"B_DOOM_SRC\|[^\n]*locked=1\|path=")
        self.assertNotIn("facility_doom", out)
        timer = self.briefing("doom_lose_timer", "all")
        self.assertIn("lose_timer=13d5h20m|accelerating=1", timer)
        self.assertNotIn("kind=facility_doom", timer)
        self.assertIn("after: PHASE", timer)

    def test_chosen_near_level(self):
        out = self.briefing("chosen_near_level")
        line = next(l for l in out.splitlines() if "chosen_t=Chosen_Warlock" in l and l.startswith("B_CHOSEN"))
        self.assertIn("knowledge=72|level=哨兵", line)
        self.assertIn("to_next=3", line)
        self.assertIn("month_end=76 收藏家", line)
        self.assertIn("stronghold=", line)
        self.assertIn("captured_ids=", line)

    def test_edge_empty(self):
        out = self.briefing("edge_empty")
        self.assertIn("B_MISSING|item=scan_sites", out)
        self.assertIn("B_MISSING|item=black_market", out)
        self.assertIn("B_GTS|status=no_facility", out)
        self.assertEqual(len(re.findall(r"^B_CHOSEN\|chosen_id=\d+\|known=0$", out, re.M)), 3)
        self.assertNotIn("B_COVERT", out)

    def timeline(self, name, visibility="player", facility=False):
        p = self.write_log(scenario_text(name), name)
        return tl.timeline_text(log_path=p, visibility=visibility, facility=facility_id(p) if facility else None)

    @staticmethod
    def tl_line(out, prefix, contains=""):
        return next(l for l in out.splitlines() if l.startswith(prefix + "|") and contains in l)

    def test_timeline_doom(self):
        """The values the doom_pressure / doom_lose_timer docstrings promise (worked through by hand)."""
        out = self.timeline("doom_pressure", facility=True)
        self.assertIn("|de_doom=秘密|full_min=0天(9+秘密≤2+设施≤2)|", self.tl_line(out, "TL_DOOM"))
        self.assertEqual(self.tl_line(out, "TL_HIT"), "TL_HIT|id=1009|reg=东欧|rm=3"
                                                      "|full_min=34天(6+秘密≤2+设施≤2+要塞≤1+新设施≤2)|est=1")
        out = self.timeline("doom_pressure", "all", facility=True)
        self.assertIn("|full_min=5天(9+秘密≤2+要塞≤1)|", self.tl_line(out, "TL_DOOM"))
        self.assertEqual(self.tl_line(out, "TL_HIT"), "TL_HIT|id=1009|reg=东欧|rm=3"
                                                      "|full_min=40天(6+秘密≤2+设施≤2+要塞≤1+新设施≤2)|est=1|spoiler=1")
        self.assertIn("|can_launch=0|locked=1|path=东欧|cost=150 情报|est=1", self.tl_line(out, "TL_SRC", "id=1009"))
        out = self.timeline("doom_lose_timer", facility=True)
        doom = self.tl_line(out, "TL_DOOM")
        self.assertIn("|accel=1|lose_timer=13d5h20m", doom)
        self.assertNotIn("full_min", doom)
        self.assertEqual(self.tl_line(out, "TL_HIT"), "TL_HIT|id=1009|reg=东欧|rm=3|stops_timer=1"
                                                      "|resume_h=744(推迟672+宽限72)|full_min=31天(9+秘密≤2+设施≤2)|est=1")

    def test_timeline_chosen_near_level(self):
        """The covert soldiers' time comes from the running action (60 h), as the docstring promises."""
        out = self.timeline("chosen_near_level")
        self.assertIn("|hero_out=Omar#1006(执行隐秘行动中60h)|", self.tl_line(out, "TL_CHOSEN", "n=术士"))
        # The mock's status days match the action as the game's do: ceil(60 / 24) = 3.
        self.assertEqual(re.findall(r"\|status_n=(\d+)\|status_unit=[^|]*\|hq_status=eStatus_CovertAction",
                                    scenario_text("chosen_near_level")), ["3", "3"])

    def test_timeline_covert_levers(self):
        out = self.timeline("covert_levers")
        self.assertEqual(self.tl_line(out, "TL_IDLE"), "TL_IDLE|covert=空|eng=2|slots=反抗军议事厅:1,反抗军通讯:1")
        self.assertIn("|know=47(破坏者)|me=50(哨兵)|cap1=60(哨兵)|scalar=0.67|", self.tl_line(out, "TL_CHOSEN", "n=术士"))
        self.assertIn("|know=72(破坏者)|me=75(收藏家)|cap1=74(哨兵)|scalar=0.67|", self.tl_line(out, "TL_CHOSEN", "n=猎人"))
        self.assertIn("|scalar=0.67|", out)
        # The mock writes what the exporter writes for these levers.
        text = scenario_text("covert_levers")
        self.assertRegex(text, r"XSE\|R_HAND\|[^\n]*\|card_t=ResCard_GuardianAngels\|")
        self.assertNotRegex(text, r"XSE\|R_ORDER\|[^\n]*\|card_t=ResCard_GuardianAngels\|")
        self.assertRegex(text, r"XSE\|COVERT\|[^\n]*CovertActionRisk_Ambush[^\n]*\|ambush=1")

    def test_covert_and_guerrilla_docstrings(self):
        """covert_levers / covert_month: people as name#id, month_end_h on the card lever, risk_ui, tired."""
        p = self.write_log(scenario_text("covert_levers"), "covert_levers")
        out = xcv.covert_text(log_path=p)
        ring = self.tl_line(out, "CV_LEVER", "kind=ring")
        self.assertRegex(ring, r"\|ids=(\w+#\d+,){3}\w+#\d+\|")
        self.assertIn("|month_end_h=386|", self.tl_line(out, "CV_LEVER", "kind=card"))
        self.assertTrue(all(re.search(r"\|ids=\w+#\d+", l) for l in out.splitlines() if l.startswith("CV_POOL|")))
        p = self.write_log(scenario_text("covert_month"), "covert_month")
        out = xcv.covert_text(log_path=p)
        self.assertIn("|starts_left=1|", self.tl_line(out, "CV_WIN"))
        self.assertIn("|risk_ui=偏低", self.tl_line(out, "CV", "id=1014"))
        ctx = self.tl_line(xg.guerrilla_text(log_path=p), "GU_CTX")
        self.assertIn("|tired=Tomas#1004(7d)", ctx)
        self.assertNotIn("out=", ctx)
        self.assertIn("|appear=0(距上次天选者出场0个任务，满3个后才可能出场)|", self.tl_line(tl.timeline_text(log_path=p), "TL_CHOSEN", "id=360"))

    def test_timeline_cap(self):
        """The player view stays within 1600 characters in every scenario, with a facility too."""
        for name in xm.SCENARIOS:
            for facility in (False, True):
                with self.subTest(scenario=name, facility=facility):
                    self.assertLessEqual(len(self.timeline(name, facility=facility)), 1600)


class SpoilerLeakTests(TempDirTest):
    """The player view must be the same with and without spoilers in the log; any difference is a leak."""

    def assert_no_spoiler_leak(self, text, view, label=""):
        """Run view(log_path) on text and on text without spoilers; fail if the outputs differ."""
        orig = self.write_log(text, "orig")
        stripped = self.write_log(xm.strip_spoilers(text), "stripped")
        a, b = without_time(view(orig)), without_time(view(stripped))
        if a != b:
            diff = [f"- {x}" for x in a.splitlines() if x not in b.splitlines()]
            diff += [f"+ {x}" for x in b.splitlines() if x not in a.splitlines()]
            self.fail(f"{label}: player view changes when spoilers are stripped:\n" + "\n".join(diff[:20]))

    def test_player_views(self):
        for name in xm.SCENARIOS:
            for label, view in PLAYER_VIEWS.items():
                with self.subTest(scenario=name, view=label):
                    self.assert_no_spoiler_leak(scenario_text(name), view, f"{name} / {label}")


class StripSpoilersTests(unittest.TestCase):
    def test_removes_spoilers_and_recounts(self):
        spec = xm.load_spec()
        records = spec["records"]
        text = xm.strip_spoilers(scenario_text("squad_select"), spec)
        count = None
        for line in text.splitlines():
            m = re.match(r"\[[^\]]*\] XSE: XSE\|(.*)", line)
            if not m:
                continue
            rtype, *parts = m[1].split("|")
            d = records[rtype]
            self.assertFalse(d.get("spoilerRecord"), rtype)
            keys = {p.split("=", 1)[0] for p in parts}
            self.assertFalse(keys & set(d.get("spoiler", [])), rtype)
            if rtype == "BEGIN":
                count = 0
            if count is not None:
                count += 1
            if rtype == "END":
                self.assertIn(f"lines={count}", parts)
                count = None

    def test_keeps_crlf(self):
        text = scenario_text("edge_empty").replace("\n", "\r\n")
        out = xm.strip_spoilers(text)
        self.assertTrue(all(l.endswith("\r") for l in out.split("\n")[:-1]))


class SpecDrivenTests(unittest.TestCase):
    def test_missing_default_raises(self):
        """A new required field without a default must fail loudly, naming record and field."""
        spec = copy.deepcopy(xm.load_spec())
        spec["records"]["SOLDIER"]["required"].append("brand_new_field")
        ex = xm.MockExport(spec=spec)
        with self.assertRaises(xm.MockError) as cm:
            ex.soldier("Ana Ruiz", "Ranger", 3)
        self.assertIn("SOLDIER.brand_new_field", str(cm.exception))

    def test_given_value_satisfies_new_required_field(self):
        spec = copy.deepcopy(xm.load_spec())
        spec["records"]["SOLDIER"]["required"].append("brand_new_field")
        ex = xm.MockExport(spec=spec)
        s = ex.soldier("Ana Ruiz", "Ranger", 3, brand_new_field=1)
        self.assertEqual(s["brand_new_field"], "1")

    def test_new_record_without_section_raises(self):
        spec = copy.deepcopy(xm.load_spec())
        spec["records"]["NEW_THING"] = {"scope": "block", "required": ["x"], "optional": []}
        ex = xm.MockExport(spec=spec)
        with self.assertRaises(xm.MockError) as cm:
            ex.add("NEW_THING", x=1)
        self.assertIn("NEW_THING", str(cm.exception))

    def test_unknown_field_and_record_raise(self):
        ex = xm.MockExport()
        with self.assertRaises(xm.MockError):
            ex.add("RESOURCES", not_a_field=1)
        with self.assertRaises(xm.MockError):
            ex.add("NOT_A_RECORD")

    def test_required_field_passed_as_none_raises(self):
        ex = xm.MockExport()
        with self.assertRaises(xm.MockError) as cm:
            ex.add("RESOURCES", supplies=None)
        self.assertIn("RESOURCES.supplies", str(cm.exception))

    def test_variant_fields(self):
        ex = xm.MockExport()
        m = ex.mission("x", "DestroyRelay", enemies="not_cached")
        e = next(r for r in ex.sections["missions"] if r.type == "M_ENEMIES")
        self.assertEqual(set(e.fields), {"id", "status"})
        self.assertEqual(e["id"], m["id"])

    def test_template_name_must_be_ascii(self):
        ex = xm.MockExport()
        ex.add("INV", item="x", item_t="不是模板")
        with self.assertRaises(xm.MockError):
            ex.bodies()

    def test_sub_record_follows_parent(self):
        ex = xm.MockExport()
        a = ex.soldier("A", "Ranger", 1)
        b = ex.soldier("B", "Ranger", 1)
        ex.add("S_ABIL", a, abil="late", abil_t="Late")
        recs = ex.sections["soldiers"]
        i = next(i for i, r in enumerate(recs) if r.get("abil_t") == "Late")
        self.assertLess(i, recs.index(b))
        self.assertEqual(recs[i]["id"], a["id"])

    def test_section_counts(self):
        ex = xm.MockExport()
        ex.soldier("A", "Ranger", 1)
        body = ex.bodies()
        self.assertIn("SECTION|name=soldiers|count=1", body)
        self.assertEqual(body[-1], f"END|seq=1|lines={len(body)}")


class EscapeTests(unittest.TestCase):
    def test_escape(self):
        self.assertEqual(xm.escape("a|b=c\\d\ne\rf"), "a\\u007Cb\\u003Dc\\\\d\\nef")
        self.assertEqual(xm.escape("游侠"), "\\u6E38\\u4FA0")
        self.assertEqual(xm.escape("\x01\x7f"), "\\u0001\\u007F")
        self.assertEqual(xm.escape("\U0001F600"), "\\uD83D\\uDE00")

    def test_round_trip_through_query_decode(self):
        s = "双|刃=剑\\ 换\n行"
        self.assertEqual(xq.decode(xm.escape(s)), s)


class CliTests(TempDirTest):
    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = xm.main(argv)
        return code, out.getvalue()

    def test_list(self):
        code, out = self.run_main(["--list"])
        self.assertEqual(code, 0)
        for name in xm.SCENARIOS:
            self.assertIn(name + ":", out)

    def test_write_one_and_all(self):
        target = self.dir / "one.log"
        code, out = self.run_main(["edge_empty", "--out", str(target)])
        self.assertEqual(code, 0, out)
        self.assertTrue(target.read_bytes().startswith(b"Log: Log file open"))
        code, out = self.run_main(["all", "--out", str(self.dir / "all")])
        self.assertEqual(code, 0, out)
        self.assertEqual(len(list((self.dir / "all").glob("*.log"))), len(xm.SCENARIOS))

    def test_unknown_scenario(self):
        with self.assertRaises(xm.MockError):
            xm.scenario("nope")


if __name__ == "__main__":
    unittest.main()
