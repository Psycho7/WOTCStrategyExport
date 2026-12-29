"""Tests for tools/xse_changes.py (FORMAT.md, 两份导出的变化), using only the standard library.

Run with:
    uv run python -m unittest discover -s tools/tests -p "test_*.py"

Test logs are written to a temporary folder. Set XSE_CHANGES_LOGS to real log paths (separated by
os.pathsep) to also check that comparing real exports runs.
"""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import xse_changes as xc  # noqa: E402
import xse_query as xq  # noqa: E402
import xse_report as xr  # noqa: E402

V = xq.load_spec()["version"]
D1, D2, D3 = "2035-09-10T09:06", "2035-09-10T15:00", "2035-09-12T08:00"


def u(s):
    """Escape non-ASCII text the way the exporter does (\\uXXXX)."""
    return "".join(c if ord(c) < 128 else "\\u%04X" % ord(c) for c in s)


def soldier(sid, name, rank_n=3, *, hq="eStatus_Active", status="可供使用", n="", unit="", hp="6/6", will="40/40",
            mental="eMentalState_Ready", kills=0, extra=""):
    return (f"SOLDIER|id={sid}|name={name}|nick=|rank=军衔{rank_n}|rank_n={rank_n}|class=游侠|class_t=Ranger"
            f"|char_t=Soldier|status={status}|status_n={n}|status_unit={unit}|hq_status={hq}|can_deploy=1|mental=x"
            f"|mental_t={mental}|will={will}|hp={hp}|aim=70|mob=12|def=0|dodge=0|hack=0|psi=0|armor=0|in_squad=0"
            f"|util_slots=2|util_used=1|pcs_slots=1|kills={kills}{extra}")


HURT = dict(hq="eStatus_Healing", status="受伤", n="4", unit="天", hp="3/6")


def item(sid, slot, name, t, extra=""):
    return f"S_ITEM|id={sid}|slot=eInvSlot_{slot}|item={name}|item_t={t}{extra}"


def inv(name, t, qty=1, cat="Weapon", extra=""):
    return f"INV|item={name}|item_t={t}|qty={qty}|cat={cat}|tier=0{extra}"


def cohesion(a, b, name, level=0, ready=True):
    return (f"S_COHESION|id={a}|mate_id={b}|mate={name}|level={level}|cohesion=30|threshold=30|compat=1"
            f"|compat_label=高" + ("|ready=1" if ready else ""))


def mission(mid, name="任务", src="MissionSource_GuerillaOp", reward="100 补给"):
    return (f"MISSION|id={mid}|source=s|source_t={src}|mission={name}|mission_t=M|op=o|region=东欧|region_t=R"
            f"|difficulty=困难|reward={reward}|can_launch=1|squad_max=6")


def dark(i, name, where, extra=""):
    return f"DARK_EVENT|de_id={i}|list={where}|de={name}" + (extra or f"|de_t=DarkEvent_{i}|summary=s")


def room(i, state, fac=""):
    return f"ROOM|room_id={i}|map={i}|row=0|state={state}" + (f"|facility={fac}|facility_t={fac}" if fac else "")


def covert(i, name, status):
    return f"COVERT|action_id={i}|status={status}|faction=死神|faction_t=F|objective=o|action={name}|action_t=A"


def base_world():
    """Sections of a small export; tests change copies of it."""
    return {
        "resources": ["RESOURCES|supplies=100|intel=50|alloys=10|elerium=5|elerium_cores=1|monthly_supplies=200"
                      "|ability_points=9|scientists=3|engineers=4|contacts=5/7|power=20/30"],
        "inventory": [inv("步枪", "AssaultRifle_CV", "inf", extra="|infinite=1"),
                      inv("外星合金", "AlienAlloy", 10, "Resource"),
                      inv("灰人尸体", "CorpseSectoid", 3, "Resource"),
                      inv("瞄准镜", "AimUpgrade_Bsc", 1, "Upgrade"),
                      inv("太刀", "ChosenSword_XCOM", 1)],
        "soldiers": [soldier(1, "Ann One"), item(1, "PrimaryWeapon", "步枪", "AssaultRifle_CV"),
                     soldier(2, "Bob Two"), item(2, "Utility", "急救包", "Medikit"),
                     soldier(3, "Cid Three"), cohesion(1, 2, "Bob Two", ready=False)],
        "missions": [mission(50, "破坏设施", "MissionSource_AlienNetwork"), mission(60)],
        "research": ["R_DONE|tech=甲|tech_t=TechA", "R_DONE|tech=线索|tech_t=Lead"],
        "proving_ground": ["PG_QUEUE|pos=1|tech=重甲|tech_t=OneTime", "PG_QUEUE|pos=2|tech=榴弹|tech_t=Repeat"],
        "facilities": [room(1, "under_construction", "电力"), room(2, "empty"), room(3, "facility", "实验室")],
        "covert_actions": [covert(70, "招募", "in_progress"), covert(71, "侦察", "blocked")],
        "threats": ["AVATAR|doom=4/12", "DOOM_SOURCE|mission_id=50|source_t=MissionSource_AlienNetwork|region=东欧|doom=2",
                    dark(80, "合金垫料", "pending"), dark(81, "关门", "pending"), dark(82, "秘密", "pending", "|secret=1"),
                    "CHOSEN|chosen_id=90|known=1|chosen=K|class=术士|chosen_t=Chosen_Warlock|kn_level=1|hunt_stage=1",
                    "CHOSEN|chosen_id=91|known=0"],
        "projects": ["PJ|kind=pg|pj=别的|pj_t=Other|visible=1|cost_t=|meets_req=1",
                     "PJ_REPEAT|kind=pg|pj=榴弹|pj_t=Repeat|cost_t=|meets_req=1|visible=1"],
    }


def export(seq, date=D1, world=None, *, load=1, kind="new_campaign", rewind=0, changed=0, camp="c1",
           screen="UIFacilityGrid", v=V):
    body = [f"BEGIN|v={v}|seq={seq}|trigger=avenger_open|date={date}|history={seq}|realtime=1|load={load}"
            f"|load_kind={kind}|rewind={rewind}|campaign_changed={changed}|screen={screen}",
            f"CAMPAIGN|campaign={camp}|difficulty=d"]
    for name, recs in (base_world() if world is None else world).items():
        body += [f"SECTION|name={name}|count={len(recs)}", *recs]
    return [u(x) for x in body] + [f"END|seq={seq}|lines={len(body) + 1}"]


REGION = "REGION|region_id=9|region=西亚|region_t=T|continent_id=9|linked=|level="


def phase(seq):
    return [f"PHASE|phase=tactical|seq={seq}|campaign=c1|date={D2}|mission=m|mission_id=60"]


def rec(text, rtype):
    return [dict(p.partition("=")[::2] for p in line.split("|")[1:]) for line in text.splitlines()
            if line.split("|")[0] == rtype]


class ChangesTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def run_tool(self, *parts, base=None):
        lines = ["Log: Log file open, 12/16/26 18:36:56"]
        lines += [f"[{i:07.2f}] XSE: XSE|{x}" for i, x in enumerate(x for p in parts for x in p)]
        (self.dir / "Launch.log").write_bytes(("\r\n".join(lines) + "\r\n").encode())
        return xc.changes_text(str(self.dir), base=base)

    def diff(self, change):
        """Return the report for a mission between base_world() and a copy that change(world) edited."""
        w = base_world()
        change(w)
        return self.run_tool(export(1), phase(2), export(3, D3, w, load=2, kind="from_tactical"))

    def body(self, t):
        return [x for x in t.splitlines() if not x.startswith("#")]

    # --- choosing the base ---
    def test_no_change_is_ch_none(self):
        t = self.diff(lambda w: None)
        self.assertEqual(self.body(t), ["CH_NONE"])
        self.assertIn(f"# base: 1@{D1} screen=UIFacilityGrid (last export before the last tactical mission); now: 3@{D3}", t)
        self.assertNotIn("warning", t)

    def test_no_base_is_refused_not_unchanged(self):
        for parts in ([export(1)], [export(1), export(2, D3)], [phase(1), export(2)], [export(1), phase(2)]):
            t = self.run_tool(*parts)
            self.assertTrue(rec(t, "CH_REFUSED")[0]["why"].startswith("没有可比的导出"), t)
            self.assertNotIn("CH_NONE", t)

    def test_default_base_skips_a_run_of_phases(self):
        """A mission restarted from a tactical save logs several PHASE lines: the base is before the first."""
        t = self.run_tool(export(1), phase(2), export(3, D2, load=2, kind="from_tactical"), phase(4), phase(5),
                          phase(6), export(7, D3, load=3, kind="from_tactical"), export(8, D3, load=3, kind="from_tactical"))
        self.assertIn(f"# base: 3@{D2} ", t)

    def test_in_tactical_uses_the_previous_mission(self):
        t = self.run_tool(export(1), phase(2), export(3, D3, load=2, kind="from_tactical"), phase(4))
        self.assertIn(f"# base: 1@{D1} ", t)
        self.assertIn("this export is out of date", t)

    def test_given_base(self):
        logs = [export(1), export(2, D2), export(3, D3)]
        self.assertIn(f"# base: 2@{D2} screen=UIFacilityGrid (as asked)", self.run_tool(*logs, base=f"2@{D2}"))
        for bad, why in (("2", "must be seq@date"), (f"2@{D1}", "has date"), (f"9@{D1}", "no complete export"),
                         (f"3@{D3}", "is the latest export")):
            with self.assertRaisesRegex(xq.XseError, why):
                self.run_tool(*logs, base=bad)

    def test_phase_seq_is_not_a_base(self):
        with self.assertRaisesRegex(xq.XseError, "no complete export"):
            self.run_tool(export(1), phase(2), export(3, D3), base=f"2@{D2}")

    # --- loads in between ---
    def test_rewind_is_refused_with_the_earliest_base(self):
        t = self.run_tool(export(1), phase(2), export(3, D2, load=2, kind="save", rewind=1),
                          export(4, D2, load=2, kind="save"), export(5, D3, load=2, kind="save"))
        self.assertEqual(rec(t, "CH_REFUSED"), [{"why": "中间读过更早的存档", "base_ok": f"3@{D2}"}])
        t = self.run_tool(export(1), export(3, D2, load=2, kind="save", rewind=1), export(5, D3, load=2, kind="save"),
                          base=f"3@{D2}")
        self.assertEqual(self.body(t), ["CH_NONE"])

    def test_rewind_on_the_latest_has_no_base_yet(self):
        t = self.run_tool(export(1), phase(2), export(3, D1, load=2, kind="save", rewind=1))
        self.assertEqual(rec(t, "CH_REFUSED"), [{"why": "中间读过更早的存档"}])
        self.assertIn("no base exists yet", t)

    def test_other_campaign_is_refused(self):
        t = self.run_tool(export(1), phase(2), export(3, D2, load=2, kind="save", changed=1, camp="c2"),
                          export(4, D3, load=2, kind="save", camp="c2"))
        self.assertEqual(rec(t, "CH_REFUSED"), [{"why": "中间换过战役", "base_ok": f"3@{D2}"}])

    def test_save_load_is_compared_with_a_warning(self):
        t = self.run_tool(export(1), export(2, D3, load=2, kind="save"), base=f"1@{D1}")
        self.assertIn("# warning: 中间读过档,可能不是同一条分支", t)
        self.assertEqual(self.body(t), ["CH_NONE"])
        # A load that no export shows may have been a save load too.
        t = self.run_tool(export(1), export(2, D3, load=3, kind="from_tactical"), base=f"1@{D1}")
        self.assertIn("# warning", t)
        # The base's own load is before the comparison.
        t = self.run_tool(export(1, load=4, kind="save"), export(2, D3, load=4, kind="save"), base=f"1@{D1}")
        self.assertNotIn("# warning", t)

    def test_other_version_is_an_error(self):
        with self.assertRaisesRegex(xq.XseError, "format v1"):
            self.run_tool(export(1, v=1), phase(2), export(3, D3))

    # --- what changed ---
    def test_resources(self):
        def change(w):
            w["resources"] = [w["resources"][0].replace("supplies=100", "supplies=80").replace("contacts=5/7", "contacts=6/7")]
        self.assertEqual(rec(self.diff(change), "CH_RES"), [{"supplies": "100→80(-20)", "contacts": "5/7→6/7"}])

    def test_doom(self):
        def change(w):
            w["threats"] = ["AVATAR|doom=7/12", "DOOM_SOURCE|mission_id=51|source_t=MissionSource_AlienNetwork|region=西亚|doom=4",
                            *w["threats"][2:]]
            w["missions"] = [mission(51, "破坏设施", "MissionSource_AlienNetwork"), mission(60)]
        t = self.diff(change)
        self.assertEqual(rec(t, "CH_DOOM"), [{"doom": "4/12→7/12(+3)", "rest": "+1"}])   # +4 -2 by source
        self.assertEqual([(r["id"], r["doom"], r["chg"]) for r in rec(t, "CH_DOOM_SRC")],
                         [("50", "2→0(-2)", "消失"), ("51", "0→4(+4)", "出现")])

    def test_doom_acceleration(self):
        slow, fast = "AVATAR|doom=4/12", "AVATAR|doom=4/12|accelerating=1"
        for old, new, want in ((slow, fast, [{"accel": "开始"}]), (fast, slow, [{"accel": "结束"}]), (fast, fast, [])):
            with self.subTest(old=old, new=new):
                a, b = base_world(), base_world()
                a["threats"][0], b["threats"][0] = old, new
                t = self.run_tool(export(1, world=a), phase(2), export(3, D3, b, load=2, kind="from_tactical"))
                self.assertEqual(rec(t, "CH_DOOM"), want)

    def test_regions(self):
        def world(*levels):
            w = base_world()
            w["resistance"] = [f"REGION|region_id={i}|region=R{i}|region_t=T{i}|continent_id=9|level={level}|linked="
                               for i, level in enumerate(levels)]
            return w
        t = self.run_tool(export(1, world=world("outpost", "unlocked", "contact", "locked", "contact")), phase(2),
                          export(3, D3, world("unlocked", "contact", "outpost", "unlocked", "contact"),
                                 load=2, kind="from_tactical"))
        self.assertEqual(rec(t, "CH_REG"), [{"id": "0", "reg": "R0", "level": "有中继站→未联络"},
                                            {"id": "1", "reg": "R1", "level": "未联络→已联络"},
                                            {"id": "2", "reg": "R2", "level": "已联络→有中继站"}])

    def test_hidden_doom_meter(self):
        def change(w):
            w["threats"][0] = "AVATAR|doom=9/12|meter_hidden=1"
        self.assertEqual(rec(self.diff(change), "CH_DOOM"), [])

    def test_soldiers(self):
        def change(w):
            w["soldiers"] = [
                soldier(1, "Ann One", 4, **HURT), item(1, "PrimaryWeapon", "步枪", "AssaultRifle_CV"),
                "S_TRAIT|id=1|trait=怕火|trait_t=FearOfFire|desc=d", "S_TRAIT|id=1|trait=好|trait_t=G|desc=d|positive=1",
                soldier(2, "Bob Two", mental="eMentalState_Tired", will="9/40", kills=5),
                item(2, "Utility", "急救包", "Medikit"),
                soldier(4, "Dee Four", 5)]
        s = {r["id"]: r for r in rec(self.diff(change), "CH_SOLDIER")}
        self.assertEqual((s["1"]["r"], s["1"]["status"], s["1"]["hp"], s["1"]["trait"]),
                         ("军衔3→军衔4", "受伤4d", "3/6", "怕火"))
        self.assertEqual({k: v for k, v in s["2"].items() if k not in "idnrc"}, {"m": "疲惫"})
        self.assertEqual((s["3"]["chg"], s["4"]["chg"]), ("不在名单里了", "新加入"))

    def test_will_and_kills_alone_are_not_listed(self):
        def change(w):
            w["soldiers"][0] = soldier(1, "Ann One", will="20/40", kills=9)
        self.assertEqual(self.body(self.diff(change)), ["CH_NONE"])

    def test_healing_and_recovering_are_not_new_wounds(self):
        def pair(old, new):
            a, b = base_world(), base_world()
            a["soldiers"][0], b["soldiers"][0] = soldier(1, "Ann One", **old), soldier(1, "Ann One", **new)
            return rec(self.run_tool(export(1, world=a), phase(2), export(3, D3, b, load=2, kind="from_tactical")), "CH_SOLDIER")
        self.assertEqual(pair(HURT, {**HURT, "n": "2"}), [])
        self.assertEqual(pair(HURT, {}), [])
        self.assertEqual(pair(HURT, {**HURT, "n": "9"})[0]["status"], "受伤9d")            # hurt again
        self.assertEqual(pair({**HURT, "n": "2908854"}, HURT), [])                        # timer paused at launch
        self.assertEqual(pair(dict(mental="eMentalState_Shaken"), dict(mental="eMentalState_Tired")), [])

    def test_captured(self):
        def change(w):
            w["soldiers"][0] = soldier(1, "Ann One", extra="|captured=1|captor=术士 K|captor_t=Chosen_Warlock")
        s = rec(self.diff(change), "CH_SOLDIER")
        self.assertEqual([(r["id"], r["captor"]) for r in s], [("1", "术士 K")])

    def test_bond_newly_ready(self):
        def change(w):
            w["soldiers"][-1] = cohesion(1, 2, "Bob Two")
        self.assertEqual(rec(self.diff(change), "CH_BOND"), [{"ids": "Ann#1,Bob#2", "bond_to": "L1"}])
        w = base_world()
        change(w)
        t = self.run_tool(export(1, world=w), phase(2), export(3, D3, w, load=2, kind="from_tactical"))
        self.assertEqual(rec(t, "CH_BOND"), [])

    def test_missions(self):
        def change(w):
            w["missions"] = [w["missions"][0], mission(61, "新任务", "MissionSource_Council")]
        m = rec(self.diff(change), "CH_MIS")
        self.assertEqual([(r["chg"], r["id"], r["source_t"]) for r in m],
                         [("出现", "61", "MissionSource_Council"), ("消失", "60", "MissionSource_GuerillaOp")])
        self.assertNotIn("rw", m[1])

    def test_done(self):
        def change(w):
            w["research"] = ["R_DONE|tech=甲|tech_t=TechA", "R_DONE|tech=线索|tech_t=Lead|times=2", "R_DONE|tech=乙|tech_t=TechB"]
            w["proving_ground"] = []
            w["facilities"] = [room(1, "facility", "电力"), room(2, "under_construction", "通讯"), room(3, "facility", "实验室")]
            w["covert_actions"] = [covert(71, "侦察", "in_progress")]
        # 榴弹 is repeatable: finished or taken out of the queue cannot be told, so it is not reported.
        self.assertEqual({r["kind"]: r["items"] for r in rec(self.diff(change), "CH_DONE")},
                         {"lab": "线索,乙", "pg": "重甲", "facility": "电力", "covert": "招募"})

    def test_cancelled_pg_project_is_not_done(self):
        def change(w):
            w["proving_ground"] = []
            w["projects"].append("PJ|kind=pg|pj=重甲|pj_t=OneTime|visible=1|cost_t=|meets_req=1")
        self.assertEqual(rec(self.diff(change), "CH_DONE"), [])

    def test_dark_events(self):
        def change(w):
            w["threats"][2:5] = [dark(80, "合金垫料", "active"), dark(82, "真名", "pending"), dark(83, "新的", "pending")]
        self.assertEqual({r["id"]: (r["n"], r["chg"]) for r in rec(self.diff(change), "CH_DARK")},
                         {"80": ("合金垫料", "准备中→进行中"), "81": ("关门", "准备中→无"), "82": ("真名", "已揭示"),
                          "83": ("新的", "无→准备中")})

    def test_chosen(self):
        def change(w):
            w["threats"][5:] = [
                "CHOSEN|chosen_id=90|known=1|chosen=K|class=术士|chosen_t=Chosen_Warlock|kn_level=2|hunt_stage=2",
                "CHOSEN|chosen_id=91|known=1|chosen=H|class=猎人|chosen_t=Chosen_Hunter|kn_level=0|hunt_stage=0"]
        c = rec(self.diff(change), "CH_CHOSEN")
        self.assertEqual(c, [{"id": "90", "n": "术士", "know": "破坏者→哨兵", "hunt": "1→2"},
                             {"id": "91", "n": "猎人", "chg": "首次遇到"}])

    def test_chosen_defeated(self):
        def change(w):
            w["threats"][5] = "CHOSEN|chosen_id=90|known=1|chosen=K|class=术士|chosen_t=Chosen_Warlock|defeated=1|hunt_stage=1"
        self.assertEqual(rec(self.diff(change), "CH_CHOSEN"), [{"id": "90", "n": "术士", "defeated": "1"}])

    # --- items ---
    def test_moving_gear_is_no_change(self):
        """Gear, an upgrade and a kit move between the storage and soldiers; the infinite rifle is swapped out."""
        def change(w):
            w["inventory"] = [x for x in w["inventory"] if "ChosenSword" not in x and "AimUpgrade" not in x]
            w["inventory"].append(inv("急救包", "Medikit", 1, "heal"))
            w["soldiers"] = [
                soldier(1, "Ann One"), item(1, "SecondaryWeapon", "太刀", "ChosenSword_XCOM"),
                soldier(2, "Bob Two"), item(2, "PrimaryWeapon", "步枪", "AssaultRifle_CV",
                                            "|upg_slots=1|upg_used=1|upgrades=瞄准镜|upgrades_t=AimUpgrade_Bsc"),
                soldier(3, "Cid Three"), cohesion(1, 2, "Bob Two", ready=False)]
        self.assertEqual(self.body(self.diff(change)), ["CH_NONE"])

    def test_items_gained_and_lost(self):
        def change(w):
            w["inventory"] = [*w["inventory"][:1], inv("外星合金", "AlienAlloy", 99, "Resource"),
                              inv("灰人尸体", "CorpseSectoid", 5, "Resource"), inv("蛇尸体", "CorpseViper", 1, "Resource"),
                              inv("瞄准镜", "AimUpgrade_Bsc", 2, "Upgrade"),
                              inv("加农炮", "Cannon_BM", 1, extra="|modified=1|upgrades=枪托|upgrades_t=Stock"),
                              inv("芯片", "PCS", 1, "CombatSim"), inv("数据", "Datapad", 1, "Utility")]
        self.assertEqual({r["kind"]: r["items"] for r in rec(self.diff(change), "CH_ITEM")},
                         {"weapon": "加农炮 +1,太刀 -1", "upg": "枪托 +1,瞄准镜 +1", "pcs": "芯片 +1", "item": "数据 +1",
                          "corpse": "灰人尸体 +2,蛇尸体 +1"})   # alloys belong to CH_RES

    def test_attached_parts_are_not_items(self):
        def change(w):
            w["soldiers"].insert(1, item(1, "TertiaryWeapon", "战斧", "AlienHunterAxeThrown_MG"))
            w["soldiers"].insert(1, item(1, "SecondaryWeapon", "", "WristBladeLeft_MG"))
        self.assertEqual(self.body(self.diff(change)), ["CH_NONE"])

    def test_missing_sections(self):
        """An export without a section (cut short, status error) reports nothing for it instead of failing."""
        self.assertEqual(self.body(self.diff(lambda w: w.pop("inventory"))), ["CH_NONE"])
        self.assertEqual(rec(self.diff(lambda w: w.pop("covert_actions")), "CH_DONE"), [])

    def test_short_keys(self):
        def change(w):
            w["soldiers"] = [soldier(1, "Ann One", 4, **HURT)]
            w["missions"] = []
            w["threats"] = ["AVATAR|doom=5/12|lose_timer=1d2h3m|accelerating=1"]
            w["inventory"] = w["inventory"][:2]
            w["resistance"] = [REGION + "contact"]
        old, new = (base_world() | {"resistance": [REGION + "outpost"]} for _ in range(2))
        change(new)
        t = self.run_tool(export(1, world=old), phase(2), export(3, D3, new, load=2, kind="from_tactical"))
        keys = {k for line in self.body(t) for k in (p.split("=", 1)[0] for p in line.split("|")[1:])}
        self.assertLessEqual(keys, set(xr.SHORT_KEYS))

    def test_command_line(self):
        self.diff(lambda w: None)
        self.assertEqual(xq.main(["changes", "--log-path", str(self.dir), "--base", "1"]), 1)

    def test_real_logs(self):
        paths = [p for p in os.environ.get("XSE_CHANGES_LOGS", "").split(os.pathsep) if p]
        if not paths:
            self.skipTest("set XSE_CHANGES_LOGS to real logs")
        for p in paths:
            with self.subTest(log=p):
                self.assertIn("CH_", xc.changes_text(p))


if __name__ == "__main__":
    unittest.main()
