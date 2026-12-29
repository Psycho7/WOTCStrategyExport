"""Tests for tools/xse_guerrilla.py (FORMAT.md, 游击选择), using only the standard library.

Run with:
    uv run python -m unittest discover -s tools/tests -p "test_*.py"

Test logs are written to a temporary folder. Set XSE_GUERRILLA_LOGS to real Launch.log paths
(separated by os.pathsep) to also check the length cap on real exports with guerrilla ops.
"""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import xse_query as xq  # noqa: E402
import xse_report as xr  # noqa: E402
import xse_guerrilla as xg  # noqa: E402

V = xq.load_spec()["version"]
CAP = 2000


def u(s):
    """Escape non-ASCII text the way the exporter does (\\uXXXX)."""
    return "".join(c if ord(c) < 128 else "\\u%04X" % ord(c) for c in s)


def soldier(sid, name, rank_n, cls, cls_t, status="可供使用", n="", unit="", hq="eStatus_Active",
            mental="准备", mental_t="eMentalState_Ready", can_deploy="1", extra=""):
    return u(f"SOLDIER|id={sid}|name={name}|nick=|rank=r|rank_n={rank_n}|class={cls}|class_t={cls_t}"
             f"|char_t=Soldier|status={status}|status_n={n}|status_unit={unit}|hq_status={hq}"
             f"|can_deploy={can_deploy}|mental={mental}|mental_t={mental_t}|will=40/40|hp=5/5|aim=70|mob=12"
             f"|def=0|dodge=0|hack=0|psi=0|in_squad=0|util_slots=1|util_used=0|pcs_slots=1|armor=0{extra}")


GUERRILLA = "source=游击行动|source_t=MissionSource_GuerillaOp"


def mission(mid, name, mt, reg, diff, reward, source=GUERRILLA, extra=""):
    return u(f"MISSION|id={mid}|{source}|mission={name}|mission_t={mt}|op=op|region={reg}|region_t=R"
             f"|difficulty={diff}|reward={reward}|expires_h=23|expiring=1|can_launch=1|squad_max=6{extra}")


def export(missions=None, soldiers=None, threats=None, resources=True, seq=1, covert=None):
    body = [f"BEGIN|v={V}|seq={seq}|trigger=gops_open|date=2035-09-18T09:06|history=1|realtime=1|load=1"
            "|load_kind=save|rewind=0|campaign_changed=0|screen=UIMission_GOps",
            "CAMPAIGN|campaign=c|difficulty=d"]
    if resources:
        body += ["SECTION|name=resources|count=1", "RESOURCES|supplies=39|intel=129|alloys=1|elerium=1"]
    if soldiers is not None:
        body += [f"SECTION|name=soldiers|count={sum(1 for s in soldiers if s.startswith('SOLDIER|'))}"] + soldiers
    if missions is not None:
        body += [f"SECTION|name=missions|count={sum(1 for m in missions if m.startswith('MISSION|'))}"] + missions
    if covert is not None:
        body += [f"SECTION|name=covert_actions|count={sum(1 for c in covert if c.startswith('COVERT|'))}"] + covert
    if threats is not None:
        body += [f"SECTION|name=threats|count={sum(1 for t in threats if t.startswith('DARK_EVENT|'))}"] + threats
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def log_text(bodies):
    lines = ["Log: Log file open, 12/17/26 11:00:00", "Init: synthetic"]
    lines += [f"[0006.{i:02d}] XSE: XSE|{b}" for i, b in enumerate(bodies)]
    return "\r\n".join(lines) + "\r\n"


# A U-a style scene (09-18): three ops, one other mission, a hidden event and a soldier reward.
SOLDIERS = [
    soldier(457, "Harald Larsen", 7, "游侠", "Ranger", status="轻伤", n="1", unit="天", hq="eStatus_Healing",
            mental="疲惫", mental_t="eMentalState_Tired", can_deploy="0"),
    soldier(469, "Adam Taylor", 7, "神枪手", "Sharpshooter", status="疲惫", n="9", unit="天",
            mental="疲惫", mental_t="eMentalState_Tired"),
    soldier(416, "Lily Levi", 7, "游侠", "Ranger"),
    soldier(525, "Kenji Ogawa", 7, "灵能士兵", "PsiOperative", status="安慰训练中", n="2", unit="天",
            hq="eStatus_PsiTraining"),
    soldier(428, "Tracy Weaver", 6, "死神", "Reaper", status="动摇", n="13", unit="天",
            mental="动摇", mental_t="eMentalState_Shaken", can_deploy="0"),
    soldier(433, "Tom Ferguson", 3, "榴弹兵", "Grenadier", status="执行隐秘行动中", n="3", unit="天",
            hq="eStatus_CovertAction", can_deploy="0"),
    soldier(883, "Rosa Martinez", 5, "游侠", "Ranger"),
    soldier(53689, "Boris Bogdanov", 4, "游侠", "Ranger", can_deploy="", extra="|captured=1"),
]
MISSIONS = [
    mission(85564, "破坏外星人设施", "SabotageAlienFacility", "东欧", "困难", "",
            source="source=外星设施|source_t=MissionSource_AlienNetwork"),
    u("M_REWARD|id=85564|reward=|reward_t=Reward_None"),
    mission(90953, "消灭战地指挥官", "NeutralizeFieldCommander", "东亚", "极难", "65 情报"),
    u("M_REWARD|id=90953|reward=65 情报|reward_t=Reward_Intel"),
    u("M_SITREP|id=90953|sitrep=地区侦查|sitrep_t=LocationScout|negative=0|desc=x"),
    u("M_DARKEVENT|id=90953|hidden=1|de=隐藏事件|de_t=HIDDEN|pre=|de_id=633"),
    u("M_CHOSEN|id=90953|chosen=Kon-Rai Balladhur|class=术士|chosen_t=Chosen_Warlock"),
    mission(90955, "破坏信号发射器", "SabotageTransmitter", "新北极地区", "困难", "213 补给"),
    u("M_REWARD|id=90955|reward=213 补给|reward_t=Reward_Supplies"),
    u("M_SITREP|id=90955|sitrep=自动防御设备|sitrep_t=AutomatedDefenses|negative=1|desc=炮塔守卫着该区域。"),
    u("M_DARKEVENT|id=90955|hidden=0|de=新建设|de_t=DarkEvent_NewConstruction|summary=长说明。"
      "|pre=外星人设施倒计时减少2 周|de_id=629"),
    mission(90965, "保护装置", "ProtectDevice", "新印度", "极难", "上校 Lok Xiao - 游侠"),
    u("M_REWARD|id=90965|reward=上校 Lok Xiao - 游侠|reward_t=Reward_Soldier"),
    u("M_SITREP|id=90965|hidden=1"),
    u("M_DARKEVENT|id=90965|hidden=0|de=变种人密封式护甲|de_t=DarkEvent_SealedArmor"
      "|summary=所有变种人士兵完全免疫毒素。|pre=|de_id=631"),
]
THREATS = [
    "AVATAR|doom=5/12|facility_doom_h=810|fortress_doom_h=174|new_facility_weeks=1|retaliation_weeks=2",
    u("DARK_EVENT|de_id=629|list=pending|de=新建设|de_t=DarkEvent_NewConstruction|summary=s"),
    u("DARK_EVENT|de_id=633|list=pending|de=隐藏事件|secret=1|cost=20 情报|cost_t=Intel:20|afford=1"),
    u("DARK_EVENT|de_id=612|list=active|de=附带损害|de_t=DarkEvent_CollateralDamage|summary=s"),
]


class GuerrillaTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xse_guerrilla_test_"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def run_tool(self, body, **kw):
        p = self.dir / "Launch.log"
        p.write_bytes(log_text(body).encode("utf-8"))
        return xg.guerrilla_text(str(p), **kw)

    def lines(self, text, rtype):
        return [ln for ln in text.splitlines() if ln.startswith(rtype + "|")]

    def fields(self, line):
        return dict(p.split("=", 1) for p in line.split("|")[1:])

    def test_scene(self):
        text = self.run_tool(export(MISSIONS, SOLDIERS, THREATS))
        self.assertTrue(text.startswith("# guerrilla v=2 | export seq=1"), text)
        ctx = self.fields(self.lines(text, "GU_CTX")[0])
        self.assertEqual(ctx["supplies"], "39")
        self.assertEqual(ctx["intel"], "129")
        self.assertEqual(ctx["doom"], "5/12")
        self.assertEqual(ctx["new_fac_w"], "1")
        # can_deploy=1: Adam, Lily, Kenji, Rosa; Adam is tired. Captured Boris is not counted.
        self.assertEqual(ctx["deploy"], "4(疲惫1)")   # same key and form as timeline
        # Roster order: rank_n high first, then id. Ready Lily and psi-training Kenji are not listed.
        # out: only who cannot deploy (Harald is injured and tired); tired Adam can deploy, so he is in tired.
        self.assertEqual(ctx["out"], "Harald#457(轻伤1d/疲惫),Tracy#428(动摇13d),Tom#433(执行隐秘行动中3d)")
        self.assertEqual(ctx["tired"], "Adam#469(9d)")
        gu = [self.fields(ln) for ln in self.lines(text, "GU")]
        self.assertEqual([g["id"] for g in gu], ["90953", "90955", "90965"])   # not the alien facility
        a, b, c = gu
        self.assertEqual(a["de"], "隐藏事件(揭示20 情报)")   # the game's cost text
        self.assertEqual(a["chosen"], "术士")
        self.assertNotIn("sitrep", a)               # positive sitreps are left out
        self.assertEqual(self.fields(self.lines(text, "GU")[2])["sitrep"], "隐藏")   # the op hides its sitreps
        self.assertEqual(a["t"], "NeutralizeFieldCommander")
        self.assertEqual(b["de"], "新建设:外星人设施倒计时减少2 周")   # the GOps screen text (pre)
        self.assertEqual(b["sitrep"], "自动防御设备:炮塔守卫着该区域")   # effect from desc, no 。
        self.assertEqual(b["rw"], "213 补给")
        self.assertEqual(c["de"], "变种人密封式护甲:所有变种人士兵完全免疫毒素")  # summary when pre is empty
        self.assertNotIn("chosen", c)
        self.assertNotIn("same_class", c)            # no v13 class on the reward
        self.assertNotIn("expires_h", text)          # spoiler, and not part of this report
        self.assertNotIn("spoiler=1", text)
        self.assertLess(len(text), CAP)

    def test_top_limits_main_force(self):
        text = self.run_tool(export(MISSIONS, SOLDIERS, THREATS), top=3)   # Lily, Harald, Adam
        ctx = self.fields(self.lines(text, "GU_CTX")[0])
        self.assertEqual(ctx["out"], "Harald#457(轻伤1d/疲惫)")
        self.assertEqual(ctx["tired"], "Adam#469(9d)")

    def test_covert_time_from_the_action(self):
        # Tom is in a slot of the running covert action: its COVERT.hours, not the status days.
        covert = [u("COVERT|action_id=93440|status=in_progress|faction=死神|faction_t=Faction_Reapers|objective=o"
                    "|action=英雄的礼遇|action_t=CovertAction_RecruitExtraFactionSoldier|hours=50|days=3|location=l"
                    "|cost=|cost_t=|afford=1"),
                  "CA_STAFF|action_id=93440|slot=0|required=1|type=soldier|slot_t=S|unit_id=433"]
        text = self.run_tool(export(MISSIONS, SOLDIERS, THREATS, covert=covert))
        self.assertTrue(self.fields(self.lines(text, "GU_CTX")[0])["out"].endswith(",Tom#433(执行隐秘行动中50h)"))
        self.assertNotIn("# not shown in the game UI", text)   # reports name no uiHidden fields

    def test_v13_fields(self):
        missions = [m.replace("reward_t=Reward_Soldier", "reward_t=Reward_Soldier|unit_id=90970"
                              + u("|rank=上校|class=游侠|class_t=Ranger")) for m in MISSIONS]
        missions = [m + "|appear_pct=50|spawns=1" if m.startswith("M_CHOSEN|") else m for m in missions]
        body = export(missions, SOLDIERS, THREATS)
        player = self.run_tool(body)
        c = self.fields(self.lines(player, "GU")[2])
        self.assertEqual(c["same_class"], "游侠3")   # Harald, Lily, Rosa; captured Boris is not counted
        a = self.fields(self.lines(player, "GU")[0])
        self.assertEqual(a["appear"], "50")
        if "spawns" in xq.load_spec()["records"]["M_CHOSEN"].get("spoiler", ()):
            self.assertNotIn("spawns", a)
            every = self.run_tool(body, visibility="all")
            a = self.fields(self.lines(every, "GU")[0])
            self.assertEqual(a["spawns"], "1")
            self.assertEqual(a["spoiler"], "1")
            self.assertIn("M_CHOSEN.spawns", every)

    def test_appear_held_by_the_gap(self):
        # appear_pct=0 while fewer missions than RULES.chosen_gap passed since any Chosen appeared.
        missions = [m + "|appear_pct=0|spawns=0" if m.startswith("M_CHOSEN|") else m for m in MISSIONS]
        rules = "RULES|chosen_gap=3"

        def appear(since, rules=rules):
            threats = [THREATS[0] + (f"|chosen_missions_since={since}" if since is not None else "")] + THREATS[1:]
            text = self.run_tool(export(missions, SOLDIERS, threats + ([rules] if rules else [])))
            return self.fields(self.lines(text, "GU")[0])["appear"], text

        a, text = appear(1)
        self.assertEqual(a, "0(距上次天选者出场1个任务，满3个后才可能出场)")
        self.assertNotIn("# not shown in the game UI", text)   # reports name no uiHidden fields
        self.assertEqual(appear(3)[0], "0")      # the gap is met: 0 for another reason
        self.assertEqual(appear(None)[0], "0")   # no counter in the export
        self.assertEqual(appear(1, rules=None)[0], "0")   # no RULES.chosen_gap

    def test_secret_costs_differ(self):
        threats = THREATS + [u("DARK_EVENT|de_id=640|list=pending|de=隐藏事件|secret=1|cost=30 情报"
                               "|cost_t=Intel:30|afford=1")]
        text = self.run_tool(export(MISSIONS, SOLDIERS, threats))
        self.assertEqual(self.fields(self.lines(text, "GU")[0])["de"], "隐藏事件(揭示20 情报)")
        # M_DARKEVENT.de_id names the exact DARK_EVENT, so only its cost is given.
        missions = [m.replace("|de_id=633", "|de_id=640") for m in MISSIONS]
        text = self.run_tool(export(missions, SOLDIERS, threats))
        self.assertEqual(self.fields(self.lines(text, "GU")[0])["de"], "隐藏事件(揭示30 情报)")

    def test_dark_event_duration(self):
        # The DARK_EVENT with the same de_id gives how long the event lasts once active (not shown in the UI).
        def de(extra):
            threats = [t + extra if "de_id=629" in t or "de_id=631" in t else t
                       for t in THREATS + [u("DARK_EVENT|de_id=631|list=pending|de=变种人密封式护甲|de_t=DarkEvent_SealedArmor|summary=s")]]
            gu = self.lines(self.run_tool(export(MISSIONS, SOLDIERS, threats)), "GU")
            return self.fields(gu[1])["de"], self.fields(gu[2])["de"]
        self.assertEqual(de("|dur_d=14-21"), ("新建设:外星人设施倒计时减少2 周(持续14-21天)",
                                              "变种人密封式护甲:所有变种人士兵完全免疫毒素(持续14-21天)"))
        self.assertEqual(de("|until_supply_drop=1")[0], "新建设:外星人设施倒计时减少2 周(持续到下次补给空投)")
        self.assertEqual(de("|infinite=1")[0], "新建设:外星人设施倒计时减少2 周(永久)")
        self.assertEqual(de("")[0], "新建设:外星人设施倒计时减少2 周")   # one-time event
        # end_h is a spoiler and never reaches the player view.
        self.assertNotIn("end_h", self.run_tool(export(MISSIONS, SOLDIERS, [t + "|end_h=50" if t.startswith("DARK_EVENT|") else t for t in THREATS])))

    def test_cannot_launch(self):
        missions = [m.replace("can_launch=1", "can_launch=0|launch_block=" + u("需要上校"))
                    if m.startswith("MISSION|id=90955") else m for m in MISSIONS]
        b = self.fields(self.lines(self.run_tool(export(missions, SOLDIERS, THREATS)), "GU")[1])
        self.assertEqual(b["can_launch"], "0")
        self.assertEqual(b["launch_block"], "需要上校")
        a = self.fields(self.lines(self.run_tool(export(MISSIONS, SOLDIERS, THREATS)), "GU")[0])
        self.assertNotIn("can_launch", a)

    def test_no_guerrilla_ops(self):
        text = self.run_tool(export(MISSIONS[:2], SOLDIERS, THREATS))
        body = [ln for ln in text.splitlines() if not ln.startswith("#")]
        self.assertEqual(body, ["GU|cnt=0"])

    def test_missing_records(self):
        text = self.run_tool(export(MISSIONS, None, None, resources=False))
        self.assertNotIn("GU_CTX", text)   # nothing to say: no resources, Avatar or soldiers
        self.assertEqual(self.fields(self.lines(text, "GU")[0])["de"], "隐藏事件")   # no DARK_EVENT to match

    def test_short_keys(self):
        """Every key the report writes is a shared short key (xse_report.SHORT_KEYS)."""
        missions = [m.replace("can_launch=1", "can_launch=0|launch_block=x") for m in MISSIONS]
        missions = [m + "|appear_pct=50|spawns=1" if m.startswith("M_CHOSEN|") else m for m in missions]
        for vis in ("player", "all"):
            text = self.run_tool(export(missions, SOLDIERS, THREATS), visibility=vis)
            self.assertIn("tired=", text)
            keys = {p.split("=", 1)[0] for line in text.splitlines() if not line.startswith("#")
                    for p in line.split("|")[1:]}
            self.assertLessEqual(keys, set(xr.SHORT_KEYS))

    def test_bad_visibility(self):
        with self.assertRaises(xq.XseError):
            self.run_tool(export(MISSIONS, SOLDIERS, THREATS), visibility="spoiler")

    @unittest.skipUnless(os.environ.get("XSE_GUERRILLA_LOGS"), "set XSE_GUERRILLA_LOGS to real logs")
    def test_cap_on_real_logs(self):
        for path in os.environ["XSE_GUERRILLA_LOGS"].split(os.pathsep):
            for vis in ("player", "all"):
                text = xg.guerrilla_text(path, visibility=vis)
                self.assertLess(len(text), CAP, path)
                self.assertTrue(any(ln.startswith("GU|") for ln in text.splitlines()), path)


if __name__ == "__main__":
    unittest.main()
